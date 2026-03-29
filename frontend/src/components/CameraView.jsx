/**
 * components/CameraView.jsx
 * ──────────────────────────
 * The core mobile scanning screen.
 *
 *  ┌──────────────────────────┐
 *  │  <video> live preview    │
 *  │  <OcrOverlay> boxes      │
 *  │  tap ripple animation    │
 *  └──────────────────────────┘
 *  [Scan OCR]  [Tap element]  [Back]
 *
 * Workflow:
 *   1. User taps "Scan OCR" → analyses current frame, shows bounding boxes.
 *   2. User taps on the video → captures tap position, fires full query pipeline.
 *   3. ResultPanel slides up with code explanation.
 */

import { useState, useRef, useEffect, useCallback } from "react";
import { useCamera } from "../hooks/useCamera";
import OcrOverlay from "./OcrOverlay";
import ResultPanel from "./ResultPanel";
import { analyseFrame, queryVision } from "../utils/api";

export default function CameraView({ indexId, repoName, onBack }) {
  const { videoRef, canvasRef, isStreaming, error, startCamera, stopCamera, captureFrame } =
    useCamera();

  const containerRef = useRef(null);
  const [videoDims, setVideoDims] = useState({ w: 0, h: 0 });
  const [components, setComponents] = useState([]);
  const [tapRipple, setTapRipple] = useState(null);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [query, setQuery] = useState("");
  const [statusMsg, setStatusMsg] = useState("Starting real-time component detection...");
  const [mode, setMode] = useState("idle"); // "idle" | "ocr-ready" | "loading"
  const [isAutoOcrActive, setIsAutoOcrActive] = useState(false);
  const processingRef = useRef(false);

  // Start camera on mount
  useEffect(() => {
    startCamera();
    return () => stopCamera();
  }, [startCamera, stopCamera]);

  // Keep rendered video dimensions in sync (used for overlay)
  useEffect(() => {
    const el = videoRef.current;
    if (!el) return;
    const observer = new ResizeObserver(() => {
      setVideoDims({ w: el.clientWidth, h: el.clientHeight });
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [videoRef]);

  // ── Auto OCR Detection (every 1.5 seconds) ─────────────────────────────
  useEffect(() => {
    if (!isStreaming || !isAutoOcrActive) return;

    const runAutoOcr = async () => {
      if (processingRef.current) return; // Skip if busy
      processingRef.current = true;
      
      try {
        const frame = captureFrame();
        if (!frame) return;
      
        const { data, error: err } = await analyseFrame(frame);
        if (err) {
          console.error("Auto OCR error:", err);
          return;
        }
        
        setComponents(data.components || []);
        setMode("ocr-ready");
        
        const count = data.components?.length || 0;
        setStatusMsg(
          count === 0
            ? "Scanning for UI elements..."
            : `Detected ${count} UI elements — tap any colored box`
        );
      } finally {
        processingRef.current = false;
      }
    };

    // Start auto OCR after a brief delay to let camera stabilize
    const startDelay = setTimeout(() => {
      runAutoOcr(); // Run immediately
      const interval = setInterval(runAutoOcr, 2500); // Then every 2.5 seconds (Tesseract is heavier)
      
      return () => clearInterval(interval);
    }, 1000);

    return () => {
      clearTimeout(startDelay);
    };
  }, [isStreaming, isAutoOcrActive, captureFrame]);

  // Start auto OCR when camera is ready
  useEffect(() => {
    if (isStreaming && !isAutoOcrActive) {
      setIsAutoOcrActive(true);
      setStatusMsg("Real-time component detection active - point camera at UI elements");
    }
  }, [isStreaming, isAutoOcrActive]);

  // ── Manual Scan OCR (kept for manual refresh) ──────────────────────────
  const handleScanOcr = useCallback(async () => {
    const frame = captureFrame();
    if (!frame) return;
    setLoading(true);
    setStatusMsg("Running OCR…");
    const { data, error: err } = await analyseFrame(frame);
    setLoading(false);
    if (err) return setStatusMsg(`OCR error: ${err}`);
    setComponents(data.components || []);
    setMode("ocr-ready");
    const count = data.components?.length || 0;
    setStatusMsg(
      count > 0
        ? `Found ${count} UI components — now tap a colored box`
        : "No components detected — try better lighting"
    );
  }, [captureFrame]);

  // ── Component tap handler (when clicking directly on bounding box) ──────────
  const handleComponentTap = useCallback(
    async (component) => {
      if (mode !== "ocr-ready") {
        setStatusMsg("Wait for component detection to complete.");
        return;
      }

      const frame = captureFrame();
      if (!frame) return;

      setLoading(true);
      setMode("loading");
      setStatusMsg(`Analyzing "${component.text}"...`);

      const { data, error: err } = await queryVision({
        imageBase64: frame,
        tapX: component.x, // Use component center coordinates
        tapY: component.y,
        indexId,
      });

      setLoading(false);
      setMode("ocr-ready");

      if (err) return setStatusMsg(`Error: ${err}`);
      if (!data.result) return setStatusMsg(data.message || "No match found.");

      setQuery(data.query);
      setResult(data.result);
      setStatusMsg("Code located! ✓");
    },
    [mode, captureFrame, indexId]
  );

  // ── Tap handler (fallback for video taps) ─────────────────────────────
  const handleVideoTap = useCallback(
    async (e) => {
      if (mode !== "ocr-ready" || components.length === 0) {
        setStatusMsg("Wait for component detection, then tap a colored box.");
        return;
      }

      const rect = videoRef.current.getBoundingClientRect();
      const rawX = e.clientX - rect.left;
      const rawY = e.clientY - rect.top;
      const tapX = rawX / rect.width;
      const tapY = rawY / rect.height;

      // Check if tap is within any bounding box
      const tappedComponent = components.find(component => {
        const boxLeft = (component.x - component.width / 2);
        const boxRight = (component.x + component.width / 2);
        const boxTop = (component.y - component.height / 2);
        const boxBottom = (component.y + component.height / 2);
        
        return tapX >= boxLeft && tapX <= boxRight && 
               tapY >= boxTop && tapY <= boxBottom;
      });

      if (!tappedComponent) {
        setStatusMsg("Tap directly on a colored box to analyze that UI element.");
        return;
      }

      // Ripple animation
      setTapRipple({ x: rawX, y: rawY });
      setTimeout(() => setTapRipple(null), 600);

      const frame = captureFrame();
      if (!frame) return;

      setLoading(true);
      setMode("loading");
      setStatusMsg(`Analyzing "${tappedComponent.text}"...`);

      const { data, error: err } = await queryVision({
        imageBase64: frame,
        tapX,
        tapY,
        indexId,
      });

      setLoading(false);
      setMode("ocr-ready");

      if (err) return setStatusMsg(`Error: ${err}`);
      if (!data.result) return setStatusMsg(data.message || "No match found.");

      setQuery(data.query);
      setResult(data.result);
      setStatusMsg("Code located! ✓");
    },
    [mode, components, videoRef, captureFrame, indexId]
  );

  return (
    <div style={styles.root}>
      {/* ── Header ── */}
      <div style={styles.header}>
        <button style={styles.backBtn} onClick={onBack}>← Back</button>
        <div style={styles.headerCenter}>
          <span style={styles.repoName}>{repoName}</span>
          <span style={styles.indexBadge}>id: {indexId}</span>
        </div>
        <div style={styles.statusDot(isStreaming)} />
      </div>

      {/* ── Camera area ── */}
      <div ref={containerRef} style={styles.cameraContainer}>
        {/* Video */}
        <video
          ref={videoRef}
          style={styles.video}
          muted
          playsInline
          autoPlay
        />
        {/* Hidden canvas for frame capture */}
        <canvas ref={canvasRef} style={{ display: "none" }} />

        {/* OCR overlay */}
        <OcrOverlay 
          components={components} 
          videoW={videoDims.w} 
          videoH={videoDims.h}
          onComponentTap={handleComponentTap}
        />

        {/* Tap ripple */}
        {tapRipple && (
          <div
            style={{
              ...styles.ripple,
              left: tapRipple.x,
              top: tapRipple.y,
            }}
          />
        )}

        {/* Crosshair when ready */}
        {mode === "ocr-ready" && (
          <div style={styles.crosshair}>
            <div style={styles.crosshairH} />
            <div style={styles.crosshairV} />
          </div>
        )}

        {/* Loading spinner */}
        {loading && (
          <div style={styles.loadingOverlay}>
            <div style={styles.spinner} />
            <span style={styles.loadingText}>{statusMsg}</span>
          </div>
        )}

        {/* Camera error */}
        {error && (
          <div style={styles.errorBox}>
            <p>⚠️ {error}</p>
            <button style={styles.retryBtn} onClick={startCamera}>Retry</button>
          </div>
        )}
      </div>

      {/* ── Status bar ── */}
      <div style={styles.statusBar}>
        <span style={styles.statusText}>{statusMsg}</span>
      </div>

      {/* ── Controls ── */}
      <div style={styles.controls}>
        <button
          style={{ ...styles.ctrlBtn, ...(isAutoOcrActive ? styles.ctrlBtnActive : {}) }}
          onClick={handleScanOcr}
          disabled={loading || !isStreaming}
        >
          🔄 Refresh OCR
        </button>
        <div style={styles.modeIndicator}>
          {mode === "idle" && <span style={styles.modeText}>Starting...</span>}
          {mode === "ocr-ready" && <span style={{ ...styles.modeText, color: "#00e5ff" }}>Tap green boxes</span>}
          {mode === "loading" && <span style={{ ...styles.modeText, color: "#ffd600" }}>Searching…</span>}
        </div>
      </div>

      {/* ── Result panel ── */}
      {result && (
        <ResultPanel
          result={result}
          query={query}
          onClose={() => { setResult(null); setStatusMsg("Tap an element to search again."); }}
        />
      )}
    </div>
  );
}

// ── Styles ─────────────────────────────────────────────────────────────────

const styles = {
  root: {
    height: "100dvh",
    display: "flex", flexDirection: "column",
    background: "#000", color: "#e8eaf6",
    overflow: "hidden",
    fontFamily: "system-ui, sans-serif",
    userSelect: "none",
  },
  header: {
    display: "flex", alignItems: "center",
    padding: "10px 14px",
    background: "rgba(0,0,0,0.8)",
    borderBottom: "1px solid rgba(255,255,255,0.06)",
    gap: 10, zIndex: 20,
  },
  backBtn: {
    background: "none", border: "none",
    color: "#00e5ff", fontSize: 14, cursor: "pointer", padding: "4px 0",
  },
  headerCenter: { flex: 1, display: "flex", flexDirection: "column", alignItems: "center" },
  repoName: { fontSize: 13, fontWeight: 700, color: "#80cbc4" },
  indexBadge: { fontSize: 10, color: "#37474f" },
  statusDot: (on) => ({
    width: 8, height: 8, borderRadius: "50%",
    background: on ? "#00e676" : "#f44336",
  }),
  cameraContainer: {
    flex: 1, position: "relative", overflow: "hidden",
    display: "flex", alignItems: "center", justifyContent: "center",
  },
  video: { width: "100%", height: "100%", objectFit: "cover" },
  ripple: {
    position: "absolute",
    width: 60, height: 60,
    marginLeft: -30, marginTop: -30,
    borderRadius: "50%",
    border: "2px solid #00e5ff",
    animation: "ripple 0.6s ease-out forwards",
    pointerEvents: "none",
    zIndex: 15,
  },
  crosshair: {
    position: "absolute", inset: 0,
    display: "flex", alignItems: "center", justifyContent: "center",
    pointerEvents: "none", zIndex: 5,
  },
  crosshairH: {
    position: "absolute",
    width: "30%", height: 1,
    background: "rgba(0,229,255,0.3)",
  },
  crosshairV: {
    position: "absolute",
    width: 1, height: "30%",
    background: "rgba(0,229,255,0.3)",
  },
  loadingOverlay: {
    position: "absolute", inset: 0,
    background: "rgba(0,0,0,0.6)",
    display: "flex", flexDirection: "column",
    alignItems: "center", justifyContent: "center", gap: 12,
    zIndex: 20,
  },
  spinner: {
    width: 36, height: 36, borderRadius: "50%",
    border: "3px solid rgba(0,229,255,0.2)",
    borderTopColor: "#00e5ff",
    animation: "spin 0.8s linear infinite",
  },
  loadingText: { fontSize: 14, color: "#00e5ff" },
  errorBox: {
    position: "absolute", inset: 0,
    background: "rgba(0,0,0,0.8)",
    display: "flex", flexDirection: "column",
    alignItems: "center", justifyContent: "center", gap: 12,
    color: "#ef9a9a",
  },
  retryBtn: {
    padding: "8px 20px", borderRadius: 10,
    background: "#00e5ff22", border: "1px solid #00e5ff",
    color: "#00e5ff", cursor: "pointer",
  },
  statusBar: {
    padding: "6px 16px",
    background: "rgba(0,0,0,0.85)",
    borderTop: "1px solid rgba(255,255,255,0.05)",
    minHeight: 32, display: "flex", alignItems: "center",
  },
  statusText: { fontSize: 12, color: "#78909c" },
  controls: {
    display: "flex", alignItems: "center",
    padding: "12px 16px",
    background: "#0a0d14",
    borderTop: "1px solid rgba(255,255,255,0.05)",
    gap: 12,
  },
  ctrlBtn: {
    flex: 1, padding: "12px",
    borderRadius: 14, border: "1px solid rgba(255,255,255,0.1)",
    background: "rgba(255,255,255,0.04)",
    color: "#cfd8dc", fontSize: 14, fontWeight: 600, cursor: "pointer",
  },
  ctrlBtnActive: {
    border: "1px solid #00e5ff",
    background: "rgba(0,229,255,0.12)",
    color: "#00e5ff",
  },
  modeIndicator: { width: 90, textAlign: "center" },
  modeText: { fontSize: 12, color: "#546e7a" },
};
