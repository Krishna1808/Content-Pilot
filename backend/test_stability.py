import os
import subprocess
import unittest
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from fastapi.testclient import TestClient
from imageio_ffmpeg import get_ffmpeg_exe

import main
from agents import planner_agent as db
from services import jobs, products, recovery, usage
from services.media_checks import inspect_frames
from services.readiness import refresh_readiness


class Stability(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(chdir(folder))
        self.enterContext(patch.object(db, "DB_PATH", "memory/state.sqlite"))
        self.enterContext(patch.dict(os.environ, PILOT_HOSTED="0", PILOT_BACKUPS="backups"))
        self.client = TestClient(main.app)

    def test_product_selection(self):
        state = {"media":{"products":[{"name":"cake"},{"name":"tart"}]}}
        self.assertEqual(products.matches(state, "Tarts without cake"), [{"name":"tart"}])
        self.assertEqual(products.matches(state, "cupcakes"), [])
        self.assertEqual(products.matches(state, "cake and tart", ["cake"]), [{"name":"cake"}])

    def test_export_requires_both_reels(self):
        state = dict(posts=[dict(day=i, approved=True, locked=True, reviewed_sha256="abc")
                            for i in (1,2,4,5,7)],
                     reels=[dict(day=d, approved=False, reviewed_sha256="abc") for d in (3,6)],
                     review_report=dict(validation_passed=True, checks=[
                         dict(item=f"Day {i} poster review", status="pass") for i in (1,2,4,5,7)]))
        report = state["review_report"]
        refresh_readiness(state)
        self.assertEqual(report["pending_reels"], [3,6])
        self.assertFalse(report["ready_for_export"])
        for reel in state["reels"]:
            reel["approved"] = True
        refresh_readiness(state)
        self.assertTrue(report["ready_for_export"])
        report["checks"][0]["status"] = "warning"
        refresh_readiness(state)
        self.assertFalse(state["posts"][0]["locked"])
        self.assertFalse(report["ready_for_export"])

    def test_profiles_boundary(self):
        data = {"selected":"", "items":[]}
        self.assertEqual(self.client.put("/api/brands", json=data).status_code, 200)
        self.assertEqual(self.client.put("/api/brands", json=data).status_code, 409)
        self.assertEqual(self.client.get("/api/brands", headers={"Origin":"https://example.org"}).status_code,403)
        with patch.dict(os.environ, PILOT_HOSTED="1", PILOT_PROXY_SECRET="test"):
            self.assertEqual(self.client.get("/api/brands").status_code,403)
            self.assertEqual(self.client.get("/api/brands", headers={"X-Pilot-Proxy":"test"}).status_code,200)

    def test_copy_trash_recovery(self):
        cid = "a"*32
        folder = Path("outputs/campaigns")/cid
        folder.mkdir(parents=True)
        photo = folder/"photo.jpg"
        photo.write_bytes(b"sample")
        state = dict(campaign_id=cid, campaign_name="Test", posts=[], reels=[], review_report={"checks":[]})
        db.save_state_to_db("campaign:"+cid, state)
        def change(action, revision):
            res = self.client.post("/api/library/"+action, json=dict(campaign_id=cid,revision=revision))
            self.assertEqual(res.status_code,200,res.text)
            return res.json()
        other = change("duplicate",1)["id"]
        change("trash",1)
        change("restore",2)
        archive = recovery.snapshot()
        change("trash",3)
        change("purge",4)
        self.assertFalse(photo.exists())
        self.assertTrue((folder.parent/other/photo.name).exists())
        recovery.recover(archive, "restored")
        self.assertEqual((Path("restored")/photo).read_bytes(), b"sample")
        with self.assertRaises(ValueError):
            recovery.recover(archive, "restored")

    def test_upload_and_sample_footage(self):
        subprocess.run([get_ffmpeg_exe(), "-v","error","-f","lavfi","-i",
                        "testsrc2=size=180x320:rate=12:duration=2","clip.mp4"],check=True)
        with patch.object(products,"ROOT",Path("memory/products").resolve()):
            result = self.client.post("/api/product-clips",content=Path("clip.mp4").read_bytes())
            self.assertEqual(result.status_code,200,result.text)
            self.assertEqual(inspect_frames(products.ROOT/(result.json()["id"]+".mp4"),2), "")
            self.assertTrue(inspect_frames("missing.mp4",2))

    def test_jobs(self):
        ready, release, cancelled, other = Event(), Event(), Event(), Event()
        def run():
            ready.set()
            release.wait(3)
            try:
                jobs.checkpoint()
            except jobs.Stopped:
                cancelled.set()
        worker = jobs.start("first",run)
        self.assertTrue(ready.wait(3))
        jobs.control("first","pause")
        second = jobs.start("second",other.set)
        self.assertTrue(other.wait(3))
        release.set()
        jobs.control("first","cancel")
        worker.join(3)
        second.join(3)
        self.assertTrue(cancelled.is_set())
        self.assertIsNone(jobs.status("first"))

    def test_pricing(self):
        with patch.dict(os.environ,PILOT_RATES_INR='{"sample":{"per_call":0.5}}'):
            costs = usage.summarize({"sample":{"requests":4,"successes":3},"unknown":{"requests":2}})
            self.assertEqual(costs["estimate_inr"],1.5)
            self.assertEqual(costs["unpriced"],["unknown"])
