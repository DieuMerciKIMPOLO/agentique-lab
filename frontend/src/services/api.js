const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

const TOKEN_KEY = 'agentique-lab-token';
const USER_KEY = 'agentique-lab-user';

export function getToken() {
  try { return window.localStorage.getItem(TOKEN_KEY); } catch { return null; }
}

export function setToken(token, user) {
  try {
    if (token) window.localStorage.setItem(TOKEN_KEY, token);
    if (user) window.localStorage.setItem(USER_KEY, JSON.stringify(user));
  } catch { /* stockage indisponible : session mémoire uniquement */ }
}

export function getStoredUser() {
  try {
    const raw = window.localStorage.getItem(USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch { return null; }
}

export function clearToken() {
  try {
    window.localStorage.removeItem(TOKEN_KEY);
    window.localStorage.removeItem(USER_KEY);
  } catch { /* ignore */ }
}

export function websocketUrl(sessionId) {
  const url = new URL(API_URL);
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  url.pathname = `/ws/sessions/${sessionId}`;
  // Depuis la v0.6.0, la WebSocket vocale exige le jeton quand
  // l'authentification est active côté backend : les navigateurs ne
  // peuvent pas poser d'en-tête Authorization sur une WebSocket, le
  // jeton transite donc en paramètre d'URL.
  const token = getToken();
  if (token) url.searchParams.set('token', token);
  return url.toString();
}

async function request(path, options = {}) {
  const token = getToken();
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || `Erreur API ${response.status}`);
  }
  return data;
}

const post = (path, body) => request(path, { method: 'POST', body: JSON.stringify(body) });

export const api = {
  health: () => request('/api/health'),
  authConfig: () => request('/api/auth/config'),
  login: (body) => post('/api/auth/login', body),
  register: (body) => post('/api/auth/register', body),
  me: () => request('/api/auth/me'),
  observability: () => request('/api/observability'),
  createSession: () => post('/api/sessions', { title: 'Session agentique-lab' }),
  tasks: (sessionId) => request(`/api/tasks?session_id=${encodeURIComponent(sessionId)}`),
  events: (sessionId) => request(`/api/events?session_id=${encodeURIComponent(sessionId)}&limit=80`),
  createTask: (body) => post('/api/tasks', body),
  cancelTask: (taskId) => post(`/api/tasks/${taskId}/cancel`, {}),
  incidentExamples: () => request('/api/examples/incidents'),
  analyzeIncident: (body) => post('/api/incidents/analyze', body),
  approveIncident: (incidentId, approved) =>
    post(`/api/incidents/${incidentId}/approval`, { approved, comment: '' }),
  documents: () => request('/api/documents'),
  addDocument: (body) => post('/api/documents', body),
  ragAnswer: (body) => post('/api/rag/answer', body),
  tools: () => request('/api/tools'),
  invokeTool: (name, body) => post(`/api/tools/${encodeURIComponent(name)}/invoke`, body),
};
