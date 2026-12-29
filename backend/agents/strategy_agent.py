import json
from services.intelligence import guidance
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
    system_prompt += (" Include a recommendations array with three objects, one each for Awareness, "
                      "Engagement and Conversion. Each has stage, idea and reason (short strings). "
                      "Include an optional promotional idea as a proposal requiring approval. "
                      "Do not describe an unconfirmed offer as available.")
    user_prompt = load_template("strategy", "user",
                                business_analysis=json.dumps(business_analysis, indent=2),
                                trend_research=json.dumps(trend_research, indent=2))
    
    try:
        result_json = LLMClient("business", config).generate_json(
            agent_name="StrategyAgent",
            system_prompt=system_prompt,
            user_prompt=user_prompt + guidance(state),
        )
        for key in ("objective", "target_audience", "content_pillars", "tone", "ctas", "key_messages", "format_mix", "justification"):
            if not result_json.get(key):
                raise ValueError(f"Missing strategy field: {key}")
        if not all(isinstance(result_json[k], list) for k in ("content_pillars", "ctas", "key_messages")):
            raise ValueError("Invalid strategy lists")
        recommendations = result_json.get("recommendations")
        result_json["recommendations"] = [r for r in recommendations if isinstance(r, dict)
            and all(isinstance(r.get(k), str) for k in ("stage", "idea", "reason"))][:3] if isinstance(recommendations, list) else []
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
        biz = state["business_details"]
        state["execution_logs"][-1]["message"] = f"Using profile-based draft. {e}"
        state["strategy"] = {
            "objective": biz.get("brief") or biz["goal"],
            "target_audience": business_analysis["target_audience"],
            "content_pillars": [biz["category"], biz["usp"], "Customer questions"],
            "key_messages": [biz["usp"]], "tone": biz["tone"],
            "ctas": ["Message us for details", "Share your questions"],
            "format_mix": {"posts": 5, "reels": 2},
            "justification": "Draft from the supplied brief. AI strategy unavailable."
        }

    state["spend_log"] = llm_helper.log_spend(state["spend_log"], "StrategyAgent", "Business LLM", 0.0)
    return state
