import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import TasksPanel from './TasksPanel.jsx';
import { api } from '../services/api.js';

vi.mock('../services/api.js', () => ({
  api: { createTask: vi.fn(), cancelTask: vi.fn() },
}));

const runningTask = {
  id: 'task_1',
  type: 'demo_long',
  status: 'running',
  progress: 40,
  message: 'Analyse en cours',
  attempts: 1,
  correlation_id: 'corr_1',
  result: null,
  error: null,
};

describe('TasksPanel', () => {
  beforeEach(() => vi.clearAllMocks());

  it('affiche une tâche et permet son annulation', async () => {
    const onActivity = vi.fn();
    api.cancelTask.mockResolvedValue({});
    render(<TasksPanel tasks={[runningTask]} session={{ id: 'session_1' }} onActivity={onActivity} setError={vi.fn()} />);

    expect(screen.getByText('En cours')).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: 'Annuler' }));
    expect(api.cancelTask).toHaveBeenCalledWith('task_1');
    expect(onActivity).toHaveBeenCalledOnce();
  });

  it('lance une tâche longue pour la session courante', async () => {
    api.createTask.mockResolvedValue({});
    render(<TasksPanel tasks={[]} session={{ id: 'session_1' }} onActivity={vi.fn()} setError={vi.fn()} />);

    await userEvent.click(screen.getByRole('button', { name: 'Lancer une tâche longue' }));
    expect(api.createTask).toHaveBeenCalledWith(expect.objectContaining({ session_id: 'session_1' }));
  });
});
