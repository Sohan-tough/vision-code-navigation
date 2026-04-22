/**
 * components/RepoSetup.jsx
 * ─────────────────────────
 * Screen shown before the camera view.
 * Lets the user connect a GitHub repo or upload a ZIP.
 */

import React, { useState, useEffect } from "react";
import { indexGitHub, uploadRepo, listIndexes } from "../utils/api";

export default function RepoSetup({ onReady }) {
  const [tab, setTab] = useState("github");
  const [url, setUrl] = useState("");
  const [indexId, setIndexId] = useState("");
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState(null);
  const [indexes, setIndexes] = useState([]);

  // Add scrollbar styles for mobile
  useEffect(() => {
    const style = document.createElement('style');
    style.textContent = `
      .index-list-scroll {
        -webkit-overflow-scrolling: touch;
        scroll-behavior: smooth;
      }
      .index-list-scroll::-webkit-scrollbar {
        width: 6px;
      }
      .index-list-scroll::-webkit-scrollbar-track {
        background: rgba(255,255,255,0.05);
        border-radius: 3px;
      }
      .index-list-scroll::-webkit-scrollbar-thumb {
        background: rgba(0,229,255,0.3);
        border-radius: 3px;
      }
      .index-list-scroll::-webkit-scrollbar-thumb:hover {
        background: rgba(0,229,255,0.5);
      }
      /* Mobile-specific improvements */
      @media (max-width: 768px) {
        .index-list-scroll {
          max-height: 60vh !important;
          min-height: 250px !important;
        }
      }
    `;
    document.head.appendChild(style);
    return () => document.head.removeChild(style);
  }, []);

  useEffect(() => {
    listIndexes().then(({ data }) => {
      if (data?.indexes) setIndexes(data.indexes);
    });
  }, []);

  async function handleGitHub(e) {
    e.preventDefault();
    if (!url.trim()) return;
    setLoading(true);
    setMessage(null);
    const { data, error } = await indexGitHub(url, indexId);
    setLoading(false);
    if (error) return setMessage({ type: "error", text: error });
    setMessage({ type: "ok", text: `Indexed ${data.meta.total_chunks} chunks!` });
    const idx = data.index_id;
    setIndexes((prev) => [...prev.filter((i) => i.index_id !== idx), data.meta]);
  }

  async function handleUpload(e) {
    e.preventDefault();
    if (!file) return;
    setLoading(true);
    setMessage(null);
    const { data, error } = await uploadRepo(file, indexId);
    setLoading(false);
    if (error) return setMessage({ type: "error", text: error });
    setMessage({ type: "ok", text: `Indexed ${data.meta.total_chunks} chunks!` });
    const idx = data.index_id;
    setIndexes((prev) => [...prev.filter((i) => i.index_id !== idx), data.meta]);
  }

  return (
    <div style={s.root}>
      <div style={s.card}>
        <h1 style={s.title}>🔭 Vision Code Nav</h1>
        <p style={s.sub}>Connect a repository to begin</p>

        {/* Tabs */}
        <div style={s.tabs}>
          {["github", "upload"].map((t) => (
            <button
              key={t}
              style={{ ...s.tab, ...(tab === t ? s.tabActive : {}) }}
              onClick={() => setTab(t)}
            >
              {t === "github" ? "GitHub URL" : "Upload ZIP"}
            </button>
          ))}
        </div>

        {tab === "github" ? (
          <form onSubmit={handleGitHub} style={s.form}>
            <input
              style={s.input}
              placeholder="https://github.com/user/repo"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
            />
            <input
              style={s.input}
              placeholder="Index ID (optional)"
              value={indexId}
              onChange={(e) => setIndexId(e.target.value)}
            />
            <button style={s.btn} disabled={loading} type="submit">
              {loading ? "Indexing…" : "Index Repository"}
            </button>
          </form>
        ) : (
          <form onSubmit={handleUpload} style={s.form}>
            <label style={s.fileLabel}>
              {file ? file.name : "Choose .zip file"}
              <input
                type="file"
                accept=".zip"
                style={{ display: "none" }}
                onChange={(e) => setFile(e.target.files[0])}
              />
            </label>
            <input
              style={s.input}
              placeholder="Index ID (optional)"
              value={indexId}
              onChange={(e) => setIndexId(e.target.value)}
            />
            <button style={s.btn} disabled={loading || !file} type="submit">
              {loading ? "Indexing…" : "Upload & Index"}
            </button>
          </form>
        )}

        {message && (
          <div style={{ ...s.msg, background: message.type === "ok" ? "#1b5e20" : "#b71c1c" }}>
            {message.text}
          </div>
        )}

        {/* Existing indexes */}
        {indexes.length > 0 && (
          <div style={s.indexList} className="index-list-scroll">
            <p style={s.indexTitle}>Available indexes</p>
            {indexes.map((idx) => (
              <button
                key={idx.index_id}
                style={s.indexBtn}
                onClick={() => onReady(idx.index_id, idx.repo_name)}
              >
                <span style={s.indexName}>{idx.repo_name}</span>
                <span style={s.indexMeta}>
                  {idx.total_chunks} chunks · {idx.files_indexed} files
                </span>
                <span style={s.indexId}>id: {idx.index_id}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

const s = {
  root: {
    minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center",
    background: "#070a10", padding: 16,
  },
  card: {
    width: "100%", maxWidth: 420,
    background: "#0d1117", borderRadius: 20,
    padding: "28px 24px",
    border: "1px solid rgba(255,255,255,0.06)",
  },
  title: { margin: 0, fontSize: 26, fontWeight: 800, color: "#e8eaf6", letterSpacing: "-0.5px" },
  sub: { margin: "6px 0 20px", color: "#546e7a", fontSize: 14 },
  tabs: { display: "flex", gap: 6, marginBottom: 16 },
  tab: {
    flex: 1, padding: "8px 0", border: "1px solid rgba(255,255,255,0.1)",
    borderRadius: 10, background: "transparent", color: "#78909c",
    cursor: "pointer", fontSize: 13, fontWeight: 600,
  },
  tabActive: { background: "#00e5ff22", borderColor: "#00e5ff", color: "#00e5ff" },
  form: { display: "flex", flexDirection: "column", gap: 10 },
  input: {
    padding: "11px 14px", borderRadius: 10,
    border: "1px solid rgba(255,255,255,0.1)",
    background: "rgba(255,255,255,0.04)", color: "#e8eaf6",
    fontSize: 14, outline: "none",
  },
  fileLabel: {
    padding: "11px 14px", borderRadius: 10,
    border: "1px dashed rgba(0,229,255,0.4)",
    color: "#80cbc4", fontSize: 13, cursor: "pointer",
    textAlign: "center",
  },
  btn: {
    padding: "12px", borderRadius: 10, border: "none",
    background: "linear-gradient(135deg, #00e5ff, #7c4dff)",
    color: "#fff", fontWeight: 700, fontSize: 15, cursor: "pointer",
  },
  msg: { marginTop: 10, padding: "10px 14px", borderRadius: 10, fontSize: 13, color: "#fff" },
  indexList: { 
    marginTop: 20, 
    borderTop: "1px solid rgba(255,255,255,0.06)", 
    paddingTop: 16,
    maxHeight: "50vh",
    minHeight: "200px",
    overflowY: "auto",
    overflowX: "hidden",
    WebkitOverflowScrolling: "touch", // Smooth scrolling on iOS
    scrollbarWidth: "thin",
    scrollbarColor: "rgba(0,229,255,0.3) transparent",
    // Better mobile scrolling
    touchAction: "pan-y",
    // Ensure scrollable area is properly sized
    position: "relative"
  },
  indexTitle: { margin: "0 0 10px", fontSize: 11, color: "#546e7a", textTransform: "uppercase", letterSpacing: "0.1em" },
  indexBtn: {
    width: "100%", display: "flex", flexDirection: "column", alignItems: "flex-start",
    padding: "10px 14px", marginBottom: 8,
    background: "rgba(0,229,255,0.05)", border: "1px solid rgba(0,229,255,0.2)",
    borderRadius: 12, cursor: "pointer", color: "inherit", textAlign: "left",
  },
  indexName: { fontSize: 14, fontWeight: 700, color: "#80cbc4" },
  indexMeta: { fontSize: 11, color: "#546e7a", marginTop: 2 },
  indexId: { fontSize: 10, color: "#37474f", marginTop: 1 },
};
