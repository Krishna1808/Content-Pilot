"""Offline API regressions for the full campaign lifecycle."""
import io
import json
import os
import shutil
import tempfile
import unittest
import zipfile
from contextlib import chdir, ExitStack
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

import main
from agents import planner_agent as db


class PipelineTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        backend = Path(main.__file__).parent
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(chdir(root))
        for folder in ("templates", "config"):
            shutil.copytree(backend / folder, root / folder)
        stack.enter_context(patch.object(main, "__file__", str(root / "main.py")))
        stack.enter_context(patch.dict(os.environ, VISION_PROVIDER="split",
                                      GEMINI_API_KEY="test", GROQ_VISION_API_KEY="test"))
        stack.enter_context(patch("requests.post", side_effect=AssertionError("Unexpected network request")))
        stack.enter_context(patch("services.llm_client.LLMClient.generate_json", side_effect=self.write_copy))
        self.images = stack.enter_context(patch("services.image_client.ImageClient.generate",
                                                side_effect=self.generate))
        self.video = stack.enter_context(patch.object(db, "run_video_agent", side_effect=self.reels))
        stack.enter_context(patch("agents.review_packaging_agent.ffmpeg_parse_infos",
                                  return_value=dict(video_size=[1080,1920], duration=15, audio_found=True)))
        self.gemini = stack.enter_context(patch("services.visual_review.gemini_batch", side_effect=self.passed))
        self.groq = stack.enter_context(patch("services.visual_review.groq_batch", side_effect=self.passed))
        self.client = TestClient(main.app)
        self.plan = [dict(day=i, format="reel" if i in (2,5) else "post", topic="Beans",
                          content_idea="A cup", hook="Fresh coffee", cta="Visit us") for i in range(1,8)]
        self.copy_calls = []

    def write_copy(self, agent_name, **kwargs):
        self.copy_calls.append(agent_name)
        if agent_name == "PlannerAgent":
            return dict(products=["coffee"])
        if agent_name == "StrategyAgent":
            return dict(objective="Visit", target_audience="Readers", content_pillars=["Coffee"],
                        key_messages=["Morning"], ctas=["Visit"], tone="Warm",
                        format_mix={"posts":5}, justification="Weekend")
        if agent_name == "ContentPlannerAgent":
            return dict(days=self.plan)
        if agent_name == "ContentWriterAgent":
            return dict(posts=[dict(day=i, caption="A relaxed morning with a good book and a fresh cup of coffee.",
                                    hashtags=["#coffee"]*5, image_prompt="cup") for i in (1,3,4,6,7)],
                        reels=[dict(day=i, voiceover_text="Coffee", script="Coffee",
                                    scene_plan=[dict(scene=j, duration_sec=4, image_prompt="coffee",spoken=line)
                                                for j,line in enumerate(("Need a morning break?", "Take a seat by the window.",
                                                                        "Enjoy the warmth of a fresh cup of coffee.",
                                                                        "Bring a friend to visit us."),1)])
                               for i in (2,5)])
        if agent_name == "ReviewPackagingAgent":
            return dict(ready_for_export=True, unsupported_claims_flagged=[],
                        checks=[dict(item="Copy", status="pass", note="OK")])
        raise AssertionError(agent_name)

    def generate(self, prompt, size, path):
        Image.new("RGB", size, "brown").save(path)
        return True

    def reels(self, state):
        folder = Path(state["config"]["paths"]["reels"])
        folder.mkdir(exist_ok=True, parents=True)
        state["reels"] = []
        for day in (2,5):
            path = folder / f"{day}.mp4"
            path.write_bytes(b"video fixture")
            state["reels"].append(dict(day=day,video_file_path=str(path),script="Coffee",voiceover_text="Coffee"))
        state["execution_logs"].append(dict(agent="VideoAgent",status="success",message="done"))
        return state

    def passed(self, batch):
        return [dict(day=p["day"],item=f"Day {p['day']} AI poster review",status="pass",note="OK") for p in batch]

    def run_stage(self, route, payload):
        response = self.client.post("/api/campaign/"+route,json=payload)
        self.assertEqual(response.status_code,200,response.text)
        main._RUNNING_THREAD.join(10)
        self.assertFalse(main._RUNNING_THREAD.is_alive())
        return self.client.get("/api/campaign/state").json()["state"]

    def version(self,s):
        return dict(campaign_id=s["campaign_id"],revision=s["revision"])

    def campaign(self):
        s = self.run_stage("run-phase1",dict(prompt="Weekend coffee"))
        self.assertEqual(s["next_agent"],"HumanFeedbackAgent")
        self.assertEqual(self.images.call_count,0)
        return self.run_stage("approve-phase2",{**self.version(s),**s["strategy"]})

    def approve(self,s):
        for p in s["posts"]:
            data = dict(p["creative_brief"],**self.version(s),version=p["image_file_path"],
                        action="approve",caption=p["caption"],color="#112233",accent="#ccbbaa")
            r=self.client.post(f"/api/campaign/posts/{p['day']}/studio",json=data)
            self.assertEqual(r.status_code,200)
            s=r.json()["state"]
        if s["review_report"]["pending_reels"]:
            self.assertEqual(self.export(s).status_code,409)
            r = self.client.post("/api/campaign/review",json=dict(
                self.version(s), action="approve", days=s["review_report"]["pending_reels"], manual=True))
            self.assertEqual(r.status_code,200)
            s=r.json()["state"]
        return s

    def export(self,s):
        return self.client.get("/api/campaign/export",params=self.version(s))

    def test_full_flow_and_changed_asset(self):
        s=self.campaign()
        self.assertEqual(s["review_report"]["status"],"pending")
        self.assertEqual(self.export(s).status_code,409)
        approved=self.approve(s)
        with zipfile.ZipFile(io.BytesIO(self.export(approved).content)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(len(archive.namelist()),16)
            self.assertTrue(all(p["approved"] for p in json.loads(archive.read("posts.json"))))
        Path(s["posts"][0]["image_file_path"]).write_bytes(b"damaged")
        self.assertEqual(self.export(approved).status_code,409)

    def test_legacy_report_and_changed_reel(self):
        s=self.approve(self.campaign())
        s["posts"][0].pop("reviewed_sha256")
        db.save_state_to_db(main.SESSION_ID,s)
        self.assertEqual(self.export(s).status_code,409)
        s=self.run_stage("retry",self.version(s))
        self.assertEqual(s["review_report"]["pending_days"],[1])
        approved=self.approve(s)
        Path(approved["reels"][0]["video_file_path"]).write_bytes(b"replacement")
        self.assertEqual(self.export(approved).status_code,409)

    def test_image_outage_resumes_before_video(self):
        self.images.side_effect = lambda *args: False
        s = self.campaign()
        self.assertEqual(s["resume_stage"], "ImageAgent")
        self.video.assert_not_called()
        self.images.side_effect = self.generate
        recovered = self.run_stage("retry", self.version(s))
        self.assertEqual(recovered["review_report"]["status"], "pending")
        self.assertEqual(self.copy_calls.count("ContentWriterAgent"), 1)
        self.video.assert_called_once()

    def test_interruption_resumes_at_video(self):
        self.video.side_effect=RuntimeError("render interrupted")
        s=self.campaign()
        self.assertEqual(s["resume_stage"],"VideoAgent")
        self.assertEqual(self.export(s).status_code,409)
        self.video.side_effect=self.reels
        recovered=self.run_stage("retry",self.version(s))
        self.assertEqual(recovered["review_report"]["status"],"pending")
        self.assertEqual(self.images.call_count,5)
        self.assertEqual(self.copy_calls.count("ContentWriterAgent"),1)

    def test_no_cta_stops_before_image_generation(self):
        self.plan[0].pop("cta")
        s=self.campaign()
        self.assertEqual(s["resume_stage"],"ContentPlannerAgent")
        self.images.assert_not_called()

    def test_vision_outages(self):
        for provider,days in (("gemini",[1,3,4]),("groq",[6,7]),("both",[1,3,4,6,7])):
            with self.subTest(provider=provider):
                self.gemini.side_effect = self.passed if provider=="groq" else lambda batch: [
                    dict(item="Gemini poster review",status="skipped",note="unavailable")]
                self.groq.side_effect = self.passed if provider=="gemini" else lambda batch: [
                    dict(day=p["day"],item=f"Day {p['day']} Groq poster review",
                         status="skipped",note="unavailable") for p in batch]
                self.images.reset_mock()
                s=self.campaign()
                self.assertEqual(s["review_report"]["status"],"manual")
                self.assertEqual(self.export(s).status_code,409)
                self.gemini.side_effect=self.groq.side_effect=self.passed
                self.gemini.reset_mock()
                self.groq.reset_mock()
                s=self.run_stage("retry",self.version(s))
                self.assertEqual(s["review_report"]["status"],"pending")
                retried=[p["day"] for mock in (self.gemini,self.groq) for call in mock.call_args_list
                         for p in call.args[0]]
                self.assertEqual(retried,days)
                self.assertEqual(self.images.call_count,5)
