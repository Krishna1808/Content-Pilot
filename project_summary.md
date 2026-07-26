# Content Pilot: Complete Project Technical Specification & Summary

This document provides a comprehensive, production-grade technical summary of the **Content Pilot** project. It is designed to give an LLM (like Claude or Gemini) full context on the architecture, codebase, multi-agent orchestrations, custom media rendering pipeline, and system design decisions.

---

## 1. Executive Summary
**Content Pilot** is a full-stack, multi-agent marketing campaign orchestrator. It takes a simple, natural-language campaign brief from a local business (configured default: **Brew & Bloom Café**, Koregaon Park, Pune), enriches it with trend research, plans a strategy, gets human approval, writes social copy/video scripts, generates custom AI images, synthesizes neural voiceovers, and compiles complete vertical video reels (MP4) with background music and pan-zoom animations.

---

## 2. Technology Stack & Architecture

### Backend (Python 3.10+ & FastAPI)
* **API Framework**: `FastAPI` (with `Uvicorn` ASGI server) for concurrent, non-blocking requests.
* **Orchestration**: `LangGraph` defining a Directed Acyclic Graph (DAG) state machine.
* **Database**: `SQLite` (via native `sqlite3` library) for ACID-compliant session state checkpoints and API call response caching.
* **Audio Synthesis**: `edge-tts` (utilizing Microsoft Edge's Neural Text-To-Speech websocket service).
* **Video Composition**: `moviepy` wrapper calling a local `FFmpeg` CLI subprocess for video encoding and track mixing.
* **Image Processing & Typography**: `Pillow` (PIL) for drawing subtitle boxes, banners, and local graphic cards.
* **LLM & Image Generation APIs**: Hugging Face Serverless Inference API running `Qwen/Qwen2.5-72B-Instruct` (for text processing) and `black-forest-labs/FLUX.1-schnell` (for image generation).

### Frontend (Next.js 16+ & React 19)
* **Framework**: Next.js App Router (TypeScript).
* **Styling**: Tailwind CSS v4.
* **Animations**: Framer Motion (renders real-time graph node pulses, progress reveals).
* **Icons**: Lucide React.
* **Utilities**: `JSZip` (compiles and packages media assets into a zip folder in the browser).
* **State Persistence**: HTML5 `localStorage` (backs up campaign summaries client-side before resetting backend state).

---

## 3. The Centralized State & Persistence Pattern
The agents communicate using a **Blackboard Design Pattern**. Instead of calling each other directly, they read and write to a global shared dictionary called `AgentState`.
* **State DB**: The state is serialized to a JSON string and persisted in the `workflow_state` table of `memory/state.sqlite` under the ID `"default_campaign_session"`.
* **Resumability**: The state is written to SQLite immediately before and after every agent executes. If a server crashes or an API times out, the pipeline resumes from the last successful node.
* **Request Cache**: To optimize API costs, `LLMClient` generates an MD5 hash of the prompt. If the prompt has been called before, the response is retrieved from the `llm_cache` SQLite table.

---

## 4. Asynchronous Threading & Concurrency Controls
Because media synthesis takes a long time, running it synchronously inside API routes would cause gateway timeouts.
* **Non-blocking Spawning**: The backend endpoints trigger background threads using Python's standard `threading.Thread` library and immediately return `{"status": "started"}` to the frontend, which starts short-polling.
* **Concurrency Lock**: A global mutex lock `_THREAD_LOCK` and thread reference `_RUNNING_THREAD` ensure that only one campaign workflow thread executes at a time. Spawning a new thread while one is active returns an HTTP 400 Bad Request error.
* **Daemon Configuration**: Background threads are marked as `daemon = True` so they terminate immediately if the parent FastAPI application shuts down, preventing orphaned processes.
* **Rate-Limit Lock**: `LLMClient` uses a global `_REQUEST_LOCK` to serialize LLM API queries, preventing concurrent hits that trigger HTTP 429 rate limit errors.

---

## 5. End-to-End Campaign Workflow

### Phase 1: Research, Intelligence & Strategy
1. **Intent Extraction**: FastAPI handles `/api/campaign/run-phase1`, calls the Qwen LLM to extract key details (objective, target demographics, offers) from the user brief, and stores them in the state.
2. **TrendResearchAgent**: Runs locally (cost = ₹0) to bootstrap seasonal vibes (Monsoon vs Summer), hashtags, mock menus, website pages, and competitive gaps into the state.
3. **BusinessAnalysisAgent**: Compiles USP opportunities and target demographics, skipping redundant LLM calls if precomputed.
4. **StrategyAgent**: Ingests trend research and business analysis, drafting a campaign strategy (pillars, tone, CTAs).
5. **The Strategy Gate Pause**: The orchestrator updates the SQLite DB, resets the current agent to `None`, sets `next_agent = "HumanFeedbackAgent"`, and the thread terminates. The Next.js frontend detects this via its 2-second polling loop and displays the Strategy Gate Review panel.

### Phase 2: Generation & Rendering
6. **Strategy Approval**: The user reviews and edits the strategy in the UI, clicking "Approve". The frontend posts edits to `/api/campaign/approve-phase2`, starting the Phase 2 background thread.
7. **ContentPlannerAgent**: Generates a 7-day schedule. It executes a **3-attempt retry loop** to programmatically verify that the calendar contains exactly 7 days, 5 posts, and 2 reels. If it fails three times, it writes a pre-coded fallback calendar.
8. **ContentWriterAgent**: Generates detailed copy briefs: captions/hashtags for the posts, and scene descriptions/voiceover scripts for the reels.
9. **ImageAgent**: Processes the 5 posts, boosts the prompts with photography tags, and calls the FLUX model via Hugging Face to generate and save `1080x1350px` (4:5) PNGs on disk.
10. **VideoAgent**: Processes the 2 reels:
    * Synthesizes scripts into `.mp3` audio voiceovers using `edge-tts` (Indian-accented English voice `en-IN-NeerjaNeural`).
    * Measures voiceover duration and scales scene durations proportionally.
    * Generates vertical `1080x1920px` (9:16) background frames using FLUX.
    * Applies a Ken Burns zoom animation (`apply_zoom` using Pillow frame resizing).
    * Overlays subtitles and crossfades scenes (0.5s overlap).
    * Mixes voiceovers with background lofi music (volume scaled to 12%) and renders H.264 `.mp4` video files using an FFmpeg CLI subprocess via `moviepy`.
11. **ReviewPackagingAgent**: Validates file counts, captions lengths, and runs an LLM audit checking generated copy against source facts to flag unsupported claims. It writes state logs to JSON files on disk and saves the cost ledger to `spend_log.csv`.
12. **ZIP Export**: The frontend detects completion, displays the media gallery, and calls `GET /api/campaign/export`. The backend packages the assets on the fly into an in-memory byte buffer using `zipfile` and streams the `.zip` archive to the client.

---

## 6. Advanced Custom Solutions & Engineering Highlights

### Programmatic Subtitles & Drawing (Bypassing ImageMagick)
To avoid deploying heavy ImageMagick binaries to render text on video frames, the team wrote a custom PIL-based frame transformer:
* It intercepts the video's numpy frame arrays on the fly.
* It wraps text based on character limits, draws a translucent subtitle box at the bottom, overlays title banners, and returns the modified frame back to the video writer.

### Tri-Tier Image Generation Fallback
Image APIs frequently suffer from rate limits or credit exhaustion. The project implements a three-tier rendering pipeline:
1. **Tier 1 (Hugging Face / FLUX)**: High-quality primary rendering.
2. **Tier 2 (Pollinations AI)**: A free, keyless online generation endpoint using random seed parameters.
3. **Tier 3 (Local Pillow Card Generator)**: If offline or API errors occur, a local script programmatically draws a styled coffee-themed vector card (using geometry and fonts) and writes the topic text onto the canvas, keeping the video composition loop from crashing.

### Voiceover Sanitization
To prevent neural speech generators from reading stage directions out loud (e.g., `[Laughter]`, `*Barista pours latte*`), the `VideoAgent` uses a regex sanitizer that strips brackets, parentheticals, asterisks, and speaker tags before audio synthesis.

### HTTP 206 Partial Content Streaming
To make video previews scrubbable on the React app, the backend parses browser `Range` headers, seeks the file on disk, and streams the video in 64KB chunks under HTTP status `206 Partial Content`.

---

## 7. Project File Sitemap

* **Backend Entrypoint**: [main.py](file:///c:/Users/User/Content%20Pilot/backend/main.py)
* **Orchestration**: [planner_agent.py](file:///c:/Users/User/Content%20Pilot/backend/agents/planner_agent.py)
* **Agents**:
  * [trend_research_agent.py](file:///c:/Users/User/Content%20Pilot/backend/agents/trend_research_agent.py)
  * [business_analysis_agent.py](file:///c:/Users/User/Content%20Pilot/backend/agents/business_analysis_agent.py)
  * [strategy_agent.py](file:///c:/Users/User/Content%20Pilot/backend/agents/strategy_agent.py)
  * [content_planner_agent.py](file:///c:/Users/User/Content%20Pilot/backend/agents/content_planner_agent.py)
  * [content_writer_agent.py](file:///c:/Users/User/Content%20Pilot/backend/agents/content_writer_agent.py)
  * [image_agent.py](file:///c:/Users/User/Content%20Pilot/backend/agents/image_agent.py)
  * [video_agent.py](file:///c:/Users/User/Content%20Pilot/backend/agents/video_agent.py)
  * [review_packaging_agent.py](file:///c:/Users/User/Content%20Pilot/backend/agents/review_packaging_agent.py)
* **Services**:
  * [llm_client.py](file:///c:/Users/User/Content%20Pilot/backend/services/llm_client.py)
  * [image_client.py](file:///c:/Users/User/Content%20Pilot/backend/services/image_client.py)
* **Frontend Entrypoint**: [page.tsx](file:///c:/Users/User/Content%20Pilot/frontend/app/page.tsx)
* **Frontend API Client**: [api.ts](file:///c:/Users/User/Content%20Pilot/frontend/services/api.ts)
* **Frontend UI Views**: [CampaignViews.tsx](file:///c:/Users/User/Content%20Pilot/frontend/components/CampaignViews.tsx)
