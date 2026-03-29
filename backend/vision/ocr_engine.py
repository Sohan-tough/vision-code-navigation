"""
vision/ocr_engine.py
────────────────────
Processes a camera frame and returns grouped UI components instead of raw word boxes.

Uses Tesseract OCR with intelligent post-processing to merge words into clean UI components:
- Buttons, inputs, headings, navigation links, labels, and text blocks
- Component-type classification based on text content and visual properties
- Smart grouping by text lines and proximity
"""

from __future__ import annotations

import base64
import io
import math
from dataclasses import dataclass
from typing import Literal
import re

import cv2
import numpy as np
from PIL import Image
import pytesseract

from config import settings

# ── Data models ────────────────────────────────────────────────────────────

@dataclass
class UIComponent:
    id: str
    type: str           # BUTTON, INPUT, HEADING, NAV_LINK, LABEL, TEXT
    text: str
    x: float           # normalised [0, 1] – centre
    y: float
    width: float       # normalised
    height: float
    confidence: float
    word_count: int

@dataclass
class FrameAnalysis:
    components: list[UIComponent]
    page_title: str
    all_text: str
    raw_word_count: int
    component_count: int
    width: int
    height: int

# ── Smart component grouping ───────────────────────────────────────────────

def group_into_components(ocr_data: dict, frame_width: int, frame_height: int) -> list[UIComponent]:
    """
    Convert raw Tesseract word-level output into clean UI components.
    
    Steps:
    1. Filter raw words (confidence, length)
    2. Group words by text lines using Tesseract's line_num
    3. Classify each line as component type
    4. Proximity merge for multi-line components
    5. Final filter and normalize
    """
    
    # ── STEP 1: Filter raw Tesseract words ─────────────────────────────────
    raw_words = []
    n = len(ocr_data["text"])
    
    for i in range(n):
        text = ocr_data["text"][i].strip()
        conf = int(ocr_data["conf"][i])
        left = ocr_data["left"][i]
        top = ocr_data["top"][i]
        width = ocr_data["width"][i]
        height = ocr_data["height"][i]
        
        # Filter criteria
        if (conf >= 45 and 
            len(text) >= 2 and 
            width > 0 and height > 0):
            
            raw_words.append({
                'text': text,
                'conf': conf,
                'left': left,
                'top': top,
                'width': width,
                'height': height,
                'block_num': ocr_data["block_num"][i],
                'par_num': ocr_data["par_num"][i],
                'line_num': ocr_data["line_num"][i],
                'word_num': ocr_data["word_num"][i]
            })
    
    if not raw_words:
        return []
    
    # ── STEP 2: Line grouping (merge same-line words) ──────────────────────
    line_groups = {}
    
    for word in raw_words:
        # Group by (block_num, par_num, line_num) tuple
        line_key = (word['block_num'], word['par_num'], word['line_num'])
        
        if line_key not in line_groups:
            line_groups[line_key] = []
        line_groups[line_key].append(word)
    
    # Merge words within each line
    merged_lines = []
    
    for line_key, words in line_groups.items():
        if not words:
            continue
            
        # Sort words by horizontal position
        words.sort(key=lambda w: w['left'])
        
        # Merge text
        merged_text = ' '.join(w['text'] for w in words)
        
        # Calculate merged bounding box
        min_left = min(w['left'] for w in words)
        min_top = min(w['top'] for w in words)
        max_right = max(w['left'] + w['width'] for w in words)
        max_bottom = max(w['top'] + w['height'] for w in words)
        
        merged_width = max_right - min_left
        merged_height = max_bottom - min_top
        
        # Average confidence
        avg_conf = sum(w['conf'] for w in words) / len(words)
        
        merged_lines.append({
            'text': merged_text,
            'left': min_left,
            'top': min_top,
            'width': merged_width,
            'height': merged_height,
            'confidence': avg_conf,
            'word_count': len(words)
        })
    
    # ── STEP 3: Classify each line as component type ───────────────────────
    components = []
    
    for i, line in enumerate(merged_lines):
        component_type = classify_component_type(line, frame_width, frame_height)
        
        components.append({
            'id': f'comp_{i}',
            'type': component_type,
            'text': line['text'],
            'left': line['left'],
            'top': line['top'],
            'width': line['width'],
            'height': line['height'],
            'confidence': line['confidence'],
            'word_count': line['word_count']
        })
    
    # ── STEP 4: Proximity merge (optional second pass) ─────────────────────
    components = proximity_merge_components(components)
    
    # ── STEP 5: Final filter and normalise ─────────────────────────────────
    components = final_filter_and_normalize(components, frame_width, frame_height)
    
    return components

def classify_component_type(line: dict, frame_width: int, frame_height: int) -> str:
    """Classify a merged text line as a UI component type."""
    
    text = line['text'].lower().strip()
    height_px = line['height']
    width_px = line['width']
    y_center = line['top'] + line['height'] / 2
    y_ratio = y_center / frame_height
    
    # BUTTON patterns
    button_keywords = {
        'submit', 'login', 'sign in', 'sign up', 'register', 'get started',
        'start', 'continue', 'next', 'back', 'cancel', 'confirm', 'ok',
        'save', 'delete', 'upload', 'download', 'search', 'send', 'apply',
        'watch demo', 'free trial', 'try', 'buy', 'shop', 'learn more',
        'index repository', 'refresh ocr', 'connect', 'create', 'add',
        'remove', 'edit', 'update', 'view', 'open', 'close'
    }
    
    if (any(keyword in text for keyword in button_keywords) or
        (len(text) <= 30 and height_px >= 28) or
        (80 <= width_px <= 400 and height_px >= 24)):
        return 'BUTTON'
    
    # INPUT patterns
    input_keywords = {
        'email', 'password', 'username', 'search', 'phone', 'name',
        'enter', 'type', 'write', 'github.com', 'http', 'url', 'id',
        'address', 'message', 'comment', 'description'
    }
    
    if (any(keyword in text for keyword in input_keywords) or
        (20 <= height_px <= 50 and width_px > 150)):
        return 'INPUT'
    
    # HEADING patterns
    if (height_px >= 35 or
        (text.isupper() or text.istitle()) and len(text) < 60 or
        (len(text) < 40 and y_ratio < 0.25)):  # Top 25% of frame
        return 'HEADING'
    
    # NAV_LINK patterns (top 18% of frame)
    if y_ratio < 0.18 and len(text) < 25:
        return 'NAV_LINK'
    
    # LABEL patterns
    if len(text) < 40 and height_px < 22:
        return 'LABEL'
    
    # Everything else is TEXT
    return 'TEXT'

def proximity_merge_components(components: list) -> list:
    """Merge components that are close together and of compatible types."""
    
    if len(components) <= 1:
        return components
    
    # Sort by vertical position
    components.sort(key=lambda c: c['top'])
    
    merged = []
    i = 0
    
    while i < len(components):
        current = components[i]
        
        # Look for components to merge with current
        merge_candidates = [current]
        j = i + 1
        
        while j < len(components):
            next_comp = components[j]
            
            # Check if they should be merged
            vertical_gap = next_comp['top'] - (current['top'] + current['height'])
            horizontal_alignment = abs(current['left'] - next_comp['left'])
            
            # Merge conditions
            should_merge = (
                vertical_gap < 8 and  # Close vertically
                horizontal_alignment < 15 and  # Similar horizontal alignment
                current['type'] == next_comp['type'] and  # Same type
                current['type'] in ['LABEL', 'TEXT']  # Only merge labels and text
            )
            
            if should_merge:
                merge_candidates.append(next_comp)
                j += 1
            else:
                break
        
        # Merge the candidates
        if len(merge_candidates) > 1:
            merged_component = merge_component_group(merge_candidates)
            merged.append(merged_component)
        else:
            merged.append(current)
        
        i += len(merge_candidates)
    
    return merged

def merge_component_group(components: list) -> dict:
    """Merge a group of components into a single component."""
    
    # Merge text
    merged_text = ' '.join(c['text'] for c in components)
    
    # Calculate merged bounding box
    min_left = min(c['left'] for c in components)
    min_top = min(c['top'] for c in components)
    max_right = max(c['left'] + c['width'] for c in components)
    max_bottom = max(c['top'] + c['height'] for c in components)
    
    # Average confidence
    avg_conf = sum(c['confidence'] for c in components) / len(components)
    
    # Sum word count
    total_words = sum(c['word_count'] for c in components)
    
    return {
        'id': components[0]['id'],  # Keep first ID
        'type': components[0]['type'],  # Keep first type
        'text': merged_text,
        'left': min_left,
        'top': min_top,
        'width': max_right - min_left,
        'height': max_bottom - min_top,
        'confidence': avg_conf,
        'word_count': total_words
    }

def final_filter_and_normalize(components: list, frame_width: int, frame_height: int) -> list[UIComponent]:
    """Apply final filters and normalize coordinates."""
    
    filtered = []
    
    for comp in components:
        # Filter criteria
        if (len(comp['text'].strip()) >= 2 and
            comp['confidence'] >= 50 and
            comp['width'] / frame_width <= 0.95):  # Not full-width noise
            
            # Normalize coordinates to [0, 1]
            normalized = UIComponent(
                id=comp['id'],
                type=comp['type'],
                text=comp['text'].strip(),
                x=(comp['left'] + comp['width'] / 2) / frame_width,  # Center X
                y=(comp['top'] + comp['height'] / 2) / frame_height,  # Center Y
                width=comp['width'] / frame_width,
                height=comp['height'] / frame_height,
                confidence=round(comp['confidence'], 1),
                word_count=comp['word_count']
            )
            
            filtered.append(normalized)
    
    # Sort by confidence descending and keep top 12
    filtered.sort(key=lambda c: c.confidence, reverse=True)
    return filtered[:12]

# ── Main OCR function ──────────────────────────────────────────────────────

def analyse_frame(image_data: str | bytes) -> FrameAnalysis:
    """
    Full frame analysis: decode → preprocess → OCR → group into components.
    """
    img = decode_image(image_data)
    img = _preprocess(img)
    h, w = img.shape[:2]

    # Run Tesseract OCR
    ocr_data = pytesseract.image_to_data(
        img, output_type=pytesseract.Output.DICT, lang="eng"
    )
    
    # Group into UI components
    components = group_into_components(ocr_data, w, h)
    
    # Generate page title and all text
    page_title = _infer_page_title(components)
    all_text = " | ".join(c.text for c in components if c.confidence > 50)
    
    raw_word_count = len([t for t in ocr_data["text"] if t.strip()])
    
    return FrameAnalysis(
        components=components,
        page_title=page_title,
        all_text=all_text,
        raw_word_count=raw_word_count,
        component_count=len(components),
        width=w,
        height=h,
    )

# ── Helper functions ───────────────────────────────────────────────────────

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

def _preprocess(img_rgb: np.ndarray) -> np.ndarray:
    """
    Light preprocessing to improve OCR accuracy on phone camera captures.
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

def _infer_page_title(components: list[UIComponent]) -> str:
    """
    Heuristic: find the best candidate for page title.
    """
    if not components:
        return ""
    
    # Look for headings first
    headings = [c for c in components if c.type == 'HEADING']
    if headings:
        # Return the topmost, highest confidence heading
        best_heading = min(headings, key=lambda c: (c.y, -c.confidence))
        return best_heading.text
    
    # Fallback to highest confidence component
    best_component = max(components, key=lambda c: c.confidence * len(c.text))
    return best_component.text

def build_contextual_query(
    analysis: FrameAnalysis,
    tap_x: float,
    tap_y: float,
    radius: float = 0.12,
) -> str:
    """
    Build contextual query from tapped component and nearby components.
    """
    if not analysis.components:
        return f"UI element at position ({tap_x:.2f}, {tap_y:.2f})"

    # Find the tapped component
    def dist(c: UIComponent) -> float:
        return math.hypot(c.x - tap_x, c.y - tap_y)

    sorted_by_dist = sorted(analysis.components, key=dist)
    tapped = sorted_by_dist[0]
    tapped_text = tapped.text

    # Find nearby components
    nearby = [
        c.text for c in analysis.components
        if c is not tapped and dist(c) <= radius and c.confidence > 50
    ]

    # Build query
    parts = [f"{tapped.type.lower()} {tapped_text}"]
    if analysis.page_title and analysis.page_title != tapped_text:
        parts.append(f"on {analysis.page_title} page")
    if nearby:
        parts.append("near " + " ".join(nearby[:3]))

    return " ".join(parts)

def get_tap_component(analysis: FrameAnalysis, tap_x: float, tap_y: float) -> UIComponent | None:
    """Return the UIComponent closest to the tap point, or None if no components."""
    if not analysis.components:
        return None
    return min(analysis.components, key=lambda c: math.hypot(c.x - tap_x, c.y - tap_y))
