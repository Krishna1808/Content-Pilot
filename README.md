# Content Pilot 🚀

**Content Pilot** is a full-stack, multi-agent marketing campaign orchestrator. It takes a simple, natural-language campaign brief from a local business, enriches it with trend research, plans a strategy, seeks human approval, writes social copy/video scripts, generates custom AI images, synthesizes neural voiceovers, and compiles complete vertical video reels (MP4) with background music and pan-zoom animations.

The default business case is configured for **Brew & Bloom Café**, Koregaon Park, Pune.

---

## 🌟 Features

*   **Stateful Agent Orchestration**: Powered by `LangGraph` defining a Directed Acyclic Graph (DAG) state machine with a centralized SQLite checkpoint blackboard database.
*   **Aesthetic Image Generation**: Tri-tier fallback system supporting Hugging Face Serverless Inference API (FLUX), Pollinations AI, and a local Pillow vector-card generator.
*   **Neural Voiceover Synthesis**: Speech synthesis via `edge-tts` (Indian-accented voice `en-IN-NeerjaNeural`).
*   **Automated Video Composition**: Renders H.264 `.mp4` reels with background music, Ken Burns pan-zoom animations, and dynamic subtitle burn-in using `moviepy` and standard `FFmpeg`.
*   **Human-in-the-Loop Review Gate**: Halts execution after the strategy planning phase to allow the user to review, edit, and approve the campaign strategy in the Next.js UI.
*   **Real-Time Status & Graph Visualization**: Interactive graph interface showing active executing agent nodes, execution logs, and detailed cost accounting.
*   **HTTP 206 Partial Content Streaming**: Supports media scrubbing/seeking in the preview gallery by streaming in 64KB chunks.

---

## 🛠️ Technology Stack

### Backend (Python 3.10+)
*   **FastAPI & Uvicorn**: High-performance REST API.
*   **LangGraph**: Core multi-agent state manager.
*   **SQLite**: ACID state checkpoint store and prompt cache (`llm_cache` table).
*   **moviepy & FFmpeg**: Media track mixing and video encoding.
*   **edge-tts**: Neural text-to-speech engine.
*   **Pillow**: Image processing and subtitle overlays.
*   **Qwen2.5-72B & FLUX.1-schnell**: Integrated via Hugging Face Serverless Inference.

### Frontend (Next.js 16+ & React 19)
*   **Next.js App Router**: TypeScript framework.
*   **Tailwind CSS v4**: Utility styling framework.
*   **Framer Motion**: Animations for workflow nodes, logs, and layout changes.
*   **JSZip**: Browser-side package download compiler.

---

## 📂 Project Directory Structure

```text
Content Pilot/
├── backend/
│   ├── main.py                     # FastAPI server entry point
│   ├── agents/
│   │   ├── planner_agent.py        # LangGraph definitions & state manager
│   │   ├── trend_research_agent.py # Research competitor and local vibes
│   │   ├── business_analysis_agent.py # Audit USP and positioning gaps
│   │   ├── strategy_agent.py       # Develop content pillars and tone
│   │   ├── content_planner_agent.py# Create 7-day schedule (5 posts + 2 reels)
│   │   ├── content_writer_agent.py # Generate captions, hashtags, & scripts
│   │   ├── image_agent.py          # Render post graphics
│   │   ├── video_agent.py          # Render mp4 reels & sync voiceover
│   │   ├── review_packaging_agent.py # Verification, costs, and audit
│   │   └── image_generator.py      # HF, Pollinations, and Pillow generators
│   ├── services/
│   │   ├── llm_client.py           # LLM request caching & retries
│   │   └── image_client.py         # Visual API interface
│   ├── config/
│   │   └── config.yaml             # Settings, models, and filepaths
│   └── requirements.txt            # Python dependencies
├── frontend/
│   ├── app/                        # Next.js pages and layouts
│   ├── components/                 # React UI elements (Agent Graph, views)
│   ├── services/                   # Client-side API and type files
│   └── package.json                # Frontend dependencies
└── README.md                       # This documentation
```

---

## 🚀 Getting Started

### 1. Backend Setup

1. Navigate to the `backend` directory:
    ```bash
    cd backend
    ```
2. Create and activate a Python virtual environment:
    ```bash
    python -m venv .venv
    # Windows:
    .venv\Scripts\activate
    # macOS/Linux:
    source .venv/bin/activate
    ```
3. Install the required dependencies:
    ```bash
    pip install -r requirements.txt
    ```
4. Create a `.env` file in the `backend/` folder and add your Hugging Face API tokens:
    ```env
    # API key for business/planning tasks (Qwen)
    HF_LLM_KEY_1=your_huggingface_key_here
    # API key for creative text/writing tasks
    HF_LLM_KEY_2=your_huggingface_key_here
    # API key for image generation (FLUX)
    HF_IMAGE_KEY=your_huggingface_key_here
    ```
5. Run the FastAPI development server:
    ```bash
    python main.py
    ```
    The API will be available at `http://localhost:8000`.

### 2. Frontend Setup

1. Navigate to the `frontend` directory:
    ```bash
    cd ../frontend
    ```
2. Install npm packages:
    ```bash
    npm install
    ```
3. Run the Next.js development server:
    ```bash
    npm run dev
    ```
    Open `http://localhost:3000` in your web browser.

---

## 🔄 The Multi-Agent Workflow Sequence

```mermaid
sequenceDiagram
    autonumber
    actor User as Brand Manager
    participant UI as Next.js Dashboard
    participant API as FastAPI Backend
    participant AG as LangGraph Orchestrator
    
    User->>UI: Input Campaign Brief
    UI->>API: POST /api/campaign/run-phase1
    API->>AG: run_to_feedback_gate()
    Note over AG: Trend Research -> BI Analysis -> Strategy Generation
    AG-->>API: Strategy generated. Paused at gate.
    API-->>UI: Return phase 1 complete status
    UI->>User: Display Strategy gate review panel
    User->>UI: Modify & Approve Strategy
    UI->>API: POST /api/campaign/approve-phase2
    API->>AG: resume_from_feedback_gate()
    Note over AG: Content Planner -> Content Writer -> Image Gen -> Video Render -> Packaging Audit
    AG-->>API: Package ZIP and cost logs compiled.
    API-->>UI: Return completion status
    UI->>User: Render Media Gallery & Download ZIP button
```

---

## 📝 License
This project is proprietary and built for automated campaign orchestration.
