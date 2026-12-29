"""Validate the actual spoken track before generating expensive assets."""
from services.progress import detail
import json
import re

from services.llm_client import LLMClient


def usable(lines, seconds):
    if isinstance(lines,list) and all(isinstance(line,str) for line in lines):
        normalized = [re.findall(r"\w+",line.lower()) for line in lines]
        words = sum(normalized,[])
        if len(set(words)) < 12 or any(len(set(row))<2 for row in normalized):
            return False
        if any(len(set(a)&set(b))/max(1,min(len(set(a)),len(set(b)))) >= .8
               for i,a in enumerate(normalized) for b in normalized[i+1:]):
            return False

    return (isinstance(lines,list) and len(lines) == 4
            and all(isinstance(line,str) and len(line.split()) >= 2 for line in lines)
            and len(lines[0].split()) <= 8
            and len({line.strip().casefold() for line in lines}) == 4
            and seconds*1.5 <= len(" ".join(lines).split()) <= seconds*2.65)


def apply_lines(reel, lines):
    track = []
    for scene, line in zip(reel["scene_plan"], lines):
        text = " ".join(line.split())
        scene["spoken"] = text if text.endswith((".", "!", "?")) else text+"."
        track.append(scene["spoken"])
    reel["voiceover_text"] = reel["script"] = " ".join(track)


def complete_stories(reels, state, seconds):
    missing = []
    for reel in reels:
        shots = reel["scene_plan"]
        lines = [shot.get("spoken") for shot in shots]
        if len(shots) == 4 and usable(lines, seconds):
            apply_lines(reel, lines)
            continue
        for field in ("voiceover_text", "script"):
            value = reel.get(field)
            if isinstance(value,str):
                lines = re.split(r"(?<=[.!?])\s+", value.strip())
                if len(shots) == 4 and usable(lines,seconds):
                    apply_lines(reel, lines)
                    break
        else:
            missing.append(reel)
    if not missing:
        return
    detail(state, "Refining reel narration across all four shots")
    request = [dict(day=r["day"], shots=[s.get("description") or s.get("image_prompt")
               for s in r["scene_plan"]]) for r in missing]
    budgets = {15:"5, 8, 10, 7", 30:"6, 22, 22, 10", 60:"6, 50, 52, 12"}
    prompt = (f"Write four distinct spoken lines for each {seconds}-second reel, about {2*seconds} words "
              f"total per reel. Strict word budgets for lines one to four respectively: {budgets[seconds]}. "
              "Keep the hook under seven words. Name the actual products. Write natural speech, no stage directions. "
              "Open with a short question, set the scene, describe a specific product "
              "detail and finish by inviting a visit. Only the brief supplies facts. No invented offers. "
              'Return JSON {"reels":[{"day":1,"lines":["hook","setting","detail","invitation"]}]}.')
    result = LLMClient("creative", state["config"]).generate_json(
        agent_name="NarrationRepair",system_prompt=prompt,
        user_prompt=json.dumps(dict(brief=state.get("business_details",{}).get("brief",""), reels=request)))
    for reel in missing:
        lines = next((r.get("lines") for r in result.get("reels",[]) if r.get("day")==reel["day"]), None)
        if len(reel["scene_plan"]) != 4 or not usable(lines,seconds):
            raise ValueError(f"Day {reel['day']} needs four narrated shots. Retry the writer.")
        apply_lines(reel, lines)
