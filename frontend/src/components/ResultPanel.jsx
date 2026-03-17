/**
 * components/ResultPanel.jsx
 * ───────────────────────────
 * Slides up from the bottom of the screen to show:
 *   - File path + line range
 *   - Code snippet with syntax highlighting
 *   - LLM explanation
 *   - Confidence badge + related files
 */

import React from "react";

const CONFIDENCE_COLORS = {
  high:   { bg: "#00c853", label: "High confidence" },
  medium: { bg: "#ffd600", label: "Medium confidence" },
  low:    { bg: "#ff6d00", label: "Low confidence" },
};

export default function ResultPanel({ result, query, onClose }) {
  if (!result) return null;

  const conf = CONFIDENCE_COLORS[result.confidence] || CONFIDENCE_COLORS.low;

  return (
    <div style={styles.backdrop} onClick={onClose}>
      <div style={styles.panel} onClick={(e) => e.stopPropagation()}>

        {/* ── Header ── */}
        <div style={styles.header}>
          <div style={styles.handle} />
          <span style={styles.tag}>Code Located</span>
          <button style={styles.closeBtn} onClick={onClose}>✕</button>
        </div>

        {/* ── Query ── */}
        <div style={styles.queryBox}>
          <span style={styles.queryLabel}>Query</span>
          <p style={styles.queryText}>{query}</p>
        </div>

        {/* ── File location ── */}
        <div style={styles.locationRow}>
          <span style={styles.fileIcon}>📄</span>
          <div>
            <div style={styles.filePath}>{result.file_path}</div>
            <div style={styles.lineRange}>
              Lines {result.start_line} – {result.end_line}
              &nbsp;·&nbsp;
              <span style={styles.langBadge}>{result.language}</span>
            </div>
          </div>
          <div style={{ ...styles.confBadge, background: conf.bg }}>
            {conf.label}
          </div>
        </div>

        {/* ── Code snippet ── */}
        <div style={styles.snippetBox}>
          <div style={styles.snippetHeader}>
            <span style={styles.snippetTitle}>Source Code</span>
            <button
              style={styles.copyBtn}
              onClick={() => navigator.clipboard?.writeText(result.snippet)}
            >
              Copy
            </button>
          </div>
          <pre style={styles.pre}>
            <code>{result.snippet}</code>
          </pre>
        </div>

        {/* ── Explanation ── */}
        <div style={styles.explanationBox}>
          <span style={styles.explanationLabel}>🤖 AI Explanation</span>
          <p style={styles.explanationText}>{result.explanation}</p>
        </div>

        {/* ── Related files ── */}
        {result.related_files?.length > 0 && (
          <div style={styles.relatedBox}>
            <span style={styles.relatedLabel}>Related files</span>
            <div style={styles.relatedList}>
              {result.related_files.map((f, i) => (
                <span key={i} style={styles.relatedFile}>{f}</span>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

// ── Styles ─────────────────────────────────────────────────────────────────

const styles = {
  backdrop: {
    position: "fixed", inset: 0,
    background: "rgba(0,0,0,0.55)",
    zIndex: 100,
    display: "flex",
    alignItems: "flex-end",
  },
  panel: {
    width: "100%",
    maxHeight: "80vh",
    overflowY: "auto",
    background: "#0f1117",
    borderRadius: "18px 18px 0 0",
    padding: "0 0 32px",
    color: "#e8eaf6",
    fontFamily: "'Fira Code', 'Courier New', monospace",
    animation: "slideUp 0.3s ease",
  },
  header: {
    position: "sticky", top: 0,
    background: "#0f1117",
    display: "flex",
    alignItems: "center",
    padding: "12px 16px 8px",
    borderBottom: "1px solid rgba(255,255,255,0.07)",
    gap: 8,
    zIndex: 10,
  },
  handle: {
    width: 36, height: 4,
    background: "#444",
    borderRadius: 2,
    position: "absolute",
    top: 8, left: "50%",
    transform: "translateX(-50%)",
  },
  tag: {
    fontSize: 13, fontWeight: 700,
    color: "#00e5ff",
    letterSpacing: "0.05em",
    flex: 1, textAlign: "center",
  },
  closeBtn: {
    background: "none", border: "none",
    color: "#888", fontSize: 16, cursor: "pointer",
    padding: "2px 6px",
  },
  queryBox: {
    margin: "12px 16px 0",
    background: "rgba(255,255,255,0.04)",
    borderRadius: 10, padding: "8px 12px",
    borderLeft: "3px solid #00e5ff",
  },
  queryLabel: { fontSize: 10, color: "#00e5ff", textTransform: "uppercase", letterSpacing: "0.1em" },
  queryText: { margin: "4px 0 0", fontSize: 13, color: "#cfd8dc", fontFamily: "sans-serif" },
  locationRow: {
    display: "flex", alignItems: "flex-start", gap: 10,
    margin: "12px 16px",
    background: "rgba(255,255,255,0.04)",
    borderRadius: 10, padding: "10px 12px",
  },
  fileIcon: { fontSize: 20, marginTop: 2 },
  filePath: { fontSize: 13, color: "#80cbc4", fontWeight: 600, wordBreak: "break-all" },
  lineRange: { fontSize: 11, color: "#78909c", marginTop: 2 },
  langBadge: {
    background: "rgba(0,229,255,0.15)", color: "#00e5ff",
    padding: "1px 6px", borderRadius: 4, fontSize: 10,
  },
  confBadge: {
    marginLeft: "auto", alignSelf: "flex-start",
    padding: "3px 8px", borderRadius: 12,
    fontSize: 10, fontWeight: 700, color: "#000",
    whiteSpace: "nowrap",
  },
  snippetBox: {
    margin: "0 16px 12px",
    borderRadius: 10,
    overflow: "hidden",
    border: "1px solid rgba(255,255,255,0.08)",
  },
  snippetHeader: {
    background: "#1a1d27",
    display: "flex", justifyContent: "space-between", alignItems: "center",
    padding: "6px 12px",
  },
  snippetTitle: { fontSize: 11, color: "#78909c", textTransform: "uppercase", letterSpacing: "0.08em" },
  copyBtn: {
    fontSize: 11, padding: "2px 10px",
    background: "rgba(0,229,255,0.15)", border: "none",
    borderRadius: 6, color: "#00e5ff", cursor: "pointer",
  },
  pre: {
    margin: 0, padding: "12px",
    background: "#12141f",
    overflowX: "auto",
    fontSize: 12, lineHeight: 1.6,
    color: "#c5e1a5",
    maxHeight: 220,
  },
  explanationBox: {
    margin: "0 16px 12px",
    background: "rgba(255,255,255,0.04)",
    borderRadius: 10, padding: "10px 12px",
  },
  explanationLabel: { fontSize: 12, fontWeight: 700, color: "#ce93d8" },
  explanationText: {
    margin: "6px 0 0", fontSize: 13, color: "#cfd8dc",
    fontFamily: "sans-serif", lineHeight: 1.6,
  },
  relatedBox: { margin: "0 16px" },
  relatedLabel: { fontSize: 11, color: "#78909c", textTransform: "uppercase", letterSpacing: "0.08em" },
  relatedList: { display: "flex", flexWrap: "wrap", gap: 6, marginTop: 6 },
  relatedFile: {
    fontSize: 11, padding: "3px 8px",
    background: "rgba(255,255,255,0.06)",
    borderRadius: 6, color: "#90a4ae",
  },
};
