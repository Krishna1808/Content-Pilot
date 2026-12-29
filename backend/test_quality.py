import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from fastapi.testclient import TestClient

import main
from agents.content_writer_agent import run_content_writer_agent
from services import products, progress
from services.intelligence import WEIGHTS, score
from services.narration import complete_stories, usable
from services.studio import inspect_posts


class QualityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        context = patch.object(products, "ROOT", self.root)
        context.start()
        self.addCleanup(context.stop)
        self.client = TestClient(main.app)
        self.lines = ["Fancy a chocolate break?", "Pull up a chair by the window.",
                      "See the glossy fudge between those dark chocolate layers.", "Bring a friend and share a slice."]

    def upload(self, color):
        data = io.BytesIO()
        Image.new("RGB",(400,400),color).save(data,"PNG")
        response = self.client.post("/api/products",content=data.getvalue())
        self.assertEqual(response.status_code,200)
        return response.json()["id"]

    def test_photos(self):
        self.assertEqual(self.client.post("/api/products",content=b"oops").status_code,422)
        one,two = self.upload("red"),self.upload("blue")
        self.assertEqual(self.client.get("/api/products/"+one).headers["content-type"],"image/jpeg")
        with self.assertRaises(ValueError):
            products.path("../file")
        state = dict(media=dict(products=[dict(id=one,name="hot chocolate"),dict(id=two,name="cake")]))
        self.assertFalse(products.matches(state,"cupcakes"))
        matches = products.matches(state,"Hot Chocolate and cake")
        self.assertEqual(len(matches),2)
        for size,end in [((500,400),(450,20)),((400,800),(20,750))]:
            dest = self.root/"pair.png"
            products.compose(matches,size,dest)
            with Image.open(dest) as image:
                self.assertEqual(image.size,size)
                self.assertGreater(image.getpixel((20,20))[0],245)
                self.assertGreater(image.getpixel(end)[2],245)

    def test_repair_short_story(self):
        reel = dict(day=3,voiceover_text="Just a hook?",scene_plan=[{} for _ in range(4)])
        with patch("services.llm_client.LLMClient.generate_json",
                   return_value={"reels":[{"day":3,"lines":self.lines}]}) as repair:
            complete_stories([reel],dict(config={}),15)
            complete_stories([reel],dict(config={}),15)
            repair.assert_called_once()
        self.assertEqual(reel["voiceover_text"]," ".join(self.lines))
        self.assertFalse(usable(["Hello again"]*4,15))
        self.assertFalse(usable(self.lines,60))

    def test_invalid_reel_recovers_only_affected_group(self):
        state = dict(content_plan=dict(days=[dict(day=1,format="post"),dict(day=2,format="reel")]),
                     config={},strategy={},errors=[],execution_logs=[],spend_log=[])
        good = dict(day=1,caption="Coffee",image_prompt="Coffee mug",hashtags=["#coffee"])
        reel = dict(day=2,scene_plan=[dict(duration_sec=4,spoken=line) for line in self.lines])
        with patch("services.llm_client.LLMClient.generate_json",
                   side_effect=[dict(posts=[good],reels=["invalid"]),dict(reels=[reel])]) as writer:
            run_content_writer_agent(state)
        self.assertEqual(state["errors"],[])
        self.assertEqual(writer.call_args.kwargs["agent_name"],"ContentWriterAgent:reels")
        self.assertEqual(state["creative_assets"]["posts"],[good])

    def test_no_auto_replacement_of_real_photo(self):
        post = dict(day=3,product_names=["Cake"],source_path="cake.jpg")
        with patch("services.studio.review_posters",return_value=[dict(day=3,status="warning",note="Soft image")]), patch("services.studio.candidate") as replace:
            inspect_posts(dict(posts=[post]),[post],True)
            replace.assert_not_called()

    def test_progress_is_ephemeral(self):
        state = dict(campaign_id="first")
        progress.begin(state,2,5)
        try:
            progress.detail(state,"Encoding MP4")
            self.assertEqual(progress.read(state)["step"],3)
            self.assertEqual(progress.read(state)["detail"],"Encoding MP4")
            self.assertIsNone(progress.read(dict(campaign_id="second")))
        finally:
            progress.finish(state)
        self.assertIsNone(progress.read(state))

    def test_evidence(self):
        rating = score(dict(scores=dict.fromkeys(WEIGHTS,80),evidence=dict(
            appeal="Visible steam",brand=123,other="ignore")))
        self.assertEqual(rating["score"],80)
        self.assertEqual(rating["evidence"],{"appeal":"Visible steam"})
