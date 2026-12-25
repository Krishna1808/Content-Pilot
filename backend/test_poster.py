import base64
import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from agents.poster import direct, ink, render
from agents.review_packaging_agent import unverified_claims


class PosterTests(unittest.TestCase):
    def test_layouts(self):
        brand = dict(name="Brew & Bloom", color="#123456", accent="#fedcba")
        data = io.BytesIO()
        Image.new("RGB", (32, 32), "red").save(data, "PNG")
        logo = "data:image/png;base64," + base64.b64encode(data.getvalue()).decode()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "photo.png"
            result = Path(folder) / "poster.png"
            Image.new("RGB", (200, 250), "blue").save(source)
            for day in [1, 2]:
                brief = direct(dict(day=day, hook="Weekend coffee", cta="Come visit"), {}, brand)
                render(source, result, brief, brand, logo)
                with Image.open(result) as poster:
                    self.assertEqual(poster.size, (1080, 1350))
                    self.assertEqual(poster.getpixel((540, 810)), (254, 220, 186))
                    self.assertEqual(poster.getpixel((540, 840)), (18, 52, 86))
                    self.assertEqual(poster.getpixel((150,107) if day == 1 else (102,75)), (255,0,0))
            with self.assertRaises(ValueError):
                render(source, result, brief, brand, "data:image/png;base64,!!")

    def test_contrast_and_claims(self):
        self.assertEqual(ink("#ffffff"), "black")
        self.assertEqual(ink("#000000"), "white")
        state = dict(business_details={}, posts=[dict(day=1, creative_brief=dict(headline="50% off"))])
        self.assertTrue(list(unverified_claims(state)))
