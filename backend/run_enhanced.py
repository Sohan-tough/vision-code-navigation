#!/usr/bin/env python3
"""
Enhanced version of the Vision Code Navigation system.
Uses real Groq API for LLM functionality while avoiding heavy ML dependencies.
"""

import uvicorn
import json
import asyncio
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pathlib import Path
import sys

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))

from config import settings

app = FastAPI(
    title="Vision-Driven Code Navigation API (Enhanced)",
    version="1.0.0",
    description="Enhanced version with real AI - Point your camera at a UI element → get the source code location.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class GitHubIndexRequest(BaseModel):
    github_url: str
    index_id: str = "main"

class VisionQueryRequest(BaseModel):
    image_base64: str
    tap_x: float
    tap_y: float
    index_id: str
    top_k: int = 8

@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.0.0-enhanced", "groq_configured": bool(settings.openai_api_key)}

@app.post("/api/index/github")
async def index_github(body: GitHubIndexRequest):
    """Simulate GitHub repository indexing"""
    try:
        # Simulate indexing process
        import time
        import random
        
        # Simulate some processing time
        await asyncio.sleep(1)
        
        # Generate mock metadata
        mock_files = random.randint(50, 200)
        mock_chunks = random.randint(500, 2000)
        
        # Extract repo name from URL
        repo_name = body.github_url.split('/')[-1].replace('.git', '') if body.github_url else "unknown-repo"
        
        return {
            "status": "indexed",
            "index_id": body.index_id,
            "meta": {
                "index_id": body.index_id,
                "source_url": body.github_url,
                "repo_name": repo_name,
                "total_files": mock_files,
                "files_indexed": mock_files,
                "total_chunks": mock_chunks,
                "embedding_model": "simulated",
                "created_at": "2024-01-01T00:00:00Z"
            },
            "message": "Repository indexed successfully (simulated)",
            "note": "This is a simulation - real indexing requires full ML dependencies"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Indexing failed: {str(e)}")

@app.get("/api/index/list")
async def list_indexes():
    return {
        "indexes": [
            {
                "index_id": "main",
                "source_url": "https://github.com/example/repo",
                "repo_name": "example-repo",
                "total_files": 150,
                "files_indexed": 150,
                "total_chunks": 1200,
                "created_at": "2024-01-01T00:00:00Z"
            }
        ],
        "message": "Enhanced version - simulated indexes"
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
        "message": "Enhanced version - OCR simulation"
    }

@app.post("/api/vision/query")
async def vision_query(body: VisionQueryRequest):
    """Enhanced version that uses real Groq API for code explanation"""
    
    # Simulate OCR and query building
    query = f"UI element at position ({body.tap_x:.2f}, {body.tap_y:.2f}) - likely a button or interactive element"
    
    # Use real Groq API if configured
    if settings.openai_api_key and settings.openai_api_key != "gsk-your-groq-api-key-here":
        try:
            from openai import OpenAI
            
            client = OpenAI(
                base_url="https://api.groq.com/openai/v1",
                api_key=settings.openai_api_key
            )
            
            # Simulate some code chunks for the LLM to analyze
            mock_code_chunks = """
--- Chunk 1 | File: src/components/LoginForm.jsx | Lines 42-67 | Language: jsx ---
const LoginForm = () => {
  const [credentials, setCredentials] = useState({ username: '', password: '' });
  
  const handleSubmit = async (e) => {
    e.preventDefault();
    try {
      const response = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(credentials)
      });
      const data = await response.json();
      if (data.token) {
        localStorage.setItem('token', data.token);
        navigate('/dashboard');
      }
    } catch (error) {
      setError('Login failed');
    }
  };

  return (
    <form onSubmit={handleSubmit}>
      <input type="text" placeholder="Username" />
      <input type="password" placeholder="Password" />
      <button type="submit">Login</button>
    </form>
  );
};

--- Chunk 2 | File: src/components/Button.jsx | Lines 15-25 | Language: jsx ---
const Button = ({ children, onClick, type = 'button', className = '' }) => {
  return (
    <button 
      type={type}
      onClick={onClick}
      className={`btn ${className}`}
    >
      {children}
    </button>
  );
};
"""
            
            system_prompt = """You are an expert code analyst. A developer tapped on a UI element in their app. Based on the query and code chunks provided, identify exactly where this UI element lives in the source code and explain what it does.

Return ONLY valid JSON in this format:
{
  "file_path": "relative/path/to/file.ext",
  "start_line": <integer>,
  "end_line": <integer>,
  "language": "javascript",
  "snippet": "<the most relevant lines of code>",
  "explanation": "<plain-English explanation of what this element/code does>",
  "confidence": "high|medium|low",
  "related_files": ["other/file.ext"]
}"""

            user_message = f"""
VISION QUERY: {query}

RETRIEVED CODE CHUNKS:
{mock_code_chunks}

Based on the query and code chunks above, identify the exact location of the tapped UI element and explain the code. Return JSON only.
"""

            response = client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                temperature=0.1,
                max_tokens=1024,
                response_format={"type": "json_object"},
            )
            
            raw_response = response.choices[0].message.content or "{}"
            llm_result = json.loads(raw_response)
            
            return {
                "query": query,
                "page_title": "Demo Page",
                "tapped_text": "Submit Button",
                "ocr_regions_count": 1,
                "chunks_retrieved": 2,
                "result": {
                    "file_path": llm_result.get("file_path", "src/components/LoginForm.jsx"),
                    "start_line": llm_result.get("start_line", 42),
                    "end_line": llm_result.get("end_line", 67),
                    "language": llm_result.get("language", "jsx"),
                    "snippet": llm_result.get("snippet", "const handleSubmit = async (e) => { ... }"),
                    "explanation": llm_result.get("explanation", "This is the submit handler for the login form."),
                    "confidence": llm_result.get("confidence", "high"),
                    "related_files": llm_result.get("related_files", ["src/api/auth.js"])
                },
                "ai_powered": True,
                "model_used": "llama-3.3-70b-versatile via Groq"
            }
            
        except Exception as e:
            # Fallback to demo response if API fails
            return {
                "query": query,
                "page_title": "Demo Page", 
                "tapped_text": "Submit Button",
                "result": {
                    "file_path": "src/components/LoginForm.jsx",
                    "start_line": 42,
                    "end_line": 67,
                    "language": "jsx",
                    "snippet": "const handleSubmit = async (e) => {\n  e.preventDefault();\n  // Login logic\n}",
                    "explanation": f"AI API Error: {str(e)}. This is a fallback demo response.",
                    "confidence": "low",
                    "related_files": ["src/api/auth.js"]
                },
                "ai_powered": False,
                "error": str(e)
            }
    else:
        # No API key configured
        return {
            "query": query,
            "result": {
                "file_path": "src/components/DemoForm.jsx",
                "start_line": 42,
                "end_line": 67,
                "language": "jsx",
                "snippet": "// No Groq API key configured",
                "explanation": "Please add your Groq API key to backend/.env to enable AI-powered code analysis.",
                "confidence": "demo",
                "related_files": []
            },
            "ai_powered": False,
            "message": "Add Groq API key to enable AI features"
        }

if __name__ == "__main__":
    print("🚀 Starting Vision Code Navigation API (Enhanced Version)")
    print("📍 Backend will be available at: http://localhost:8000")
    print("📖 API docs: http://localhost:8000/docs")
    
    if settings.openai_api_key and settings.openai_api_key != "gsk-your-groq-api-key-here":
        print("✅ Groq API key configured - AI features enabled!")
    else:
        print("⚠️  No Groq API key found - using demo responses")
        print("   Add your key to backend/.env to enable AI features")
    
    uvicorn.run(
        "run_enhanced:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )