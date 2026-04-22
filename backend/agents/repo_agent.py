"""
agents/repo_agent.py
────────────────────
Handles everything related to a source-code repository:

  1. Clone (GitHub URL) or accept an uploaded folder path.
  2. Walk the tree and read supported source files.
  3. Split each file into overlapping token chunks.
  4. Build FAISS vector index using sentence-transformers embeddings.
  5. Store chunks and index on disk for persistence.
  6. Use FAISS semantic search for code retrieval.

Public surface
──────────────
  build_index(repo_path, index_id)  → IndexMeta
  load_index(index_id)              → (faiss.Index, list[ChunkRecord])
  search(query, index_id, top_k)    → list[ChunkRecord]
"""

from __future__ import annotations

import json
import os
import pickle
import shutil
import tempfile
from dataclasses import dataclass, asdict
from pathlib import Path

import faiss
import numpy as np
import git
from sentence_transformers import SentenceTransformer

from config import settings

# ── Supported file extensions ──────────────────────────────────────────────
SUPPORTED_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx",
    ".html", ".htm", ".css", ".scss", ".less",
    ".vue", ".svelte", ".java", ".go",
    ".rb", ".php", ".cs", ".rs", ".swift",
    ".json", ".yaml", ".yml", ".md",
}

# Directories to always skip
SKIP_DIRS = {
    ".git", "node_modules", "__pycache__",
    ".venv", "venv", "dist", "build",
    ".next", ".nuxt", "coverage",
}

# ── Data model ─────────────────────────────────────────────────────────────

@dataclass
class ChunkRecord:
    chunk_id: int
    file_path: str
    start_line: int
    end_line: int
    language: str
    text: str
    
    def to_dict(self):
        return asdict(self)

@dataclass
class IndexMeta:
    index_id: str
    repo_name: str
    total_chunks: int
    files_indexed: int

# ── Embedding model — lazy load once ──────────────────────────────────────

_embedder = None

def _get_embedder():
    global _embedder
    if _embedder is None:
        _embedder = SentenceTransformer(settings.embedding_model)
    return _embedder

# ── Helper functions ───────────────────────────────────────────────────────

def _ext_to_language(ext: str) -> str:
    """Map file extension to language name."""
    mapping = {
        ".py": "python",
        ".js": "javascript",
        ".jsx": "jsx",
        ".ts": "typescript",
        ".tsx": "tsx",
        ".html": "html",
        ".htm": "html",
        ".css": "css",
        ".scss": "scss",
        ".vue": "vue",
        ".go": "go",
        ".rb": "ruby",
        ".php": "php",
        ".java": "java",
        ".rs": "rust",
        ".swift": "swift",
        ".md": "markdown",
    }
    return mapping.get(ext, "text")

def _walk_repo(repo_root: Path):
    """Walk all files recursively using os.walk."""
    for dirpath, dirnames, filenames in os.walk(repo_root):
        # Skip any directory in SKIP_DIRS
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            fpath = Path(dirpath) / fname
            # Only yield files whose suffix is in SUPPORTED_EXTENSIONS
            if fpath.suffix.lower() in SUPPORTED_EXTENSIONS:
                yield fpath

def _read_file(fpath: Path) -> str | None:
    """Try reading as UTF-8 first. If that fails try latin-1. If both fail return None."""
    try:
        return fpath.read_text(encoding="utf-8")
    except Exception:
        try:
            return fpath.read_text(encoding="latin-1")
        except Exception:
            return None

def _chunk_text(text: str) -> list[tuple[int, int, str]]:
    """Split file into overlapping chunks."""
    # Increased chunk size for faster processing
    char_limit = settings.chunk_size * 6  # Increased from 4 to 6
    overlap_lines = 30  # Reduced from 50 to 30
    
    lines = text.splitlines(keepends=True)
    current_lines = []
    current_chars = 0
    start_line = 1
    chunks = []
    
    for i, line in enumerate(lines, start=1):
        current_lines.append(line)
        current_chars += len(line)
        
        if current_chars >= char_limit:
            chunk_text = "".join(current_lines)
            chunks.append((start_line, i, chunk_text))
            
            # Keep overlap lines
            overlap = current_lines[-overlap_lines:] if len(current_lines) > overlap_lines else current_lines
            start_line = i - len(overlap) + 1
            current_lines = overlap
            current_chars = sum(len(l) for l in overlap)
    
    # Add remaining lines
    if current_lines:
        end = start_line + len(current_lines) - 1
        chunks.append((start_line, end, "".join(current_lines)))
    
    return chunks

# ── Main functions ─────────────────────────────────────────────────────────

def build_index(repo_source: str, index_id: str, fast_mode: bool = False) -> IndexMeta:
    """Build FAISS index without progress tracking (backward compatibility)."""
    return build_index_with_progress(repo_source, index_id, fast_mode, None)


def build_index_with_progress(repo_source: str, index_id: str, fast_mode: bool = False, progress_callback=None):
    """Build FAISS index with progress tracking."""
    def update_progress(status, progress, message):
        if progress_callback:
            progress_callback(index_id, status, progress, message)
    
    temp_dir: str | None = None
    
    # 1. Create index directory
    update_progress("initializing", 5, "Creating index directory...")
    index_dir = Path(settings.index_dir) / index_id
    index_dir.mkdir(parents=True, exist_ok=True)
    
    # 2. Acquire repo
    if repo_source.startswith("http"):
        update_progress("cloning", 10, f"Cloning repository from {repo_source}...")
        temp_dir = tempfile.mkdtemp()
        print(f"[repo_agent] Cloning {repo_source} …")
        git.Repo.clone_from(repo_source, temp_dir, depth=1)
        repo_root = Path(temp_dir)
        repo_name = repo_source.rstrip("/").split("/")[-1].replace(".git", "")
    else:
        repo_root = Path(repo_source)
        repo_name = repo_root.name
    
    update_progress("processing", 20, "Processing files and creating chunks...")
    
    # 3. Walk and chunk
    print(f"[repo_agent] Processing files...")
    all_chunks = []
    chunk_id = 0
    files_indexed = 0
    
    # Fast mode: limit file types and size
    if fast_mode:
        print(f"[repo_agent] Fast mode enabled - processing key files only")
    
    # Get total files for progress calculation
    all_files = list(_walk_repo(repo_root))
    total_files = len(all_files)
    
    for i, fpath in enumerate(all_files):
        # Update progress every 10 files
        if i % 10 == 0:
            file_progress = 20 + int((i / total_files) * 30)  # 20-50% for file processing
            update_progress("processing", file_progress, f"Processing files... ({i}/{total_files})")
        
        raw = _read_file(fpath)
        if not raw or not raw.strip():
            continue
        
        # Fast mode: skip very large files and focus on key file types
        if fast_mode:
            if len(raw) > 50000:  # Skip files larger than 50KB
                continue
            ext = fpath.suffix.lower()
            if ext not in {'.js', '.jsx', '.ts', '.tsx', '.py', '.html', '.vue'}:
                continue
        
        rel = str(fpath.relative_to(repo_root))
        lang = _ext_to_language(fpath.suffix.lower())
        files_indexed += 1
        
        for start, end, text in _chunk_text(raw):
            all_chunks.append(ChunkRecord(
                chunk_id=chunk_id,
                file_path=rel,
                start_line=start,
                end_line=end,
                language=lang,
                text=text,
            ))
            chunk_id += 1
    
    print(f"[repo_agent] {files_indexed} files → {len(all_chunks)} chunks")
    update_progress("embedding", 55, f"Generating embeddings for {len(all_chunks)} chunks...")
    
    # 4. Generate embeddings with progress tracking
    print(f"[repo_agent] Generating embeddings...")
    embedder = _get_embedder()
    texts = [c.text for c in all_chunks]
    
    # Custom progress tracking for embeddings
    batch_size = 8 if fast_mode else 16
    total_batches = (len(texts) + batch_size - 1) // batch_size
    
    embeddings_list = []
    for i in range(0, len(texts), batch_size):
        batch_texts = texts[i:i + batch_size]
        batch_embeddings = embedder.encode(
            batch_texts,
            batch_size=batch_size,
            show_progress_bar=False,  # Disable internal progress bar
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        embeddings_list.append(batch_embeddings)
        
        # Update progress
        batch_num = (i // batch_size) + 1
        embedding_progress = 55 + int((batch_num / total_batches) * 35)  # 55-90% for embeddings
        update_progress("embedding", embedding_progress, f"Generating embeddings... ({batch_num}/{total_batches} batches)")
    
    # Combine all embeddings
    embeddings = np.vstack(embeddings_list).astype("float32")
    
    update_progress("indexing", 92, "Building FAISS index...")
    print(f"[repo_agent] Building FAISS index...")
    
    # 5. Build and save FAISS index
    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)
    faiss.write_index(index, str(index_dir / "index.faiss"))
    
    update_progress("saving", 96, "Saving chunks and metadata...")
    print(f"[repo_agent] Saving chunks...")
    
    # 6. Save chunks and metadata
    with open(index_dir / "chunks.pkl", "wb") as f:
        pickle.dump(all_chunks, f)
    
    meta = IndexMeta(
        index_id=index_id,
        repo_name=repo_name,
        total_chunks=len(all_chunks),
        files_indexed=files_indexed,
    )
    
    with open(index_dir / "meta.json", "w") as f:
        json.dump(asdict(meta), f, indent=2)
    
    # 7. Cleanup
    if temp_dir:
        shutil.rmtree(temp_dir, ignore_errors=True)
    
    print(f"[repo_agent] ✅ Index complete! Saved to {index_dir}")
    update_progress("completed", 100, f"✅ Indexing complete! {len(all_chunks)} chunks created.")
    
    # 8. Return meta
    return meta
    """Build FAISS index with sentence-transformers embeddings."""
    temp_dir: str | None = None
    
    # 1. Create index directory
    index_dir = Path(settings.index_dir) / index_id
    index_dir.mkdir(parents=True, exist_ok=True)
    
    # 2. Acquire repo
    if repo_source.startswith("http"):
        temp_dir = tempfile.mkdtemp()
        print(f"[repo_agent] Cloning {repo_source} …")
        git.Repo.clone_from(repo_source, temp_dir, depth=1)
        repo_root = Path(temp_dir)
        repo_name = repo_source.rstrip("/").split("/")[-1].replace(".git", "")
    else:
        repo_root = Path(repo_source)
        repo_name = repo_root.name
    
    # 3. Walk and chunk
    print(f"[repo_agent] Processing files...")
    all_chunks = []
    chunk_id = 0
    files_indexed = 0
    
    # Fast mode: limit file types and size
    if fast_mode:
        print(f"[repo_agent] Fast mode enabled - processing key files only")
    
    for fpath in _walk_repo(repo_root):
        raw = _read_file(fpath)
        if not raw or not raw.strip():
            continue
        
        # Fast mode: skip very large files and focus on key file types
        if fast_mode:
            if len(raw) > 50000:  # Skip files larger than 50KB
                continue
            ext = fpath.suffix.lower()
            if ext not in {'.js', '.jsx', '.ts', '.tsx', '.py', '.html', '.vue'}:
                continue
        
        rel = str(fpath.relative_to(repo_root))
        lang = _ext_to_language(fpath.suffix.lower())
        files_indexed += 1
        
        for start, end, text in _chunk_text(raw):
            all_chunks.append(ChunkRecord(
                chunk_id=chunk_id,
                file_path=rel,
                start_line=start,
                end_line=end,
                language=lang,
                text=text,
            ))
            chunk_id += 1
    
    print(f"[repo_agent] {files_indexed} files → {len(all_chunks)} chunks")
    
    # 4. Generate embeddings with optimized settings
    print(f"[repo_agent] Generating embeddings...")
    embedder = _get_embedder()
    texts = [c.text for c in all_chunks]
    
    # Use smaller batch size for faster processing and better memory usage
    batch_size = 8 if fast_mode else 16
    embeddings = embedder.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=True,
        normalize_embeddings=True,
        convert_to_numpy=True,  # Direct numpy conversion
    )
    embeddings = embeddings.astype("float32")  # Ensure float32
    
    print(f"[repo_agent] Building FAISS index...")
    # 5. Build and save FAISS index
    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)
    faiss.write_index(index, str(index_dir / "index.faiss"))
    
    print(f"[repo_agent] Saving chunks...")
    # 6. Save chunks and metadata
    with open(index_dir / "chunks.pkl", "wb") as f:
        pickle.dump(all_chunks, f)
    
    meta = IndexMeta(
        index_id=index_id,
        repo_name=repo_name,
        total_chunks=len(all_chunks),
        files_indexed=files_indexed,
    )
    
    with open(index_dir / "meta.json", "w") as f:
        json.dump(asdict(meta), f, indent=2)
    
    # 7. Cleanup
    if temp_dir:
        shutil.rmtree(temp_dir, ignore_errors=True)
    
    print(f"[repo_agent] ✅ Index complete! Saved to {index_dir}")
    
    # 8. Return meta
    return meta

def load_index(index_id: str) -> tuple[faiss.Index, list[ChunkRecord]]:
    """Load FAISS index and chunks from disk."""
    index_dir = Path(settings.index_dir) / index_id
    if not index_dir.exists():
        raise FileNotFoundError(f"No index found for '{index_id}'")
    
    faiss_index = faiss.read_index(str(index_dir / "index.faiss"))
    
    with open(index_dir / "chunks.pkl", "rb") as f:
        chunks = pickle.load(f)
    
    return faiss_index, chunks

def search(query: str, index_id: str, top_k: int = None) -> list[ChunkRecord]:
    """Search using FAISS semantic similarity."""
    if top_k is None:
        top_k = settings.top_k
    
    # 1. Load index and chunks
    faiss_index, chunks = load_index(index_id)
    
    # 2. Encode query
    embedder = _get_embedder()
    q_vec = embedder.encode([query], normalize_embeddings=True)
    q_vec = np.array(q_vec, dtype="float32")
    
    # 3. Search
    scores, ids = faiss_index.search(q_vec, top_k)
    
    # 4. Build results
    results = []
    for score, idx in zip(scores[0], ids[0]):
        if idx == -1:
            continue
        results.append(chunks[idx])
    
    return results

def list_indexes() -> list[dict]:
    """List all indexed repositories."""
    base = Path(settings.index_dir)
    if not base.exists():
        return []
    
    out = []
    for d in base.iterdir():
        if not d.is_dir():
            continue
        meta_path = d / "meta.json"
        if meta_path.exists():
            try:
                out.append(json.loads(meta_path.read_text()))
            except Exception:
                continue
    
    return out