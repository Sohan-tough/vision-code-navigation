/**
 * utils/api.js
 * ────────────
 * Thin wrapper around fetch for the Vision Code Nav backend.
 * All functions return { data, error }.
 */

const BASE = process.env.REACT_APP_API_URL || "";

async function post(path, body) {
  try {
    const res = await fetch(`${BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) return { data: null, error: data.detail || "Request failed" };
    return { data, error: null };
  } catch (err) {
    return { data: null, error: err.message };
  }
}

async function get(path) {
  try {
    const res = await fetch(`${BASE}${path}`);
    const data = await res.json();
    if (!res.ok) return { data: null, error: data.detail || "Request failed" };
    return { data, error: null };
  } catch (err) {
    return { data: null, error: err.message };
  }
}

// ── Index endpoints ───────────────────────────────────────────────────────

export async function indexGitHub(githubUrl, indexId) {
  return post("/api/index/github", { github_url: githubUrl, index_id: indexId || undefined });
}

export async function listIndexes() {
  return get("/api/index/list");
}

export async function uploadRepo(file, indexId) {
  const fd = new FormData();
  fd.append("file", file);
  if (indexId) fd.append("index_id", indexId);
  try {
    const res = await fetch(`${BASE}/api/index/upload`, { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) return { data: null, error: data.detail || "Upload failed" };
    return { data, error: null };
  } catch (err) {
    return { data: null, error: err.message };
  }
}

// ── Vision endpoints ──────────────────────────────────────────────────────

export async function analyseFrame(imageBase64) {
  return post("/api/vision/analyse", { image_base64: imageBase64 });
}

export async function queryVision({ imageBase64, tapX, tapY, indexId, topK = 8 }) {
  return post("/api/vision/query", {
    image_base64: imageBase64,
    tap_x: tapX,
    tap_y: tapY,
    index_id: indexId,
    top_k: topK,
  });
}
