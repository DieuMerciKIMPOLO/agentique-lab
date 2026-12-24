import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import ToolsPanel from './ToolsPanel.jsx';
import { api } from '../services/api.js';

vi.mock('../services/api.js', () => ({ api: { invokeTool: vi.fn() } }));

const sensitiveTool = {
  name: 'incident.approve_fix',
  description: 'Approuve un correctif',
  permission: 'write',
  requires_approval: true,
  input_schema: { type: 'object' },
};

describe('ToolsPanel', () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(() => vi.restoreAllMocks());

  it("n'invoque pas un outil sensible sans confirmation", async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(false);
    render(<ToolsPanel tools={[sensitiveTool]} session={{ id: 's1' }} onActivity={vi.fn()} setError={vi.fn()} />);

    await userEvent.click(screen.getByRole('button', { name: /Invoquer avec/ }));
    expect(api.invokeTool).not.toHaveBeenCalled();
  });

  it('invoque un outil sensible après confirmation explicite', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    api.invokeTool.mockResolvedValue({ result: { status: 'approved' } });
    render(<ToolsPanel tools={[sensitiveTool]} session={{ id: 's1' }} onActivity={vi.fn()} setError={vi.fn()} />);

    await userEvent.click(screen.getByRole('button', { name: /Invoquer avec/ }));
    expect(api.invokeTool).toHaveBeenCalledWith(
      'incident.approve_fix',
      expect.objectContaining({ approved: true, session_id: 's1' }),
    );
    expect(await screen.findByText(/approved/)).toBeTruthy();
  });
});
