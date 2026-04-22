/**
 * components/CameraView.jsx
 * ──────────────────────────
 * New ROI-based vision pipeline with 4 screens:
 * 1. "camera" - Live video feed with capture button
 * 2. "captured" - Static photo with ROI drawing capability
 * 3. "roi_selected" - Photo with drawn ROI and confirm/redraw buttons
 * 4. "result" - Shows analysis result with "New Search" option
 */

import React, { useState, useRef, useEffect, useCallback } from "react";
import { useCamera } from "../hooks/useCamera";
import ResultPanel from "./ResultPanel";
import { queryVision } from "../utils/api";

export default function CameraView({ indexId, repoName, onBack }) {
  // Screen state management
  const [screen, setScreen] = useState("camera"); // "camera" | "captured" | "roi_selected" | "result"
  
  // Image and ROI state
  const [capturedImage, setCapturedImage] = useState(null);
  const [roiBox, setRoiBox] = useState(null);
  
  // Drawing state
  const [isDragging, setIsDragging] = useState(false);
  const [dragStart, setDragStart] = useState(null);
  
  // UI state
  const [isLoading, setIsLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState(null);
  
  // Refs
  const drawRef = useRef(null);   // Canvas for ROI drawing
  const imgRef = useRef(null);    // Captured photo img element

  // Camera setup
  const { videoRef, canvasRef, isStreaming, error: cameraError, startCamera, stopCamera, captureFrame } = useCamera();

  // Start camera on mount
  useEffect(() => {
    startCamera();
    return () => stopCamera();
  }, [startCamera, stopCamera]);

  // Canvas sizing - match image dimensions
  useEffect(() => {
    if (!imgRef.current || !drawRef.current) return;
    
    const sync = () => {
      if (imgRef.current && drawRef.current) {
        drawRef.current.width = imgRef.current.clientWidth;
        drawRef.current.height = imgRef.current.clientHeight;
      }
    };
    
    const observer = new ResizeObserver(sync);
    observer.observe(imgRef.current);
    sync();
    
    return () => observer.disconnect();
  }, [capturedImage]);

  // Error auto-dismiss after 4 seconds
  useEffect(() => {
    if (!error) return;
    const t = setTimeout(() => setError(null), 4000);
    return () => clearTimeout(t);
  }, [error]);

  // ── SCREEN 1: "camera" ─────────────────────────────────────────────────

  function capturePhoto() {
    const frame = captureFrame();
    if (!frame) return;
    
    setCapturedImage(frame);
    stopCamera();
    setRoiBox(null);
    setError(null);
    setScreen("captured");
  }

  // ── SCREEN 2 & 3: "captured" and "roi_selected" ───────────────────────

  function getEventPos(e, canvas) {
    const rect = canvas.getBoundingClientRect();
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    const clientY = e.touches ? e.touches[0].clientY : e.clientY;
    return {
      x: clientX - rect.left,
      y: clientY - rect.top,
    };
  }

  function drawRect(ctx, x, y, w, h, isFinal) {
    const cw = drawRef.current.width;
    const ch = drawRef.current.height;
    ctx.clearRect(0, 0, cw, ch);
    
    ctx.fillStyle = "rgba(0, 229, 255, 0.10)";
    ctx.strokeStyle = "#00E5FF";
    ctx.lineWidth = isFinal ? 2.5 : 2;
    ctx.fillRect(x, y, w, h);
    ctx.strokeRect(x, y, w, h);
    
    if (isFinal) {
      const m = 12;
      ctx.strokeStyle = "#FFFFFF";
      ctx.lineWidth = 2.5;
      
      // Top-left
      ctx.beginPath();
      ctx.moveTo(x, y + m);
      ctx.lineTo(x, y);
      ctx.lineTo(x + m, y);
      ctx.stroke();
      
      // Top-right
      ctx.beginPath();
      ctx.moveTo(x + w - m, y);
      ctx.lineTo(x + w, y);
      ctx.lineTo(x + w, y + m);
      ctx.stroke();
      
      // Bottom-left
      ctx.beginPath();
      ctx.moveTo(x, y + h - m);
      ctx.lineTo(x, y + h);
      ctx.lineTo(x + m, y + h);
      ctx.stroke();
      
      // Bottom-right
      ctx.beginPath();
      ctx.moveTo(x + w - m, y + h);
      ctx.lineTo(x + w, y + h);
      ctx.lineTo(x + w, y + h - m);
      ctx.stroke();
    }
  }

  // Pointer event handlers
  function handlePointerDown(e) {
    e.preventDefault();
    const pos = getEventPos(e, drawRef.current);
    setIsDragging(true);
    setDragStart(pos);
    setRoiBox(null);
  }

  function handlePointerMove(e) {
    if (!isDragging || !dragStart) return;
    e.preventDefault();
    
    const pos = getEventPos(e, drawRef.current);
    const x = Math.min(dragStart.x, pos.x);
    const y = Math.min(dragStart.y, pos.y);
    const w = Math.abs(pos.x - dragStart.x);
    const h = Math.abs(pos.y - dragStart.y);
    
    const ctx = drawRef.current.getContext("2d");
    drawRect(ctx, x, y, w, h, false);
  }

  function handlePointerUp(e) {
    if (!isDragging || !dragStart) return;
    e.preventDefault();
    setIsDragging(false);
    
    const pos = getEventPos(e, drawRef.current);
    const x = Math.min(dragStart.x, pos.x);
    const y = Math.min(dragStart.y, pos.y);
    const w = Math.abs(pos.x - dragStart.x);
    const h = Math.abs(pos.y - dragStart.y);
    
    if (w < 10 || h < 10) {
      setDragStart(null);
      return;
    }
    
    const ctx = drawRef.current.getContext("2d");
    drawRect(ctx, x, y, w, h, true);
    
    const rect = drawRef.current.getBoundingClientRect();
    setRoiBox({
      px: x, py: y, pw: w, ph: h,
      x: x / rect.width,
      y: y / rect.height,
      width: w / rect.width,
      height: h / rect.height,
    });
    setDragStart(null);
    setScreen("roi_selected");
  }

  // ROI action handlers
  async function handleConfirm() {
    if (!roiBox || !capturedImage) return;
    
    setIsLoading(true);
    setError(null);
    
    const { data, error: err } = await queryVision({
      imageBase64: capturedImage,
      boxX: roiBox.x,
      boxY: roiBox.y,
      boxWidth: roiBox.width,
      boxHeight: roiBox.height,
      indexId: indexId,
    });
    
    setIsLoading(false);
    
    if (err) {
      setError(err);
      return;
    }
    
    if (!data || !data.result) {
      setError(data?.ocr_warning || 
               data?.message || 
               "No matching code found. Try selecting a " +
               "different area or improve lighting.");
      return;
    }
    
    setQuery(data.query);
    
    // Show OCR warning as subtitle in result if present
    if (data.ocr_warning) {
      setResult({
        ...data.result,
        ocr_warning: data.ocr_warning
      });
    } else {
      setResult(data.result);
    }
    
    setScreen("result");
  }

  function handleRetake() {
    setCapturedImage(null);
    setRoiBox(null);
    setError(null);
    setResult(null);
    setScreen("camera");
    startCamera();
  }

  function handleNewSearch() {
    setResult(null);
    setQuery("");
    setRoiBox(null);
    setCapturedImage(null);
    setError(null);
    setScreen("camera");
    startCamera();
  }

  // ── RENDER ─────────────────────────────────────────────────────────────

  return (
    <>
      <style>
        {`
          @keyframes spin {
            to { transform: rotate(360deg); }
          }
        `}
      </style>
      <div style={styles.root}>
        {/* ── Header ── */}
        <div style={styles.header}>
          {screen === "camera" && (
            <button style={styles.backBtn} onClick={onBack}>← Back</button>
          )}
          {(screen === "captured" || screen === "roi_selected") && (
            <button style={styles.backBtn} onClick={handleRetake}>↩ Retake</button>
          )}
          {screen === "result" && (
            <button style={styles.backBtn} onClick={handleNewSearch}>↩ New Search</button>
          )}
          
          <div style={styles.headerCenter}>
            <span style={styles.repoName}>{repoName}</span>
            <span style={styles.indexBadge}>id: {indexId}</span>
          </div>
          
          <div style={styles.statusDot(isStreaming)} />
        </div>

        {/* ── Instruction text ── */}
        {(screen === "captured" || screen === "roi_selected") && (
          <div style={styles.instructionBar}>
            {screen === "captured" && <span>✏️ Touch and drag to draw a box around a component</span>}
            {screen === "roi_selected" && <span>✅ Selection made — confirm or redraw below</span>}
          </div>
        )}

        {/* ── Main content area ── */}
        <div style={styles.contentArea}>
          
          {/* SCREEN 1: Live camera */}
          {screen === "camera" && (
            <>
              <video
                ref={videoRef}
                autoPlay
                muted
                playsInline
                style={styles.video}
              />
              <canvas ref={canvasRef} style={{ display: "none" }} />
              
              {cameraError && (
                <div style={styles.errorOverlay}>
                  <p>⚠️ {cameraError}</p>
                  <button style={styles.retryBtn} onClick={startCamera}>Retry</button>
                </div>
              )}
            </>
          )}

          {/* SCREEN 2 & 3: Captured photo with drawing */}
          {(screen === "captured" || screen === "roi_selected") && capturedImage && (
            <div style={styles.photoContainer}>
              <img
                ref={imgRef}
                src={capturedImage}
                alt="captured"
                style={styles.capturedPhoto}
              />
              <canvas
                ref={drawRef}
                style={styles.drawingCanvas}
                onPointerDown={handlePointerDown}
                onPointerMove={handlePointerMove}
                onPointerUp={handlePointerUp}
              />
            </div>
          )}

          {/* SCREEN 4: Result with photo background */}
          {screen === "result" && capturedImage && (
            <div style={styles.photoContainer}>
              <img
                src={capturedImage}
                alt="captured"
                style={{ ...styles.capturedPhoto, opacity: 0.4 }}
              />
            </div>
          )}
        </div>

        {/* ── Bottom controls ── */}
        {screen === "camera" && (
          <div style={styles.bottomBar}>
            <button
              onClick={capturePhoto}
              style={styles.captureBtn}
            >
              📷 Capture Photo
            </button>
            {/* Debug info */}
            <div style={{ fontSize: '10px', color: '#666', position: 'absolute', top: '5px', right: '5px' }}>
              Stream: {isStreaming ? '✅' : '❌'}
            </div>
          </div>
        )}

        {screen === "roi_selected" && (
          <div style={styles.bottomBar}>
            <button
              onClick={() => {
                setRoiBox(null);
                setScreen("captured");
                const ctx = drawRef.current?.getContext("2d");
                if (ctx) ctx.clearRect(0, 0, drawRef.current.width, drawRef.current.height);
              }}
              style={styles.redrawBtn}
            >
              ✏️ Redraw
            </button>
            <button
              onClick={handleConfirm}
              style={styles.confirmBtn}
            >
              🔍 Confirm Selection
            </button>
          </div>
        )}

        {/* ── Loading overlay ── */}
        {isLoading && (
          <div style={styles.loadingOverlay}>
            <div style={styles.spinner} />
            <span style={styles.loadingText}>Analysing component...</span>
            <span style={styles.loadingSubtext}>Searching codebase...</span>
          </div>
        )}

        {/* ── Error banner ── */}
        {error && (
          <div style={styles.errorBanner}>
            <span>{error}</span>
            <button 
              style={styles.errorTryAgain} 
              onClick={() => {
                setError(null);
                setScreen("captured");
              }}
            >
              Try Again
            </button>
          </div>
        )}

        {/* ── Result panel ── */}
        {result && (
          <ResultPanel
            result={result}
            query={query}
            onClose={handleNewSearch}
          />
        )}
      </div>
    </>
  );
}

// ── Styles ─────────────────────────────────────────────────────────────────

const styles = {
  root: {
    position: "fixed",
    inset: 0,
    background: "#000",
    display: "flex",
    flexDirection: "column",
    fontFamily: "system-ui, sans-serif",
    color: "#e8eaf6",
  },
  header: {
    height: "52px",
    display: "flex",
    alignItems: "center",
    padding: "0 16px",
    gap: "12px",
    background: "rgba(0,0,0,0.9)",
    borderBottom: "1px solid rgba(255,255,255,0.07)",
    position: "relative",
    zIndex: 10,
  },
  backBtn: {
    background: "none",
    border: "none",
    color: "#00e5ff",
    fontSize: "14px",
    cursor: "pointer",
    padding: "4px 0",
  },
  headerCenter: {
    flex: 1,
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
  },
  repoName: {
    fontSize: "13px",
    fontWeight: 600,
    color: "#80cbc4",
  },
  indexBadge: {
    fontSize: "10px",
    color: "#37474f",
  },
  statusDot: (on) => ({
    width: "8px",
    height: "8px",
    borderRadius: "50%",
    background: on ? "#00e676" : "#f44336",
  }),
  instructionBar: {
    height: "36px",
    background: "rgba(0,229,255,0.08)",
    borderBottom: "1px solid rgba(0,229,255,0.2)",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    fontSize: "13px",
  },
  contentArea: {
    flex: 1,
    position: "relative",
  },
  video: {
    width: "100%",
    height: "100%",
    objectFit: "cover",
  },
  photoContainer: {
    position: "relative",
    width: "100%",
    height: "100%",
  },
  capturedPhoto: {
    width: "100%",
    height: "100%",
    objectFit: "contain",
    display: "block",
  },
  drawingCanvas: {
    position: "absolute",
    top: 0,
    left: 0,
    width: "100%",
    height: "100%",
    cursor: "crosshair",
    touchAction: "none",
  },
  bottomBar: {
    position: "fixed",
    bottom: 0,
    left: 0,
    right: 0,
    padding: "16px",
    display: "flex",
    gap: "12px",
    background: "rgba(0,0,0,0.9)",
    justifyContent: "center",
    zIndex: 100,
  },
  captureBtn: {
    background: "#00E5FF",
    color: "#000",
    border: "none",
    borderRadius: "50px",
    padding: "14px 48px",
    fontSize: "16px",
    fontWeight: 700,
    cursor: "pointer",
  },
  redrawBtn: {
    flex: 1,
    padding: "13px",
    borderRadius: "50px",
    border: "2px solid #00E5FF",
    background: "transparent",
    color: "#00E5FF",
    fontSize: "15px",
    fontWeight: 600,
    cursor: "pointer",
  },
  confirmBtn: {
    flex: 2,
    padding: "13px",
    borderRadius: "50px",
    border: "none",
    background: "#00E5FF",
    color: "#000",
    fontSize: "15px",
    fontWeight: 700,
    cursor: "pointer",
  },
  loadingOverlay: {
    position: "fixed",
    inset: 0,
    background: "rgba(0,0,0,0.75)",
    zIndex: 999,
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    justifyContent: "center",
    gap: "16px",
  },
  spinner: {
    width: "44px",
    height: "44px",
    borderRadius: "50%",
    border: "3px solid rgba(0,229,255,0.2)",
    borderTop: "3px solid #00E5FF",
    animation: "spin 0.9s linear infinite",
  },
  loadingText: {
    color: "#00E5FF",
    fontSize: "16px",
  },
  loadingSubtext: {
    color: "#78909c",
    fontSize: "13px",
  },
  errorBanner: {
    position: "fixed",
    bottom: 0,
    left: 0,
    right: 0,
    background: "#b71c1c",
    color: "#fff",
    padding: "12px 16px",
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    zIndex: 998,
    fontSize: "13px",
  },
  errorTryAgain: {
    background: "transparent",
    border: "1px solid rgba(255,255,255,0.5)",
    color: "white",
    padding: "6px 12px",
    borderRadius: "6px",
    cursor: "pointer",
  },
  errorOverlay: {
    position: "absolute",
    inset: 0,
    background: "rgba(0,0,0,0.8)",
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    justifyContent: "center",
    gap: "12px",
    color: "#ef9a9a",
  },
  retryBtn: {
    padding: "8px 20px",
    borderRadius: "10px",
    background: "#00e5ff22",
    border: "1px solid #00e5ff",
    color: "#00e5ff",
    cursor: "pointer",
  },
};