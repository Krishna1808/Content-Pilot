import json
import logging
from agents.state_model import AgentState
from agents.template_manager import load_template
import agents.llm_helper as llm_helper
from services.llm_client import LLMClient

logger = logging.getLogger("ContentPilot.BusinessAnalysisAgent")

def run_business_analysis_agent(state: AgentState) -> AgentState:
    logger.info("Starting Business Analysis Agent...")
    if state.get("business_analysis") is not None:
        state["execution_logs"].append({
            "agent": "BusinessAnalysisAgent",
            "status": "success",
            "message": "Used business facts supplied in the profile."
        })
        state["spend_log"] = llm_helper.log_spend(state["spend_log"], "BusinessAnalysisAgent", "Business profile", 0.0)
        return state

    source_pack = state["source_pack"]
    config = state["config"]
    
    # Load templates
    system_prompt = load_template("business_analysis", "system")
    user_prompt = load_template("business_analysis", "user",
                                source_pack=json.dumps(source_pack, indent=2))
    
    try:
        result_json = LLMClient("business", config).generate_json(
            agent_name="BusinessAnalysisAgent",
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
        state["business_analysis"] = result_json
        state["execution_logs"].append({
            "agent": "BusinessAnalysisAgent",
            "status": "success",
            "message": "Analyzed business context (facts vs assumptions) successfully."
        })
    except Exception as e:
        logger.error(f"BusinessAnalysisAgent error: {e}")
        state["errors"].append(f"BusinessAnalysisAgent error: {str(e)}")
        state["execution_logs"].append({
            "agent": "BusinessAnalysisAgent",
            "status": "failed",
            "message": str(e)
        })
        biz = state["business_details"]
        state["business_analysis"] = {
            "facts": [biz["name"], biz["category"], biz["location"]],
            "assumptions": [], "usp": [biz["usp"]],
            "target_audience": biz.get("audience", ""), "brand_voice": biz["tone"],
            "opportunities": [biz["goal"]], "gaps": ["Analysis unavailable"]
        }

    state["spend_log"] = llm_helper.log_spend(state["spend_log"], "BusinessAnalysisAgent", "Business LLM", 0.0)
    return state
