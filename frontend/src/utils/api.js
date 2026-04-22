/**
 * utils/api.js
 * ────────────
 * Thin wrapper around fetch for the Vision Code Nav backend.
 * All functions return { data, error }.
 */

// Detect if we're running through ngrok and use appropriate backend URL
const getBaseUrl = () => {
  if (window.location.hostname.includes('ngrok-free.dev')) {
    // When accessed through ngrok, use the network IP for backend
    return "http://192.168.0.107:8000";
  }
  return process.env.REACT_APP_API_URL || "";
};

const BASE = getBaseUrl();

async function post(path, body) {
  try {
    const res = await fetch(`${BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) {
      // Handle FastAPI validation errors (422)
      if (res.status === 422 && data.detail && Array.isArray(data.detail)) {
        const errorMessages = data.detail.map(err => `${err.loc.join('.')}: ${err.msg}`);
        return { data: null, error: errorMessages.join(', ') };
      }
      return { data: null, error: data.detail || "Request failed" };
    }
    return { data, error: null };
  } catch (err) {
    return { data: null, error: err.message };
  }
}

async function get(path) {
  try {
    const res = await fetch(`${BASE}${path}`);
    const data = await res.json();
    if (!res.ok) {
      // Handle FastAPI validation errors (422)
      if (res.status === 422 && data.detail && Array.isArray(data.detail)) {
        const errorMessages = data.detail.map(err => `${err.loc.join('.')}: ${err.msg}`);
        return { data: null, error: errorMessages.join(', ') };
      }
      return { data: null, error: data.detail || "Request failed" };
    }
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
    if (!res.ok) {
      // Handle FastAPI validation errors (422)
      if (res.status === 422 && data.detail && Array.isArray(data.detail)) {
        const errorMessages = data.detail.map(err => `${err.loc.join('.')}: ${err.msg}`);
        return { data: null, error: errorMessages.join(', ') };
      }
      return { data: null, error: data.detail || "Upload failed" };
    }
    return { data, error: null };
  } catch (err) {
    return { data: null, error: err.message };
  }
}

// ── Vision endpoints ──────────────────────────────────────────────────────

export async function queryVision({
  imageBase64,
  boxX,
  boxY,
  boxWidth,
  boxHeight,
  indexId,
  topK = 8,
}) {
  return post("/api/vision/query", {
    image_base64: imageBase64,
    box_x: boxX,
    box_y: boxY,
    box_width: boxWidth,
    box_height: boxHeight,
    index_id: indexId,
    top_k: topK,
  });
}
