/**
 * App.jsx – root component
 * Manages two screens: RepoSetup → CameraView
 */

import React, { useState } from "react";
import RepoSetup from "./components/RepoSetup";
import CameraView from "./components/CameraView";
import CameraDebug from "./components/CameraDebug";

// Global styles injected once
const GLOBAL_CSS = `
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: #070a10; -webkit-tap-highlight-color: transparent; }
  @keyframes spin { to { transform: rotate(360deg); } }
  @keyframes ripple {
    0% { transform: scale(0.5); opacity: 1; }
    100% { transform: scale(2.5); opacity: 0; }
  }
  @keyframes slideUp {
    from { transform: translateY(100%); }
    to { transform: translateY(0); }
  }
  ::-webkit-scrollbar { width: 4px; }
  ::-webkit-scrollbar-track { background: transparent; }
  ::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.1); border-radius: 2px; }
`;

export default function App() {
  const [screen, setScreen] = useState("setup");   // "setup" | "camera"
  const [activeIndex, setActiveIndex] = useState(null);
  const [repoName, setRepoName] = useState("");

  // Check if debug mode is requested via URL
  const isDebugMode = window.location.search.includes('debug=camera');

  function handleReady(indexId, name) {
    setActiveIndex(indexId);
    setRepoName(name || indexId);
    setScreen("camera");
  }

  // Show debug component if requested
  if (isDebugMode) {
    return (
      <>
        <style>{GLOBAL_CSS}</style>
        <CameraDebug />
      </>
    );
  }

  return (
    <>
      <style>{GLOBAL_CSS}</style>

      {screen === "setup" && (
        <RepoSetup onReady={handleReady} />
      )}

      {screen === "camera" && activeIndex && (
        <CameraView
          indexId={activeIndex}
          repoName={repoName}
          onBack={() => setScreen("setup")}
        />
      )}
    </>
  );
}
