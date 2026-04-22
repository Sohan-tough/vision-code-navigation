"""
agents/llm_agent.py
────────────────────
Takes retrieved code chunks + the vision-derived query and asks an LLM to:
  • Identify the most likely file / line range for the tapped UI element.
  • Explain what the code does in plain English.
  • Return a structured JSON response.

Works with OpenAI-compatible APIs (GPT-4o, GPT-4-turbo, local Ollama, etc.).
Falls back gracefully when no API key is set (returns a stub for development).
"""

from __future__ import annotations

import json
import os
import textwrap
from dataclasses import dataclass
from typing import Any

from config import settings
from agents.repo_agent import ChunkRecord

# Debug function to check API key loading
def debug_api_key():
    """Debug function to check if API key is loaded correctly"""
    key = settings.openai_api_key
    if key:
        print(f"[llm_agent] API key loaded: {key[:10]}...{key[-4:]} (length: {len(key)})")
        return True
    else:
        print("[llm_agent] No API key found in settings")
        return False

# ── Response model ─────────────────────────────────────────────────────────

@dataclass
class CodeExplanation:
    file_path: str
    start_line: int
    end_line: int
    language: str
    snippet: str
    explanation: str
    confidence: str          # "high" | "medium" | "low"
    related_files: list[str]
    raw_chunks_used: int


# ── Prompt construction ────────────────────────────────────────────────────

SYSTEM_PROMPT = textwrap.dedent("""
You are an expert code analyst embedded in a Vision-Driven Code Navigation System.

A developer pointed their phone camera at a running web application, tapped on a
UI element, and the system extracted:
  1. OCR text visible on the screen (nearby labels, page title, button text).
  2. The most semantically similar code chunks retrieved from the repository.

Your job is to identify EXACTLY where the tapped UI element lives in the source code
and explain what it does.

RESPONSE FORMAT – return ONLY valid JSON, no markdown fences:
{
  "file_path": "relative/path/to/file.ext",
  "start_line": <integer>,
  "end_line": <integer>,
  "language": "javascript",
  "snippet": "<the most relevant lines of code>",
  "explanation": "<plain-English explanation of what this element/code does>",
  "confidence": "high|medium|low",
  "related_files": ["other/file.ext"],
  "reasoning": "<brief internal chain-of-thought>"
}

Rules:
- Base your answer only on the retrieved chunks provided; do not hallucinate file names.
- If multiple chunks point to the same element, merge them and cite the broader range.
- `confidence` reflects how certain you are given the available evidence.
- `explanation` should be 2-4 sentences, developer-friendly, and concrete.
""").strip()


def _build_user_message(query: str, chunks: list[ChunkRecord]) -> str:
    chunks_text = "\n\n".join(
        f"--- Chunk {i+1} | File: {c.file_path} | Lines {c.start_line}-{c.end_line} "
        f"| Language: {c.language} ---\n{c.text}"
        for i, c in enumerate(chunks)
    )
    return textwrap.dedent(f"""
VISION QUERY (what the developer tapped):
{query}

RETRIEVED CODE CHUNKS (top semantic matches from the repository):
{chunks_text}

Based on the query and the code chunks above, identify the exact location of the
tapped UI element and explain the code. Return JSON only.
""").strip()


# ── LLM call ──────────────────────────────────────────────────────────────

def explain_code(query: str, chunks: list[ChunkRecord]) -> CodeExplanation:
    """
    Main entry point called by the API.
    Falls back to a stub response if no API key is configured (useful for demos).
    """
    # Debug: Check if API key is loaded
    debug_api_key()
    
    if not settings.openai_api_key:
        return _stub_response(query, chunks)

    from openai import OpenAI
    # Define client OUTSIDE try block so it is accessible
    # in except block for fallback model call
    client = OpenAI(
        base_url="https://api.groq.com/openai/v1",
        api_key=settings.openai_api_key
    )

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _build_user_message(query, chunks)},
            ],
            temperature=0.1,
            max_tokens=1024,
            response_format={"type": "json_object"},
        )

        raw = response.choices[0].message.content or "{}"
        data: dict[str, Any] = json.loads(raw)
        return _parse_response(data, chunks)

    except Exception as exc:
        error_msg = str(exc).lower()
        if "rate limit" in error_msg or "quota" in error_msg:
            print(f"[llm_agent] Rate limit hit, trying fallback: {exc}")
            try:
                # client is now accessible here (defined outside try)
                response = client.chat.completions.create(
                    model="llama-3.1-8b-instant",
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": _build_user_message(query, chunks)},
                    ],
                    temperature=0.1,
                    max_tokens=512,
                    response_format={"type": "json_object"},
                )
                raw = response.choices[0].message.content or "{}"
                data: dict[str, Any] = json.loads(raw)
                return _parse_response(data, chunks)
            except Exception as fallback_exc:
                print(f"[llm_agent] Fallback failed: {fallback_exc}")
                return _stub_response(query, chunks, error=f"Rate limit exceeded. Try again later.")
        
        print(f"[llm_agent] LLM call failed: {exc}")
        return _stub_response(query, chunks, error=str(exc))


# ── Helpers ────────────────────────────────────────────────────────────────

def _parse_response(data: dict, chunks: list[ChunkRecord]) -> CodeExplanation:
    best_chunk = chunks[0] if chunks else None
    return CodeExplanation(
        file_path=data.get("file_path", best_chunk.file_path if best_chunk else "unknown"),
        start_line=data.get("start_line", best_chunk.start_line if best_chunk else 0),
        end_line=data.get("end_line", best_chunk.end_line if best_chunk else 0),
        language=data.get("language", best_chunk.language if best_chunk else "text"),
        snippet=data.get("snippet", best_chunk.text[:500] if best_chunk else ""),
        explanation=data.get("explanation", "No explanation returned."),
        confidence=data.get("confidence", "low"),
        related_files=data.get("related_files", []),
        raw_chunks_used=len(chunks),
    )


def _stub_response(
    query: str,
    chunks: list[ChunkRecord],
    error: str | None = None,
) -> CodeExplanation:
    """Used when no API key is set or LLM call fails."""
    best = chunks[0] if chunks else None
    explanation = (
        f"[STUB – no OpenAI key set] Best semantic match for '{query}' "
        f"is in {best.file_path} lines {best.start_line}-{best.end_line}."
        if best else "No code chunks retrieved."
    )
    if error:
        explanation += f" LLM error: {error}"
    return CodeExplanation(
        file_path=best.file_path if best else "unknown",
        start_line=best.start_line if best else 0,
        end_line=best.end_line if best else 0,
        language=best.language if best else "text",
        snippet=best.text[:500] if best else "",
        explanation=explanation,
        confidence="low",
        related_files=[c.file_path for c in chunks[1:4]],
        raw_chunks_used=len(chunks),
    )
