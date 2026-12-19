const API_BASE = import.meta.env.VITE_API_BASE || '';
const TOKEN_STORAGE_KEY = 'jp_auth_token';

export function getStoredAuthToken() {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY) || '';
  } catch {
    return '';
  }
}

export function setStoredAuthToken(token) {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage quota / privacy mode errors
  }
}

function authHeaders(extra = {}) {
  const token = getStoredAuthToken();
  return token ? { ...extra, Authorization: `Bearer ${token}` } : { ...extra };
}

async function handleResponse(res) {
  if (!res.ok) {
    let detail =
      res.status >= 500
        ? `Backend service unavailable or returned HTTP ${res.status}. Ensure FastAPI is running on port 8000.`
        : `Request failed (HTTP ${res.status})`;
    try {
      const data = await res.json();
      if (typeof data?.detail === 'string') {
        detail = data.detail;
      } else if (Array.isArray(data?.detail)) {
        detail = data.detail.map((item) => item?.msg || JSON.stringify(item)).join('; ');
      }
    } catch {
      // Non-JSON error bodies (for example proxy errors when FastAPI is stopped)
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
    headers: authHeaders(),
    body: formData,
  });
  return handleResponse(res);
}

export async function loadSyntheticDemo(replace = true) {
  const res = await fetch(`${API_BASE}/api/data/upload?demo=true&replace=${replace}`, {
    method: 'POST',
    headers: authHeaders(),
  });
  return handleResponse(res);
}

export async function runAnalysis(reanalyzeAll = true) {
  const res = await fetch(`${API_BASE}/api/analyze`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ reanalyze_all: reanalyzeAll }),
  });
  return handleResponse(res);
}

export async function fetchDashboard() {
  const res = await fetch(`${API_BASE}/api/dashboard`, { headers: authHeaders() });
  return handleResponse(res);
}

export async function fetchSessions(filters = {}) {
  const params = new URLSearchParams();
  if (filters.search) params.set('search', filters.search);
  if (filters.status) params.set('status', filters.status);
  if (filters.friction_category) params.set('friction_category', filters.friction_category);
  if (filters.risk_level) params.set('risk_level', filters.risk_level);
  params.set('limit', String(filters.limit || 500));
  const qs = params.toString();
  const res = await fetch(`${API_BASE}/api/sessions${qs ? `?${qs}` : ''}`, { headers: authHeaders() });
  return handleResponse(res);
}

export async function fetchSessionDetail(sessionId) {
  const res = await fetch(`${API_BASE}/api/sessions/${encodeURIComponent(sessionId)}`, {
    headers: authHeaders(),
  });
  return handleResponse(res);
}

export async function fetchFrictionFindings(filters = {}) {
  const params = new URLSearchParams();
  if (filters.category) params.set('category', filters.category);
  if (filters.risk_level) params.set('risk_level', filters.risk_level);
  if (filters.min_score) params.set('min_score', String(filters.min_score));
  const qs = params.toString();
  const res = await fetch(`${API_BASE}/api/friction${qs ? `?${qs}` : ''}`, { headers: authHeaders() });
  return handleResponse(res);
}

export async function updateRecoveryAction(recoveryId, payload) {
  const res = await fetch(`${API_BASE}/api/recovery/${recoveryId}`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function fetchReport() {
  const res = await fetch(`${API_BASE}/api/reports`, { headers: authHeaders() });
  return handleResponse(res);
}

/* --- JourneyPulse AI 2.0 API Helpers --- */

export async function ingestEvents(payload) {
  const res = await fetch(`${API_BASE}/api/events`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function fetchRecentEvents({ limit = 50, since = '', eventType = '' } = {}) {
  const params = new URLSearchParams();
  params.set('limit', String(limit));
  if (since) params.set('since', since);
  if (eventType) params.set('event_type', eventType);
  const res = await fetch(`${API_BASE}/api/events/recent?${params.toString()}`, {
    headers: authHeaders(),
  });
  return handleResponse(res);
}

export async function compareRecoveryScenarios(payload) {
  const res = await fetch(`${API_BASE}/api/simulator/compare`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function fetchSystemStatus() {
  const res = await fetch(`${API_BASE}/api/system/status`, { headers: authHeaders() });
  return handleResponse(res);
}

export async function fetchAuditEvents(limit = 50) {
  const res = await fetch(`${API_BASE}/api/audit?limit=${limit}`, { headers: authHeaders() });
  return handleResponse(res);
}

export function getSampleCsvUrl() {
  return `${API_BASE}/api/data/sample-csv`;
}

/* --- AI Customer Assistant, NLP Eval & Auth/Admin Helpers --- */

export async function askCustomerAssistant({ message, session_id = null }) {
  const res = await fetch(`${API_BASE}/api/assistant/respond`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ message, session_id }),
  });
  return handleResponse(res);
}

export async function fetchNlpEvaluation() {
  const res = await fetch(`${API_BASE}/api/nlp/evaluation`, { headers: authHeaders() });
  return handleResponse(res);
}

export async function fetchAuthMe() {
  const res = await fetch(`${API_BASE}/api/auth/me`, { headers: authHeaders() });
  return handleResponse(res);
}

export async function bootstrapAdmin({ username, password }) {
  const res = await fetch(`${API_BASE}/api/auth/bootstrap`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
  const data = await handleResponse(res);
  if (data?.access_token) setStoredAuthToken(data.access_token);
  return data;
}

export async function loginUser({ username, password }) {
  const res = await fetch(`${API_BASE}/api/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
  const data = await handleResponse(res);
  if (data?.access_token) setStoredAuthToken(data.access_token);
  return data;
}

export function logoutUser() {
  setStoredAuthToken('');
}

export async function fetchAdminUsers() {
  const res = await fetch(`${API_BASE}/api/admin/users`, { headers: authHeaders() });
  return handleResponse(res);
}

export async function createAdminUser(payload) {
  const res = await fetch(`${API_BASE}/api/admin/users`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function maskStoredPii() {
  const res = await fetch(`${API_BASE}/api/admin/privacy/mask-pii`, {
    method: 'POST',
    headers: authHeaders(),
  });
  return handleResponse(res);
}

export async function dispatchRecoveryAction(recoveryId, payload = {}) {
  const res = await fetch(`${API_BASE}/api/recovery/${recoveryId}/dispatch`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function fetchSuppressionList() {
  const res = await fetch(`${API_BASE}/api/admin/suppression`, { headers: authHeaders() });
  return handleResponse(res);
}

export async function addSuppressionEntry(payload) {
  const res = await fetch(`${API_BASE}/api/admin/suppression`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function evaluateHistoricalPaymentModel(file) {
  const formData = new FormData();
  formData.append('file', file);
  const res = await fetch(`${API_BASE}/api/ml/evaluate-payment-model`, {
    method: 'POST',
    headers: authHeaders(),
    body: formData,
  });
  return handleResponse(res);
}
