"""Turn a reel storyboard into timed shots and shared visual direction."""
import math
import re

from PIL import Image, ImageDraw
from agents.poster import ink, label


def direction(reel, brand, tone):
    visual = reel.get("visual_direction")
    if not isinstance(visual, str) or not visual.strip():
        visual = f"{brand['category']}, soft window light, natural colors"
    return f"{visual.strip()}, {tone}, consistent lighting and materials, vertical cinematic photography"


def storyboard(scenes, day, seconds, cues=()):
    """Keep scene boundaries on 24fps frames, including the final narration."""
    if not scenes:
        raise ValueError("Empty reel storyboard")
    count = len(scenes)
    frames = max(360, math.ceil(seconds * 24), count * 36)
    weights = [max(0.1, float(s.get("duration_sec", 3))) for s in scenes]
    if all(s.get("manual_timing") for s in scenes):
        cuts=[0]
        for length in weights:
            cuts.append(cuts[-1]+round(length*24))
        cuts[-1]=max(cuts[-1],frames)
        return [dict(s,scene=i+1, start_sec=cuts[i]/24,duration_sec=(cuts[i+1]-cuts[i])/24,
                     role="Hook" if i==0 else "Action" if i==count-1 else "Setup" if i==1 else "Detail")
                for i,s in enumerate(scenes)]
    # Sentence timings only map unambiguously when one sentence matches each shot.
    spoken = len(cues) == count and all(0 <= t < seconds for t in cues)
    cuts = [0]
    for i in range(1, count):
        requested = round(cues[i] * 24) if spoken else round(frames * sum(weights[:i]) / sum(weights))
        earliest = cuts[-1] + (48 if i == 1 else 36)
        latest = frames - 72 - (count - i - 1) * 36
        if i == 1:
            latest = min(latest, 84)
        cuts.append(max(earliest, min(requested, latest)))
    cuts.append(frames)
    plan = []
    for i, scene in enumerate(scenes):
        role = "Hook" if i == 0 else "Action" if i == count-1 else "Setup" if i == 1 else "Detail"
        fallback = day["hook"] if i == 0 else day["cta"] if i == count-1 else ""
        line = scene.get("subtitle")
        if not isinstance(line, str) or not line.strip() or len(line) > 70:
            line = fallback
        plan.append(dict(scene, scene=i+1, role=role, subtitle=" ".join(line.split()),
                         start_sec=cuts[i]/24, duration_sec=(cuts[i+1]-cuts[i])/24))
    return plan


def title_card(brand, line):
    """Create just the text strip so the underlying photograph stays visible."""
    def palette(key, default):
        value = brand.get(key) or ""
        return value if re.fullmatch("#[a-fA-F0-9]{6}", value) else default

    primary = palette("color", "#37473a")
    accent = palette("accent", "#ebd5ac")
    card = Image.new("RGB", (864, 310), primary)
    draw = ImageDraw.Draw(card)
    draw.rectangle((0, 0, 11, 310), fill=accent)
    label(draw, brand["name"], (48, 29, 775, 46), 36, ink(primary))
    label(draw, line, (48, 88, 775, 190), 72, ink(primary), brand.get("typography") != "Modern", 3)
    return card
