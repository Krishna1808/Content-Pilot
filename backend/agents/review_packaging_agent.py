from services.progress import detail
import os
from services.studio import inspect_posts
from services.media_checks import fingerprint, inspect_frames
from services.readiness import media_digest, refresh_readiness
from PIL import Image
from moviepy.video.io.ffmpeg_reader import ffmpeg_parse_infos
import csv
import re
import json
import logging
from agents.state_model import AgentState
from agents.template_manager import load_template
import agents.llm_helper as llm_helper
from services.llm_client import LLMClient

logger = logging.getLogger("ContentPilot.ReviewPackagingAgent")

def unverified_claims(state):
    """Flag high-risk wording for manual review even when the LLM approves."""
    business = state["business_details"]
    supplied = " ".join(str(business.get(k, "")) for k in
                        ("brief", "usp", "name", "category", "location")).casefold()
    pattern = re.compile(
        r"\b(?:only\s+\d+|\d+\s+(?:units?\s+)?(?:left|remaining)|"
        r"archival|acid[- ]free|guaranteed|forever|last chance)\b|"
        r"\d+%|[“\"][^”\"]{24,}[”\"]", re.IGNORECASE)
    for item in (state.get("posts") or []) + (state.get("reels") or []):
        text = " ".join(str(item.get(k, "")) for k in
                        ("caption", "image_prompt", "script", "voiceover_text"))
        brief = item.get("creative_brief") or {}
        text += " " + " ".join(brief.get(k, "") for k in ("headline", "cta"))
        text += " " + " ".join(scene.get("subtitle") or "" for scene in item.get("scene_plan", []))
        for match in pattern.finditer(text):
            phrase = match.group()
            if phrase.casefold() not in supplied:
                yield f"Day {item['day']}: verify {phrase}"


def visual_checks(state, valid, repair, days):
    if days is None:
        return inspect_posts(state, valid, repair)
    previous = (state.get("review_report") or {}).get("checks", [])
    saved = {}
    for check in previous:
        item = check.get("item", "")
        if not item.endswith("poster review"):
            continue
        for post in valid:
            day = post["day"]
            if check.get("day") == day or item.startswith(f"Day {day} "):
                saved[day] = check
            elif item == "Gemini poster review" and check.get("status") == "skipped":
                saved[day] = dict(check, day=day, item=f"Day {day} Gemini poster review")
    selected = [p for p in valid if p["day"] in days]
    for post in selected:
        saved.pop(post["day"], None)
    if selected:
        for check in inspect_posts(state, selected, repair):
            if "day" in check:
                saved[check["day"]] = check
            elif check.get("status") == "skipped":
                for post in selected:
                    day = post["day"]
                    saved[day] = dict(check, day=day, item=f"Day {day} Gemini poster review")
    return [saved[p["day"]] for p in valid if p["day"] in saved]


def run_review_packaging_agent(state: AgentState, repair=True, visual_days=None) -> AgentState:
    logger.info("Starting Review & Packaging Agent...")
    posts = state.get("posts", [])
    reels = state.get("reels", [])
    content_plan = state.get("content_plan", {})
    business_analysis = state.get("business_analysis", {})
    config = state["config"]
    
    # 1. Run Automated Quality Checks
    checks = []
    
    # History is immutable. Only the latest outcome for a stage is active.
    latest = {log["agent"]: log for log in state["execution_logs"]}
    for log in latest.values():
        if log["agent"] == "ImageAgent" and posts and all(
                p.get("source_path") and os.path.isfile(p["source_path"])
                and p.get("caption") and p.get("hashtags") for p in posts):
            # Regenerated assets replace failed previews. Keep unrelated copy failures.
            if all("local preview" in part or "poster rendering failed" in part
                   for part in log["message"].split("; ")):
                continue
        if log["status"] != "success" and log["agent"] != "ReviewPackagingAgent":
            checks.append(dict(item=log["agent"], status="flag", note=log["message"]))
    for error in state["errors"]:
        if any(error.startswith(agent + " ") and entry["status"] == "success"
               for agent, entry in latest.items()):
            continue
        if not any(error.startswith(c["item"]) for c in checks):
            checks.append(dict(item="Generation error", status="flag", note=error))

    for note in sorted(set(unverified_claims(state))):
        checks.append(dict(item="Unverified wording", status="flag", note=note))

    # Verify exact count
    total_posts = len(posts)
    total_reels = len(reels)
    if total_posts == 5:
        checks.append({"item": "Post Count", "status": "pass", "note": "Exactly 5 posts generated."})
    else:
        checks.append({"item": "Post Count", "status": "flag", "note": f"Expected 5 posts, got {total_posts}."})
        
    if total_reels == 2:
        checks.append({"item": "Reel Count", "status": "pass", "note": "Exactly 2 reels generated."})
    else:
        checks.append({"item": "Reel Count", "status": "flag", "note": f"Expected 2 reels, got {total_reels}."})

    # Verify post image dimensions and caption details
    valid_images = []
    for post in posts:
        day = post["day"]
        caption = post["caption"]
        hashtags = post["hashtags"]
        img_path = post["image_file_path"]
        
        try:
            with Image.open(img_path) as image:
                if image.size != (1080, 1350) or image.format != "PNG":
                    raise ValueError("Expected a 1080 × 1350 PNG")
                image.load()
            digest = media_digest(img_path)
            if post.get("reviewed_sha256") != digest and visual_days is not None:
                post.update(approved=False, accepted_issue="")
                visual_days = visual_days | {day}
            source = post.get("source_path")
            post["fingerprint"] = fingerprint(source if source and os.path.isfile(source) else img_path)
            post["reviewed_sha256"] = digest
            valid_images.append(post)
            checks.append(dict(item=f"Day {day} Post Image File", status="pass", note="1080 × 1350 PNG"))
        except (OSError, ValueError) as exc:
            checks.append(dict(item=f"Day {day} Post Image File", status="flag", note=str(exc)))

        # Caption length warning (ideal is ~300 chars, visible before cutoff is 125-150)
        cap_len = len(caption)
        if cap_len >= 50 and cap_len <= 400:
            checks.append({"item": f"Day {day} Caption Length", "status": "pass", "note": f"Caption length is {cap_len} characters."})
        else:
            checks.append({"item": f"Day {day} Caption Length", "status": "flag", "note": f"Caption length {cap_len} is outside typical range (50-400)."})
            
        # Hashtag check
        tag_count = len(hashtags)
        if tag_count >= 5 and tag_count <= 8:
            checks.append({"item": f"Day {day} Hashtag Count", "status": "pass", "note": f"Hashtag count is {tag_count}."})
        else:
            checks.append({"item": f"Day {day} Hashtag Count", "status": "flag", "note": f"Hashtag count is {tag_count} (specification suggests 5-8)."})

    detail(state, "Reviewing poster design and readability")
    checks.extend(visual_checks(state, valid_images, repair, visual_days))

    # Verify reel video files
    for reel in reels:
        day = reel["day"]
        vid_path = reel["video_file_path"]
        
        try:
            info = ffmpeg_parse_infos(vid_path)
            if list(info.get("video_size", [])) != [1080, 1920] or info.get("duration", 0) < 14.95 or not info.get("audio_found"):
                raise ValueError("Expected 1080 × 1920, at least 15 seconds and audio")
            original = (reel.get("reviewed_sha256"),reel.get("cover_sha256"))
            if reel.get("thumbnail_file_path"):
                with Image.open(reel["thumbnail_file_path"]) as cover:
                    if cover.size != (1080, 1920) or cover.format != "PNG":
                        raise ValueError("Invalid reel cover")
                    cover.verify()
                reel["cover_sha256"] = media_digest(reel["thumbnail_file_path"])
            reel["reviewed_sha256"] = media_digest(vid_path)
            if original != (reel["reviewed_sha256"],reel.get("cover_sha256")):
                reel.update(approved=False,locked=False)
                reel.pop("frame_warning",None)
            if "frame_warning" not in reel or reel["frame_warning"]:
                reel["frame_warning"] = inspect_frames(vid_path,info["duration"])
            checks.append(dict(item=f"Day {day} Reel frame check",day=day,
                               status="warning" if reel["frame_warning"] else "pass",
                               note=reel["frame_warning"] or "12 sampled frames checked for exposure and motion."))
            checks.append(dict(item=f"Day {day} Reel Video File", status="pass", note="Duration, dimensions and audio verified"))
        except Exception as exc:
            reel.update(approved=False,locked=False)
            checks.append(dict(item=f"Day {day} Reel Video File", status="flag", note=str(exc)))

    # 2. Run LLM Compliance Checks (Unsupported Claims Guard)
    detail(state, "Checking copy and verifying the campaign package")
    system_prompt = load_template("review", "system")
    
    # Prepare details for the LLM review
    facts = [*business_analysis.get("facts", []), state["business_details"].get("brief", "")]
    posts_payload = [{"day": p["day"], "caption": p["caption"], "poster": p.get("creative_brief")} for p in posts]
    reels_payload = [{"day": r["day"], "script": r["script"], "voiceover": r["voiceover_text"],
                      "on_screen": [scene.get("subtitle") for scene in r.get("scene_plan", [])
                                    if scene.get("role") in ("Hook", "Action")]} for r in reels]
    
    user_prompt = load_template("review", "user",
                                facts=json.dumps(facts, indent=2),
                                posts=json.dumps(posts_payload, indent=2),
                                reels=json.dumps(reels_payload, indent=2),
                                content_plan=json.dumps(content_plan, indent=2))
    
    unsupported_claims = []
    ready_for_export = not any(c.get("status") == "flag" for c in checks)
    
    try:
        result_json = LLMClient("creative", config).generate_json(
            agent_name="ReviewPackagingAgent",
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
        if result_json.get("ready_for_export") is not True or not result_json.get("checks"):
            ready_for_export = False
            checks.append(dict(item="AI review", status="flag", note="No affirmative review."))
        unsupported_claims = result_json.get("unsupported_claims_flagged", [])
        if unsupported_claims:
            ready_for_export = False
        
        if not isinstance(result_json.get("unsupported_claims_flagged"), list):
            raise ValueError("Incomplete claim review")
        # Merge LLM-detected checks
        llm_checks = result_json.get("checks", [])
        for c in llm_checks:
            if not isinstance(c, dict) or c.get("status") not in ("pass", "flag"):
                raise ValueError("Invalid review check")
            checks.append(c)
            if c.get("status") != "pass":
                ready_for_export = False
                
    except Exception as e:
        logger.error(f"Compliance check failed: {e}")
        checks.append({"item": "AI Compliance Verification", "status": "flag", "note": "Copy review unavailable. Retry validation in Costs & exports."})
        ready_for_export = False
        
    state["review_report"] = {
        "checks": checks,
        "unsupported_claims_flagged": unsupported_claims,
        "ready_for_export": ready_for_export
    }
    
    # Log review call spend (₹0)
    state["spend_log"] = llm_helper.log_spend(state["spend_log"], "ReviewPackagingAgent", "Creative LLM", 0.0)
    
    # 3. Export Spend Log CSV
    spend_log_file = config.get("paths", {}).get("spend_log", "outputs/spend_log.csv")
    try:
        with open(spend_log_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Date", "Agent", "Tool / API", "Cost (\u20b9)", "Running Total (\u20b9)"])
            for item in state["spend_log"]:
                writer.writerow([
                    item.get("date"),
                    item.get("agent"),
                    item.get("tool"),
                    str(item.get("cost") or "Unreported"),
                    str(item.get("running_total") or "Unreported")
                ])
        logger.info(f"Spend log written to {spend_log_file}")
    except Exception as e:
        state["review_report"]["ready_for_export"] = False
        checks.append(dict(item="Packaging", status="flag", note=str(e)))
        logger.error(f"Failed writing spend log csv: {e}")
        
    # 4. Generate README.md (Skipped per user request - submitted separately)
    pass
        
    # 5. Write state files to outputs for traceability
    try:
        paths = config["paths"]
        for folder, key, filename in [
            ("source_pack", "source_pack", "source_pack"),
            ("analysis", "business_analysis", "analysis"),
            ("strategy", "strategy", "strategy"),
            ("content_plan", "content_plan", "content_plan"),
            ("logs", "execution_logs", "execution_trace"),
        ]:
            directory = paths.get(folder, f"outputs/{folder}")
            os.makedirs(directory, exist_ok=True)
            with open(os.path.join(directory, filename + ".json"), "w", encoding="utf-8") as f:
                json.dump(state[key], f, indent=2)
    except Exception as e:
        state["review_report"]["ready_for_export"] = False
        checks.append(dict(item="Packaging", status="flag", note=str(e)))
        logger.error(f"Failed writing state outputs: {e}")

    state["execution_logs"].append({
        "agent": "ReviewPackagingAgent",
        "status": "success" if state["review_report"]["ready_for_export"] else "failed",
        "message": "Validation complete. Check post approvals." if state["review_report"]["ready_for_export"] else "Review required. ZIP export blocked."
    })
    
    refresh_readiness(state)
    return state
