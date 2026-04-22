"""
vision/ocr_engine.py
────────────────────
New ROI-based OCR pipeline for Vision Code Navigation.

User draws a rectangle on a captured photo, backend runs dual Tesseract OCR:
- Tight crop: exactly what user selected
- Expanded crop: selection + 100px padding for context
- Combines both texts into rich query string
"""

from __future__ import annotations

import base64
import io
import cv2
import numpy as np
import pytesseract
from PIL import Image


def decode_image(image_data: str | bytes) -> np.ndarray:
    """
    Accept base64 string with or without data URI prefix.
    Returns RGB numpy array.
    """
    if isinstance(image_data, str):
        # Strip data URI prefix if present
        if "," in image_data:
            image_data = image_data.split(",", 1)[1]
        raw_bytes = base64.b64decode(image_data)
    else:
        raw_bytes = image_data

    pil_img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    return np.array(pil_img)


def extract_roi(image: np.ndarray, box_x: float, box_y: float, box_width: float, box_height: float) -> tuple[np.ndarray, np.ndarray]:
    """
    Extract tight crop and expanded crop from image.
    All box values are normalised (0.0 to 1.0).
    Returns (tight_crop, expanded_crop).
    """
    img_h, img_w = image.shape[:2]
    
    # Convert to pixel coordinates
    px = int(box_x * img_w)
    py = int(box_y * img_h)
    pw = int(box_width * img_w)
    ph = int(box_height * img_h)
    
    # Clamp everything to prevent out-of-bounds
    px = max(0, min(px, img_w - 1))
    py = max(0, min(py, img_h - 1))
    pw = max(1, min(pw, img_w - px))
    ph = max(1, min(ph, img_h - py))
    
    # Tight crop - exactly what user selected
    tight_crop = image[py:py + ph, px:px + pw]
    
    # Expanded crop - 100px padding, clamped to image edges
    EXPAND = 100
    ex = max(0, px - EXPAND)
    ey = max(0, py - EXPAND)
    ex2 = min(img_w, px + pw + EXPAND)
    ey2 = min(img_h, py + ph + EXPAND)
    
    expanded_crop = image[ey:ey2, ex:ex2]
    
    return tight_crop, expanded_crop


def run_tesseract(crop_image: np.ndarray) -> str:
    """
    Run Tesseract OCR on a crop.
    Preprocessing optimised for phone camera photos
    of laptop/monitor screens.
    """
    # Guard: handle empty or tiny crops
    if crop_image is None or crop_image.size == 0:
        return ""
    
    if crop_image.shape[0] < 5 or crop_image.shape[1] < 5:
        return ""
    
    # Step 1: Convert to grayscale
    if len(crop_image.shape) == 3:
        gray = cv2.cvtColor(crop_image, cv2.COLOR_RGB2GRAY)
    else:
        gray = crop_image.copy()
    
    # Step 2: Upscale FIRST before any processing
    # Screen captures need more pixels for Tesseract to work
    h, w = gray.shape
    target_h = max(600, h * 2)   # at least 600px tall
    scale = target_h / h
    new_w = int(w * scale)
    gray = cv2.resize(gray, (new_w, target_h), interpolation=cv2.INTER_CUBIC)
    
    # Step 3: Moire pattern removal
    # Gaussian blur removes screen pixel grid interference
    # without destroying text edges
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    
    # Step 4: Contrast enhancement using CLAHE
    # (Contrast Limited Adaptive Histogram Equalization)
    # This handles uneven brightness from backlit screens
    # much better than Otsu thresholding
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    gray = clahe.apply(gray)
    
    # Step 5: Mild sharpening AFTER blur+CLAHE
    # (sharpening before blur makes moire worse)
    kernel = np.array([[ 0, -1,  0],
                       [-1,  5, -1],
                       [ 0, -1,  0]])
    sharpened = cv2.filter2D(gray, -1, kernel)
    
    # Step 6: Adaptive thresholding instead of Otsu
    # Adaptive handles uneven screen brightness correctly
    # Otsu fails when background is not uniform
    processed = cv2.adaptiveThreshold(
        sharpened,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        blockSize=31,
        C=10
    )
    
    # Step 7: Run Tesseract - try multiple PSM modes
    # PSM 6 = assume uniform block of text (good for paragraphs)
    # PSM 11 = sparse text (good for single words/buttons)
    # PSM 7 = single text line (good for nav items)
    best_text = ""
    for psm in [6, 11, 7]:
        try:
            text = pytesseract.image_to_string(
                processed,
                config=f'--psm {psm} --oem 3'
            )
            text = " ".join(text.split()).strip()
            
            # Keep the longest clean result
            if len(text) > len(best_text):
                # Basic quality check:
                # reject if more than 40% special characters
                alpha_count = sum(1 for c in text if c.isalnum() or c.isspace())
                if len(text) > 0:
                    quality = alpha_count / len(text)
                    if quality >= 0.6:   # at least 60% real chars
                        best_text = text
        except Exception:
            continue
    
    return best_text.strip()


def is_ocr_quality_good(text: str) -> bool:
    """Check if OCR result is good enough to send to FAISS.
    Returns False if text is too short or too garbled."""
    if not text or len(text.strip()) < 3:
        return False
    
    # Check ratio of alphanumeric characters
    alpha_count = sum(1 for c in text if c.isalnum() or c.isspace())
    quality = alpha_count / len(text)
    
    # Reject if less than 55% real characters
    if quality < 0.55:
        return False
    
    # Reject if no actual words found (only symbols)
    words = [w for w in text.split() if len(w) >= 2 
             and any(c.isalpha() for c in w)]
    if len(words) == 0:
        return False
    
    return True


def build_query(tight_text: str, context_text: str) -> str:
    """
    Build a rich natural language query from tight and context text.
    """
    selected = tight_text.strip()
    context = context_text.strip()
    
    if selected and context:
        return f"{selected} component near {context}"
    elif selected:
        return selected
    elif context:
        return f"UI component near {context}"
    else:
        return "UI component"


def analyse_roi(image_data: str | bytes, box_x: float, box_y: float, box_width: float, box_height: float) -> dict:
    """
    Main entry point for ROI-based OCR analysis.
    """
    try:
        img = decode_image(image_data)
        tight_crop, expanded_crop = extract_roi(img, box_x, box_y, box_width, box_height)
        
        tight_text = run_tesseract(tight_crop)
        expanded_text = run_tesseract(expanded_crop)
        
        # Quality check on tight text
        tight_ok = is_ocr_quality_good(tight_text)
        expanded_ok = is_ocr_quality_good(expanded_text)
        
        # Use only good quality text for query
        clean_tight = tight_text if tight_ok else ""
        clean_expanded = expanded_text if expanded_ok else ""
        
        query = build_query(clean_tight, clean_expanded)
        
        # Flag if OCR quality was poor
        ocr_warning = None
        if not tight_ok and not expanded_ok:
            ocr_warning = ("OCR quality was low. Try better lighting, "
                          "hold phone steady, and avoid screen glare.")
        elif not tight_ok:
            ocr_warning = ("Selected area text was unclear. "
                          "Result based on surrounding context only.")
        
        return {
            "query": query,
            "selected_text": tight_text,
            "context_text": expanded_text,
            "ocr_quality": {
                "tight_ok": tight_ok,
                "expanded_ok": expanded_ok,
                "warning": ocr_warning,
            },
            "box": {
                "x": box_x,
                "y": box_y,
                "width": box_width,
                "height": box_height,
            }
        }
    except Exception as e:
        return {
            "query": "UI component",
            "selected_text": "",
            "context_text": "",
            "ocr_quality": {
                "tight_ok": False,
                "expanded_ok": False,
                "warning": f"OCR failed: {str(e)}",
            },
            "error": str(e),
            "box": {
                "x": box_x, "y": box_y,
                "width": box_width, "height": box_height,
            }
        }