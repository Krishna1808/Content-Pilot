import json
from services.intelligence import guidance
import logging
from agents.state_model import AgentState
from agents.template_manager import load_template
import agents.llm_helper as llm_helper
from services.llm_client import LLMClient

logger = logging.getLogger("ContentPilot.ContentWriterAgent")


def run_content_writer_agent(state: AgentState) -> AgentState:
    logger.info("Starting Content Writer Agent...")
    content_plan = state["content_plan"]
    strategy = {k:v for k,v in state["strategy"].items() if k != "recommendations"}
    config = state["config"]

    try:
        system_prompt = load_template("content_writer", "system")
        seconds = state.get("media", {}).get("duration", 15)
        if seconds > 15:
            system_prompt = (system_prompt.replace("15-second", f"{seconds}-second")
                             .replace("28 to 34", f"{seconds*2-6} to {seconds*2}")
                             .replace("2.5, 4, 5 and 3.5", f"3, {seconds//2-4}, {seconds//2-4} and 5"))
        user_prompt = load_template(
            "content_writer",
            "user",
            business_details=json.dumps(state.get("business_details", {}), indent=2),
            strategy=json.dumps(strategy, indent=2),
            content_plan=json.dumps(content_plan, indent=2),
        )

        logger.info("Generating copy briefs (captions, scripts, hashtags, image prompts)...")
        creative = LLMClient("creative", config).generate_json(
            agent_name="ContentWriterAgent",
            system_prompt=system_prompt,
            user_prompt=user_prompt + guidance(state),
        )

        for group in ("posts", "reels"):
            expected = {d["day"] for d in content_plan["days"] if d["format"] == group[:-1]}
            if not expected:
                # A full strategy can prompt extra copy when rendering one format.
                creative[group] = []
                continue
            if not isinstance(creative.get(group), list):
                raise ValueError(f"Missing {group} array")
            # Some JSON responses include an empty separator between valid entries.
            items = [item for item in creative[group] if item not in ("", None)]
            if not all(isinstance(item, dict) for item in items):
                raise ValueError(f"Invalid {group} entries")
            creative[group] = items
            if len(items) != len(expected) or {item["day"] for item in items} != expected:
                raise ValueError(f"Incomplete {group} for this calendar")
        for post in creative["posts"]:
            if not all(isinstance(post.get(key), str) and post[key].strip()
                       for key in ("caption", "image_prompt")):
                raise ValueError("Missing caption or image prompt")
            tags = post.get("hashtags")
            if not isinstance(tags, list) or not tags or not all(isinstance(t, str) and t.strip() for t in tags):
                raise ValueError("Invalid hashtag list")
        for reel in creative["reels"]:
            if not reel.get("scene_plan") or not reel.get("voiceover_text"):
                raise ValueError("Missing storyboard or narration")
            for scene in reel["scene_plan"]:
                if not isinstance(scene.get("duration_sec"), (int, float)) or not 0 < scene["duration_sec"] <= 60:
                    raise ValueError("Invalid scene duration")
        state["creative_assets"] = creative
        state["execution_logs"].append({
            "agent": "ContentWriterAgent",
            "status": "success",
            "message": "Generated captions, hashtags, reel scripts, and visual prompts successfully."
        })

    except Exception as e:
        logger.error(f"Content Writer generation failed: {e}")
        state["errors"].append(f"ContentWriterAgent error: {str(e)}")
        # Provide blank creative assets dict to prevent total pipeline failure
        state["creative_assets"] = {"posts": [], "reels": []}
        state["execution_logs"].append({
            "agent": "ContentWriterAgent",
            "status": "failed",
            "message": f"Failed to generate creatives: {str(e)}"
        })

    # Log spend ($0 because Qwen HF inference client is free)
    state["spend_log"] = llm_helper.log_spend(
        state["spend_log"], "ContentWriterAgent", "Creative LLM", 0.0
    )

    return state
