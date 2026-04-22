/**
 * hooks/useCamera.js
 * ──────────────────
 * Manages getUserMedia camera stream, frame capture, and cleanup.
 *
 * Returns:
 *   videoRef      – attach to <video> element
 *   canvasRef     – hidden canvas used for frame extraction
 *   isStreaming   – boolean
 *   error         – string | null
 *   startCamera() – request permission and start stream
 *   stopCamera()  – stop all tracks
 *   captureFrame()– returns base-64 JPEG of current frame
 */

import { useRef, useState, useCallback } from "react";

export function useCamera() {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const streamRef = useRef(null);

  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState(null);

  const startCamera = useCallback(async () => {
    setError(null);
    
    // Check if getUserMedia is available
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setError("Camera not supported on this device/browser");
      return;
    }
    
    try {
      const constraints = {
        video: {
          facingMode: { ideal: "environment" },   // rear camera on mobile
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
        audio: false,
      };
      
      const stream = await navigator.mediaDevices.getUserMedia(constraints);
      streamRef.current = stream;
      
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        
        // Wait for video to be ready
        await new Promise((resolve, reject) => {
          videoRef.current.onloadedmetadata = () => {
            videoRef.current.play()
              .then(resolve)
              .catch(reject);
          };
          videoRef.current.onerror = reject;
        });
      }
      
      setIsStreaming(true);
    } catch (err) {
      console.error("Camera error:", err);
      let errorMessage = "Camera access failed";
      
      if (err.name === "NotAllowedError") {
        errorMessage = "Camera permission denied. Please allow camera access.";
      } else if (err.name === "NotFoundError") {
        errorMessage = "No camera found on this device.";
      } else if (err.name === "NotSupportedError") {
        errorMessage = "Camera not supported on this browser.";
      } else if (err.name === "NotReadableError") {
        errorMessage = "Camera is being used by another app.";
      } else if (err.message) {
        errorMessage = err.message;
      }
      
      setError(errorMessage);
    }
  }, []);

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setIsStreaming(false);
  }, []);

  /**
   * Capture current video frame and return it as a base-64 JPEG string.
   * quality: 0-1 (JPEG quality, default 0.85)
   */
  const captureFrame = useCallback((quality = 0.85) => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas || !isStreaming) return null;

    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(video, 0, 0);
    return canvas.toDataURL("image/jpeg", quality);
  }, [isStreaming]);

  return { videoRef, canvasRef, isStreaming, error, startCamera, stopCamera, captureFrame };
}
