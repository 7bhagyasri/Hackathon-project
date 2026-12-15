const API_BASE = import.meta.env.VITE_API_BASE || '';

async function handleResponse(res) {
  if (!res.ok) {
    let detail =
      res.status >= 500
        ? `Backend service unavailable or returned HTTP ${res.status}. Ensure FastAPI is running on port 8000.`
        : `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) detail = data.detail;
    } catch {
      // ignore non-json error bodies (e.g. proxy error when backend is down)
    }
    throw new Error(detail);
  }
  return res.json();
}

export async function uploadCsvFile(file, replace = true) {
  const formData = new FormData();
  formData.append('file', file);
  const res = await fetch(`${API_BASE}/api/data/upload?replace=${replace}`, {
    method: 'POST',
    body: formData,
  });
  return handleResponse(res);
}

export async function loadSyntheticDemo(replace = true) {
  const res = await fetch(`${API_BASE}/api/data/upload?demo=true&replace=${replace}`, {
    method: 'POST',
  });
  return handleResponse(res);
}

export async function runAnalysis(reanalyzeAll = true) {
  const res = await fetch(`${API_BASE}/api/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ reanalyze_all: reanalyzeAll }),
  });
  return handleResponse(res);
}

export async function fetchDashboard() {
  const res = await fetch(`${API_BASE}/api/dashboard`);
  return handleResponse(res);
}

export async function fetchSessions(filters = {}) {
  const params = new URLSearchParams();
  if (filters.search) params.set('search', filters.search);
  if (filters.status) params.set('status', filters.status);
  if (filters.friction_category) params.set('friction_category', filters.friction_category);
  if (filters.risk_level) params.set('risk_level', filters.risk_level);
  const qs = params.toString();
  const res = await fetch(`${API_BASE}/api/sessions${qs ? `?${qs}` : ''}`);
  return handleResponse(res);
}

export async function fetchSessionDetail(sessionId) {
  const res = await fetch(`${API_BASE}/api/sessions/${encodeURIComponent(sessionId)}`);
  return handleResponse(res);
}

export async function fetchFrictionFindings(filters = {}) {
  const params = new URLSearchParams();
  if (filters.category) params.set('category', filters.category);
  if (filters.risk_level) params.set('risk_level', filters.risk_level);
  if (filters.min_score) params.set('min_score', String(filters.min_score));
  const qs = params.toString();
  const res = await fetch(`${API_BASE}/api/friction${qs ? `?${qs}` : ''}`);
  return handleResponse(res);
}

export async function updateRecoveryAction(recoveryId, payload) {
  const res = await fetch(`${API_BASE}/api/recovery/${recoveryId}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function fetchReport() {
  const res = await fetch(`${API_BASE}/api/reports`);
  return handleResponse(res);
}
