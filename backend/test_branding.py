import base64
import io
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient
from moviepy import AudioFileClip
from PIL import Image, ImageDraw

import main
from agents.branding import Media, watermark
from agents.reel_effects import sentence_times, subtitles, soundtrack


class BrandingTests(unittest.TestCase):
    def test_mark(self):
        icon = Image.new("RGBA", (100,100))
        ImageDraw.Draw(icon).ellipse((5,5,95,95), fill="white")
        data = io.BytesIO()
        icon.save(data, "PNG")
        uri = "data:image/png;base64," + base64.b64encode(data.getvalue()).decode()
        mark, (x,y) = watermark(uri, Media(corner="Bottom left", opacity=50))
        self.assertEqual((x,y+mark.height), (60,1200))
        self.assertEqual(mark.getpixel((0,0))[3], 0)
        self.assertAlmostEqual(mark.getchannel("A").getextrema()[1],128,delta=1)

    def test_words(self):
        words = [(.1, "Coffee", .5), (.7, "Today", 1.1)]
        self.assertEqual(sentence_times("Coffee? Today.", words), [.1,.7])
        clips = list(subtitles(words, {}, "Highlight", 2))
        self.assertEqual([c.start for c in clips], [.1,.7])
        self.assertFalse(np.array_equal(clips[0].img,clips[1].img))
        self.assertEqual(list(subtitles(words, {}, "Off", 2)), [])

    def test_track(self):
        with self.assertRaises(ValueError):
            Media(track="../voice.mp3")
        data = io.BytesIO()
        with wave.open(data,"wb") as stream:
            stream.setparams((1,2,8000,0,"NONE",""))
            stream.writeframes(np.full(16000,1000,dtype="<i2").tobytes())
        with tempfile.TemporaryDirectory() as tmp, patch.object(main,"MUSIC",Path(tmp)):
            client = TestClient(main.app)
            headers = {"Content-Type":"audio/wav"}
            self.assertEqual(client.post("/api/music",headers=headers,content=b"bad").status_code,422)
            res = client.post("/api/music",headers=headers,content=data.getvalue())
            track = Media(track=res.json()["track"]).track
            with AudioFileClip(str(Path(tmp)/track)) as src:
                mixed = soundtrack(src, 5, 2, 30)
                sample = mixed.get_frame(np.array([0.,1.,3.,4.95]))
                self.assertLess(sample[0,0],sample[1,0])
                self.assertGreater(sample[2,0],2*sample[1,0])
                self.assertLess(sample[3,0],sample[1,0])
