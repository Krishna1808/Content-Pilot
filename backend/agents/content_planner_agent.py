import json
from services.intelligence import guidance, schedule
import logging
from agents.state_model import AgentState
from agents.template_manager import load_template
import agents.llm_helper as llm_helper
from services.llm_client import LLMClient

logger = logging.getLogger("ContentPilot.ContentPlannerAgent")

def run_content_planner_agent(state: AgentState) -> AgentState:
    logger.info("Starting Content Planner Agent...")
    strategy = {k:v for k,v in state["strategy"].items() if k != "recommendations"}
    business_analysis = state["business_analysis"]
    config = state["config"]
    
    # Load templates
    system_prompt = load_template("content_planner", "system")
    system_prompt += (" For each day add a suggested posting time in posting_time (24-hour HH:MM) "
                      "and a brief timing_reason based on audience routine. In seasonal_idea suggest "
                      "a relevant seasonal or festival angle to verify locally, without asserting dates or offers.")
    user_prompt = load_template("content_planner", "user",
                                strategy=json.dumps(strategy, indent=2),
                                business_analysis=json.dumps(business_analysis, indent=2))
    
    # Define a retry loop to strictly enforce exactly 7 days, 5 posts, and 2 reels
    for attempt in range(3):
        try:
            result_json = LLMClient("business", config).generate_json(
                agent_name="ContentPlannerAgent",
                system_prompt=system_prompt,
                user_prompt=user_prompt + guidance(state) + (f"\n\nRetry Attempt {attempt + 1}: Ensure exactly 7 entries are returned in the 'days' array. Make sure 5 entries are format 'post' and 2 are format 'reel'." if attempt > 0 else ""),
            )
            
            # Strict validation
            days = result_json.get("days", [])
            if len(days) != 7:
                raise ValueError(f"Plan must contain exactly 7 days, but got {len(days)}.")
            
            posts_count = sum(1 for d in days if d.get("format") == "post")
            reels_count = sum(1 for d in days if d.get("format") == "reel")
            
            if posts_count != 5 or reels_count != 2:
                raise ValueError(f"Plan must contain exactly 5 posts and 2 reels, but got {posts_count} posts and {reels_count} reels.")
                
            if sorted(d["day"] for d in days) != list(range(1, 8)):
                raise ValueError("Expected unique days 1 through 7")
            for day in days:
                if not all(isinstance(day.get(key), str) and day[key].strip()
                           for key in ("hook", "topic", "content_idea", "cta")):
                    raise ValueError("Incomplete calendar entry")
            schedule(days, state.get("created_at"))
            state["content_plan"] = result_json
            state["execution_logs"].append({
                "agent": "ContentPlannerAgent",
                "status": "success",
                "message": "Generated 7-day content calendar successfully."
            })
            break
            
        except Exception as e:
            logger.warning(f"Validation failed (attempt {attempt + 1}): {e}")
            if attempt == 2 or "is not set" in str(e):
                biz = state["business_details"]
                name, product = biz["name"], biz["usp"]
                audience = strategy["target_audience"]
                ideas = [
                    ("Introduction", f"Meet {name}", product),
                    ("A closer look", "What makes it different?", product),
                    ("In use", f"How would you use {product}?", f"Show {product} in use"),
                    ("Community", f"A question for {audience}", "What would you like to know?"),
                    ("Behind the scenes", f"Inside {name}", f"Focus on one detail of {product}"),
                    ("Everyday moments", f"Where does {product} fit in your day?", product),
                    ("Enquiries", f"Curious about {name}?", product),
                ]
                state["content_plan"] = {"days": [
                    dict(day=i, format="reel" if i in (3, 6) else "post",
                         topic=topic, hook=hook, content_idea=idea,
                         caption_direction=strategy["tone"],
                         cta="Message us for details" if i == 7 else "Share your thoughts",
                         business_insight=strategy["objective"])
                    for i, (topic, hook, idea) in enumerate(ideas, 1)
                ]}
                schedule(state["content_plan"]["days"], state.get("created_at"))
                state["execution_logs"].append(dict(agent="ContentPlannerAgent",
                    status="failed", message=f"Using a draft calendar from the profile. {e}"))
                break
    return state
