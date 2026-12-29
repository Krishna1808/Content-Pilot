import unittest
from unittest.mock import patch

from agents.content_writer_agent import run_content_writer_agent
from agents.reel_plan import storyboard, title_card, direction
from agents.review_packaging_agent import unverified_claims


class ReelPlanTests(unittest.TestCase):
    def setUp(self):
        self.day = dict(day=2, format="reel", hook="Need a break?", cta="Visit us")
        self.scenes = [dict(duration_sec=n) for n in (2, 4, 5, 4)]

    def test_sentence_cues_and_frame_boundaries(self):
        plan = storyboard(self.scenes, self.day, 16.42, [0, 2.25, 6, 13])
        self.assertEqual([s["role"] for s in plan], ["Hook", "Setup", "Detail", "Action"])
        self.assertEqual([s["start_sec"] for s in plan], [0, 2.25, 6, 13])
        self.assertGreaterEqual(sum(s["duration_sec"] for s in plan), 16.42)
        self.assertEqual(plan[0]["subtitle"], self.day["hook"])
        self.assertEqual(plan[-1]["subtitle"], self.day["cta"])

    def test_fallback_pacing(self):
        plan = storyboard(self.scenes, self.day, 10, [0, 11])
        self.assertEqual(sum(s["duration_sec"] for s in plan), 15)
        self.assertGreaterEqual(plan[-1]["duration_sec"], 3)
        self.assertEqual([s["scene"] for s in plan], [1,2,3,4])
        self.assertNotIn("role", self.scenes[0])

    def test_shared_visual_and_overlay(self):
        brand = dict(name="Cafe", category="Coffee", color="#123456")
        self.assertIn("amber mugs", direction(dict(visual_direction="amber mugs"),brand,"warm"))
        card = title_card(brand, "Take a quiet break")
        self.assertEqual(card.getpixel((20,20)), (18,52,86))
        self.assertGreater(len(card.getcolors(1024)), 2)
        state = dict(business_details={}, reels=[dict(day=2, scene_plan=[dict(subtitle="50% off")])])
        self.assertTrue(list(unverified_claims(state)))

    def test_reel_only_ignores_unsolicited_posts(self):
        state = dict(content_plan=dict(days=[self.day]), strategy={}, config={}, errors=[],
                     execution_logs=[], spend_log=[])
        creative = dict(posts=[dict(day=1)], reels=[dict(day=2, scene_plan=self.scenes,
                                                       voiceover_text="Need a short break? Take a seat by the window. Enjoy the warmth of a fresh cup of coffee. Bring a friend to visit us.")])
        with patch("services.llm_client.LLMClient.generate_json", return_value=creative):
            run_content_writer_agent(state)
        self.assertFalse(state["errors"])
        self.assertEqual(state["creative_assets"]["posts"], [])
        self.assertEqual(len(state["creative_assets"]["reels"]), 1)
