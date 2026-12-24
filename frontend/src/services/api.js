const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export function websocketUrl(sessionId) {
  const url = new URL(API_URL);
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  url.pathname = `/ws/sessions/${sessionId}`;
  return url.toString();
}

async function request(path, options = {}) {
  const response = await fetch(`${API_URL}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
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
