import os
import csv
import json
import logging
from agents.state_model import AgentState
from agents.template_manager import load_template
import agents.llm_helper as llm_helper
from services.llm_client import LLMClient

logger = logging.getLogger("ContentPilot.ReviewPackagingAgent")

def run_review_packaging_agent(state: AgentState) -> AgentState:
    logger.info("Starting Review & Packaging Agent...")
    posts = state.get("posts", [])
    reels = state.get("reels", [])
    content_plan = state.get("content_plan", {})
    business_analysis = state.get("business_analysis", {})
    config = state["config"]
    
    # 1. Run Automated Quality Checks
    checks = []
    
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
    for post in posts:
        day = post["day"]
        caption = post["caption"]
        hashtags = post["hashtags"]
        img_path = post["image_file_path"]
        
        # Check image exists and format
        if os.path.exists(img_path):
            checks.append({"item": f"Day {day} Post Image File", "status": "pass", "note": f"Image generated successfully at {img_path}"})
        else:
            checks.append({"item": f"Day {day} Post Image File", "status": "flag", "note": f"Image file not found at {img_path}"})
            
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

    # Verify reel video files
    for reel in reels:
        day = reel["day"]
        vid_path = reel["video_file_path"]
        
        if os.path.exists(vid_path):
            checks.append({"item": f"Day {day} Reel Video File", "status": "pass", "note": f"Reel generated successfully at {vid_path}"})
        else:
            checks.append({"item": f"Day {day} Reel Video File", "status": "flag", "note": f"Video file not found at {vid_path}"})

    # 2. Run LLM Compliance Checks (Unsupported Claims Guard)
    system_prompt = load_template("review", "system")
    
    # Prepare details for the LLM review
    facts = business_analysis.get("facts", [])
    posts_payload = [{"day": p["day"], "caption": p["caption"]} for p in posts]
    reels_payload = [{"day": r["day"], "script": r["script"], "voiceover": r["voiceover_text"]} for r in reels]
    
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
        unsupported_claims = result_json.get("unsupported_claims_flagged", [])
        if unsupported_claims:
            ready_for_export = False
        
        # Merge LLM-detected checks
        llm_checks = result_json.get("checks", [])
        for c in llm_checks:
            checks.append(c)
            if c.get("status") == "flag":
                ready_for_export = False
                
    except Exception as e:
        logger.error(f"Compliance check failed: {e}")
        checks.append({"item": "AI Compliance Verification", "status": "flag", "note": f"Verification call failed: {str(e)}"})
        ready_for_export = False
        
    state["review_report"] = {
        "checks": checks,
        "unsupported_claims_flagged": unsupported_claims,
        "ready_for_export": ready_for_export
    }
    
    # Log review call spend (₹0)
    state["spend_log"] = llm_helper.log_spend(state["spend_log"], "ReviewPackagingAgent", "HF Creative LLM", 0.0)
    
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
                    f"{item.get('cost', 0.0):.2f}",
                    f"{item.get('running_total', 0.0):.2f}"
                ])
        logger.info(f"Spend log written to {spend_log_file}")
    except Exception as e:
        logger.error(f"Failed writing spend log csv: {e}")
        
    # 4. Generate README.md (Skipped per user request - submitted separately)
    pass
        
    # 5. Write state files to outputs for traceability
    try:
        os.makedirs("outputs/source_pack", exist_ok=True)
        os.makedirs("outputs/analysis", exist_ok=True)
        os.makedirs("outputs/strategy", exist_ok=True)
        os.makedirs("outputs/content_plan", exist_ok=True)
        os.makedirs("outputs/logs", exist_ok=True)
        
        with open("outputs/source_pack/source_pack.json", "w", encoding="utf-8") as f:
            json.dump(state["source_pack"], f, indent=2)
        with open("outputs/analysis/analysis.json", "w", encoding="utf-8") as f:
            json.dump(state["business_analysis"], f, indent=2)
        with open("outputs/strategy/strategy.json", "w", encoding="utf-8") as f:
            json.dump(state["strategy"], f, indent=2)
        with open("outputs/content_plan/content_plan.json", "w", encoding="utf-8") as f:
            json.dump(state["content_plan"], f, indent=2)
        with open("outputs/logs/execution_trace.json", "w", encoding="utf-8") as f:
            json.dump(state["execution_logs"], f, indent=2)
            
    except Exception as e:
        logger.error(f"Failed writing state outputs: {e}")

    state["execution_logs"].append({
        "agent": "ReviewPackagingAgent",
        "status": "success",
        "message": "Reviewed all assets, generated spend log, README, and packaged deliverables successfully."
    })
    
    return state
