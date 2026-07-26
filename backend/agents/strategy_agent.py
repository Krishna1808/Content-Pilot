import json
import logging
from agents.state_model import AgentState
from agents.template_manager import load_template
import agents.llm_helper as llm_helper
from services.llm_client import LLMClient

logger = logging.getLogger("ContentPilot.StrategyAgent")

def run_strategy_agent(state: AgentState) -> AgentState:
    logger.info("Starting Strategy Agent...")
    if state.get("strategy") is not None:
        state["execution_logs"].append({
            "agent": "StrategyAgent",
            "status": "success",
            "message": "Used precomputed strategy from the shared business intelligence LLM call."
        })
        state["spend_log"] = llm_helper.log_spend(state["spend_log"], "StrategyAgent", "Shared Business LLM Result", 0.0)
        return state

    business_analysis = state["business_analysis"]
    trend_research = state["trend_research"]
    config = state["config"]
    
    # Load templates
    system_prompt = load_template("strategy", "system")
    user_prompt = load_template("strategy", "user",
                                business_analysis=json.dumps(business_analysis, indent=2),
                                trend_research=json.dumps(trend_research, indent=2))
    
    try:
        result_json = LLMClient("business", config).generate_json(
            agent_name="StrategyAgent",
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
        state["strategy"] = result_json
        state["execution_logs"].append({
            "agent": "StrategyAgent",
            "status": "success",
            "message": "Created weekly strategy and campaign pillars successfully."
        })
    except Exception as e:
        logger.error(f"StrategyAgent error: {e}")
        state["errors"].append(f"StrategyAgent error: {str(e)}")
        state["execution_logs"].append({
            "agent": "StrategyAgent",
            "status": "failed",
            "message": str(e)
        })
        # Fallback strategy
        goal_text = state.get("business_details", {}).get("goal", "")
        has_monsoon = "monsoon" in goal_text.lower()
        season_label = "Monsoon" if has_monsoon else "Summer"
        
        state["strategy"] = {
            "objective": f"Promote {season_label.lower()} menu launch and increase customer walk-ins",
            "target_audience": "Students and young professionals in Pune",
            "content_pillars": [f"{season_label} Comfort", "Craft Coffee", "Cozy Ambience"],
            "key_messages": ["Warm up with our single-origin coffees", f"Experience {season_label.lower()} vibes in a cozy spot"],
            "tone": "Warm and community-focused",
            "ctas": ["Visit us today", "Book a table"],
            "format_mix": {"posts": 5, "reels": 2},
            "justification": f"Tapping into Pune {season_label.lower()} vibes matches local seasonal traffic."
        }
        
    state["spend_log"] = llm_helper.log_spend(state["spend_log"], "StrategyAgent", "HF Business LLM", 0.0)
    return state
