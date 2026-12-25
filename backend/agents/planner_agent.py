from contextlib import closing
import os
import json
import sqlite3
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
    init_db()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    if state.get("campaign_id"):
        state["revision"] = state.get("revision", 0) + 1
        refresh_readiness(state)
    state_json = json.dumps(state)
    cursor.execute(
        "INSERT OR REPLACE INTO workflow_state (id, state_json) VALUES (?, ?)",
        (session_id, state_json)
    )
    if state.get("campaign_id"):
        cursor.execute(
            "INSERT OR REPLACE INTO workflow_state (id, state_json) VALUES (?, ?)",
            ("campaign:" + state["campaign_id"], state_json),
        )
    conn.commit()
    conn.close()


def list_campaigns():
    init_db()
    with closing(sqlite3.connect(DB_PATH)) as db:
        rows = db.execute("SELECT state_json FROM workflow_state WHERE id LIKE 'campaign:%'")
        results = []
        for (payload,) in rows:
            state = json.loads(payload)
            business = state["business_details"]
            refresh_readiness(state)
            report = state.get("review_report")
            status = "Strategy" if state.get("strategy") else "Brief"
            if report:
                status = "Ready" if report.get("ready_for_export") else "Needs review"
            results.append({
                "id": state["campaign_id"], "name": state["campaign_name"],
                "created": state["created_at"], "brand": business["name"],
                "brand_id": business.get("id") or business["name"],
                "status": status, "posts": len(state.get("posts") or []),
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

    def run_to_feedback_gate(self) -> AgentState:
        """Runs the pipeline from the beginning up to the Human Feedback Gate (Strategy)."""
        logger.info("Running pipeline to Human Feedback Gate...")
        
        # 1. Trend Research
        self.state["current_agent"] = "TrendResearchAgent"
        self.state["next_agent"] = "BusinessAnalysisAgent"
        save_state_to_db(self.session_id, self.state)
        self.state = run_trend_research_agent(self.state)
        save_state_to_db(self.session_id, self.state)
        
        # 2. Business Analysis
        self.state["current_agent"] = "BusinessAnalysisAgent"
        self.state["next_agent"] = "StrategyAgent"
        save_state_to_db(self.session_id, self.state)
        self.state = run_business_analysis_agent(self.state)
        save_state_to_db(self.session_id, self.state)
        
        # 3. Strategy
        self.state["current_agent"] = "StrategyAgent"
        self.state["next_agent"] = "HumanFeedbackAgent"
        save_state_to_db(self.session_id, self.state)
        self.state = run_strategy_agent(self.state)
        
        # Back to None to show idle while waiting for approval
        self.state["current_agent"] = "None"
        save_state_to_db(self.session_id, self.state)
        
        return self.state

    def resume_from_feedback_gate(self) -> AgentState:
        """Resumes the pipeline after Strategy approval."""
        logger.info("Resuming pipeline from Content Planner...")
        
        # 1. Content Planner
        self.state["current_agent"] = "ContentPlannerAgent"
        self.state["next_agent"] = "ContentWriterAgent"
        save_state_to_db(self.session_id, self.state)
        self.state = run_content_planner_agent(self.state)
        save_state_to_db(self.session_id, self.state)
        
        # 2. Content Writer
        self.state["current_agent"] = "ContentWriterAgent"
        self.state["next_agent"] = "ImageAgent"
        save_state_to_db(self.session_id, self.state)
        self.state = run_content_writer_agent(self.state)
        save_state_to_db(self.session_id, self.state)
        
        # 3. Image Agent
        self.state["current_agent"] = "ImageAgent"
        self.state["next_agent"] = "VideoAgent"
        save_state_to_db(self.session_id, self.state)
        self.state = run_image_agent(self.state)
        save_state_to_db(self.session_id, self.state)
        
        # 4. Video Agent
        self.state["current_agent"] = "VideoAgent"
        self.state["next_agent"] = "ReviewPackagingAgent"
        save_state_to_db(self.session_id, self.state)
        self.state = run_video_agent(self.state)
        save_state_to_db(self.session_id, self.state)
        
        # 5. Review Packaging
        self.state["current_agent"] = "ReviewPackagingAgent"
        self.state["next_agent"] = "END"
        save_state_to_db(self.session_id, self.state)
        self.state = run_review_packaging_agent(self.state)
        
        # Reset current agent to None on successful completion
        self.state["current_agent"] = "None"
        save_state_to_db(self.session_id, self.state)
        
        return self.state
        
    def save(self):
        save_state_to_db(self.session_id, self.state)
        
    def reset(self):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM workflow_state WHERE id = ?", (self.session_id,))
        conn.commit()
        conn.close()
