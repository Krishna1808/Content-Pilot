"""Run from backend with python -m unittest test_campaign."""
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

import main
from agents.content_planner_agent import run_content_planner_agent
from agents.strategy_agent import run_strategy_agent
from agents.trend_research_agent import run_trend_research_agent
from services.image_client import ImageClient


class CampaignTests(unittest.TestCase):
    def test_missing_keys_keep_brand(self):
        state = dict(business_details=dict(name="Paper", category="Books",
                     location="Delhi", audience="Readers", tone="Calm",
                     goal="Introduce handmade journals", usp="Handmade journals"),
                     config={}, errors=[], execution_logs=[], spend_log=[])
        run_trend_research_agent(state)
        with patch("services.llm_client.LLMClient.generate_json", side_effect=ValueError("key is not set")):
            run_strategy_agent(state)
            run_content_planner_agent(state)
        self.assertEqual(state["strategy"]["target_audience"], "Readers")
        self.assertNotRegex(str(state), "(?i)pune|café|coffee|bloom")
        self.assertEqual(len(state["content_plan"]["days"]), 7)
        self.assertEqual([log["status"] for log in state["execution_logs"][-2:]], ["failed", "failed"])

    def test_image_normalization(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "post.png"
            client = ImageClient({})
            with patch.object(client.generator, "generate", return_value=True):
                path.write_bytes(b"invalid")
                self.assertFalse(client.generate("test", (1080, 1350), path))
                Image.new("RGB", (686, 858)).save(path)
                self.assertTrue(client.generate("test", (1080, 1350), path))
                with Image.open(path) as result:
                    self.assertEqual(result.size, (1080, 1350))

    def test_export_gate(self):
        from services.readiness import media_digest
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "outputs"
            root.mkdir()
            checks = [dict(item=f"Day {day} Gemini poster review", status="pass")
                      for day in range(1, 6)]
            state = dict(posts=[], reels=[], review_report={"ready_for_export": False, "checks": checks})
            for i in range(7):
                path = root / str(i)
                path.write_bytes(b"fixture")
                group, key = ("posts", "image_file_path") if i < 5 else ("reels", "video_file_path")
                state[group].append({key: str(path), "day": i+1, "approved": True, "reviewed_sha256": media_digest(path)})
            (root / "old.png").write_bytes(b"old")
            with patch.object(main, "__file__", str(root.parent / "main.py")), patch.object(
                main, "_get_current_state", return_value=state
            ):
                client = TestClient(main.app)
                url = "/api/campaign/export?campaign_id=sample&revision=1"
                self.assertEqual(client.get(url).status_code, 409)
                state["review_report"] = {"ready_for_export": True, "checks": checks}
                response = client.get(url)
                self.assertEqual(response.status_code, 200)
                with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                    self.assertIsNone(archive.testzip())
                    self.assertNotIn("old.png", archive.namelist())
                    self.assertIn("posts.json", archive.namelist())
                state["posts"].pop()
                self.assertEqual(client.get(url).status_code, 409)

    def test_campaign_history(self):
        import os
        import shutil
        from contextlib import chdir
        backend = Path(main.__file__).parent
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp), patch.dict(os.environ, {"HF_LLM_KEY_1": "", "GROQ_API_KEY": ""}):
            shutil.copytree(backend / "templates", "templates")
            shutil.copytree(backend / "config", "config")
            client = TestClient(main.app)
            self.assertEqual(client.get("/api/campaigns").json(), [])
            def launch(name):
                brand = dict(id=name, name=name, category="Books", location="Delhi",
                             tone="Warm", usp="Handmade", audience="Readers",
                             color="#000000", accent="#FFFFFF")
                result = client.post("/api/campaign/run-phase1", json=dict(
                    name=name+" launch", prompt="Introduce the range", brand=brand))
                self.assertEqual(result.status_code, 200)
                main._RUNNING_THREAD.join(10)
                return client.get("/api/campaign/state").json()["state"]

            first = launch("Paper")
            self.assertTrue(first["strategy"])
            asset = Path(first["config"]["paths"]["posts"]) / "day_1.png"
            asset.parent.mkdir(parents=True)
            Image.new("RGB", (32, 32)).save(asset)
            first["posts"] = [{"image_file_path": str(asset)}]
            main.save_state_to_db(main.SESSION_ID, first)
            self.assertEqual(client.post("/api/campaign/reset").status_code, 200)
            self.assertIsNone(client.get("/api/campaign/state").json()["state"]["strategy"])
            second = launch("Ink")
            self.assertNotEqual(first["config"]["paths"]["posts"], second["config"]["paths"]["posts"])
            rows = client.get("/api/campaigns").json()
            self.assertEqual({row["brand_id"] for row in rows}, {"Paper", "Ink"})
            endpoint = "/api/campaigns/" + first["campaign_id"] + "/open"
            with patch.object(main, "_RUNNING_THREAD") as worker:
                worker.is_alive.return_value = True
                self.assertEqual(client.post(endpoint).status_code, 409)
            restored = client.post(endpoint).json()["state"]
            self.assertEqual(restored["campaign_name"], "Paper launch")
            self.assertTrue(Path(restored["posts"][0]["image_file_path"]).is_file())
            self.assertEqual(client.post("/api/campaigns/unknown/open").status_code, 404)
            self.assertEqual(len(client.get("/api/campaigns").json()), 2)

    def test_direct_providers(self):
        import base64
        import os
        from services.llm_client import LLMClient
        env = {"GROQ_API_KEY": "dummy", "CLOUDFLARE_ACCOUNT_ID": "0"*32,
               "CLOUDFLARE_API_TOKEN": "dummy"}
        with patch.dict(os.environ, env), patch("requests.post") as post:
            reply = post.return_value
            reply.status_code = 200
            reply.json.return_value = {"choices": [{"message": {"content": '{"ok":true}'}}]}
            client = LLMClient("business", {"settings": {"use_cache": False, "hf_llm_delay_sec": 0}})
            result = client.generate_json(agent_name="Test", system_prompt="JSON", user_prompt="Test")
            self.assertTrue(result["ok"])
            self.assertEqual(post.call_args.kwargs["json"]["model"], "openai/gpt-oss-120b")
            raw = io.BytesIO()
            Image.new("RGB", (64,64)).save(raw, "PNG")
            reply.headers = {"Content-Type": "application/json"}
            reply.json.return_value = {"result":{"image":base64.b64encode(raw.getvalue()).decode()}}
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "output.png"
                images = ImageClient({})
                self.assertTrue(images.generate("journal", (128,160), path))
                reply.status_code = 401
                self.assertFalse(images.generate("journal", (128,160), path))
                self.assertEqual(images.generator.error, "Cloudflare HTTP 401")

    def test_unverified_wording(self):
        from agents.review_packaging_agent import unverified_claims
        state = {"business_details": {"usp": "Handmade journals"},
                 "posts": [{"day": 3, "caption": "Only 20 archival journals left."}]}
        self.assertEqual(len(list(unverified_claims(state))), 2)
        state["business_details"]["brief"] = "Only 20 archival journals left."
        self.assertFalse(list(unverified_claims(state)))
