import os
import csv
import logging
import threading
import yaml
import json
import sqlite3
from typing import Any, Dict, Optional, List
from fastapi import FastAPI, HTTPException, BackgroundTasks, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

# Setup backend directory relative imports
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Load .env FIRST so all HF/Gemini keys are in os.environ before any agent imports
from dotenv import load_dotenv
_env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(dotenv_path=_env_path, override=True)

from agents.planner_agent import WorkflowManager, load_state_from_db, save_state_to_db


# Configure logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ContentPilot.API")

app = FastAPI(title="Content Pilot API", description="Thin adapter for Content Pilot Multi-Agent orchestrator")

# Enable CORS for Next.js dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SESSION_ID = "default_campaign_session"
CONFIG_PATH = "config/config.yaml"

# Global lock and thread reference for background agent execution
_RUNNING_THREAD: Optional[threading.Thread] = None
_THREAD_LOCK = threading.Lock()

class CampaignBrief(BaseModel):
    prompt: str

class StrategyApproval(BaseModel):
    objective: str
    content_pillars: list[str]
    tone: str

STATIC_BREW_BLOOM_SPECS = {
    "name": "Brew & Bloom Café",
    "category": "Specialty coffee café + all-day light dining",
    "location": "Koregaon Park, Pune, Maharashtra",
    "usp": "Cozy, work-friendly ambience; specialty single-origin coffee; fresh in-house bakes; free Wi-Fi; seasonal menu storytelling",
    "tone": "Warm, inviting, aesthetic, and community-centric"
}

def extract_brief_details(prompt: str, config: Dict[str, Any]) -> Dict[str, Any]:
    from services.llm_client import LLMClient
    
    system_prompt = (
        "You are an expert campaign coordinator. Your job is to analyze a natural-language "
        "marketing campaign brief for 'Brew & Bloom Café' and extract structured details in JSON.\n\n"
        "Return EXACTLY a JSON object with these keys:\n"
        "- products (list of strings): Any products mentioned (e.g., ['Hazelnut Cold Brew'])\n"
        "- offer (string): Any discount or deal mentioned (e.g., '20% discount'), or 'None'\n"
        "- objective (string): The primary marketing goal (e.g., 'Increase café visits and Instagram engagement')\n"
        "- audience (string): The target customer demographic (e.g., 'college students and young professionals')\n"
        "- tone (string): The emotional resonance or tone requested (e.g., 'Warm and energetic')\n"
        "- theme (string): The creative angle/theme (e.g., 'Premium hazelnut cold brew summer launch')\n\n"
        "Do NOT return any explanation or markdown formatting, just the raw JSON."
    )
    
    try:
        client = LLMClient("business", config)
        response_json = client.generate_json(
            agent_name="PlannerAgent",
            system_prompt=system_prompt,
            user_prompt=f"Extract campaign details from this brief:\n\n{prompt}"
        )
        return response_json
    except Exception as e:
        logger.error(f"Failed to extract brief details: {e}")
        # Return fallback values
        return {
            "products": ["Signature Cold Brew"],
            "offer": "None",
            "objective": "Promote café parameters and increase engagement",
            "audience": "Local coffee lovers",
            "tone": "Warm and inviting",
            "theme": "Cozy café ambience"
        }

def _load_config() -> Dict[str, Any]:
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}

def _save_config(config: Dict[str, Any]):
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump(config, f)

def _get_current_state() -> Dict[str, Any]:
    state = load_state_from_db(SESSION_ID)
    if not state:
        config = _load_config()
        biz = {
            "name": STATIC_BREW_BLOOM_SPECS["name"],
            "category": STATIC_BREW_BLOOM_SPECS["category"],
            "location": STATIC_BREW_BLOOM_SPECS["location"],
            "usp": STATIC_BREW_BLOOM_SPECS["usp"],
            "goal": "Promote summer cold brew specialties",
            "tone": STATIC_BREW_BLOOM_SPECS["tone"]
        }
        # Initialize default state
        state = {
            "business_details": biz,
            "config": config,
            "trend_research": None,
            "source_pack": None,
            "business_analysis": None,
            "strategy": None,
            "content_plan": None,
            "posts": None,
            "reels": None,
            "review_report": None,
            "creative_assets": None,
            "current_agent": "None",
            "next_agent": "TrendResearchAgent",
            "errors": [],
            "spend_log": [],
            "execution_logs": []
        }
        save_state_to_db(SESSION_ID, state)
    return state

def _spawn_thread(target_fn):
    global _RUNNING_THREAD
    with _THREAD_LOCK:
        if _RUNNING_THREAD and _RUNNING_THREAD.is_alive():
            raise HTTPException(status_code=400, detail="A pipeline task is already executing.")
        
        _RUNNING_THREAD = threading.Thread(target=target_fn, name="WorkflowThread")
        _RUNNING_THREAD.daemon = True
        _RUNNING_THREAD.start()

# API Endpoints

@app.get("/api/campaign/state")
def get_campaign_state():
    """Retrieve the current campaign execution state."""
    state = _get_current_state()
    is_running = False
    with _THREAD_LOCK:
        if _RUNNING_THREAD and _RUNNING_THREAD.is_alive():
            is_running = True
    
    return {
        "status": "running" if is_running else "idle",
        "state": state
    }

@app.post("/api/campaign/run-phase1")
def run_phase1(brief: CampaignBrief):
    """Trigger Phase 1 agent workflow (Research -> Strategy)."""
    state = _get_current_state()
    with _THREAD_LOCK:
        if _RUNNING_THREAD and _RUNNING_THREAD.is_alive():
            raise HTTPException(status_code=400, detail="A pipeline task is already executing.")
            
    config = _load_config()
    
    # Extract details using LLM from natural-language campaign brief
    extracted = extract_brief_details(brief.prompt, config)
    
    goal_string = (
        f"Campaign Brief: {brief.prompt}\n\n"
        f"Objective: {extracted.get('objective', '')}\n"
        f"Products: {', '.join(extracted.get('products', []))}\n"
        f"Offer: {extracted.get('offer', '')}\n"
        f"Audience: {extracted.get('audience', '')}\n"
        f"Theme: {extracted.get('theme', '')}"
    )
    
    biz_details = {
        "name": STATIC_BREW_BLOOM_SPECS["name"],
        "category": STATIC_BREW_BLOOM_SPECS["category"],
        "location": STATIC_BREW_BLOOM_SPECS["location"],
        "usp": STATIC_BREW_BLOOM_SPECS["usp"],
        "goal": goal_string,
        "tone": extracted.get("tone") or STATIC_BREW_BLOOM_SPECS["tone"]
    }
    
    # Update state with extracted input and clear previous agent execution outputs
    state["business_details"] = biz_details
    state["trend_research"] = None
    state["source_pack"] = None
    state["business_analysis"] = None
    state["strategy"] = None
    state["content_plan"] = None
    state["posts"] = None
    state["reels"] = None
    state["review_report"] = None
    state["creative_assets"] = None
    state["errors"] = []
    state["execution_logs"] = []
    state["spend_log"] = []
    
    # Restore standard paths
    state["config"]["paths"] = {
        "posts": "outputs/posts",
        "reels": "outputs/reels",
        "analysis": "outputs/analysis",
        "strategy": "outputs/strategy",
        "content_plan": "outputs/content_plan",
        "source_pack": "outputs/source_pack",
        "logs": "outputs/logs",
        "spend_log": "outputs/spend_log.csv",
    }
    
    config["business"] = biz_details
    _save_config(config)
    save_state_to_db(SESSION_ID, state)
    
    def task():
        logger.info("Background thread starting Phase 1 pipeline...")
        wm = WorkflowManager(SESSION_ID, biz_details, config)
        wm.state = state
        wm.run_to_feedback_gate()
        logger.info("Background thread completed Phase 1.")
        
    _spawn_thread(task)
    return {"status": "started"}

@app.post("/api/campaign/approve-phase2")
def approve_phase2(approval: StrategyApproval):
    """Save strategy approval and trigger Phase 2 agent workflow (Planner -> Assets -> Review)."""
    state = _get_current_state()
    with _THREAD_LOCK:
        if _RUNNING_THREAD and _RUNNING_THREAD.is_alive():
            raise HTTPException(status_code=400, detail="A pipeline task is already executing.")
            
    if not state.get("strategy"):
        raise HTTPException(status_code=400, detail="No strategy found to approve. Please run Phase 1 first.")
        
    # Update strategy with edited inputs
    state["strategy"]["objective"] = approval.objective
    state["strategy"]["content_pillars"] = approval.content_pillars
    state["strategy"]["tone"] = approval.tone
    config = _load_config()
    save_state_to_db(SESSION_ID, state)
    
    def task():
        logger.info("Background thread resuming Phase 2 pipeline...")
        wm = WorkflowManager(SESSION_ID, state["business_details"], config)
        wm.state = state
        wm.resume_from_feedback_gate()
        logger.info("Background thread completed Phase 2.")
        
    _spawn_thread(task)
    return {"status": "started"}

@app.post("/api/campaign/reset")
def reset_campaign():
    """Wipe session cache, database, and outputs."""
    with _THREAD_LOCK:
        if _RUNNING_THREAD and _RUNNING_THREAD.is_alive():
            raise HTTPException(status_code=400, detail="Cannot reset while a pipeline task is executing.")
            
    config = _load_config()
    wm = WorkflowManager(SESSION_ID, {}, config)
    wm.reset()
    
    # Wipe SQLite prompt response cache
    try:
        conn = sqlite3.connect("memory/state.sqlite")
        cursor = conn.cursor()
        cursor.execute("DELETE FROM llm_cache")
        conn.commit()
        conn.close()
        logger.info("Cleared SQLite prompt response cache.")
    except Exception as e:
        logger.warning(f"Failed to clear SQLite cache: {e}")
        
    # Wipe outputs folders
    outputs_dirs = ["outputs/posts", "outputs/reels", "outputs/analysis", "outputs/strategy", "outputs/content_plan", "outputs/source_pack", "outputs/logs"]
    for directory in outputs_dirs:
        dir_path = os.path.join(os.path.dirname(__file__), directory)
        if os.path.exists(dir_path):
            for file in os.listdir(dir_path):
                file_path = os.path.join(dir_path, file)
                try:
                    if os.path.isfile(file_path):
                        os.unlink(file_path)
                except Exception as e:
                    logger.warning(f"Failed to delete file {file_path}: {e}")
                    
    # Delete spend_log.csv
    spend_log_path = os.path.join(os.path.dirname(__file__), "outputs/spend_log.csv")
    if os.path.exists(spend_log_path):
         try:
             os.unlink(spend_log_path)
         except Exception:
             pass
             
    # Delete README.md
    readme_path = os.path.join(os.path.dirname(__file__), "outputs/README.md")
    if os.path.exists(readme_path):
         try:
             os.unlink(readme_path)
         except Exception:
             pass
             
    return {"status": "success"}

@app.get("/api/campaign/export")
def export_campaign():
    """Package generated campaign assets into a single downloadable ZIP file."""
    import zipfile
    import io
    from fastapi.responses import StreamingResponse
    
    zip_buffer = io.BytesIO()
    outputs_dir = os.path.join(os.path.dirname(__file__), "outputs")
    if not os.path.exists(outputs_dir):
        raise HTTPException(status_code=400, detail="No campaign outputs generated yet to export.")
        
    has_files = False
    with zipfile.ZipFile(zip_buffer, "a", zipfile.ZIP_DEFLATED, False) as zip_file:
        for root, dirs, files in os.walk(outputs_dir):
            for file in files:
                if "reels_test" in root or "reels_flux_test" in root:
                    continue
                file_path = os.path.join(root, file)
                rel_path = os.path.relpath(file_path, outputs_dir)
                zip_file.write(file_path, arcname=rel_path)
                has_files = True
                
    if not has_files:
        raise HTTPException(status_code=400, detail="Campaign has not been fully compiled yet. No posts or reels found.")
        
    zip_buffer.seek(0)
    
    headers = {
        'Content-Disposition': 'attachment; filename="instagram_campaign_package.zip"'
    }
    return StreamingResponse(zip_buffer, media_type="application/zip", headers=headers)

@app.get("/api/campaign/assets/{path:path}")
def get_asset(path: str, range: Optional[str] = Header(None)):
    """Serve generated file assets (images, videos, logs) supporting range requests for video seeking."""
    sanitized_path = os.path.normpath(path).lstrip(os.sep)
    full_path = os.path.join(os.path.dirname(__file__), "outputs", sanitized_path)
    
    if not os.path.exists(full_path) or os.path.isdir(full_path):
        raise HTTPException(status_code=404, detail=f"Asset not found: {path}")
        
    # Explicit MIME mapping to resolve Windows binary octet-stream fallback
    media_type = "application/octet-stream"
    if full_path.lower().endswith(".mp4"):
        media_type = "video/mp4"
    elif full_path.lower().endswith(".mp3"):
        media_type = "audio/mpeg"
    elif full_path.lower().endswith(".png"):
        media_type = "image/png"
    elif full_path.lower().endswith(".jpg") or full_path.lower().endswith(".jpeg"):
        media_type = "image/jpeg"

    # Serve partial bytes content (status code 206) for video and audio to allow scrubbing/seeking
    if range and (full_path.lower().endswith(".mp4") or full_path.lower().endswith(".mp3")):
        try:
            file_size = os.path.getsize(full_path)
            range_type, range_content = range.split("=")
            start_str, end_str = range_content.split("-")
            
            start = int(start_str) if start_str else 0
            end = int(end_str) if end_str else file_size - 1
            
            if start >= file_size:
                raise HTTPException(status_code=416, detail="Range Not Satisfiable")
            end = min(end, file_size - 1)
            
            chunk_size = end - start + 1
            
            def file_generator():
                with open(full_path, "rb") as f:
                    f.seek(start)
                    remaining = chunk_size
                    while remaining > 0:
                        chunk = f.read(min(remaining, 65536))  # 64KB chunks
                        if not chunk:
                            break
                        remaining -= len(chunk)
                        yield chunk
                        
            headers = {
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Accept-Ranges": "bytes",
                "Content-Length": str(chunk_size),
            }
            return StreamingResponse(file_generator(), status_code=206, media_type=media_type, headers=headers)
        except Exception as e:
            logger.warning(f"Error handling range request: {e}. Falling back to standard FileResponse.")
            
    return FileResponse(full_path, media_type=media_type)

@app.get("/api/campaign/logs/trace")
def get_execution_trace():
    """Retrieve raw agent execution trace JSON."""
    trace_path = os.path.join(os.path.dirname(__file__), "outputs/logs/execution_trace.json")
    if os.path.exists(trace_path):
        try:
            with open(trace_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []

@app.get("/api/campaign/spend-log")
def get_spend_log():
    """Retrieve spend log as parsed JSON array."""
    csv_path = os.path.join(os.path.dirname(__file__), "outputs/spend_log.csv")
    logs = []
    if os.path.exists(csv_path):
        try:
            with open(csv_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    logs.append(row)
        except Exception as e:
            logger.error(f"Failed to read spend log CSV: {e}")
    return logs

@app.get("/api/campaign/readme")
def get_readme():
    """Retrieve generated README.md text content."""
    readme_path = os.path.join(os.path.dirname(__file__), "outputs/README.md")
    if os.path.exists(readme_path):
        try:
            with open(readme_path, "r", encoding="utf-8") as f:
                return {"content": f.read()}
        except Exception:
            pass
    return {"content": ""}

@app.get("/api/campaign/config")
def get_campaign_config():
    """Get the current settings configuration."""
    return _load_config()

@app.post("/api/campaign/config")
def save_campaign_config(config: Dict[str, Any]):
    """Update settings configuration."""
    _save_config(config)
    return {"status": "success"}
