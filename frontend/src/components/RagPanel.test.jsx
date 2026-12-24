import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import RagPanel from './RagPanel.jsx';
import { api } from '../services/api.js';

vi.mock('../services/api.js', () => ({
  api: { ragAnswer: vi.fn(), addDocument: vi.fn() },
}));

describe('RagPanel', () => {
  beforeEach(() => vi.clearAllMocks());

  it('affiche la réponse et ses citations', async () => {
    api.ragAnswer.mockResolvedValue({
      answer: 'Les workers publient des événements.',
      provider: 'local',
      fallback_used: false,
      citations: [
        { chunk_id: 'doc:chunk-1', title: 'Guide', score: 0.9, excerpt: 'Preuve', source: 'test' },
      ],
    });
    render(<RagPanel documents={[]} onActivity={vi.fn()} setError={vi.fn()} />);

    await userEvent.click(screen.getByRole('button', { name: 'Interroger les documents' }));
    expect(await screen.findByText('Les workers publient des événements.')).toBeTruthy();
    expect(screen.getByText(/Guide/)).toBeTruthy();
    expect(api.ragAnswer).toHaveBeenCalledWith(expect.objectContaining({ use_llm: false }));
  });
});
