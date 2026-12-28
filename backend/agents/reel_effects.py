"""Timed overlays and soundtrack mixing for vertical reels."""
import re

import numpy as np
from moviepy import ImageClip, afx
from moviepy.video.fx import CrossFadeIn
from PIL import Image, ImageDraw

from agents.branding import watermark
from agents.poster import font, ink
from agents.reel_plan import title_card


def sentence_times(text, words):
    lengths = [len(line.split()) for line in re.split(r"(?<=[.!?])\s+", text.strip())]
    if sum(lengths) != len(words):
        return []
    return [words[sum(lengths[:i])][0] for i in range(len(lengths))]


def subtitles(words, brand, style, duration):
    if style == "Off":
        return
    accent = brand.get("accent", "")
    if not re.fullmatch("#[a-fA-F0-9]{6}", accent):
        accent = "#ebd5ac"
    for i in range(0, len(words), 4):
        phrase = words[i:i+4]
        lines = [phrase[:2], phrase[2:]] if len(" ".join(w[1] for w in phrase)) > 23 else [phrase]
        size = 66
        while True:
            face = font(size, brand.get("typography") == "Editorial")
            if max(sum(face.getlength(w[1]) + 32 for w in line) for line in lines) <= 900:
                break
            size -= 4
            if size < 10:
                raise ValueError("Subtitle word too long")
        for j, (start, _, stop) in enumerate(phrase):
            end = min(duration, words[i+j+1][0] if i+j+1 < len(words) else duration, stop+.55)
            if end <= start:
                continue
            tile = Image.new("RGBA", (920, 96*len(lines)))
            draw = ImageDraw.Draw(tile)
            index = 0
            for row, line in enumerate(lines):
                x = (920 - sum(face.getlength(w[1]) + 32 for w in line))/2
                y = row*96
                for _, word, _ in line:
                    active = index == j and style == "Highlight"
                    width = face.getlength(word) + 32
                    draw.rounded_rectangle((x, y, x+width, y+88), 15, accent if active else (0,0,0,190))
                    draw.text((x+width/2,y+42), word, font=face, anchor="mm",
                              fill=ink(accent) if active else "white")
                    index += 1
                    x += width
            yield (ImageClip(np.array(tile)).with_start(start).with_duration(end-start)
                   .with_position((48, 1170-tile.height)))


def overlays(plan, brand, words, options, logo, duration):
    for scene in (plan[0], plan[-1]):
        strip = ImageClip(np.array(title_card(brand, scene["subtitle"])))
        yield (strip.with_duration(scene["duration_sec"]).with_effects([CrossFadeIn(.25)])
               .with_position(lambda t: (72, 1220 + int(90*max(0, 1-t/.45)**3)))
               .with_start(scene["start_sec"]))
    yield from subtitles(words, brand, options.captions, duration)
    if logo and options.reels:
        mark, (x,y) = watermark(logo, options, 190, 920)
        outro = plan[-1]["start_sec"]
        def position(t):
            progress = min(1, max(0, (t-outro)/.55))**2
            return (round(x+(510-mark.width/2-x)*progress), round(y+(565-y)*progress))
        yield ImageClip(np.array(mark)).with_duration(duration).with_position(position)


def make_cover(frame, scene, brand, options, logo, path):
    cover = Image.fromarray(frame).convert("RGB")
    cover.paste(title_card(brand, scene["subtitle"]), (72, 1220))
    if logo and options.covers:
        mark, pos = watermark(logo, options)
        cover.paste(mark, pos, mark)
    cover.save(path)


def soundtrack(source, duration, speech_end, volume):
    bed = source.with_effects([afx.AudioLoop(duration=duration), afx.AudioFadeIn(.5), afx.AudioFadeOut(1)])
    def mix(get_frame, t):
        frames = get_frame(t)
        gain = volume/100 * (.35 + .65*np.clip((np.asarray(t)-speech_end)/.6, 0, 1))
        return frames * (gain[:, None] if np.ndim(gain) else gain)
    return bed.transform(mix)
