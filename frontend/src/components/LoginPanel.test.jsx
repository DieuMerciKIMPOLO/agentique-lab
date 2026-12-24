import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import LoginPanel from './LoginPanel.jsx';
import { api } from '../services/api.js';

vi.mock('../services/api.js', async (importOriginal) => {
  const original = await importOriginal();
  return { ...original, api: { ...original.api, login: vi.fn(), register: vi.fn() } };
});

describe('LoginPanel', () => {
  it('connecte et transmet le jeton', async () => {
    api.login.mockResolvedValue({ token: 'jeton', user: { email: 'a@example.com', role: 'admin' } });
    const onAuthenticated = vi.fn();
    render(<LoginPanel onAuthenticated={onAuthenticated} setError={vi.fn()} />);
    fireEvent.change(screen.getByLabelText('E-mail'), { target: { value: 'a@example.com' } });
    fireEvent.change(screen.getByLabelText('Mot de passe'), { target: { value: 'mot-de-passe' } });
    fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }));
    await waitFor(() => expect(onAuthenticated).toHaveBeenCalledWith({ email: 'a@example.com', role: 'admin' }));
    expect(window.localStorage.getItem('agentique-lab-token')).toBe('jeton');
  });

  it('affiche le mode inscription avec organisation', () => {
    render(<LoginPanel onAuthenticated={vi.fn()} setError={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: /Créer une organisation/ }));
    expect(screen.getByLabelText('Nom de l’organisation')).toBeTruthy();
  });
});
