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
            "message": "Used precomputed business analysis from the shared SourcePackAgent HF LLM call."
        })
        state["spend_log"] = llm_helper.log_spend(state["spend_log"], "BusinessAnalysisAgent", "Shared SourcePackAgent HF LLM Result", 0.0)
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
        # Minimal fallback
        state["business_analysis"] = {
            "facts": ["Located in Pune", "Serves coffee"],
            "assumptions": ["Prefers cozy atmosphere", "High weekend footfall"],
            "usp": ["Specialty local brews"],
            "target_audience": "Coffee lovers and students",
            "brand_voice": "Friendly and cozy",
            "opportunities": ["Monsoon seasonal menu"],
            "gaps": ["No digital marketing footprint"]
        }
        
    state["spend_log"] = llm_helper.log_spend(state["spend_log"], "BusinessAnalysisAgent", "HF Business LLM", 0.0)
    return state
