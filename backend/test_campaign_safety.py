"""Sprint A regression tests with disposable storage and no live providers."""
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

import main
from services.readiness import media_digest
from agents import planner_agent as db
from agents.review_packaging_agent import run_review_packaging_agent


class CampaignSafetyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "outputs"
        self.root.mkdir()
        for target, attr, value in [(main, "__file__", tmp.name + "/main.py"),
                                    (db, "DB_PATH", tmp.name + "/state.sqlite")]:
            context = patch.object(target, attr, value)
            context.start()
            self.addCleanup(context.stop)
        self.a, self.b = TestClient(main.app), TestClient(main.app)
        for name in ("alpha", "beta"):
            folder = self.root / name
            folder.mkdir()
            posts, reels = [], []
            for day in range(1, 8):
                if day in (2, 5):
                    file = folder / f"{day}.mp4"
                    file.write_bytes(b"reel")
                    reels.append(dict(day=day, approved=True, video_file_path=str(file),reviewed_sha256=media_digest(file), script="test", voiceover_text="test"))
                else:
                    file = folder / f"{day}.png"
                    Image.new("RGB", (1080, 1350)).save(file)
                    posts.append(dict(day=day, image_file_path=str(file), source_path=str(file),
                                      approved=True, reviewed_sha256=media_digest(file), caption="A caption long enough to pass the automated check today.",
                                      image_prompt="coffee", hashtags=list("abcde")))
            paths = {k: str(folder) for k in ("analysis","strategy","content_plan","logs","source_pack","posts")}
            paths["spend_log"] = str(folder / "log.csv")
            self.checks = [dict(day=p["day"], item=f"Day {p['day']} Gemini poster review",
                                status="pass", note="Reviewed") for p in posts]
            state = dict(campaign_id=name, campaign_name=name, created_at="today", posts=posts, reels=reels,
                         business_details=dict(name=name), strategy=dict(objective=name),
                         business_analysis={}, content_plan={}, source_pack={}, execution_logs=[],
                         errors=[], spend_log=[], config=dict(paths=paths),
                         review_report=dict(ready_for_export=True, checks=self.checks))
            db.save_state_to_db(main.SESSION_ID, state)

    def test_cover_export_requires_reviewed_bytes(self):
        state = db.load_state_from_db("campaign:alpha")
        cover = self.root / "alpha" / "cover.png"
        Image.new("RGB", (1080, 1920)).save(cover)
        state["reels"][0].update(thumbnail_file_path=str(cover), cover_sha256=media_digest(cover))
        db.save_state_to_db(main.SESSION_ID, state)
        url = "/api/campaign/export?campaign_id=alpha&revision=2"
        with zipfile.ZipFile(io.BytesIO(self.a.get(url).content)) as package:
            self.assertEqual(package.read("alpha/cover.png"), cover.read_bytes())
        cover.write_bytes(b"changed")
        self.assertEqual(self.a.get(url).status_code, 409)

    def test_two_tabs_and_export(self):
        a = self.a.post("/api/campaigns/alpha/open").json()["state"]
        self.b.post("/api/campaigns/beta/open")
        self.assertEqual(self.a.get("/api/campaign/state?campaign_id=alpha").json()["state"]["campaign_id"], "alpha")
        self.assertEqual(self.a.get("/api/campaign/export").status_code, 422)
        url = "/api/campaign/export?campaign_id=alpha&revision=1"
        response = self.a.get(url)
        self.assertEqual(response.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            self.assertEqual(json.loads(archive.read("business_details.json"))["name"], "alpha")
            self.assertNotIn("beta/1.png", archive.namelist())
        db.save_state_to_db(main.SESSION_ID, a)
        self.assertEqual(self.a.get(url).status_code, 409)

    def test_strategy_scoped_and_versioned(self):
        for name in ("alpha","beta"):
            s = db.load_state_from_db("campaign:"+name)
            s["review_report"] = None
            db.save_state_to_db(main.SESSION_ID, s)
        body = dict(campaign_id="alpha", revision=2, objective="alpha promo", content_pillars=["news"], tone="soft")
        with patch.object(main, "_spawn_thread"):
            url = "/api/campaign/approve-phase2"
            self.assertEqual(self.a.post(url, json=body).status_code, 200)
            self.assertEqual(self.b.post(url, json=body).status_code, 409)
        self.assertEqual(db.load_state_from_db("campaign:alpha")["strategy"]["objective"], "alpha promo")
        self.assertEqual(db.load_state_from_db("campaign:beta")["strategy"]["objective"], "beta")

    def test_manual_review_and_undo(self):
        for name, status in (("alpha","warning"), ("beta","skipped")):
            s = db.load_state_from_db("campaign:"+name)
            s["review_report"]["checks"][0].update(status=status, note="Check text")
            db.save_state_to_db(main.SESSION_ID, s)
            self.assertEqual(s["review_report"]["status"], "manual")
            payload = dict(campaign_id=name, revision=2, action="approve", layout="cover", typography="Modern",
                           version=s["posts"][0]["image_file_path"], color="#123456", accent="#654321",
                           headline="Coffee", cta="Come in", caption="Demo")
            url = "/api/campaign/posts/1/studio"
            export = f"/api/campaign/export?campaign_id={name}&revision="
            self.assertEqual(self.a.get(export+"2").status_code, 409)
            self.assertEqual(self.a.post(url, json=payload).status_code, 409)
            payload["manual_review"] = True
            self.assertEqual(self.a.post(url, json=payload).status_code, 200)
            self.assertEqual(self.a.get(export+"3").status_code, 200)
            self.assertEqual(self.b.post(url, json=payload).status_code, 409)
            payload.update(action="unapprove", revision=3)
            self.assertEqual(self.a.post(url, json=payload).status_code, 200)
            self.assertEqual(self.a.get(export+"4").status_code, 409)

    def test_missing_legacy_review_needs_confirmation(self):
        state = db.load_state_from_db("campaign:alpha")
        state["review_report"]["checks"].pop()
        db.save_state_to_db(main.SESSION_ID, state)
        self.assertEqual(state["review_report"]["status"], "manual")
        self.assertEqual(state["review_report"]["pending_days"], [7])
        self.assertFalse(state["review_report"]["ready_for_export"])

    def test_resolved_failure_and_current_blocker(self):
        s = db.load_state_from_db("campaign:alpha")
        s["execution_logs"].append(dict(agent="ImageAgent", status="failed", message="Day 1: local preview"))
        result = dict(checks=[dict(item="copy",status="pass", note="ok")],
                      unsupported_claims_flagged=[],ready_for_export=True)
        info = dict(video_size=[1080,1920],duration=15,audio_found=True)
        with patch("agents.review_packaging_agent.ffmpeg_parse_infos",return_value=info), patch(
                "agents.review_packaging_agent.inspect_posts",return_value=self.checks), patch(
                "services.llm_client.LLMClient.generate_json",return_value=result):
            post = s["posts"][0]
            post["source_path"] = None
            run_review_packaging_agent(s)
            self.assertFalse(s["review_report"]["ready_for_export"])
            post["source_path"] = post["image_file_path"]
            run_review_packaging_agent(s)
            self.assertTrue(s["review_report"]["ready_for_export"])
            self.assertEqual(s["execution_logs"][0]["status"], "failed")
            result["unsupported_claims_flagged"] = ["invented discount"]
            run_review_packaging_agent(s)
            self.assertFalse(s["review_report"]["ready_for_export"])

    def test_history_roundtrip(self):
        from zipfile import ZipFile
        from io import BytesIO
        state = db.load_state_from_db("campaign:alpha")
        first = state["posts"][0]
        original = first["caption"]
        first.update(creative_brief=dict(layout="cover", headline="Morning", cta="Visit",
                                         typography="Editorial", framing="center"))
        db.save_state_to_db(main.SESSION_ID, state)
        body = dict(campaign_id="alpha", revision=state["revision"], version=first["image_file_path"],
                    layout="frame", headline="New headline", cta="Visit", typography="Modern",
                    color="#123456", accent="#eeeeee", caption="A new caption with enough text for a demo post.")
        def send(action, **extra):
            return self.a.post("/api/campaign/posts/1/studio", json={**body, "action":action, **extra})
        with patch("agents.review_packaging_agent.run_review_packaging_agent") as review:
            saved = send("save").json()["state"]
            new = saved["posts"][0]
            self.assertNotEqual(new["image_file_path"], first["image_file_path"])
            self.assertEqual(new["history"][0]["caption"], original)
            self.assertEqual(send("restore", history_index=0).status_code,409)
            body.update(revision=saved["revision"],version=new["image_file_path"])
            self.assertEqual(send("restore", history_index=3).status_code,404)
            restored = send("restore", history_index=0).json()["state"]
            post = restored["posts"][0]
            self.assertEqual(post["caption"], original)
            self.assertEqual(post["image_file_path"],first["image_file_path"])
            self.assertFalse(post["approved"])
            self.assertEqual(len(post["history"]),2)
            self.assertNotIn("history",post["history"][1])
            self.assertEqual(post["history"][1]["caption"],new["caption"])
            self.assertEqual(review.call_args.kwargs["visual_days"],{1})
            body.update(revision=restored["revision"],version=post["image_file_path"])
            approved = send("approve").json()["state"]
            response=self.a.get("/api/campaign/export?campaign_id=alpha&revision="+str(approved["revision"]))
            with ZipFile(BytesIO(response.content)) as z:
                self.assertNotIn("history",json.loads(z.read("posts.json"))[0])
            body.update(revision=approved["revision"])
            Path(new["image_file_path"]).unlink()
            self.assertEqual(send("restore",history_index=1).status_code,409)
