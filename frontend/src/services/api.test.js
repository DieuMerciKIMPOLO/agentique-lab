import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, websocketUrl } from './api.js';

afterEach(() => vi.unstubAllGlobals());

describe('service API', () => {
  it('construit une URL WebSocket cohérente', () => {
    expect(websocketUrl('session_123')).toBe('ws://localhost:8000/ws/sessions/session_123');
  });

  it('ajoute le jeton stocké à l’URL WebSocket (auth vocale v0.6.0)', async () => {
    const { setToken, clearToken } = await import('./api.js');
    setToken('jeton-ws', { email: 'a@example.com' });
    try {
      expect(websocketUrl('session_123')).toBe('ws://localhost:8000/ws/sessions/session_123?token=jeton-ws');
    } finally {
      clearToken();
    }
  });

  it('envoie une requête JSON et retourne la réponse', async () => {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      status: 201,
      json: async () => ({ id: 'task_1' }),
    }));
    vi.stubGlobal('fetch', fetchMock);

    await expect(api.createTask({ type: 'demo_long' })).resolves.toEqual({ id: 'task_1' });
    expect(fetchMock).toHaveBeenCalledWith(
      'http://localhost:8000/api/tasks',
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ type: 'demo_long' }) }),
    );
  });

  it('transforme une erreur API en message lisible', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({
      ok: false,
      status: 403,
      json: async () => ({ detail: 'Approbation requise' }),
    })));

    await expect(api.health()).rejects.toThrow('Approbation requise');
  });

  it('récupère le snapshot d’observabilité', async () => {
    const fetchMock = vi.fn(async () => ({ ok: true, status: 200, json: async () => ({ http: { requests: 1 } }) }));
    vi.stubGlobal('fetch', fetchMock);
    await expect(api.observability()).resolves.toEqual({ http: { requests: 1 } });
    expect(fetchMock.mock.calls[0][0]).toBe('http://localhost:8000/api/observability');
  });

  it('encode les paramètres de session', async () => {
    const fetchMock = vi.fn(async () => ({ ok: true, status: 200, json: async () => [] }));
    vi.stubGlobal('fetch', fetchMock);

    await api.tasks('session avec espace');
    expect(fetchMock.mock.calls[0][0]).toContain('session_id=session%20avec%20espace');
  });
});

describe('authentification du service API', () => {
  it('ajoute l’en-tête Authorization quand un jeton est stocké', async () => {
    const { setToken, clearToken } = await import('./api.js');
    setToken('jeton-de-test', { email: 'a@example.com' });
    const fetchMock = vi.fn(async () => ({ ok: true, status: 200, json: async () => [] }));
    vi.stubGlobal('fetch', fetchMock);
    await api.tasks('session_1');
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe('Bearer jeton-de-test');
    clearToken();
  });

  it('connecte un utilisateur via /api/auth/login', async () => {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({ token: 't', user: { email: 'a@example.com' } }),
    }));
    vi.stubGlobal('fetch', fetchMock);
    await expect(api.login({ email: 'a@example.com', password: 'x' })).resolves.toEqual({
      token: 't',
      user: { email: 'a@example.com' },
    });
    expect(fetchMock.mock.calls[0][0]).toBe('http://localhost:8000/api/auth/login');
  });
});
