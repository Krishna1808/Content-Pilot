import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main
from agents import planner_agent as db
from services.intelligence import WEIGHTS, score, metrics, schedule, guidance, repetitions


class IntelligenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        context = patch.object(db, "DB_PATH", str(Path(tmp.name)/"test.sqlite"))
        context.start()
        self.addCleanup(context.stop)

    def test_identity_limit_and_feedback(self):
        for i in range(5):
            state = dict(campaign_id=str(i), campaign_name=str(i), created_at=f"2026-01-0{i+1}",
                         business_details=dict(name="Coffee", id="a" if i<4 else "b"),
                         posts=[dict(day=1, caption="Take a break", approved=True, image_file_path="secret.png",
                                     history=[dict(feedback="rejected",caption="Skip this")])])
            db.save_state_to_db(main.SESSION_ID,state)
        history = db.brand_memory({"id":"a"})
        self.assertEqual([h["name"] for h in history], ["3","2","1"])
        self.assertEqual(db.brand_memory({"name":"Coffee"}), [])
        prompt = guidance(dict(memory=history))
        self.assertNotIn("secret.png",prompt)
        self.assertIn("rejected",prompt)
        self.assertIn("approved",prompt)
        self.assertEqual(guidance({}),"")

    def test_duplicate_copy(self):
        state = dict(memory=[dict(name="April",posts=[dict(caption="A coffee break!",headline="Coffee")])],
                     posts=[dict(day=1,caption="A Coffee BREAK"),dict(day=2,caption="A coffee break.")])
        repetitions(state)
        self.assertEqual(state["posts"][0]["repeats"],[dict(field="caption",source="April")])
        self.assertEqual(state["posts"][1]["repeats"][0]["source"],"Day 1")
        state["posts"][0]["caption"]="A picnic in Pune"
        repetitions(state)
        self.assertFalse(state["posts"][0]["repeats"])

    def test_score_and_partial_coverage(self):
        values = dict.fromkeys(WEIGHTS,0)
        values.update(appeal=100,brand=75)
        result = score({"scores":values})
        self.assertEqual(result["score"],40)
        for bad in (-1,101,None,True,"80"):
            self.assertEqual(score(dict(scores=dict(values,brand=bad))),{})
        checks = [dict(item="Day 1 Groq poster review",**result),dict(item="Day 2 Gemini poster review")]
        stats = metrics(dict(review_report=dict(checks=checks)))
        self.assertEqual((stats["rated"],stats["quality"],stats["consistency"]),(1,40,75))
        self.assertIsNone(metrics({})["quality"])

    def test_slots_and_stale_update(self):
        days = [dict(day=1,format="post",posting_time="14:30"),dict(day=2,format="reel",posting_time="27:00")]
        schedule(days,"2026-12-31")
        self.assertEqual(days[0]["scheduled"],"2027-01-01T14:30")
        self.assertEqual(days[1]["scheduled"],"2027-01-02T18:00")
        state = dict(campaign_id="a",content_plan=dict(days=days))
        db.save_state_to_db(main.SESSION_ID,state)
        client = TestClient(main.app)
        def move(value):
            return client.post("/api/campaign/calendar/1",json=dict(campaign_id="a",revision=1,scheduled=value))
        self.assertEqual(move("2027-02-31T14:00").status_code,422)
        self.assertEqual(move(days[1]["scheduled"]).status_code,409)
        self.assertEqual(move("2027-01-04T12:15").status_code,200)
        self.assertEqual(move("2027-01-06T12:15").status_code,409)
        self.assertEqual(db.load_state_from_db("campaign:a")["content_plan"]["days"][0]["scheduled"],"2027-01-04T12:15")

    def test_missing_reel_frames(self):
        state = dict(campaign_id="a",reels=[dict(day=3)],review_report=dict(checks=[]))
        db.save_state_to_db(main.SESSION_ID,state)
        result = TestClient(main.app).post("/api/campaign/reels/3/edit",json=dict(
            campaign_id="a",revision=1,opening="Title",closing="CTA",voice="Hello"))
        self.assertEqual(result.status_code,409)
