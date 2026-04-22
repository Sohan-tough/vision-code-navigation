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
POST /api/ocr/extract           – extract text from cropped image
POST /api/search/text           – search repository using extracted text

GET  /health                    – liveness probe
"""

from __future__ import annotations

import asyncio
import base64
import io
import os
import shutil
import tempfile
import uuid
import zipfile
import json
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from PIL import Image

# ── Local modules ──────────────────────────────────────────────────────────
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import settings
from agents import repo_agent, llm_agent
from vision import ocr_engine

# ── Progress tracking ──────────────────────────────────────────────────────
progress_store = {}  # {index_id: {"status": str, "progress": int, "message": str}}

def update_progress(index_id: str, status: str, progress: int, message: str):
    """Update progress for a specific indexing operation"""
    progress_store[index_id] = {
        "status": status,
        "progress": progress,
        "message": message,
        "timestamp": time.time()
    }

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


class VisionQueryRequest(BaseModel):
    image_base64: str
    box_x: float        # normalised 0-1, top-left x
    box_y: float        # normalised 0-1, top-left y
    box_width: float    # normalised 0-1
    box_height: float   # normalised 0-1
    index_id: str
    top_k: int = 8


class TextSearchRequest(BaseModel):
    extracted_text: str
    index_id: str
    top_k: int = 8


class OCRRequest(BaseModel):
    image_base64: str


# ═══════════════════════════════════════════════════════════════════════════
# Health
# ═══════════════════════════════════════════════════════════════════════════

@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}


# ═══════════════════════════════════════════════════════════════════════════
# Index endpoints
# ═══════════════════════════════════════════════════════════════════════════

@app.get("/api/index/progress/{index_id}")
async def get_indexing_progress(index_id: str):
    """Server-Sent Events endpoint for real-time indexing progress"""
    async def event_stream():
        while True:
            if index_id in progress_store:
                progress_data = progress_store[index_id]
                yield f"data: {json.dumps(progress_data)}\n\n"
                
                # If completed or failed, send final event and stop
                if progress_data["status"] in ["completed", "failed"]:
                    yield f"data: {json.dumps({'status': 'done'})}\n\n"
                    break
            else:
                # Send initial waiting state
                yield f"data: {json.dumps({'status': 'waiting', 'progress': 0, 'message': 'Initializing...'})}\n\n"
            
            await asyncio.sleep(0.5)  # Update every 500ms
    
    return StreamingResponse(
        event_stream(),
        media_type="text/plain",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*",
        }
    )


@app.post("/api/index/github")
async def index_github(body: GitHubIndexRequest):
    """Clone a GitHub repository and build a FAISS index with progress tracking."""
    index_id = body.index_id or str(uuid.uuid4())[:8]
    
    # Initialize progress
    update_progress(index_id, "starting", 0, "Starting repository indexing...")
    
    try:
        # Run in thread pool to avoid blocking the event loop
        loop = asyncio.get_event_loop()
        # Pass progress callback to build_index
        meta = await loop.run_in_executor(
            None, repo_agent.build_index_with_progress, body.github_url, index_id, True, update_progress
        )
        
        # Mark as completed
        update_progress(index_id, "completed", 100, f"✅ Indexing complete! {meta.total_chunks} chunks created.")
        
        return {"status": "indexed", "index_id": index_id, "meta": asdict(meta)}
    except Exception as exc:
        # Mark as failed
        update_progress(index_id, "failed", 0, f"❌ Indexing failed: {str(exc)}")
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
        # Use fast_mode=True for better performance
        meta = await loop.run_in_executor(
            None, repo_agent.build_index, repo_root, idx, True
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

@app.post("/api/vision/query")
async def vision_query(body: VisionQueryRequest):
    """
    New ROI-based pipeline:
      1. Extract ROI from image using user-drawn box
      2. Run dual Tesseract OCR (tight + expanded crops)
      3. Build contextual query
      4. Search FAISS index
      5. Ask LLM to explain retrieved code
      6. Return structured result
    """
    try:
        # ── Step 1: ROI OCR Analysis ───────────────────────────────────────
        roi_data = ocr_engine.analyse_roi(
            body.image_base64,
            body.box_x,
            body.box_y,
            body.box_width,
            body.box_height
        )
        
        query = roi_data["query"]
        
        # ── Step 2: FAISS search ───────────────────────────────────────────
        chunks = repo_agent.search(query, body.index_id, body.top_k)
        
        if not chunks:
            return JSONResponse(status_code=200, content={
                "query": query,
                "selected_text": roi_data["selected_text"],
                "context_text": roi_data["context_text"],
                "ocr_warning": roi_data.get("ocr_quality", {}).get("warning"),
                "chunks_retrieved": 0,
                "result": None,
                "message": (roi_data.get("ocr_quality", {}).get("warning") 
                           or "No matching code found. "
                              "Try selecting a different area."),
            })

        # ── Step 3: LLM explanation ────────────────────────────────────────
        loop = asyncio.get_event_loop()
        explanation = await loop.run_in_executor(
            None, llm_agent.explain_code, query, chunks
        )

        # ── Step 4: Return ─────────────────────────────────────────────────
        return {
            "query": query,
            "selected_text": roi_data["selected_text"],
            "context_text": roi_data["context_text"],
            "ocr_warning": roi_data.get("ocr_quality", {}).get("warning"),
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

    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/search/text")
async def search_text(body: TextSearchRequest):
    """
    Simplified text-based search endpoint.
    Takes extracted text from frontend OCR and searches the repository.
    """
    try:
        # Clean and validate the extracted text
        query = body.extracted_text.strip()
        if not query:
            return JSONResponse(status_code=400, content={
                "error": "No text provided for search"
            })
        
        # Search the repository using the extracted text
        chunks = repo_agent.search(query, body.index_id, top_k=body.top_k)
        
        if not chunks:
            return JSONResponse(status_code=200, content={
                "query": query,
                "chunks_retrieved": 0,
                "result": None,
                "message": "No relevant code found for the extracted text.",
            })

        # Get LLM explanation
        loop = asyncio.get_event_loop()
        explanation = await loop.run_in_executor(
            None, llm_agent.explain_code, query, chunks
        )

        # Return structured result
        return {
            "query": query,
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


@app.post("/api/ocr/extract")
async def extract_text_from_image(body: OCRRequest):
    """
    Extract text from a cropped image using Tesseract OCR.
    """
    try:
        # Remove data URI prefix if present
        image_data = body.image_base64
        if "," in image_data:
            image_data = image_data.split(",", 1)[1]
        
        # Decode base64 image
        image_bytes = base64.b64decode(image_data)
        image = Image.open(io.BytesIO(image_bytes))
        
        # Convert to RGB if necessary
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        # Run Tesseract OCR with better configuration
        extracted_text = pytesseract.image_to_string(
            image, 
            config='--psm 6 --oem 3 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 '
        )
        
        # Clean the extracted text
        cleaned_text = ' '.join(extracted_text.split())
        
        return {
            "extracted_text": cleaned_text,
            "success": True
        }
        
    except Exception as exc:
        print(f"OCR extraction error: {exc}")  # Debug logging
        raise HTTPException(status_code=500, detail=f"OCR extraction failed: {str(exc)}")
