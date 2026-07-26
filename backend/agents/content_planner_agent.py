import json
import logging
from agents.state_model import AgentState
from agents.template_manager import load_template
import agents.llm_helper as llm_helper
from services.llm_client import LLMClient

logger = logging.getLogger("ContentPilot.ContentPlannerAgent")

def run_content_planner_agent(state: AgentState) -> AgentState:
    logger.info("Starting Content Planner Agent...")
    strategy = state["strategy"]
    business_analysis = state["business_analysis"]
    config = state["config"]
    
    # Load templates
    system_prompt = load_template("content_planner", "system")
    user_prompt = load_template("content_planner", "user",
                                strategy=json.dumps(strategy, indent=2),
                                business_analysis=json.dumps(business_analysis, indent=2))
    
    # Define a retry loop to strictly enforce exactly 7 days, 5 posts, and 2 reels
    for attempt in range(3):
        try:
            result_json = LLMClient("business", config).generate_json(
                agent_name="ContentPlannerAgent",
                system_prompt=system_prompt,
                user_prompt=user_prompt + (f"\n\nRetry Attempt {attempt + 1}: Ensure exactly 7 entries are returned in the 'days' array. Make sure 5 entries are format 'post' and 2 are format 'reel'." if attempt > 0 else ""),
            )
            
            # Strict validation
            days = result_json.get("days", [])
            if len(days) != 7:
                raise ValueError(f"Plan must contain exactly 7 days, but got {len(days)}.")
            
            posts_count = sum(1 for d in days if d.get("format") == "post")
            reels_count = sum(1 for d in days if d.get("format") == "reel")
            
            if posts_count != 5 or reels_count != 2:
                raise ValueError(f"Plan must contain exactly 5 posts and 2 reels, but got {posts_count} posts and {reels_count} reels.")
                
            state["content_plan"] = result_json
            state["execution_logs"].append({
                "agent": "ContentPlannerAgent",
                "status": "success",
                "message": "Generated 7-day content calendar successfully."
            })
            break
            
        except Exception as e:
            logger.warning(f"Validation failed (attempt {attempt + 1}): {e}")
            if attempt == 2:
                # Absolute fallback if all attempts fail
                logger.error("Content planning failed validation after 3 attempts. Writing safe fallback calendar.")
                state["errors"].append(f"ContentPlannerAgent fallback triggered: {str(e)}")
                state["content_plan"] = {
                    "days": [
                        {"day": 1, "format": "post", "topic": "Cozy Monsoon Welcomes", "hook": "Rainy day comfort inside.", "content_idea": "Show café window seat.", "caption_direction": "Highlight warm lights.", "cta": "Visit us in KP", "business_insight": "Monsoon aesthetics drive traffic"},
                        {"day": 2, "format": "post", "topic": "Monsoon Specials Menu", "hook": "Introducing our Spiced Cardamom Latte.", "content_idea": "Latte photo.", "caption_direction": "Feature rich spices.", "cta": "Try it today", "business_insight": "Menu launch anchor"},
                        {"day": 3, "format": "reel", "topic": "Brewing the Perfect Cardamom Latte", "hook": "This is how we pour comfort.", "content_idea": "Pouring espresso over milk.", "caption_direction": "Visual sensory coffee prep.", "cta": "Save this reel", "business_insight": "Reels expand reach"},
                        {"day": 4, "format": "post", "topic": "Work-From-Cafe Spaces", "hook": "Need a rainy day workspace?", "content_idea": "Freelancer desk setup.", "caption_direction": "Highlight fast Wi-Fi and power outlets.", "cta": "Book a table", "business_insight": "Targeting remote workers"},
                        {"day": 5, "format": "post", "topic": "Fresh In-House Bakes", "hook": "Fresh bakes just out of the oven.", "content_idea": "Croissants tray.", "caption_direction": "Baking process.", "cta": "Pair with coffee", "business_insight": "Cross-selling food"},
                        {"day": 6, "format": "reel", "topic": "Monsoon Vibe Tour", "hook": "Your ultimate cozy spot in KP.", "content_idea": "Tour of cozy lighting and music.", "caption_direction": "Aesthetic cafe tour.", "cta": "Share with a friend", "business_insight": "Ambience is a major decision factor"},
                        {"day": 7, "format": "post", "topic": "Weekend Cozy Reservations", "hook": "Make your weekend cozy.", "content_idea": "Café reservation setups.", "caption_direction": "Weekend menu slots.", "cta": "Reserve online", "business_insight": "Weekend footfall focus"}
                    ]
                }
                state["execution_logs"].append({
                    "agent": "ContentPlannerAgent",
                    "status": "success",
                    "message": "Generated fallback 7-day content calendar."
                })
                
    state["spend_log"] = llm_helper.log_spend(state["spend_log"], "ContentPlannerAgent", "HF Business LLM", 0.0)
    return state
