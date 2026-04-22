/**
 * CameraDebug.jsx - Debug component for camera issues
 */

import React, { useRef, useState, useEffect } from 'react';

export default function CameraDebug() {
  const videoRef = useRef(null);
  const [status, setStatus] = useState('Checking camera support...');
  const [stream, setStream] = useState(null);
  const [videoReady, setVideoReady] = useState(false);

  useEffect(() => {
    checkSupport();
  }, []);

  function checkSupport() {
    if (!navigator.mediaDevices) {
      setStatus('❌ navigator.mediaDevices not supported');
      return false;
    }
    
    if (!navigator.mediaDevices.getUserMedia) {
      setStatus('❌ getUserMedia not supported');
      return false;
    }
    
    setStatus('✅ Camera API supported - Ready to start');
    return true;
  }

  async function startCamera() {
    if (!checkSupport()) return;
    
    setStatus('📷 Requesting camera access...');
    
    try {
      const constraints = {
        video: {
          facingMode: { ideal: "environment" },
          width: { ideal: 1280 },
          height: { ideal: 720 }
        },
        audio: false
      };
      
      const newStream = await navigator.mediaDevices.getUserMedia(constraints);
      setStream(newStream);
      
      if (videoRef.current) {
        videoRef.current.srcObject = newStream;
        
        videoRef.current.onloadedmetadata = () => {
          setStatus('📹 Video metadata loaded');
          videoRef.current.play()
            .then(() => {
              setStatus('✅ Camera started successfully!');
              setVideoReady(true);
            })
            .catch(err => {
              setStatus(`❌ Video play failed: ${err.message}`);
            });
        };
        
        videoRef.current.onerror = (err) => {
          setStatus(`❌ Video error: ${err.message}`);
        };
      }
      
    } catch (err) {
      console.error('Camera error:', err);
      let errorMsg = '❌ Camera failed: ';
      
      switch(err.name) {
        case 'NotAllowedError':
          errorMsg += 'Permission denied. Please allow camera access.';
          break;
        case 'NotFoundError':
          errorMsg += 'No camera found on this device.';
          break;
        case 'NotSupportedError':
          errorMsg += 'Camera not supported on this browser.';
          break;
        case 'NotReadableError':
          errorMsg += 'Camera is being used by another app.';
          break;
        default:
          errorMsg += err.message || 'Unknown error';
      }
      
      setStatus(errorMsg);
    }
  }

  function stopCamera() {
    if (stream) {
      stream.getTracks().forEach(track => track.stop());
      setStream(null);
      setVideoReady(false);
      if (videoRef.current) {
        videoRef.current.srcObject = null;
      }
      setStatus('📷 Camera stopped');
    }
  }

  function captureTest() {
    if (!videoRef.current || !videoReady) {
      setStatus('❌ Video not ready for capture');
      return;
    }

    const canvas = document.createElement('canvas');
    const video = videoRef.current;
    
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0);
    
    const dataURL = canvas.toDataURL('image/jpeg', 0.8);
    setStatus(`✅ Capture successful! Image size: ${dataURL.length} bytes`);
    
    // Show captured image in a new tab for verification
    const newWindow = window.open();
    newWindow.document.write(`<img src="${dataURL}" style="max-width:100%">`);
  }

  return (
    <div style={styles.container}>
      <h2>Camera Debug Tool</h2>
      
      <div style={styles.status}>
        {status}
      </div>
      
      <video 
        ref={videoRef}
        autoPlay 
        muted 
        playsInline
        style={styles.video}
      />
      
      <div style={styles.controls}>
        <button onClick={startCamera} style={styles.button}>
          Start Camera
        </button>
        <button onClick={stopCamera} style={styles.button}>
          Stop Camera
        </button>
        <button onClick={captureTest} style={styles.button} disabled={!videoReady}>
          Test Capture
        </button>
      </div>
      
      <div style={styles.info}>
        <h3>Debug Info:</h3>
        <p>Video Ready: {videoReady ? '✅' : '❌'}</p>
        <p>Stream Active: {stream ? '✅' : '❌'}</p>
        <p>Video Element: {videoRef.current ? '✅' : '❌'}</p>
        <p>User Agent: {navigator.userAgent}</p>
        <p>HTTPS: {window.location.protocol === 'https:' ? '✅' : '❌'}</p>
      </div>
    </div>
  );
}

const styles = {
  container: {
    padding: '20px',
    background: '#000',
    color: '#fff',
    minHeight: '100vh',
    fontFamily: 'Arial, sans-serif',
  },
  status: {
    padding: '10px',
    margin: '10px 0',
    background: '#333',
    borderRadius: '5px',
    fontSize: '14px',
  },
  video: {
    width: '100%',
    maxWidth: '400px',
    border: '2px solid #00e5ff',
    borderRadius: '5px',
    display: 'block',
    margin: '10px 0',
  },
  controls: {
    display: 'flex',
    gap: '10px',
    flexWrap: 'wrap',
    margin: '20px 0',
  },
  button: {
    background: '#00e5ff',
    color: '#000',
    border: 'none',
    padding: '10px 15px',
    borderRadius: '5px',
    cursor: 'pointer',
    fontSize: '14px',
  },
  info: {
    marginTop: '20px',
    padding: '15px',
    background: '#222',
    borderRadius: '5px',
    fontSize: '12px',
  },
};