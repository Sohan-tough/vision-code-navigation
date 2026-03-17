"""
vision/ocr_engine.py
────────────────────
Processes a camera frame (JPEG/PNG bytes or base-64 string) and returns:

  • A list of detected text regions (bounding box + text + confidence).
  • A context string describing the page (title, nearby labels).
  • A tap-aware contextual query given (x, y) normalised coordinates [0-1].

Supports two OCR backends:
  - easyocr  (default, GPU-optional, no binary deps)
  - tesseract (requires pytesseract + Tesseract binary)

The module is intentionally backend-agnostic: swap _run_easyocr for any other
OCR provider without touching the API layer.
"""

from __future__ import annotations

import base64
import io
import math
from dataclasses import dataclass
from typing import Literal

import cv2
import numpy as np
from PIL import Image

from config import settings

# ── Data models ────────────────────────────────────────────────────────────

@dataclass
class TextRegion:
    text: str
    confidence: float
    x: float          # normalised [0, 1]  – centre
    y: float
    width: float      # normalised
    height: float
    raw_box: list     # [[x1,y1],[x2,y2],[x3,y3],[x4,y4]]


@dataclass
class FrameAnalysis:
    regions: list[TextRegion]
    page_title: str           # best guess at the page/screen title
    all_text: str             # full concatenated OCR dump
    width: int
    height: int


# ── Backend lazy-loaders ───────────────────────────────────────────────────

_easy_reader = None


def _get_easy_reader():
    global _easy_reader
    if _easy_reader is None:
        import easyocr
        _easy_reader = easyocr.Reader(["en"], gpu=False, verbose=False)
    return _easy_reader


# ── Core OCR ──────────────────────────────────────────────────────────────

def _run_easyocr(img_rgb: np.ndarray) -> list[TextRegion]:
    reader = _get_easy_reader()
    results = reader.readtext(img_rgb)
    h, w = img_rgb.shape[:2]
    regions: list[TextRegion] = []
    for box, text, conf in results:
        # box = [[x1,y1],[x2,y2],[x3,y3],[x4,y4]]
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        cx = (min(xs) + max(xs)) / 2 / w
        cy = (min(ys) + max(ys)) / 2 / h
        bw = (max(xs) - min(xs)) / w
        bh = (max(ys) - min(ys)) / h
        regions.append(TextRegion(
            text=text.strip(),
            confidence=float(conf),
            x=cx, y=cy,
            width=bw, height=bh,
            raw_box=box,
        ))
    return regions


def _run_tesseract(img_rgb: np.ndarray) -> list[TextRegion]:
    import pytesseract
    h, w = img_rgb.shape[:2]
    data = pytesseract.image_to_data(
        img_rgb, output_type=pytesseract.Output.DICT, lang="eng"
    )
    regions: list[TextRegion] = []
    n = len(data["text"])
    for i in range(n):
        text = data["text"][i].strip()
        conf = int(data["conf"][i])
        if not text or conf < 30:
            continue
        x0, y0 = data["left"][i], data["top"][i]
        bw, bh = data["width"][i], data["height"][i]
        cx = (x0 + bw / 2) / w
        cy = (y0 + bh / 2) / h
        regions.append(TextRegion(
            text=text,
            confidence=conf / 100,
            x=cx, y=cy,
            width=bw / w,
            height=bh / h,
            raw_box=[[x0, y0], [x0 + bw, y0], [x0 + bw, y0 + bh], [x0, y0 + bh]],
        ))
    return regions


def _run_ocr(img_rgb: np.ndarray) -> list[TextRegion]:
    backend: str = settings.ocr_backend.lower()
    if backend == "tesseract":
        return _run_tesseract(img_rgb)
    return _run_easyocr(img_rgb)


# ── Image pre-processing ───────────────────────────────────────────────────

def _preprocess(img_rgb: np.ndarray) -> np.ndarray:
    """
    Light preprocessing to improve OCR accuracy on phone camera captures:
      - Resize to a fixed width if too large
      - Mild sharpening
    """
    h, w = img_rgb.shape[:2]
    target_w = 1280
    if w > target_w:
        scale = target_w / w
        img_rgb = cv2.resize(img_rgb, (target_w, int(h * scale)), interpolation=cv2.INTER_AREA)

    # Mild unsharp mask
    blurred = cv2.GaussianBlur(img_rgb, (0, 0), 3)
    img_rgb = cv2.addWeighted(img_rgb, 1.5, blurred, -0.5, 0)
    return img_rgb


# ── Page-title heuristic ───────────────────────────────────────────────────

def _infer_page_title(regions: list[TextRegion]) -> str:
    """
    Heuristic: the topmost, longest, high-confidence text is likely the page title.
    Weighted score = confidence * length / (1 + normalised_y).
    """
    if not regions:
        return ""
    scored = sorted(
        regions,
        key=lambda r: (r.confidence * len(r.text)) / (1 + r.y * 3),
        reverse=True,
    )
    return scored[0].text if scored else ""


# ── Public API ─────────────────────────────────────────────────────────────

def decode_image(data: str | bytes) -> np.ndarray:
    """
    Accept:
      - raw bytes (JPEG/PNG)
      - base-64 encoded string (with or without data: URI prefix)
    Returns an RGB numpy array.
    """
    if isinstance(data, str):
        # Strip data URI prefix if present
        if "," in data:
            data = data.split(",", 1)[1]
        raw_bytes = base64.b64decode(data)
    else:
        raw_bytes = data

    pil_img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    return np.array(pil_img)


def analyse_frame(image_data: str | bytes) -> FrameAnalysis:
    """
    Full frame analysis: decode → preprocess → OCR → infer title.
    """
    img = decode_image(image_data)
    img = _preprocess(img)
    h, w = img.shape[:2]

    regions = _run_ocr(img)
    page_title = _infer_page_title(regions)
    all_text = " | ".join(r.text for r in regions if r.confidence > 0.4)

    return FrameAnalysis(
        regions=regions,
        page_title=page_title,
        all_text=all_text,
        width=w,
        height=h,
    )


def build_contextual_query(
    analysis: FrameAnalysis,
    tap_x: float,
    tap_y: float,
    radius: float = 0.12,
) -> str:
    """
    Given a tap position (normalised 0-1), find the tapped element and nearby
    labels, then construct a rich natural-language search query.

    Parameters
    ──────────
    analysis : FrameAnalysis from analyse_frame()
    tap_x    : normalised horizontal tap position [0, 1]
    tap_y    : normalised vertical tap position   [0, 1]
    radius   : how far (in normalised units) to look for "nearby" text

    Returns a string like:
      "Submit button on Login page near username password fields"
    """
    if not analysis.regions:
        return f"UI element at position ({tap_x:.2f}, {tap_y:.2f})"

    # ── Find the tapped region ─────────────────────────────────────────
    def dist(r: TextRegion) -> float:
        return math.hypot(r.x - tap_x, r.y - tap_y)

    sorted_by_dist = sorted(analysis.regions, key=dist)
    tapped = sorted_by_dist[0]
    tapped_text = tapped.text

    # ── Find nearby labels ─────────────────────────────────────────────
    nearby = [
        r.text for r in analysis.regions
        if r is not tapped and dist(r) <= radius and r.confidence > 0.4
    ]

    # ── Build query ────────────────────────────────────────────────────
    parts = [tapped_text]
    if analysis.page_title and analysis.page_title != tapped_text:
        parts.append(f"on {analysis.page_title} page")
    if nearby:
        parts.append("near " + " ".join(nearby[:5]))

    return " ".join(parts)


def get_tap_region(analysis: FrameAnalysis, tap_x: float, tap_y: float) -> TextRegion | None:
    """Return the TextRegion closest to the tap point, or None if no regions."""
    if not analysis.regions:
        return None
    return min(analysis.regions, key=lambda r: math.hypot(r.x - tap_x, r.y - tap_y))
