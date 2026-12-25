import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
from PIL import Image
from services.visual_review import review_posters


@patch.dict("os.environ", GEMINI_API_KEY="test", VISION_PROVIDER="split")
@patch("services.visual_review.requests.post")
class VisualReviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "test.png"
        Image.new("RGB", (80, 100)).save(path)
        self.posts = [dict(day=n, image_file_path=path, caption="private") for n in (1, 3)]

    def test_batch(self, send):
        send.return_value.status_code = 200
        rows = [dict(day=3, verdict="warning", note="Low contrast"),
                dict(day=1, verdict="pass", note="Readable")]
        def reply():
            send.return_value.json.return_value = dict(candidates=[
                dict(content=dict(parts=[dict(text=json.dumps(rows))]))])
            return review_posters(self.posts)
        self.assertEqual([c["status"] for c in reply()], ["pass", "warning"])
        send.assert_called_once()
        self.assertNotIn("private", str(send.call_args.kwargs["json"]))
        rows[0]["day"] = 1
        self.assertEqual(reply()[0]["status"], "skipped")

    @patch("services.usage.time.sleep")
    def test_unavailable(self, send, sleep):
        with patch.dict("os.environ", GEMINI_API_KEY=""):
            self.assertEqual(review_posters(self.posts)[0]["status"], "skipped")
            send.assert_not_called()
        for status in (429, 503, 403):
            send.return_value.status_code = status
            self.assertEqual(review_posters(self.posts)[0]["status"], "skipped")
        send.side_effect = requests.Timeout("secret")
        self.assertNotIn("secret", str(review_posters(self.posts)))

    def test_groq_batches_and_rate_limit(self, send):
        from unittest.mock import Mock
        rows = [dict(day=i, verdict="pass", note="Readable") for i in (3, 2, 1)]
        response = Mock(status_code=200)
        response.json.return_value = dict(choices=[dict(message=dict(content=json.dumps(dict(reviews=rows))))])
        send.side_effect = [response, Mock(status_code=429, headers={"Retry-After": "60"})]
        posts = [dict(self.posts[0], day=i) for i in range(1,6)]
        with patch.dict("os.environ", GROQ_VISION_API_KEY="vision-test"):
            results = review_posters(posts, "groq")
        self.assertEqual([c["day"] for c in results], list(range(1,6)))
        self.assertEqual([c["status"] for c in results], ["pass"]*3 + ["skipped"]*2)
        self.assertEqual(send.call_count, 2)
        self.assertNotIn("private", str(send.call_args.kwargs["json"]))

    def test_split_and_recheck(self, send):
        from services.studio import inspect_posts
        posts = [dict(self.posts[0], day=i) for i in (1, 3, 4, 6, 7)]
        state = dict(posts=posts)
        def passed(batch):
            return [dict(day=p["day"], status="pass") for p in batch]
        with patch.dict("os.environ", VISION_PROVIDER="split"), patch(
                "services.visual_review.gemini_batch", side_effect=passed) as gemini, patch(
                "services.visual_review.groq_batch", side_effect=passed) as groq:
            checks = inspect_posts(state, posts, False)
            gemini.assert_called_once_with(posts[:3])
            groq.assert_called_once_with(posts[3:])
            self.assertEqual([c["day"] for c in checks], [1, 3, 4, 6, 7])
            review_posters([posts[4].copy()])
            groq.assert_called_with([posts[4]])
            gemini.assert_called_once()

    def test_failed_batch_stays_with_assigned_reviewer(self, send):
        posts = [dict(self.posts[0], day=i) for i in range(1,6)]
        with patch.dict("os.environ", GEMINI_API_KEY="", GROQ_VISION_API_KEY=""):
            checks = review_posters(posts, "split")
        self.assertEqual([c["day"] for c in checks], list(range(1,6)))
        self.assertTrue(all(c["status"] == "skipped" for c in checks))
        self.assertEqual(sum("Groq" in c["item"] for c in checks), 2)
        send.assert_not_called()
