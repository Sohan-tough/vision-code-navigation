"""
api/main.py
────────────
FastAPI application – all HTTP endpoints for the Vision-Driven Code Navigation System.

Endpoints
─────────
POST /api/index/github          – index a GitHub repo by URL
POST /api/index/upload          – index an uploaded zip/folder
GET  /api/index/list            – list all available indexes
DELETE /api/index/{index_id}    – remove an index

POST /api/vision/analyse        – run OCR on a base-64 frame
POST /api/vision/query          – full pipeline: frame + tap → code explanation

GET  /health                    – liveness probe
"""

from __future__ import annotations

import asyncio
import io
import os
import shutil
import tempfile
import uuid
import zipfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

# ── Local modules ──────────────────────────────────────────────────────────
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import settings
from agents import repo_agent, llm_agent
from vision import ocr_engine

app = FastAPI(
    title="Vision-Driven Code Navigation API",
    version="1.0.0",
    description="Point your camera at a UI element → get the source code location.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # Restrict in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ═══════════════════════════════════════════════════════════════════════════
# Request / Response schemas
# ═══════════════════════════════════════════════════════════════════════════

class GitHubIndexRequest(BaseModel):
    github_url: str
    index_id: str | None = None   # auto-generated if omitted


class VisionAnalyseRequest(BaseModel):
    image_base64: str             # data:image/jpeg;base64,... OR raw base64


class VisionQueryRequest(BaseModel):
    image_base64: str
    tap_x: float                  # normalised [0, 1]
    tap_y: float
    index_id: str
    top_k: int = settings.top_k


# ═══════════════════════════════════════════════════════════════════════════
# Health
# ═══════════════════════════════════════════════════════════════════════════

@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}


# ═══════════════════════════════════════════════════════════════════════════
# Index endpoints
# ═══════════════════════════════════════════════════════════════════════════

@app.post("/api/index/github")
async def index_github(body: GitHubIndexRequest):
    """Clone a GitHub repository and build a FAISS index."""
    index_id = body.index_id or str(uuid.uuid4())[:8]
    try:
        # Run in thread pool to avoid blocking the event loop
        loop = asyncio.get_event_loop()
        meta = await loop.run_in_executor(
            None, repo_agent.build_index, body.github_url, index_id
        )
        return {"status": "indexed", "index_id": index_id, "meta": asdict(meta)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/index/upload")
async def index_upload(
    file: UploadFile = File(...),
    index_id: str = Form(default=""),
):
    """
    Accept a ZIP file containing a project.
    Extract to a temp directory, index it, then clean up.
    """
    if not file.filename.endswith(".zip"):
        raise HTTPException(status_code=400, detail="Only .zip archives are supported.")

    idx = index_id.strip() or str(uuid.uuid4())[:8]
    tmp_dir = tempfile.mkdtemp()
    zip_path = os.path.join(tmp_dir, "repo.zip")

    try:
        # Save upload
        contents = await file.read()
        with open(zip_path, "wb") as f:
            f.write(contents)

        # Extract
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(tmp_dir)

        # Find the top-level extracted folder
        extracted = [
            d for d in Path(tmp_dir).iterdir()
            if d.is_dir() and d.name != "__MACOSX"
        ]
        repo_root = str(extracted[0]) if extracted else tmp_dir

        loop = asyncio.get_event_loop()
        meta = await loop.run_in_executor(
            None, repo_agent.build_index, repo_root, idx
        )
        return {"status": "indexed", "index_id": idx, "meta": asdict(meta)}

    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@app.get("/api/index/list")
async def list_indexes():
    return {"indexes": repo_agent.list_indexes()}


@app.delete("/api/index/{index_id}")
async def delete_index(index_id: str):
    idx_path = Path(settings.index_dir) / index_id
    if not idx_path.exists():
        raise HTTPException(status_code=404, detail="Index not found.")
    shutil.rmtree(idx_path)
    return {"status": "deleted", "index_id": index_id}


# ═══════════════════════════════════════════════════════════════════════════
# Vision endpoints
# ═══════════════════════════════════════════════════════════════════════════

@app.post("/api/vision/analyse")
async def vision_analyse(body: VisionAnalyseRequest):
    """
    Run OCR on a single frame.
    Returns grouped UI components instead of raw text regions.
    """
    try:
        analysis = ocr_engine.analyse_frame(body.image_base64)
        return {
            "page_title": analysis.page_title,
            "all_text": analysis.all_text,
            "components": [
                {
                    "id": c.id,
                    "type": c.type,
                    "text": c.text,
                    "x": round(c.x, 4),
                    "y": round(c.y, 4),
                    "width": round(c.width, 4),
                    "height": round(c.height, 4),
                    "confidence": c.confidence,
                    "word_count": c.word_count,
                }
                for c in analysis.components
            ],
            "raw_word_count": analysis.raw_word_count,
            "component_count": analysis.component_count,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/vision/query")
async def vision_query(body: VisionQueryRequest):
    """
    Full pipeline:
      1. OCR the frame
      2. Build contextual query from tap position
      3. Search FAISS index
      4. Ask LLM to explain retrieved code
      5. Return structured result
    """
    try:
        # ── Step 1: OCR ────────────────────────────────────────────────
        analysis = ocr_engine.analyse_frame(body.image_base64)

        # ── Step 2: Build query ────────────────────────────────────────
        query = ocr_engine.build_contextual_query(
            analysis, body.tap_x, body.tap_y
        )
        tapped_component = ocr_engine.get_tap_component(analysis, body.tap_x, body.tap_y)

        # ── Step 3: Vector search ──────────────────────────────────────
        chunks = repo_agent.search(query, body.index_id, top_k=body.top_k)
        if not chunks:
            return JSONResponse(status_code=200, content={
                "query": query,
                "tapped_text": tapped_component.text if tapped_component else "",
                "result": None,
                "message": "No relevant code found. Try tapping closer to a UI element.",
            })

        # ── Step 4: LLM explanation ────────────────────────────────────
        loop = asyncio.get_event_loop()
        explanation = await loop.run_in_executor(
            None, llm_agent.explain_code, query, chunks
        )

        # ── Step 5: Return ─────────────────────────────────────────────
        return {
            "query": query,
            "page_title": analysis.page_title,
            "tapped_text": tapped_component.text if tapped_component else "",
            "component_count": analysis.component_count,
            "chunks_retrieved": len(chunks),
            "result": {
                "file_path": explanation.file_path,
                "start_line": explanation.start_line,
                "end_line": explanation.end_line,
                "language": explanation.language,
                "snippet": explanation.snippet,
                "explanation": explanation.explanation,
                "confidence": explanation.confidence,
                "related_files": explanation.related_files,
            },
        }

    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
