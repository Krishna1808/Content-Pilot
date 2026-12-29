import os
import logging
import threading
from services.usage import tracked
from services import jobs
import yaml
import json
from datetime import datetime, timezone
from uuid import uuid4
from functools import wraps
from typing import Any, Dict, Optional, List
from agents.branding import Media, MUSIC
from fastapi import Request, FastAPI, HTTPException, BackgroundTasks, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

# Setup backend directory relative imports
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Load .env FIRST so all HF/Gemini keys are in os.environ before any agent imports
from dotenv import load_dotenv
_env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(dotenv_path=_env_path, override=True)

from agents.planner_agent import WorkflowManager, load_state_from_db, save_state_to_db, list_campaigns


# Configure logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ContentPilot.API")

from services.recovery import lifespan
app = FastAPI(lifespan=lifespan,title="Content Pilot API", description="Thin adapter for Content Pilot Multi-Agent orchestrator")

# Enable CORS for Next.js dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3095","http://127.0.0.1:3095","http://localhost:3000","http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Hosted instances run behind an authenticated same-origin reverse proxy.
# Local mode rejects other browser origins, including cross-origin form uploads.
@app.middleware("http")
async def workspace_boundary(request: Request, call_next):
    from urllib.parse import urlsplit
    origin = request.headers.get("origin")
    local = {"localhost","127.0.0.1","::1","testserver"}
    hosted = os.getenv("PILOT_HOSTED") == "1"
    if hosted:
        import secrets
        secret = os.getenv("PILOT_PROXY_SECRET","")
        if not secret or not secrets.compare_digest(secret.encode(),request.headers.get("x-pilot-proxy","").encode()):
            return JSONResponse({"detail":"Sign in through the workspace."},403)
        if origin and origin != "https://"+os.getenv("PILOT_DOMAIN",""):
            return JSONResponse({"detail":"Unexpected origin."},403)
    else:
        if request.url.hostname not in local or (origin and urlsplit(origin).hostname not in local):
            return JSONResponse({"detail":"Local workspace only."},403)
    return await call_next(request)


SESSION_ID = "default_campaign_session"
CONFIG_PATH = "config/config.yaml"

# Global lock and thread reference for background agent execution
_RUNNING_THREAD: Optional[threading.Thread] = None
_THREAD_LOCK = threading.RLock()


def idle_only(fn):
    @wraps(fn)
    def guarded(*args, **kwargs):
        cid = kwargs.get("campaign_id") or next((v.campaign_id for v in kwargs.values()
                                                if isinstance(v,CampaignVersion)),None)
        if cid:
            with jobs.locks[cid]:
                if jobs.status(cid):
                    raise HTTPException(409, "Wait for this campaign to finish.")
                return fn(*args, **kwargs)
        return fn(*args, **kwargs)
    return guarded


class BrandProfile(BaseModel):
    id: str = ""
    name: str
    category: str
    location: str
    usp: str
    audience: str
    tone: str
    color: str
    accent: str
    typography: str = "Editorial"
    media: Optional[Media] = None
    logo: str = Field(default="", max_length=667000)


class CampaignBrief(BaseModel):
    name: str = "Untitled campaign"
    brand: Optional[BrandProfile] = None
    prompt: str

class CampaignVersion(BaseModel):
    campaign_id: str = Field(min_length=1)
    revision: int = Field(ge=0)


class StrategyApproval(CampaignVersion):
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
        "marketing campaign brief and extract structured details in JSON.\n\n"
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
            "products": [],
            "offer": "None",
            "objective": "Increase engagement",
            "audience": "Audience specified in brief",
            "tone": "Warm and inviting",
            "theme": "Brand storytelling"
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

def identify_campaign(state, name):
    state.update(campaign_id=uuid4().hex, campaign_name=name.strip() or "Untitled campaign",
                 created_at=datetime.now(timezone.utc).isoformat())


def _get_current_state(campaign_id=None, revision=None) -> Dict[str, Any]:
    if campaign_id:
        state = load_state_from_db("campaign:" + campaign_id)
        if not state or state.get("trashed") or state.get("campaign_id") != campaign_id:
            raise HTTPException(404, "Campaign not found.")
        if revision is not None and revision != state["revision"]:
            raise HTTPException(409, "Campaign changed. Refresh before continuing.")
        return state
    state = load_state_from_db(SESSION_ID) if campaign_id is None else None
    if state and state.get("trashed"):
        state = None
    if state and not state.get("campaign_id") and (state.get("strategy") or state.get("posts")):
        identify_campaign(state, state["business_details"]["name"] + " · Original campaign")
        save_state_to_db(SESSION_ID, state)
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
        if campaign_id is None:
            save_state_to_db(SESSION_ID, state)
    return state

def _spawn_thread(cid,target_fn):
    global _RUNNING_THREAD
    _RUNNING_THREAD = jobs.start(cid,target_fn)


@app.post("/api/campaigns/{campaign_id}/job/{action}")
def control_job(campaign_id:str,action:str):
    return {"mode":jobs.control(campaign_id,action)}


# API Endpoints

@app.get("/api/campaign/state")
def get_campaign_state(campaign_id: Optional[str] = None):
    """Retrieve the current campaign execution state."""
    state = _get_current_state(campaign_id)
    mode = jobs.status(state.get("campaign_id"))
    is_running = bool(mode)
    state["job_mode"] = mode
    if is_running:
        from services.progress import read
        state["progress"] = read(state)
    return {
        "status": "running" if is_running else "idle",
        "state": state
    }

@app.post("/api/product-clips")
async def upload_clip(request: Request):
    from services.products import store_clip
    from starlette.concurrency import run_in_threadpool
    data=bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>40*1024*1024:
            raise HTTPException(413,"Choose an MP4 up to 40 MB.")
        data.extend(chunk)
    try:
        return {"id":await run_in_threadpool(store_clip,data)}
    except (OSError,ValueError) as exc:
        raise HTTPException(422,"Choose a readable MP4 at least one second long.") from exc


@app.post("/api/products")
async def upload_product(request: Request):
    from services.products import store_photo
    from PIL import Image
    from starlette.concurrency import run_in_threadpool
    data = bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk) > 10*1024*1024:
            raise HTTPException(413, "Choose a photo up to 10 MB.")
        data.extend(chunk)
    try:
        return {"id": await run_in_threadpool(store_photo, data)}
    except (OSError, ValueError, Image.DecompressionBombError, SyntaxError) as exc:
        raise HTTPException(422, "Use a still JPEG, PNG or WebP at least 300 px per side and up to 16 MP.") from exc


@app.get("/api/products/{token}")
def product_photo(token: str):
    from services.products import path
    try:
        photo = path(token)
    except ValueError:
        raise HTTPException(404, "Photo not found.")
    if not photo.is_file():
        raise HTTPException(404, "Photo not found.")
    return FileResponse(photo, media_type="image/jpeg")


@app.post("/api/music")
async def upload_music(request: Request):
    extension = {"audio/mpeg": "mp3", "audio/wav": "wav", "audio/x-wav": "wav"}.get(
        request.headers.get("content-type"))
    if not extension:
        raise HTTPException(415, "Choose an MP3 or WAV file.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 10 * 1024 * 1024:
            raise HTTPException(413, "Choose a track under 10 MB.")
        data.extend(chunk)
    wave = data.startswith(b"RIFF") and data[8:12] == b"WAVE"
    mp3 = data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 255 and data[1] >= 224)
    if not (wave if extension == "wav" else mp3):
        raise HTTPException(422, "Invalid audio format.")
    MUSIC.mkdir(parents=True, exist_ok=True)
    path = MUSIC / f"{uuid4().hex}.{extension}"
    path.write_bytes(data)
    from moviepy.video.io.ffmpeg_reader import ffmpeg_parse_infos
    try:
        info = ffmpeg_parse_infos(str(path))
        if not info.get("audio_found") or info.get("duration", 0) < 1:
            raise ValueError("Empty audio")
    except Exception as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(422, "Select playable audio at least one second long.") from exc
    return {"track": path.name}


@app.post("/api/campaign/run-phase1")
@idle_only
def run_phase1(brief: CampaignBrief):
    """Trigger Phase 1 agent workflow (Research -> Strategy)."""
    _get_current_state()  # Archive a legacy session before starting a new one.
    state = {}
    if brief.brand and brief.brand.media:
        from services.products import path
        products = brief.brand.media.products
        if len({p.name.casefold() for p in products}) != len(products):
            raise HTTPException(422, "Use distinct names for product photos.")
        try:
            missing = any(not path(token).is_file() for p in products for token in [p.id,*p.angles])
            missing = missing or any(p.clip and not path(p.clip).with_suffix(".mp4").is_file() for p in products)
        except ValueError as exc:
            raise HTTPException(422,"Invalid product photo.") from exc
        if missing:
            raise HTTPException(422, "Re-upload missing product photos in Brand Kit.")
    if brief.brand and brief.brand.media and brief.brand.media.track:
        if not (MUSIC / brief.brand.media.track).is_file():
            raise HTTPException(422, "Upload the missing soundtrack again or switch music off.")
    config = _load_config()

    # Extract details using LLM from natural-language campaign brief
    profile = brief.brand.model_dump(exclude={"logo", "media"}) if brief.brand else None
    context = f"Brand profile: {json.dumps(profile, ensure_ascii=False)}\n" if profile else ""
    state["api_usage"] = {}
    state.pop("stage_failure", None)
    state.pop("retry_stage", None)
    state.pop("resume_stage", None)
    extracted = tracked(state, extract_brief_details, context + brief.prompt, config)
    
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
    
    if profile:
        biz_details = {**profile, "goal": goal_string}

    biz_details["brief"] = brief.prompt
    # Update state with extracted input and clear previous agent execution outputs
    state["media"] = brief.brand.media.model_dump() if brief.brand and brief.brand.media else {}
    state["brand_logo"] = brief.brand.logo if brief.brand else ""
    from agents.planner_agent import brand_memory
    from services.intelligence import preferences
    history = brand_memory(biz_details, limit=30)
    state["memory"] = history[:3]
    state["preferences"] = preferences(history)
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
    
    identify_campaign(state, brief.name)
    root = "outputs/campaigns/" + state["campaign_id"]
    config["paths"] = {key: f"{root}/{key}" for key in
                       ("posts", "reels", "analysis", "strategy", "content_plan", "source_pack", "logs")}
    config["paths"].update(outputs_root=root, spend_log=f"{root}/spend_log.csv", readme=f"{root}/README.md")
    config["business"] = biz_details
    state.update(config=config, current_agent="None", next_agent="TrendResearchAgent")
    return _start_stage(state, "TrendResearchAgent")


def _start_stage(state, stage):
    state["resume_stage"] = stage
    state.pop("stage_failure", None)
    # A recheck in progress must not leave an old export decision active.
    if state.get("review_report"):
        state["review_report"]["validation_passed"] = False
    save_state_to_db(SESSION_ID, state)

    def task():
        manager = WorkflowManager(SESSION_ID, state["business_details"], state["config"])
        manager.state = state
        manager.run_from(stage)

    _spawn_thread(state["campaign_id"],task)
    return {"status": "started", "campaign_id": state["campaign_id"]}


@app.post("/api/campaign/retry")
@idle_only
def retry_campaign(request: CampaignVersion):
    state = _get_current_state(request.campaign_id, request.revision)
    stage = state.get("resume_stage")
    if not stage and state.get("review_report"):
        stage = "Revalidate"
    if not stage:
        raise HTTPException(409, "No failed stage or review to retry.")
    if stage == "StrategyAgent":
        state["strategy"] = None
    elif stage == "BusinessAnalysisAgent":
        state["business_analysis"] = None
    state["retry_stage"] = stage
    return _start_stage(state, stage)


@app.post("/api/campaign/approve-phase2")
@idle_only
def approve_phase2(approval: StrategyApproval):
    """Save strategy approval and trigger Phase 2 agent workflow (Planner -> Assets -> Review)."""
    state = _get_current_state(approval.campaign_id, approval.revision)
    if state.get("resume_stage"):
        raise HTTPException(409, "Resume the unfinished campaign stage first.")
    if not state.get("strategy"):
        raise HTTPException(status_code=400, detail="No strategy found to approve. Please run Phase 1 first.")
        
    # Update strategy with edited inputs
    if state.get("review_report"):
        raise HTTPException(status_code=409, detail="This campaign has already been rendered.")
    state["strategy"]["objective"] = approval.objective
    state["strategy"]["content_pillars"] = approval.content_pillars
    state["strategy"]["tone"] = approval.tone
    return _start_stage(state, "ContentPlannerAgent")


@app.get("/api/campaigns")
def campaign_history():
    with _THREAD_LOCK:
        _get_current_state()
        from services.library import describe
        return [describe(row) for row in list_campaigns()]


@app.post("/api/campaigns/{campaign_id}/open")
def open_campaign(campaign_id: str):
    saved = load_state_from_db("campaign:" + campaign_id)
    if not saved or saved.get("trashed"):
        raise HTTPException(status_code=404, detail="Campaign not found.")
    _get_current_state()  # Preserve a legacy campaign before switching.
    return get_campaign_state(campaign_id)


@app.post("/api/campaign/reset")
@idle_only
def reset_campaign():
    """Leave the active campaign without discarding its history or assets."""
    _get_current_state()
    save_state_to_db(SESSION_ID, {})
    return {"status": "success"}


@app.get("/api/campaign/export")
@idle_only
def export_campaign(campaign_id: str, revision: int):
    """Package generated campaign assets into a single downloadable ZIP file."""
    import zipfile
    import hashlib
    import io
    from fastapi.responses import StreamingResponse
    
    if not campaign_id:
        raise HTTPException(422, "Campaign ID required.")
    state = _get_current_state(campaign_id, revision)
    if state.get("resume_stage"):
        raise HTTPException(409,"Finish the current stage before export.")
    from services.readiness import refresh_readiness
    refresh_readiness(state)
    report = state.get("review_report") or {}
    if report.get("ready_for_export") is not True:
        raise HTTPException(status_code=409, detail="Resolve campaign review flags before exporting.")
    zip_buffer = io.BytesIO()
    outputs_dir = os.path.join(os.path.dirname(__file__), "outputs")
    if not os.path.exists(outputs_dir):
        raise HTTPException(status_code=400, detail="No campaign outputs generated yet to export.")
        
    # Only include the reviewed campaign. The output tree can contain older runs.
    from pathlib import Path
    root = Path(outputs_dir).resolve()
    included = set()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for group, field, count in (("posts", "image_file_path", 5), ("reels", "video_file_path", 2)):
            items = state.get(group) or []
            if len(items) != count:
                raise HTTPException(status_code=409, detail="Missing campaign items.")
            for item in items:
                asset = (root.parent / item[field]).resolve()
                if not asset.is_relative_to(root) or not asset.is_file():
                    raise HTTPException(status_code=409, detail="Campaign file unavailable.")
                if asset in included:
                    raise HTTPException(409, "Duplicate campaign file. Check your media.")
                included.add(asset)
                try:
                    data = asset.read_bytes()
                except OSError as exc:
                    raise HTTPException(409, "Campaign file unavailable.") from exc
                expected = item.get("reviewed_sha256")
                if not data or hashlib.sha256(data).hexdigest() != expected:
                    raise HTTPException(409, "Media changed after review. Restore the file or revalidate before export.")
                archive.writestr(asset.relative_to(root).as_posix(), data)
                if group == "reels" and item.get("thumbnail_file_path"):
                    cover = (root.parent / item["thumbnail_file_path"]).resolve()
                    if not cover.is_relative_to(root) or not cover.is_file() or cover in included:
                        raise HTTPException(409, "Cover unavailable.")
                    data = cover.read_bytes()
                    if hashlib.sha256(data).hexdigest() != item.get("cover_sha256"):
                        raise HTTPException(409, "Cover changed after review.")
                    included.add(cover)
                    archive.writestr(cover.relative_to(root).as_posix(), data)
        for key in ("business_details", "strategy", "content_plan", "posts", "reels",
                    "source_pack", "business_analysis", "review_report", "execution_logs"):
            value = state.get(key)
            if key in ("posts", "reels"):
                value = [{k: v for k, v in post.items() if k not in ("history", "scene_files")} for post in value]
            archive.writestr(f"{key}.json", json.dumps(value, indent=2, ensure_ascii=False))

    zip_buffer.seek(0)
    
    headers = {
        'Content-Disposition': 'attachment; filename="instagram_campaign_package.zip"'
    }
    return StreamingResponse(zip_buffer, media_type="application/zip", headers=headers)

@app.get("/api/campaign/assets/{path:path}")
def get_asset(path: str, range: Optional[str] = Header(None), download: bool = False):
    """Serve generated file assets (images, videos, logs) supporting range requests for video seeking."""
    from pathlib import Path
    root = (Path(__file__).parent / "outputs").resolve()
    asset = (root / path).resolve()
    if not asset.is_relative_to(root) or asset.suffix.lower() not in {".png", ".jpg", ".jpeg", ".mp4", ".mp3"}:
        raise HTTPException(status_code=404, detail="Asset not found")
    full_path = str(asset)
    
    parts = asset.relative_to(root).parts
    if len(parts)>1 and parts[0]=="campaigns":
        record = load_state_from_db("campaign:"+parts[1])
        if record and record.get("trashed"):
            raise HTTPException(404,"Campaign in trash.")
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
            
    return FileResponse(full_path, media_type=media_type, filename=asset.name if download else None)

@app.get("/api/campaign/logs/trace")
def get_execution_trace(campaign_id: Optional[str] = None):
    return _get_current_state(campaign_id)["execution_logs"]


@app.get("/api/campaign/spend-log")
def get_spend_log(campaign_id: Optional[str] = None):
    return [{"Date": row["date"], "Agent": row["agent"], "Tool / API": row["tool"],
             "Cost (₹)": row["cost"], "Running Total (₹)": row["running_total"]}
            for row in _get_current_state(campaign_id)["spend_log"]]


@app.get("/api/campaign/readme")
def get_readme(campaign_id: Optional[str] = None):
    state = _get_current_state(campaign_id)
    if state.get("campaign_id"):
        path = state["config"]["paths"].get("readme", "outputs/README.md")
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                return {"content": f.read()}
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


class StudioEdit(CampaignVersion):
    reason: str = Field(default="", max_length=300)
    focus_x: int = Field(50,ge=0,le=100)
    focus_y: int = Field(50,ge=0,le=100)
    product: str = ""
    history_index: Optional[int] = Field(default=None, ge=0)
    manual_review: bool = False
    version: str
    action: str
    layout: str
    typography: str = Field(pattern="^(Editorial|Modern)$")
    headline: str = Field(min_length=1, max_length=100)
    cta: str = Field(min_length=1, max_length=100)
    caption: str = Field(min_length=1, max_length=400)
    color: str = Field(pattern="^#[a-fA-F0-9]{6}$")
    accent: str = Field(pattern="^#[a-fA-F0-9]{6}$")


@app.post("/api/campaign/posts/{day}/studio")
@idle_only
def edit_post(day: int, change: StudioEdit):
    from io import BytesIO
    from fastapi.responses import Response
    from agents.poster import LAYOUTS
    from agents.review_packaging_agent import run_review_packaging_agent
    from services.studio import candidate

    state = _get_current_state(change.campaign_id, change.revision)
    post = next((p for p in state.get("posts") or [] if p["day"] == day), None)
    if (state.get("resume_stage") or not post or change.campaign_id != state.get("campaign_id")
            or change.version != post["image_file_path"] or not state.get("review_report")):
        raise HTTPException(409, "Campaign changed or still rendering. Refresh before editing.")
    if change.action not in ("preview", "save", "regenerate", "approve", "unapprove", "reject", "lock", "unlock", "restore"):
        raise HTTPException(422, "Unknown action.")
    if change.action in ("lock", "unlock"):
        if change.action == "lock" and not post.get("approved"):
            raise HTTPException(409, "Approve the poster before locking.")
        post["locked"] = change.action == "lock"
        save_state_to_db(SESSION_ID, state)
        return {"state": state}
    if post.get("locked") and change.action != "preview":
        raise HTTPException(409, "Unlock the poster before editing.")
    history = post.get("history", [])
    if change.action in ("save", "regenerate", "restore"):
        snapshot = {k: v for k, v in post.items() if k not in
                    ("history", "approved", "accepted_issue", "review_issue")}
        snapshot["archived_at"] = datetime.now(timezone.utc).isoformat()
    if change.action == "restore":
        index = change.history_index
        if index is None or index >= len(history):
            raise HTTPException(404, "Saved version not found.")
        restored = history[index]
        if not os.path.isfile(restored["image_file_path"]) or (
                "source_path" in restored and not os.path.isfile(restored.get("source_path") or "")):
            raise HTTPException(409, "Version files unavailable. Current post kept.")
        caption_only = restored["image_file_path"] == post["image_file_path"]
        post.clear()
        post.update(restored)
        post.pop("archived_at", None)
    elif change.action in ("approve", "unapprove", "reject"):
        approving = change.action == "approve"
        issue = post.get("review_issue", "")
        if approving and issue and not change.manual_review:
            raise HTTPException(409, "Confirm manual review of the poster first.")
        post["feedback_reason"] = change.reason.strip() if change.action == "reject" else ""
        post["feedback"] = "rejected" if change.action == "reject" else "pending"
        post["approved"] = approving
        post["accepted_issue"] = issue if approving else ""
    else:
        if change.layout not in LAYOUTS or not all(
                value.strip() for value in (change.headline, change.cta, change.caption)):
            raise HTTPException(422, "Choose a layout and fill all text fields.")
        if "source_path" in post and not post["source_path"] and change.action != "regenerate" and not change.product:
            raise HTTPException(409, "Regenerate this missing photo first.")
        brief = dict(focus_x=change.focus_x,focus_y=change.focus_y,layout=change.layout, typography=change.typography,
                     headline=change.headline.strip(), cta=change.cta.strip(),
                     color=change.color, accent=change.accent,
                     framing="subject above center" if change.layout == "cover" else "centered subject")
        preview = BytesIO() if change.action == "preview" else None
        try:
            prior = post.get("creative_brief") or {}
            brand = state["business_details"]
            defaults = dict(focus_x=50,focus_y=50,layout="cover", typography=brand.get("typography") or "Editorial",
                            color=brand.get("color") or "#37473a", accent=brand.get("accent") or "#ebd5ac",
                            headline=brand["name"], cta="Learn more")
            same_design = all(brief[k] == (prior.get(k,v) if k.startswith("focus_") else prior.get(k) or v) for k, v in defaults.items())
            if change.product:
                selected = next((p for p in state.get("media",{}).get("products",[]) if p["id"] == change.product), None)
                if not selected or change.action == "regenerate":
                    raise HTTPException(422, "Choose a valid product or generate a new photo.")
                same_design = False
            caption_only = change.action == "save" and same_design
            if caption_only:
                updated = {"approved": False}
            elif change.action == "preview" and same_design:
                return FileResponse(post["image_file_path"], media_type="image/png")
            else:
                updated = tracked(state, candidate, state, post, brief, change.action == "regenerate", preview=preview,
                                  product=selected if change.product else None)
        except (OSError, ValueError, RuntimeError) as exc:
            raise HTTPException(422, "Could not render. Check the photo, logo or text length.") from exc
        if preview is not None:
            return Response(preview.getvalue(), media_type="image/png")
        post.update(updated, caption=change.caption.strip(), accepted_issue="")
    if change.action in ("save", "regenerate", "restore"):
        post.update(history=[*history, snapshot], feedback="pending", feedback_reason="", approved=False, accepted_issue="")
        tracked(state, run_review_packaging_agent, state, repair=False,
                visual_days=set() if caption_only else {day})
    save_state_to_db(SESSION_ID, state)
    return {"state": state}


class ScheduleEdit(CampaignVersion):
    scheduled: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")


@app.post("/api/campaign/calendar/{day}")
@idle_only
def reschedule(day: int, change: ScheduleEdit):
    state = _get_current_state(change.campaign_id, change.revision)
    days = (state.get("content_plan") or {}).get("days", [])
    item = next((d for d in days if d["day"] == day), None)
    if not item or state.get("resume_stage"):
        raise HTTPException(409, "Finish generation before scheduling.")
    try:
        datetime.strptime(change.scheduled, "%Y-%m-%dT%H:%M")
    except ValueError:
        raise HTTPException(422, "Select a valid date and time.")
    if any(d is not item and d.get("scheduled") == change.scheduled for d in days):
        raise HTTPException(409, "Another post occupies that slot. Pick another time.")
    item.update(scheduled=change.scheduled, posting_time=change.scheduled[11:],
                timing_reason="Scheduled manually.")
    save_state_to_db(SESSION_ID, state)
    return {"state": state}


class ReelEdit(CampaignVersion):
    durations: Optional[list[float]] = None
    voice: str = Field(min_length=1, max_length=1600)
    opening: str = Field(min_length=1, max_length=70)
    closing: str = Field(min_length=1, max_length=70)
    scene: Optional[int] = Field(default=None, ge=1)
    prompt: str = Field(default="", max_length=500)


@app.post("/api/campaign/reels/{day}/edit")
@idle_only
def edit_reel(day: int, change: ReelEdit):
    from copy import deepcopy
    from agents.video_agent import run_video_agent, sanitize_voiceover
    from agents.review_packaging_agent import run_review_packaging_agent

    state = _get_current_state(change.campaign_id, change.revision)
    reel = next((r for r in state.get("reels") or [] if r["day"] == day), None)
    if not reel or not state.get("review_report") or state.get("resume_stage"):
        raise HTTPException(409, "Finish generating the campaign before editing.")
    files = reel.get("scene_files", [])
    if reel.get("locked"):
        raise HTTPException(409, "Unlock the reel before editing.")
    if not files or len(files) != len(reel["scene_plan"]) or not all(os.path.isfile(p) for p in files):
        raise HTTPException(409, "This reel has no saved source frames.")
    if not all((change.opening.strip(), change.closing.strip(), sanitize_voiceover(change.voice))):
        raise HTTPException(422, "Fill in the title, invitation and narration.")
    if change.scene and (change.scene > len(files) or not change.prompt.strip()):
        raise HTTPException(422, "Select a scene and describe the new image.")

    work = deepcopy(state)
    work["config"]["paths"]["reels"] = os.path.join(state["config"]["paths"]["reels"], uuid4().hex)
    work["content_plan"]["days"] = [d for d in work["content_plan"]["days"] if d["day"] == day]
    creative = next(r for r in work["creative_assets"]["reels"] if r["day"] == day)
    creative.update(voiceover_text=change.voice.strip(), script=change.voice.strip())
    scenes = creative["scene_plan"]
    if change.durations is not None:
        if len(change.durations)!=len(scenes) or not all(1.5<=v<=60 for v in change.durations):
            raise HTTPException(422,"Set one duration between 1.5 and 60 seconds per scene.")
        for scene, seconds in zip(scenes,change.durations):
            scene.update(duration_sec=seconds,manual_timing=True)
    for scene, prior in zip(scenes, reel["scene_plan"]):
        scene.pop("spoken", None)
        scene["product_names"] = prior.get("product_names", [])
    scenes[0]["subtitle"], scenes[-1]["subtitle"] = change.opening.strip(), change.closing.strip()
    if change.scene:
        scenes[change.scene-1].pop("products", None)
        scenes[change.scene-1].update(image_prompt=change.prompt.strip(), description=change.prompt.strip())
    tracked(state, run_video_agent, work, files, change.scene)
    if not work.get("reels") or work["execution_logs"][-1]["status"] != "success":
        raise HTTPException(422, "Reel render failed. The current version was kept.")
    history = reel.get("history", [])
    history.append(dict(video_file_path=reel["video_file_path"], voiceover_text=reel["voiceover_text"]))
    reel.update(work["reels"][0], history=history, approved=False, feedback_reason="")
    state["creative_assets"] = work["creative_assets"]
    state["spend_log"] = work["spend_log"]
    tracked(state, run_review_packaging_agent, state, repair=False, visual_days=set())
    save_state_to_db(SESSION_ID, state)
    return {"state": state}


class ReviewSelection(CampaignVersion):
    days: list[int] = Field(min_length=1,max_length=7)
    action: str
    manual: bool = False
    reason: str = Field(default="",max_length=300)


@app.post("/api/campaign/review")
@idle_only
def review_selection(change: ReviewSelection):
    from services.readiness import media_digest
    from services.studio import candidate
    from agents.review_packaging_agent import run_review_packaging_agent
    state = _get_current_state(change.campaign_id,change.revision)
    if state.get("resume_stage") or not state.get("review_report"):
        raise HTTPException(409,"Finish generation first.")
    items = [item for item in state["posts"]+state["reels"] if item["day"] in change.days]
    if len(items)!=len(set(change.days)) or change.action not in {"approve","reject","undo","lock","unlock","regenerate"}:
        raise HTTPException(422,"Check your selection.")
    for item in items:
        if item.get("locked") and change.action!="unlock":
            raise HTTPException(409,"Unlock selected media first.")
        if change.action=="lock" and not item.get("approved"):
            raise HTTPException(409,"Only approved media can be locked.")
        if change.action=="regenerate" and ("video_file_path" in item or item.get("product_names")):
            raise HTTPException(409,"Select only AI-generated posters to regenerate.")
        if change.action=="approve":
            if (item.get("review_issue") or item.get("video_file_path")) and not change.manual:
                raise HTTPException(409,"Watch selected reels and check flagged designs before approval.")
            try:
                if media_digest(item.get("video_file_path") or item["image_file_path"]) != item.get("reviewed_sha256"):
                    raise HTTPException(409,"Media changed. Revalidate first.")
                if item.get("thumbnail_file_path") and media_digest(item["thumbnail_file_path"])!=item.get("cover_sha256"):
                    raise HTTPException(409,"Cover changed. Revalidate first.")
            except OSError as exc:
                raise HTTPException(409,"Missing media. Revalidate first.") from exc
    for item in items:
        if change.action in ("lock","unlock"):
            item["locked"] = change.action=="lock"
        elif change.action=="regenerate":
            snapshot = {k:v for k,v in item.items() if k not in ("history","approved","accepted_issue","review_issue")}
            snapshot["archived_at"] = datetime.now(timezone.utc).isoformat()
            try:
                updated = tracked(state,candidate,state,item,item["creative_brief"],True)
            except (ValueError,KeyError,RuntimeError,OSError) as exc:
                raise HTTPException(422,"Regeneration failed. Your selection was kept.") from exc
            item.update(updated)
            item.update(history=[*item.get("history",[]),snapshot],feedback="pending",feedback_reason="",accepted_issue="")
        else:
            approving = change.action=="approve"
            item.update(approved=approving,accepted_issue=item.get("review_issue","") if approving else "",
                        feedback="rejected" if change.action=="reject" else "pending",
                        feedback_reason=change.reason.strip() if change.action=="reject" else "")
    if change.action=="regenerate":
        tracked(state,run_review_packaging_agent,state,repair=False,visual_days=set(change.days))
    save_state_to_db(SESSION_ID,state)
    return {"state":state}


@app.get("/api/library")
def media_library():
    from services.library import media
    return list(media())


@app.post("/api/library/{action}")
@idle_only
def library_action(action: str, change: CampaignVersion):
    from services.library import duplicate,purge
    state = load_state_from_db("campaign:"+change.campaign_id)
    if not state or state.get("revision")!=change.revision:
        raise HTTPException(409,"Refresh campaign history and retry.")
    if action=="duplicate" and not state.get("trashed"):
        return {"id":duplicate(state)}
    if action=="purge" and state.get("trashed"):
        purge(state)
    elif action in ("trash","restore"):
        state["trashed"] = action=="trash"
        save_state_to_db("campaign:"+change.campaign_id,state)
    else:
        raise HTTPException(422,"Invalid action.")
    return {"ok":True}


class ProfileList(BaseModel):
    selected: str
    items: list[dict] = Field(max_length=100)
    revision: int = 0


@app.get("/api/brands")
def profiles():
    return load_state_from_db("profiles") or {"items":[], "selected":"", "revision":0}


@app.put("/api/brands")
def save_profiles(data:ProfileList):
    with _THREAD_LOCK:
        if profiles()["revision"]!=data.revision:
            raise HTTPException(409,"Brands changed in another tab. Refresh before saving.")
        if len(data.model_dump_json())>16000000:
            raise HTTPException(413,"Brand library too large.")
        for item in data.items:
            try:
                BrandProfile.model_validate(item)
            except ValueError as exc:
                raise HTTPException(422,"Check profile details and media settings.") from exc
        result=data.model_dump()
        result["revision"]+=1
        save_state_to_db("profiles",result)
        return result
