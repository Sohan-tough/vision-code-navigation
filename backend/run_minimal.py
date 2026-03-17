#!/usr/bin/env python3
"""
Minimal version of the Vision Code Navigation system.
Runs the API server without heavy ML dependencies for testing.
"""

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Vision-Driven Code Navigation API (Minimal)",
    version="1.0.0",
    description="Minimal version for testing - Point your camera at a UI element → get the source code location.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.0.0-minimal"}

@app.get("/api/index/list")
async def list_indexes():
    return {"indexes": [], "message": "Minimal version - no indexing available"}

@app.post("/api/index/github")
async def index_github():
    return {
        "status": "indexed", 
        "index_id": "demo-repo", 
        "meta": {
            "total_files": 42,
            "total_chunks": 156,
            "languages": ["javascript", "python", "css"],
            "message": "Demo indexing complete - this is simulated data"
        }
    }

@app.post("/api/vision/analyse")
async def vision_analyse():
    return {
        "page_title": "Demo Page",
        "all_text": "Sample text for demo",
        "regions": [
            {
                "text": "Submit Button",
                "confidence": 0.95,
                "x": 0.5,
                "y": 0.7,
                "width": 0.1,
                "height": 0.05,
            }
        ],
        "message": "Minimal version - returning demo data"
    }

@app.post("/api/vision/query")
async def vision_query():
    return {
        "query": "Submit button on demo page",
        "page_title": "Demo Page",
        "tapped_text": "Submit Button",
        "ocr_regions_count": 1,
        "chunks_retrieved": 1,
        "result": {
            "file_path": "src/components/DemoForm.jsx",
            "start_line": 42,
            "end_line": 67,
            "language": "jsx",
            "snippet": "const handleSubmit = async (e) => {\n  e.preventDefault();\n  // Demo code\n}",
            "explanation": "This is a demo response from the minimal version. The full system would analyze your camera input and find the actual code.",
            "confidence": "demo",
            "related_files": ["src/api/demo.js"]
        },
        "message": "Minimal version - returning demo data"
    }

if __name__ == "__main__":
    print("🚀 Starting Vision Code Navigation API (Minimal Version)")
    print("📍 Backend will be available at: http://localhost:8000")
    print("📖 API docs: http://localhost:8000/docs")
    print("💡 This is a minimal version for testing - install full dependencies for complete functionality")
    
    uvicorn.run(
        "run_minimal:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )