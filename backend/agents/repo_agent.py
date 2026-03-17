"""
agents/repo_agent.py
────────────────────
Handles everything related to a source-code repository:

  1. Clone (GitHub URL) or accept an uploaded folder path.
  2. Walk the tree and read supported source files.
  3. Split each file into overlapping token chunks.
  4. Generate embeddings with sentence-transformers.
  5. Store chunks + embeddings in a FAISS flat index.
  6. Persist the index and metadata to disk so the API can reload it.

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
import re
import shutil
import tempfile
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Generator

import faiss
import git
import numpy as np
from sentence_transformers import SentenceTransformer

from config import settings

# ── Supported file extensions ──────────────────────────────────────────────
SUPPORTED_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".htm",
    ".css", ".scss", ".less", ".vue", ".svelte",
    ".java", ".kt", ".go", ".rb", ".php", ".cs", ".cpp",
    ".c", ".h", ".rs", ".swift",
    ".json", ".yaml", ".yml", ".toml", ".md",
}

# Directories to always skip
SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv",
    "dist", "build", ".next", ".nuxt", "coverage",
}

_embedder: SentenceTransformer | None = None


def _get_embedder() -> SentenceTransformer:
    global _embedder
    if _embedder is None:
        _embedder = SentenceTransformer(settings.embedding_model)
    return _embedder


# ── Data model ─────────────────────────────────────────────────────────────

@dataclass
class ChunkRecord:
    """One indexable unit of source code."""
    chunk_id: int
    file_path: str        # relative to repo root
    start_line: int
    end_line: int
    language: str
    text: str             # raw source text of this chunk

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class IndexMeta:
    index_id: str
    repo_name: str
    total_chunks: int
    files_indexed: int


# ── Helpers ────────────────────────────────────────────────────────────────

def _ext_to_language(ext: str) -> str:
    mapping = {
        ".py": "python", ".js": "javascript", ".jsx": "jsx",
        ".ts": "typescript", ".tsx": "tsx", ".html": "html",
        ".htm": "html", ".css": "css", ".scss": "scss",
        ".less": "less", ".vue": "vue", ".svelte": "svelte",
        ".java": "java", ".kt": "kotlin", ".go": "go",
        ".rb": "ruby", ".php": "php", ".cs": "csharp",
        ".cpp": "cpp", ".c": "c", ".h": "c",
        ".rs": "rust", ".swift": "swift",
        ".json": "json", ".yaml": "yaml", ".yml": "yaml",
        ".toml": "toml", ".md": "markdown",
    }
    return mapping.get(ext, "text")


def _walk_repo(repo_root: Path) -> Generator[Path, None, None]:
    """Yield all indexable files under repo_root."""
    for dirpath, dirnames, filenames in os.walk(repo_root):
        # Prune skip directories in-place
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            fpath = Path(dirpath) / fname
            if fpath.suffix.lower() in SUPPORTED_EXTENSIONS:
                yield fpath


def _read_file(fpath: Path) -> str | None:
    """Try to read a file as UTF-8, fall back to latin-1."""
    try:
        return fpath.read_text(encoding="utf-8")
    except Exception:
        try:
            return fpath.read_text(encoding="latin-1")
        except Exception:
            return None


def _chunk_text(
    text: str,
    chunk_size: int = settings.chunk_size,
    overlap: int = 50,
) -> list[tuple[int, int, str]]:
    """
    Split text into (start_line, end_line, chunk_text) tuples.
    Splitting is line-based with a token-count heuristic (1 token ≈ 4 chars).
    """
    lines = text.splitlines(keepends=True)
    chunks: list[tuple[int, int, str]] = []
    char_limit = chunk_size * 4  # rough conversion

    current_lines: list[str] = []
    current_chars = 0
    start_line = 1

    for i, line in enumerate(lines, start=1):
        current_lines.append(line)
        current_chars += len(line)

        if current_chars >= char_limit:
            chunk_text = "".join(current_lines)
            end_line = i
            chunks.append((start_line, end_line, chunk_text))

            # Overlap: keep last `overlap` lines
            overlap_lines = current_lines[-overlap:] if overlap else []
            start_line = end_line - len(overlap_lines) + 1
            current_lines = overlap_lines
            current_chars = sum(len(l) for l in overlap_lines)

    # Flush remainder
    if current_lines:
        chunks.append((start_line, start_line + len(current_lines) - 1, "".join(current_lines)))

    return chunks


# ── Index build ────────────────────────────────────────────────────────────

def build_index(repo_source: str, index_id: str) -> IndexMeta:
    """
    Parameters
    ──────────
    repo_source : GitHub URL  OR  absolute path to an already-cloned folder
    index_id    : unique string key for this project
    """
    index_dir = Path(settings.index_dir) / index_id
    index_dir.mkdir(parents=True, exist_ok=True)

    temp_dir: str | None = None

    # ── 1. Acquire repository ──────────────────────────────────────────
    if repo_source.startswith("http"):
        temp_dir = tempfile.mkdtemp()
        print(f"[repo_agent] Cloning {repo_source} …")
        git.Repo.clone_from(repo_source, temp_dir, depth=1)
        repo_root = Path(temp_dir)
        repo_name = repo_source.rstrip("/").split("/")[-1].replace(".git", "")
    else:
        repo_root = Path(repo_source)
        repo_name = repo_root.name

    # ── 2. Walk & chunk ────────────────────────────────────────────────
    all_chunks: list[ChunkRecord] = []
    files_indexed = 0
    chunk_id = 0

    for fpath in _walk_repo(repo_root):
        raw = _read_file(fpath)
        if not raw or not raw.strip():
            continue
        rel_path = str(fpath.relative_to(repo_root))
        lang = _ext_to_language(fpath.suffix.lower())
        files_indexed += 1

        for start, end, chunk_text in _chunk_text(raw):
            all_chunks.append(ChunkRecord(
                chunk_id=chunk_id,
                file_path=rel_path,
                start_line=start,
                end_line=end,
                language=lang,
                text=chunk_text,
            ))
            chunk_id += 1

    print(f"[repo_agent] {files_indexed} files → {len(all_chunks)} chunks")

    # ── 3. Embed ───────────────────────────────────────────────────────
    embedder = _get_embedder()
    texts = [c.text for c in all_chunks]
    print("[repo_agent] Generating embeddings …")
    embeddings = embedder.encode(texts, batch_size=64, show_progress_bar=True,
                                 normalize_embeddings=True)
    embeddings = np.array(embeddings, dtype="float32")

    # ── 4. FAISS index ─────────────────────────────────────────────────
    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)   # Inner-product on L2-normalised vecs = cosine
    index.add(embeddings)

    # ── 5. Persist ─────────────────────────────────────────────────────
    faiss.write_index(index, str(index_dir / "index.faiss"))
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

    # Cleanup temp clone
    if temp_dir:
        shutil.rmtree(temp_dir, ignore_errors=True)

    print(f"[repo_agent] Index saved → {index_dir}")
    return meta


# ── Index load & search ────────────────────────────────────────────────────

def load_index(index_id: str) -> tuple[faiss.Index, list[ChunkRecord]]:
    index_dir = Path(settings.index_dir) / index_id
    if not index_dir.exists():
        raise FileNotFoundError(f"No index found for '{index_id}'")
    faiss_index = faiss.read_index(str(index_dir / "index.faiss"))
    with open(index_dir / "chunks.pkl", "rb") as f:
        chunks: list[ChunkRecord] = pickle.load(f)
    return faiss_index, chunks


def search(query: str, index_id: str, top_k: int = settings.top_k) -> list[ChunkRecord]:
    """
    Embed `query`, search FAISS, return the top-k ChunkRecords.
    """
    faiss_index, chunks = load_index(index_id)
    embedder = _get_embedder()
    q_vec = embedder.encode([query], normalize_embeddings=True)
    q_vec = np.array(q_vec, dtype="float32")

    scores, ids = faiss_index.search(q_vec, top_k)
    results: list[ChunkRecord] = []
    for score, idx in zip(scores[0], ids[0]):
        if idx == -1:
            continue
        chunk = chunks[idx]
        results.append(chunk)
    return results


def list_indexes() -> list[dict]:
    base = Path(settings.index_dir)
    if not base.exists():
        return []
    out = []
    for d in base.iterdir():
        meta_path = d / "meta.json"
        if meta_path.exists():
            out.append(json.loads(meta_path.read_text()))
    return out
