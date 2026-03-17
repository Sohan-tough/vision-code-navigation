/**
 * components/OcrOverlay.jsx
 * ──────────────────────────
 * Renders clickable bounding boxes over detected OCR text regions.
 * Positioned absolutely on top of the camera <video> element.
 *
 * Props:
 *   regions   – array of { text, x, y, width, height } (all normalised 0-1)
 *   videoW    – rendered width of the video element in px
 *   videoH    – rendered height of the video element in px
 *   onRegionTap – callback when a region is tapped
 */

import React from "react";

export default function OcrOverlay({ regions = [], videoW, videoH, onRegionTap }) {
  if (!videoW || !videoH || regions.length === 0) return null;

  return (
    <div
      style={{
        position: "absolute",
        top: 0, left: 0,
        width: videoW,
        height: videoH,
        pointerEvents: "none", // Allow clicks to pass through to video
        zIndex: 10,
      }}
    >
      {regions.map((r, i) => {
        // Calculate pixel positions from normalized coordinates
        const px = Math.max(0, (r.x - r.width / 2) * videoW);
        const py = Math.max(0, (r.y - r.height / 2) * videoH);
        const pw = Math.min(videoW - px, r.width * videoW);
        const ph = Math.min(videoH - py, r.height * videoH);
        
        return (
          <div
            key={i}
            style={{
              position: "absolute",
              left: px,
              top: py,
              width: pw,
              height: ph,
              border: "2px solid rgba(0, 255, 180, 0.8)",
              borderRadius: 4,
              background: "rgba(0, 255, 180, 0.1)",
              boxSizing: "border-box",
              pointerEvents: "auto", // Make this box clickable
              cursor: "pointer",
              transition: "all 0.2s ease",
            }}
            onClick={(e) => {
              e.stopPropagation();
              if (onRegionTap) {
                onRegionTap(r, i);
              }
            }}
            onMouseDown={(e) => {
              // Add visual feedback on tap
              e.currentTarget.style.background = "rgba(0, 255, 180, 0.25)";
              e.currentTarget.style.borderColor = "rgba(0, 255, 180, 1)";
            }}
            onMouseUp={(e) => {
              e.currentTarget.style.background = "rgba(0, 255, 180, 0.1)";
              e.currentTarget.style.borderColor = "rgba(0, 255, 180, 0.8)";
            }}
          >
            <span
              style={{
                position: "absolute",
                top: -20,
                left: 0,
                fontSize: 11,
                fontWeight: 600,
                background: "rgba(0,0,0,0.8)",
                color: "#00ffb4",
                padding: "2px 6px",
                borderRadius: 4,
                whiteSpace: "nowrap",
                maxWidth: Math.max(120, pw),
                overflow: "hidden",
                textOverflow: "ellipsis",
                pointerEvents: "none",
                boxShadow: "0 2px 4px rgba(0,0,0,0.3)",
              }}
            >
              {r.text} ({Math.round(r.confidence * 100)}%)
            </span>
          </div>
        );
      })}
    </div>
  );
}
