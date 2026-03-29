/**
 * components/OcrOverlay.jsx
 * ──────────────────────────
 * Renders clickable bounding boxes over detected UI components.
 * Each component type has distinct styling and behavior.
 *
 * Props:
 *   components – array of { id, type, text, x, y, width, height, confidence } (all normalised 0-1)
 *   videoW     – rendered width of the video element in px
 *   videoH     – rendered height of the video element in px
 *   onComponentTap – callback when a component is tapped
 */

import React from "react";

const COMPONENT_STYLES = {
  BUTTON: {
    border: '2.5px solid #00E5FF',
    background: 'rgba(0, 229, 255, 0.10)',
    labelColor: '#00E5FF',
    labelBg: 'rgba(0, 229, 255, 0.20)',
    clickable: true,
  },
  INPUT: {
    border: '2px solid #B388FF',
    background: 'rgba(179, 136, 255, 0.08)',
    labelColor: '#B388FF',
    labelBg: 'rgba(179, 136, 255, 0.20)',
    clickable: true,
  },
  HEADING: {
    border: '2px solid #69F0AE',
    background: 'rgba(105, 240, 174, 0.06)',
    labelColor: '#69F0AE',
    labelBg: 'rgba(105, 240, 174, 0.20)',
    clickable: true,
  },
  NAV_LINK: {
    border: '1.5px solid #FFD740',
    background: 'rgba(255, 215, 64, 0.07)',
    labelColor: '#FFD740',
    labelBg: 'rgba(255, 215, 64, 0.20)',
    clickable: true,
  },
  LABEL: {
    border: '1px dashed rgba(255,255,255,0.25)',
    background: 'transparent',
    labelColor: null,
    labelBg: null,
    clickable: false,
  },
  TEXT: {
    border: '1px dashed rgba(255,255,255,0.15)',
    background: 'transparent',
    labelColor: null,
    labelBg: null,
    clickable: false,
  },
};

export default function OcrOverlay({ components = [], videoW, videoH, onComponentTap }) {
  if (!videoW || !videoH || components.length === 0) return null;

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
      {components.map((comp) => {
        const style = COMPONENT_STYLES[comp.type] || COMPONENT_STYLES.TEXT;
        
        // Calculate pixel positions from normalized coordinates
        const px = Math.max(0, (comp.x - comp.width / 2) * videoW);
        const py = Math.max(0, (comp.y - comp.height / 2) * videoH);
        const pw = Math.min(videoW - px, comp.width * videoW);
        const ph = Math.min(videoH - py, comp.height * videoH);
        
        return (
          <div
            key={comp.id}
            style={{
              position: "absolute",
              left: px,
              top: py,
              width: pw,
              height: ph,
              border: style.border,
              background: style.background,
              borderRadius: 6,
              boxSizing: "border-box",
              cursor: style.clickable ? 'pointer' : 'default',
              pointerEvents: style.clickable ? "auto" : "none",
              transition: 'transform 0.15s',
            }}
            onClick={style.clickable ? (e) => {
              e.stopPropagation();
              if (onComponentTap) {
                onComponentTap(comp);
              }
            } : undefined}
            onMouseDown={style.clickable ? (e) => {
              e.currentTarget.style.transform = 'scale(0.98)';
            } : undefined}
            onMouseUp={style.clickable ? (e) => {
              e.currentTarget.style.transform = 'scale(1)';
            } : undefined}
          >
            {/* Label badge — only for clickable types */}
            {style.clickable && style.labelColor && (
              <div style={{
                position: 'absolute',
                top: -22,
                left: 0,
                background: style.labelBg,
                color: style.labelColor,
                fontSize: 10,
                fontWeight: 600,
                padding: '2px 7px',
                borderRadius: 10,
                whiteSpace: 'nowrap',
                maxWidth: 160,
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                letterSpacing: '0.03em',
                pointerEvents: 'none',
                boxShadow: '0 2px 4px rgba(0,0,0,0.3)',
              }}>
                {comp.text.length > 22 ? comp.text.slice(0, 22) + '…' : comp.text}
              </div>
            )}

            {/* Type chip — bottom right corner */}
            {style.clickable && (
              <div style={{
                position: 'absolute',
                bottom: -18,
                right: 0,
                color: style.labelColor,
                fontSize: 9,
                opacity: 0.7,
                letterSpacing: '0.08em',
                pointerEvents: 'none',
              }}>
                {comp.type}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
