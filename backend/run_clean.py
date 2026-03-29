#!/usr/bin/env python3
"""
Clean Vision Code Navigation System
- Real repository indexing and search
- Real AI analysis with Groq
- Simulated OCR (no ML dependencies)
- Text-based code search
"""

import uvicorn
import json
import asyncio
import base64
import os
import tempfile
import shutil
import zipfile
from pathlib import Path
from typing import List, Dict, Any
import re
import sys

from fastapi import FastAPI, HTTPException, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))
from config import settings

app = FastAPI(
    title="Vision Code Navigation API (Clean)",
    version="1.0.0",
    description="Clean version with real repository indexing and AI analysis.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Simple in-memory storage for indexed repositories
INDEXED_REPOS = {}

class GitHubIndexRequest(BaseModel):
    github_url: str
    index_id: str = "main"

class VisionQueryRequest(BaseModel):
    image_base64: str
    tap_x: float
    tap_y: float
    index_id: str
    top_k: int = 8

class TextRegion:
    def __init__(self, text: str, x: float, y: float, width: float, height: float, confidence: float):
        self.text = text
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.confidence = confidence

class CodeChunk:
    def __init__(self, file_path: str, start_line: int, end_line: int, text: str, language: str):
        self.file_path = file_path
        self.start_line = start_line
        self.end_line = end_line
        self.text = text
        self.language = language

def get_language_from_extension(file_path: str) -> str:
    """Get programming language from file extension"""
    ext = Path(file_path).suffix.lower()
    lang_map = {
        '.js': 'javascript', '.jsx': 'jsx', '.ts': 'typescript', '.tsx': 'tsx',
        '.py': 'python', '.java': 'java', '.cpp': 'cpp', '.c': 'c',
        '.html': 'html', '.css': 'css', '.scss': 'scss', '.sass': 'sass',
        '.php': 'php', '.rb': 'ruby', '.go': 'go', '.rs': 'rust',
        '.vue': 'vue', '.svelte': 'svelte', '.json': 'json', '.xml': 'xml'
    }
    return lang_map.get(ext, 'text')

def chunk_code_file(file_path: str, content: str, chunk_size: int = 20) -> List[CodeChunk]:
    """Split code file into chunks"""
    lines = content.split('\n')
    chunks = []
    language = get_language_from_extension(file_path)
    
    for i in range(0, len(lines), chunk_size):
        chunk_lines = lines[i:i + chunk_size]
        chunk_text = '\n'.join(chunk_lines)
        if chunk_text.strip():  # Only add non-empty chunks
            chunks.append(CodeChunk(
                file_path=file_path,
                start_line=i + 1,
                end_line=min(i + chunk_size, len(lines)),
                text=chunk_text,
                language=language
            ))
    
    return chunks

def simple_text_search(query: str, chunks: List[CodeChunk], top_k: int = 8) -> List[CodeChunk]:
    """Simple text-based search (no embeddings)"""
    query_lower = query.lower()
    query_words = re.findall(r'\w+', query_lower)
    
    scored_chunks = []
    for chunk in chunks:
        chunk_text_lower = chunk.text.lower()
        score = 0
        
        # Exact phrase match (high score)
        if query_lower in chunk_text_lower:
            score += 10
        
        # Word matches
        for word in query_words:
            if word in chunk_text_lower:
                score += 1
        
        # UI-related keywords boost
        ui_keywords = ['button', 'form', 'input', 'submit', 'click', 'onclick', 'onsubmit', 'login', 'signup']
        for keyword in ui_keywords:
            if keyword in query_lower and keyword in chunk_text_lower:
                score += 3
        
        # File type boost for UI files
        if any(ext in chunk.file_path.lower() for ext in ['.jsx', '.tsx', '.vue', '.html']):
            score += 2
        
        if score > 0:
            scored_chunks.append((score, chunk))
    
    # Sort by score and return top_k
    scored_chunks.sort(key=lambda x: x[0], reverse=True)
    return [chunk for _, chunk in scored_chunks[:top_k]]

def process_image_with_basic_ocr(image_base64: str) -> List[TextRegion]:
    """Process image with OCR - uses Tesseract OCR for real text detection"""
    try:
        import base64
        import io
        from PIL import Image
        import pytesseract
        
        # Decode base64 image
        if image_base64.startswith('data:image'):
            image_base64 = image_base64.split(',')[1]
        
        image_data = base64.b64decode(image_base64)
        
        # Convert to PIL Image
        pil_image = Image.open(io.BytesIO(image_data)).convert('RGB')
        
        # Try Tesseract OCR
        try:
            # Get detailed OCR data with bounding boxes
            ocr_data = pytesseract.image_to_data(pil_image, output_type=pytesseract.Output.DICT)
            
            # Convert results to TextRegion objects
            regions = []
            img_width, img_height = pil_image.size
            
            for i in range(len(ocr_data['text'])):
                text = ocr_data['text'][i].strip()
                confidence = int(ocr_data['conf'][i]) / 100.0  # Convert to 0-1 scale
                
                # Filter out low confidence and empty text
                if confidence > 0.3 and text and len(text) > 1:
                    # Get bounding box coordinates
                    x = ocr_data['left'][i]
                    y = ocr_data['top'][i]
                    width = ocr_data['width'][i]
                    height = ocr_data['height'][i]
                    
                    # Convert to normalized coordinates (0-1)
                    center_x = (x + width / 2) / img_width
                    center_y = (y + height / 2) / img_height
                    norm_width = width / img_width
                    norm_height = height / img_height
                    
                    # Only add if the region is reasonable size
                    if norm_width > 0.01 and norm_height > 0.01:
                        regions.append(TextRegion(
                            text=text,
                            x=center_x,
                            y=center_y,
                            width=norm_width,
                            height=norm_height,
                            confidence=confidence
                        ))
            
            if regions:
                print(f"✅ Tesseract OCR detected {len(regions)} text regions")
                return regions
            else:
                print("⚠️ Tesseract OCR found no text - returning empty results")
                return []
                
        except Exception as e:
            print(f"⚠️ Tesseract OCR failed: {e} - returning empty results")
            return []
        
    except Exception as e:
        print(f"❌ OCR processing error: {e} - returning empty results")
        return []


def build_contextual_query(regions: List[TextRegion], tap_x: float, tap_y: float) -> tuple:
    """Build query from tap position and OCR regions"""
    # Find closest region to tap
    closest_region = None
    min_distance = float('inf')
    
    for region in regions:
        center_x = region.x + region.width / 2
        center_y = region.y + region.height / 2
        distance = ((tap_x - center_x) ** 2 + (tap_y - center_y) ** 2) ** 0.5
        
        if distance < min_distance:
            min_distance = distance
            closest_region = region
    
    # Find nearby regions
    nearby_regions = []
    for region in regions:
        center_x = region.x + region.width / 2
        center_y = region.y + region.height / 2
        distance = ((tap_x - center_x) ** 2 + (tap_y - center_y) ** 2) ** 0.5
        
        if distance < 0.15 and region != closest_region:  # Within 15% of screen
            nearby_regions.append(region)
    
    # Build query
    tapped_text = closest_region.text if closest_region else "unknown element"
    nearby_text = " ".join([r.text for r in nearby_regions[:3]])
    
    query = f"{tapped_text}"
    if nearby_text:
        query += f" near {nearby_text}"
    
    return query, tapped_text

def index_github_repo(github_url: str, index_id: str) -> Dict[str, Any]:
    """Index a GitHub repository"""
    try:
        import git
        
        # Create temp directory
        temp_dir = tempfile.mkdtemp()
        repo_dir = os.path.join(temp_dir, "repo")
        
        print(f"Cloning {github_url}...")
        
        # Clone repository
        git.Repo.clone_from(github_url, repo_dir)
        
        # Process files
        chunks = []
        file_count = 0
        
        code_extensions = {'.js', '.jsx', '.ts', '.tsx', '.py', '.java', '.cpp', '.c', 
                          '.html', '.css', '.scss', '.php', '.rb', '.go', '.rs', '.vue'}
        
        print("Processing files...")
        
        for root, dirs, files in os.walk(repo_dir):
            # Skip common directories
            dirs[:] = [d for d in dirs if d not in {'.git', 'node_modules', '__pycache__', '.next', 'dist', 'build', 'target'}]
            
            for file in files:
                file_path = os.path.join(root, file)
                rel_path = os.path.relpath(file_path, repo_dir)
                
                if Path(file).suffix.lower() in code_extensions:
                    try:
                        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                            content = f.read()
                            if content.strip():  # Only process non-empty files
                                file_chunks = chunk_code_file(rel_path, content)
                                chunks.extend(file_chunks)
                                file_count += 1
                    except Exception as e:
                        print(f"Error processing {rel_path}: {e}")
        
        print(f"Indexed {file_count} files, {len(chunks)} chunks")
        
        # Store in memory
        repo_name = github_url.split('/')[-1].replace('.git', '')
        INDEXED_REPOS[index_id] = {
            'chunks': chunks,
            'source_url': github_url,
            'total_files': file_count,
            'total_chunks': len(chunks),
            'repo_name': repo_name,
            'created_at': '2024-01-01T00:00:00Z'
        }
        
        # Cleanup
        shutil.rmtree(temp_dir, ignore_errors=True)
        
        return INDEXED_REPOS[index_id]
        
    except ImportError:
        raise HTTPException(status_code=500, detail="GitPython not installed. Install with: pip install gitpython")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to index repository: {str(e)}")

@app.get("/health")
async def health():
    git_available = False
    
    try:
        import git
        git_available = True
    except ImportError:
        pass
    
    return {
        "status": "ok",
        "version": "1.0.0-clean",
        "groq_configured": bool(settings.openai_api_key),
        "git_available": git_available,
        "indexed_repos": len(INDEXED_REPOS),
        "features": {
            "ocr": "simulated",
            "repository_indexing": "real" if git_available else "disabled",
            "ai_analysis": "real" if settings.openai_api_key else "disabled",
            "code_search": "text-based"
        }
    }

@app.post("/api/index/github")
async def index_github(body: GitHubIndexRequest):
    """Index a GitHub repository"""
    loop = asyncio.get_event_loop()
    meta = await loop.run_in_executor(None, index_github_repo, body.github_url, body.index_id)
    
    return {
        "status": "indexed",
        "index_id": body.index_id,
        "meta": {
            "index_id": body.index_id,
            "source_url": body.github_url,
            "repo_name": meta['repo_name'],
            "total_files": meta['total_files'],
            "files_indexed": meta['total_files'],
            "total_chunks": meta['total_chunks'],
            "embedding_model": "text-search",
            "created_at": meta['created_at']
        }
    }

@app.get("/api/index/list")
async def list_indexes():
    indexes = []
    for index_id, data in INDEXED_REPOS.items():
        indexes.append({
            "index_id": index_id,
            "source_url": data['source_url'],
            "repo_name": data['repo_name'],
            "total_files": data['total_files'],
            "files_indexed": data['total_files'],
            "total_chunks": data['total_chunks'],
            "created_at": data['created_at']
        })
    
    return {"indexes": indexes}

@app.post("/api/vision/analyse")
async def vision_analyse(body: dict):
    """Analyze image with OCR to detect UI components"""
    # Import the new OCR engine
    from vision import ocr_engine
    
    # Use the new component-based OCR
    analysis = ocr_engine.analyse_frame(body['image_base64'])
    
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
        "message": f"Detected {analysis.component_count} UI components - tap on highlighted areas to analyze code"
    }

@app.post("/api/vision/query")
async def vision_query(body: VisionQueryRequest):
    """Full vision pipeline with real repository search and AI"""
    
    # Check if repository is indexed
    if body.index_id not in INDEXED_REPOS:
        raise HTTPException(status_code=404, detail=f"Repository '{body.index_id}' not found. Please index it first.")
    
    repo_data = INDEXED_REPOS[body.index_id]
    
    # Step 1: Process image with OCR to detect UI components
    from vision import ocr_engine
    analysis = ocr_engine.analyse_frame(body.image_base64)
    
    # Step 2: Build query
    query = ocr_engine.build_contextual_query(analysis, body.tap_x, body.tap_y)
    tapped_component = ocr_engine.get_tap_component(analysis, body.tap_x, body.tap_y)
    tapped_text = tapped_component.text if tapped_component else ""
    
    # Step 3: Search real code chunks
    relevant_chunks = simple_text_search(query, repo_data['chunks'], body.top_k)
    
    if not relevant_chunks:
        return {
            "query": query,
            "tapped_text": tapped_text,
            "component_count": analysis.component_count,
            "chunks_retrieved": 0,
            "result": None,
            "message": f"No relevant code found for '{query}' in {repo_data['repo_name']}. Try a different tap position or check if the repository contains UI code."
        }
    
    # Step 4: Real AI Analysis with Groq
    if settings.openai_api_key and settings.openai_api_key != "gsk-your-groq-api-key-here":
        try:
            from openai import OpenAI
            
            client = OpenAI(
                base_url="https://api.groq.com/openai/v1",
                api_key=settings.openai_api_key
            )
            
            # Format real chunks for LLM
            chunks_text = "\n\n".join([
                f"--- Chunk {i+1} | File: {chunk.file_path} | Lines {chunk.start_line}-{chunk.end_line} | Language: {chunk.language} ---\n{chunk.text}"
                for i, chunk in enumerate(relevant_chunks)
            ])
            
            system_prompt = """You are an expert code analyst. A developer tapped on a UI element and the system found relevant code chunks from their actual repository. Identify exactly where this UI element lives in the source code and explain what it does.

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
TAP POSITION: ({body.tap_x:.2f}, {body.tap_y:.2f})

RETRIEVED CODE CHUNKS FROM REPOSITORY:
{chunks_text}

Based on the query and REAL code chunks above, identify the exact location of the tapped UI element and explain the code. Return JSON only.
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
                "tapped_text": tapped_text,
                "component_count": analysis.component_count,
                "chunks_retrieved": len(relevant_chunks),
                "result": {
                    "file_path": llm_result.get("file_path", relevant_chunks[0].file_path),
                    "start_line": llm_result.get("start_line", relevant_chunks[0].start_line),
                    "end_line": llm_result.get("end_line", relevant_chunks[0].end_line),
                    "language": llm_result.get("language", relevant_chunks[0].language),
                    "snippet": llm_result.get("snippet", relevant_chunks[0].text[:500]),
                    "explanation": llm_result.get("explanation", "AI analysis of the code."),
                    "confidence": llm_result.get("confidence", "medium"),
                    "related_files": llm_result.get("related_files", [])
                },
                "ai_powered": True,
                "search_method": "text-based",
                "repository": repo_data['repo_name']
            }
            
        except Exception as e:
            # Fallback to basic response
            best_chunk = relevant_chunks[0]
            return {
                "query": query,
                "tapped_text": tapped_text,
                "component_count": analysis.component_count,
                "chunks_retrieved": len(relevant_chunks),
                "result": {
                    "file_path": best_chunk.file_path,
                    "start_line": best_chunk.start_line,
                    "end_line": best_chunk.end_line,
                    "language": best_chunk.language,
                    "snippet": best_chunk.text[:500],
                    "explanation": f"Found relevant code in {best_chunk.file_path}. AI analysis failed: {str(e)}",
                    "confidence": "low",
                    "related_files": []
                },
                "ai_powered": False,
                "error": str(e)
            }
    else:
        # No AI, return basic match
        best_chunk = relevant_chunks[0]
        return {
            "query": query,
            "tapped_text": tapped_text,
            "component_count": analysis.component_count,
            "chunks_retrieved": len(relevant_chunks),
            "result": {
                "file_path": best_chunk.file_path,
                "start_line": best_chunk.start_line,
                "end_line": best_chunk.end_line,
                "language": best_chunk.language,
                "snippet": best_chunk.text[:500],
                "explanation": f"Found text match in {best_chunk.file_path}. Add Groq API key for AI analysis.",
                "confidence": "medium",
                "related_files": []
            },
            "ai_powered": False
        }

if __name__ == "__main__":
    print("🚀 Starting Vision Code Navigation API (Clean Version)")
    print("📍 Backend will be available at: http://localhost:8000")
    print("📖 API docs: http://localhost:8000/docs")
    
    print("\n🔧 Feature Status:")
    print("✅ OCR: Smart Tesseract OCR with component grouping")
    print("   Groups words into clean UI components (buttons, inputs, headings)")
    print("   Color-coded by component type - no more cluttered word boxes")
    
    try:
        import git
        print("✅ Repository Indexing: Real GitHub cloning and processing")
    except ImportError:
        print("⚠️  Repository Indexing: Disabled - install GitPython")
        print("   Install with: pip install gitpython")
    
    if settings.openai_api_key and settings.openai_api_key != "gsk-your-groq-api-key-here":
        print("✅ AI Analysis: Real Groq API integration")
    else:
        print("⚠️  AI Analysis: Disabled - add Groq API key")
    
    print("✅ Code Search: Text-based matching")
    print(f"📊 Indexed repositories: {len(INDEXED_REPOS)}")
    
    uvicorn.run(
        "run_clean:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )