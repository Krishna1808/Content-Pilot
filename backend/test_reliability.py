"""Selective checks, retry isolation and workflow recovery."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from fastapi.testclient import TestClient
from PIL import Image

import main
from agents import planner_agent as db
from agents.review_packaging_agent import visual_checks
from services.usage import tracked
from services.visual_review import review_posters


class ReliabilityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        image = self.root / "poster.png"
        Image.new("RGB", (48, 48)).save(image)
        self.posts = [dict(day=i, image_file_path=str(image)) for i in (1, 3, 4, 6, 7)]
        checks = [dict(day=i["day"], item=f"Day {i['day']} Gemini poster review",
                       status="pass", note="Original") for i in self.posts]
        self.state = dict(posts=self.posts, review_report=dict(checks=checks))
        for context in (patch.object(db, "DB_PATH", str(self.root / "state.sqlite")),
                        patch.dict(os.environ, GEMINI_API_KEY="demo", GROQ_VISION_API_KEY="demo",
                                   VISION_PROVIDER="split")):
            context.start()
            self.addCleanup(context.stop)

    def test_selective_review_preserves_others(self):
        change = dict(day=6, status="warning", item="Day 6 Groq poster review", note="contrast")
        with patch("services.visual_review.gemini_batch") as first, patch(
                "services.visual_review.groq_batch", return_value=[change]) as second:
            old = visual_checks(self.state, self.posts, False, set())
            self.assertEqual(old, self.state["review_report"]["checks"])
            second.assert_not_called()
            new = visual_checks(self.state, self.posts, False, {6})
            first.assert_not_called()
            second.assert_called_once_with([self.posts[3]])
            self.assertEqual(new, old[:3] + [change] + old[4:])

    def test_caption_only_edit(self):
        post = self.posts[0]
        post.update(caption="Old", approved=True, creative_brief=dict(headline="Coffee", cta="Visit"))
        self.state.update(campaign_id="demo", revision=1, business_details=dict(name="Cafe"))
        body = dict(campaign_id="demo",revision=1, version=post["image_file_path"],action="save",
                    headline="Coffee",cta="Visit",layout="cover",color="#37473a",accent="#ebd5ac",
                    caption="New caption",typography="Editorial")
        with patch.object(main,"_get_current_state",return_value=self.state), patch.object(
                main,"save_state_to_db"), patch("services.studio.candidate") as render, patch(
                "agents.review_packaging_agent.run_review_packaging_agent") as validate:
            r = TestClient(main.app).post("/api/campaign/posts/1/studio",json=body)
            self.assertEqual(r.status_code,200)
            render.assert_not_called()
            validate.assert_called_once_with(self.state,repair=False,visual_days=set())
            self.assertFalse(post["approved"])
            self.assertEqual(post["caption"],"New caption")

    def test_provider_retry_and_metrics(self):
        def reply(url, **kwargs):
            if "googleapis" in url:
                if not failures:
                    failures.append(503)
                    return Mock(status_code=503, headers={})
                rows = [dict(day=i, verdict="pass", note="ok") for i in (1,3,4)]
                data = dict(candidates=[dict(content=dict(parts=[dict(text=json.dumps(rows))]))],
                            usageMetadata=dict(totalTokenCount=81))
            else:
                rows = [dict(day=i,verdict="pass",note="ok") for i in (6,7)]
                text = json.dumps(dict(reviews=rows))
                data = dict(choices=[dict(message=dict(content=text))],usage=dict(total_tokens=36))
            return Mock(status_code=200,headers={"x-ratelimit-remaining-tokens":"500"},
                        **{"json.return_value":data})
        failures = []
        with patch("requests.post",side_effect=reply),patch("services.usage.time.sleep") as delay:
            checks = tracked(self.state,review_posters,self.posts)
            self.assertEqual([c["status"] for c in checks],["pass"]*5)
            delay.assert_called_once_with(1)
            usage = self.state["api_usage"]
            self.assertEqual(usage["Gemini vision"]["requests"],2)
            self.assertEqual(usage["Gemini vision"]["errors"],1)
            self.assertEqual(usage["Groq vision"]["requests"],1)
            self.assertEqual(usage["Groq vision"]["tokens"],36)
            self.assertEqual(usage["Groq vision"]["remaining_tokens"],500)
            self.assertNotIn("demo", json.dumps(usage))

    def test_rate_limit_without_retry_hint_has_one_retry(self):
        with patch("requests.post", return_value=Mock(status_code=429, headers={})) as send, patch(
                "services.usage.time.sleep") as sleep:
            self.assertEqual(review_posters(self.posts[:1])[0]["status"], "skipped")
            self.assertEqual(send.call_count, 2)
            sleep.assert_called_once_with(2)

    def test_long_limit_does_not_block(self):
        with patch("requests.post",return_value=Mock(status_code=429,headers={"Retry-After":"60"})) as send:
            self.assertEqual(review_posters(self.posts[:1])[0]["status"],"skipped")
            send.assert_called_once()

    def test_retry_resumes_strategy_without_running_earlier_stages(self):
        state = dict(campaign_id="retry",config={},business_details={},execution_logs=[],
                     strategy=None, errors=[],spend_log=[])
        db.save_state_to_db(main.SESSION_ID,state)
        manager = db.WorkflowManager(main.SESSION_ID, {}, {})
        with patch.object(db,"run_strategy_agent",side_effect=RuntimeError("private")):
            failed = manager.run_from("StrategyAgent")
        self.assertNotIn("private",failed["stage_failure"])
        self.assertEqual(failed["resume_stage"],"StrategyAgent")
        failed["strategy"] = {"objective":"stale draft"}
        manager.save()
        def retry(s):
            self.assertIsNone(s["strategy"])
            self.assertFalse(s["config"]["settings"]["use_cache"])
            s["strategy"] = {"objective":"new goal"}
            return s
        with patch.object(db,"run_business_analysis_agent") as previous, patch.object(
                db,"run_strategy_agent",side_effect=retry):
            response = TestClient(main.app).post("/api/campaign/retry",
                json=dict(campaign_id="retry",revision=failed["revision"]))
            self.assertEqual(response.status_code,200)
            main._RUNNING_THREAD.join(5)
            previous.assert_not_called()
        saved = db.load_state_from_db("campaign:retry")
        self.assertNotIn("resume_stage",saved)
        self.assertEqual(saved["strategy"]["objective"],"new goal")
        self.assertEqual(saved["config"],{})
