import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image
import main
from agents.poster import LAYOUTS
from services.studio import inspect_posts


class StudioTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        source = str(root / "source.png")
        Image.new("RGB", (220, 320), "gray").save(source)
        self.post = dict(day=2, image_file_path=source, source_path=source,
                         image_prompt="coffee", creative_brief=dict(layout="cover",
                         headline="Hello", cta="Visit", typography="Modern", framing="center"))
        self.state = dict(campaign_id="sample", posts=[self.post], business_details=dict(name="Cafe"),
                          config=dict(paths=dict(posts=str(root))), review_report=dict(ready_for_export=True))
        self.data = dict(campaign_id="sample", revision=0, action="preview", version=source, layout="cover",
                         typography="Editorial", headline="Fresh coffee", cta="Visit us", caption="Coffee",
                         color="#293221", accent="#ffea99")

    def test_edit(self):
        client = TestClient(main.app)
        def send(**fields):
            return client.post("/api/campaign/posts/2/studio", json={**self.data, **fields})
        with patch.object(main, "_get_current_state", return_value=self.state), patch.object(
                main, "save_state_to_db") as save, patch(
                "agents.review_packaging_agent.run_review_packaging_agent") as review:
            self.assertEqual(send(campaign_id="wrong").status_code, 409)
            self.assertEqual(send(layout="unknown").status_code, 422)
            images = set()
            for layout in LAYOUTS:
                result = send(layout=layout)
                self.assertEqual(result.status_code, 200)
                with Image.open(io.BytesIO(result.content)) as image:
                    self.assertEqual(image.size, (1080, 1350))
                images.add(result.content)
            self.assertEqual(len(images), len(LAYOUTS))
            save.assert_not_called()
            self.assertEqual(send(action="approve").status_code, 200)
            self.assertTrue(self.post["approved"])
            self.assertEqual(send(action="save").status_code, 200)
            self.assertFalse(self.post["approved"])
            review.assert_called_once_with(self.state, repair=False, visual_days={2})
            self.assertEqual(send(action="save").status_code, 409)

    def test_lock_and_feedback(self):
        client = TestClient(main.app)
        def send(action):
            return client.post("/api/campaign/posts/2/studio", json=dict(self.data, action=action))
        with patch.object(main, "_get_current_state", return_value=self.state), patch.object(
                main, "save_state_to_db"):
            self.assertEqual(send("reject").json()["state"]["posts"][0]["feedback"], "rejected")
            self.assertEqual(send("lock").status_code, 409)
            self.assertEqual(send("approve").status_code, 200)
            self.assertEqual(send("lock").status_code, 200)
            for action in ("restore", "save", "regenerate", "unapprove", "reject"):
                self.assertEqual(send(action).status_code, 409)
            self.assertEqual(send("unlock").status_code, 200)
            self.assertEqual(send("unapprove").status_code, 200)

    def test_repair(self):
        new = str(Path(self.post["image_file_path"]).with_name("replacement.png"))
        Image.new("RGB", (1080, 1350), "blue").save(new)
        for verdict in ["warning", "pass", "skipped"]:
            post = self.post.copy()
            warning = [dict(day=2, status="warning", note="extra hands")]
            result = [dict(day=2, status=verdict, note="review")]
            with patch("services.studio.review_posters", side_effect=[warning, result]), patch(
                    "services.studio.candidate", return_value=dict(image_file_path=new)) as create:
                inspect_posts(self.state, [post], True)
                create.assert_called_once()
                self.assertEqual(post["image_file_path"] == new, verdict == "pass")
