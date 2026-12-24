import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import ObservabilityPanel from './ObservabilityPanel.jsx';

describe('ObservabilityPanel', () => {
  it('affiche les KPI et les erreurs agrégées', () => {
    render(
      <ObservabilityPanel
        data={{
          tracing: { enabled: false },
          http: { requests: 42, errors: 2, latency: { count: 42, average_seconds: 0.02, p95_seconds: 0.08 } },
          tasks: { completed: 5, failed: 1, retries: 2 },
          llm: { calls: 3, fallbacks: 1, latency: { p95_seconds: 0.5 } },
          tools: { calls: 4, errors: 1 },
          websocket: { active_connections: 1 },
          runtime: { workers_active: 2, queue_depth: 1, tasks_running: 1 },
          recent_errors: [{ timestamp: '2026-12-24T20:00:00Z', source: 'http', error_type: 'HttpError', status: 403 }],
        }}
      />,
    );

    expect(screen.getByText('Santé du harness')).toBeTruthy();
    expect(screen.getByText('42')).toBeTruthy();
    expect(screen.getByText(/p95 80 ms/)).toBeTruthy();
    expect(screen.getByText(/HttpError/)).toBeTruthy();
    expect(screen.getByText(/Grafana avec Prometheus, Loki et Tempo/)).toBeTruthy();
  });

  it('reste lisible pendant le chargement', () => {
    render(<ObservabilityPanel data={null} />);
    expect(screen.getByText('Chargement…')).toBeTruthy();
    expect(screen.getByText('Aucune erreur récente enregistrée.')).toBeTruthy();
  });
});
