from contextlib import closing
import os
import json
import sqlite3
import threading
from services.readiness import refresh_readiness
import logging
from typing import Dict, Any, List, Optional
from langgraph.graph import StateGraph, END

from agents.state_model import AgentState
from agents.trend_research_agent import run_trend_research_agent
from agents.business_analysis_agent import run_business_analysis_agent
from agents.strategy_agent import run_strategy_agent
from agents.content_planner_agent import run_content_planner_agent
from agents.content_writer_agent import run_content_writer_agent
from agents.image_agent import run_image_agent
from agents.video_agent import run_video_agent
from agents.review_packaging_agent import run_review_packaging_agent

logger = logging.getLogger("ContentPilot.Planner")

DB_PATH = "memory/state.sqlite"

# SQLite memory functions to persist graph state
def init_db():
    os.makedirs("memory", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS workflow_state (
            id TEXT PRIMARY KEY,
            state_json TEXT
        )
    """)
    conn.commit()
    conn.close()

def save_state_to_db(session_id: str, state: AgentState):
    from services.intelligence import repetitions
    repetitions(state)
    init_db()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    if state.get("campaign_id"):
        from services.usage import summarize
        state["billing"] = summarize(state.get("api_usage",{}))
        state["revision"] = state.get("revision", 0) + 1
        refresh_readiness(state)
    state_json = json.dumps(state)
    # A background save cannot steal another tab's selected campaign.
    if threading.current_thread().name.startswith("Campaign-") or session_id.startswith("campaign:"):
        cursor.execute("UPDATE workflow_state SET state_json=? WHERE id=? AND json_extract(state_json,'$.campaign_id')=?",
                       (state_json,"default_campaign_session",state.get("campaign_id")))
    else:
        cursor.execute("INSERT OR REPLACE INTO workflow_state (id,state_json) VALUES (?,?)",
                       (session_id,state_json))
    if state.get("campaign_id"):
        cursor.execute(
            "INSERT OR REPLACE INTO workflow_state (id, state_json) VALUES (?, ?)",
            ("campaign:" + state["campaign_id"], state_json),
        )
    conn.commit()
    conn.close()


def brand_memory(brand, limit=3):
    from services.intelligence import snapshot
    if not brand.get("id") and not (brand.get("name") and brand.get("location")):
        return []
    init_db()
    with closing(sqlite3.connect(DB_PATH)) as db:
        rows = db.execute("""
            SELECT state_json FROM workflow_state WHERE id LIKE 'campaign:%'
            AND (json_extract(state_json, '$.business_details.id') = ?
                 OR (coalesce(json_extract(state_json,'$.business_details.id'),'')=''
                     AND lower(trim(json_extract(state_json,'$.business_details.name')))=lower(trim(?))
                     AND lower(trim(json_extract(state_json,'$.business_details.location')))=lower(trim(?))))
            AND coalesce(json_extract(state_json,'$.trashed'),0)=0
            AND json_array_length(state_json, '$.posts') > 0
            ORDER BY json_extract(state_json, '$.created_at') DESC LIMIT ?
        """, (brand.get("id") or None,brand.get("name"),brand.get("location"),limit))
        return [snapshot(json.loads(row[0])) for row in rows]


def list_campaigns():
    from services.intelligence import metrics
    init_db()
    with closing(sqlite3.connect(DB_PATH)) as db:
        rows = db.execute("SELECT state_json FROM workflow_state WHERE id LIKE 'campaign:%'")
        results = []
        for (payload,) in rows:
            state = json.loads(payload)
            business = state["business_details"]
            refresh_readiness(state)
            report = state.get("review_report")
            from services.jobs import status as job_status
            status = "Strategy" if state.get("strategy") else "Brief"
            if report:
                status = "Ready" if report.get("ready_for_export") else "Needs review"
            results.append({
                "id": state["campaign_id"], "name": state["campaign_name"],
                "created": state["created_at"], "brand": business["name"],
                "brand_id": business.get("id") or business["name"],
                "trashed":bool(state.get("trashed")), "revision":state.get("revision",0), **metrics(state), "status": job_status(state["campaign_id"]) or status, "posts": len(state.get("posts") or []),
                "reels": len(state.get("reels") or []),
            })
    return sorted(results, key=lambda row: row["created"], reverse=True)


def load_state_from_db(session_id: str) -> Optional[AgentState]:
    init_db()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT state_json FROM workflow_state WHERE id = ?", (session_id,))
    row = cursor.fetchone()
    conn.close()
    if row:
        state = json.loads(row[0])
        if state.get("campaign_id"):
            state.setdefault("revision", 0)
        refresh_readiness(state)
        return state
    return None

# Node wrapper functions for LangGraph
def node_trend_research(state: AgentState) -> AgentState:
    state["current_agent"] = "TrendResearchAgent"
    state = run_trend_research_agent(state)
    state["next_agent"] = "BusinessAnalysisAgent"
    return state

def node_business_analysis(state: AgentState) -> AgentState:
    state["current_agent"] = "BusinessAnalysisAgent"
    state = run_business_analysis_agent(state)
    state["next_agent"] = "StrategyAgent"
    return state

def node_strategy(state: AgentState) -> AgentState:
    state["current_agent"] = "StrategyAgent"
    state = run_strategy_agent(state)
    state["next_agent"] = "HumanFeedbackAgent"
    return state

def node_content_planner(state: AgentState) -> AgentState:
    state["current_agent"] = "ContentPlannerAgent"
    state = run_content_planner_agent(state)
    state["next_agent"] = "ContentWriterAgent"
    return state

def node_content_writer(state: AgentState) -> AgentState:
    state["current_agent"] = "ContentWriterAgent"
    state = run_content_writer_agent(state)
    state["next_agent"] = "ImageAgent"
    return state

def node_image(state: AgentState) -> AgentState:
    state["current_agent"] = "ImageAgent"
    state = run_image_agent(state)
    state["next_agent"] = "VideoAgent"
    return state

def node_video(state: AgentState) -> AgentState:
    state["current_agent"] = "VideoAgent"
    state = run_video_agent(state)
    state["next_agent"] = "ReviewPackagingAgent"
    return state

def node_review_packaging(state: AgentState) -> AgentState:
    state["current_agent"] = "ReviewPackagingAgent"
    state = run_review_packaging_agent(state)
    state["next_agent"] = "END"
    return state

# Build the LangGraph StateGraph
def build_workflow() -> StateGraph:
    workflow = StateGraph(AgentState)
    
    # Add nodes
    workflow.add_node("trend_research", node_trend_research)
    workflow.add_node("business_analysis", node_business_analysis)
    workflow.add_node("strategy", node_strategy)
    workflow.add_node("content_planner", node_content_planner)
    workflow.add_node("content_writer", node_content_writer)
    workflow.add_node("image", node_image)
    workflow.add_node("video", node_video)
    workflow.add_node("review_packaging", node_review_packaging)
    
    # Set entry point
    workflow.set_entry_point("trend_research")
    
    # Add linear edges
    workflow.add_edge("trend_research", "business_analysis")
    workflow.add_edge("business_analysis", "strategy")
    
    # We break the workflow after strategy for Human-in-the-loop validation
    workflow.add_edge("strategy", END)
    
    # Phase 2 Entry
    # Note: Content planner will trigger when human feedback resumes the graph
    workflow.add_edge("content_planner", "content_writer")
    workflow.add_edge("content_writer", "image")
    workflow.add_edge("image", "video")
    workflow.add_edge("video", "review_packaging")
    workflow.add_edge("review_packaging", END)
    
    return workflow.compile()

class WorkflowManager:
    """
    State Manager wrapper that manages state in SQLite and runs step-by-step
    to align perfectly with Streamlit's UI rendering lifecycle.
    """
    def __init__(self, session_id: str, business_details: Dict[str, Any], config: Dict[str, Any]):
        self.session_id = session_id
        self.graph = build_workflow()
        
        # Load existing state or initialize
        state = load_state_from_db(self.session_id)
        if not state:
            state = {
                "business_details": business_details,
                "config": config,
                "trend_research": None,
                "source_pack": None,
                "business_analysis": None,
                "strategy": None,
                "content_plan": None,
                "posts": None,
                "reels": None,
                "review_report": None,
                "current_agent": "None",
                "next_agent": "TrendResearchAgent",
                "errors": [],
                "spend_log": [],
                "execution_logs": []
            }
            save_state_to_db(self.session_id, state)
        self.state = state

    def run_to_feedback_gate(self):
        return self.run_from("TrendResearchAgent")

    def resume_from_feedback_gate(self):
        return self.run_from("ContentPlannerAgent")

    def run_from(self, start):
        """Persist the next unfinished stage before any external calls."""
        from services.usage import tracked
        from services import progress, jobs
        phases = [
            [("TrendResearchAgent", run_trend_research_agent),
             ("BusinessAnalysisAgent", run_business_analysis_agent),
             ("StrategyAgent", run_strategy_agent)],
            [("ContentPlannerAgent", run_content_planner_agent),
             ("ContentWriterAgent", run_content_writer_agent),
             ("ImageAgent", run_image_agent),
             ("VideoAgent", run_video_agent),
             ("ReviewPackagingAgent", run_review_packaging_agent)],
        ]
        if start == "Revalidate":
            def revalidate(state):
                days = {p["day"] for p in state["posts"] if p.get("review_issue")
                        and not p.get("approved")}
                return run_review_packaging_agent(state, repair=False, visual_days=days)
            phases.append([("Revalidate", revalidate)])
        for phase in phases:
            names = [name for name, _ in phase]
            if start not in names:
                continue
            end = "HumanFeedbackAgent" if phase is phases[0] else "END"
            self.state.pop("stage_failure", None)
            for index in range(names.index(start), len(phase)):
                name, operation = phase[index]
                following = names[index+1] if index+1 < len(names) else end
                self.state.update(current_agent=name, next_agent=following, resume_stage=name)
                self.save()
                progress.begin(self.state, index, len(phase))
                try:
                    jobs.checkpoint()
                    before = len(self.state["execution_logs"])
                    # Never reuse the cached response that caused a failed stage.
                    if self.state.pop("retry_stage", None) == name:
                        original = self.state["config"]
                        settings = dict(original.get("settings", {}), use_cache=False)
                        self.state["config"] = dict(original, settings=settings)
                        try:
                            self.state = tracked(self.state, operation, self.state)
                        finally:
                            self.state["config"] = original
                    else:
                        self.state = tracked(self.state, operation, self.state)
                    jobs.checkpoint()
                except jobs.Stopped:
                    self.state.update(current_agent="None",stage_failure=f"Cancelled during {name}. Retry to restart this stage.")
                    self.save()
                    return self.state
                except Exception as exc:
                    logger.exception("Campaign stage %s interrupted", name)
                    self.state.update(current_agent="None",
                                      stage_failure=f"{name} interrupted ({type(exc).__name__}). Retry this stage.")
                    self.save()
                    return self.state
                finally:
                    progress.finish(self.state)
                logs = self.state["execution_logs"][before:]
                if name not in ("ReviewPackagingAgent", "Revalidate") and any(
                        log["status"] == "failed" for log in logs):
                    self.state.update(current_agent="None",
                                      stage_failure=f"{name} failed. Check AI activity before retrying.")
                    self.save()
                    return self.state
            self.state.pop("resume_stage", None)
            self.state.update(current_agent="None", next_agent=end)
            self.save()
            return self.state
        raise ValueError("Unknown workflow checkpoint")

    def save(self):
        save_state_to_db(self.session_id, self.state)
        
    def reset(self):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM workflow_state WHERE id = ?", (self.session_id,))
        conn.commit()
        conn.close()
