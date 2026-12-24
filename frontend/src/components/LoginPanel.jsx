import { useState } from 'react';
import { api, setToken } from '../services/api.js';

export default function LoginPanel({ onAuthenticated, setError }) {
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [organization, setOrganization] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    try {
      const result = mode === 'login'
        ? await api.login({ email, password })
        : await api.register({ email, password, organization_name: organization || 'Mon organisation' });
      setToken(result.token, result.user);
      onAuthenticated(result.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel login-panel" aria-label="Connexion">
      <h2>{mode === 'login' ? 'Connexion' : 'Créer une organisation'}</h2>
      <p>
        L’authentification est activée sur ce backend : connectez-vous pour
        accéder à vos sessions, tâches, incidents et documents. Chaque
        organisation ne voit que ses propres données.
      </p>
      <form onSubmit={submit}>
        <label>
          E-mail
          <input type="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
        </label>
        <label>
          Mot de passe
          <input type="password" required value={password} onChange={(event) => setPassword(event.target.value)} />
        </label>
        {mode === 'register' && (
          <label>
            Nom de l’organisation
            <input type="text" value={organization} onChange={(event) => setOrganization(event.target.value)} />
          </label>
        )}
        <button type="submit" disabled={busy}>
          {busy ? 'Patientez…' : mode === 'login' ? 'Se connecter' : 'Créer le compte'}
        </button>
      </form>
      <button
        type="button"
        className="secondary"
        onClick={() => setMode(mode === 'login' ? 'register' : 'login')}
      >
        {mode === 'login' ? 'Pas encore de compte ? Créer une organisation' : 'Déjà un compte ? Se connecter'}
      </button>
    </section>
  );
}
