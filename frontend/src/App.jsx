import { useCallback } from 'react';
import Architecture from './components/Architecture.jsx';
import EventLog from './components/EventLog.jsx';
import IncidentPanel from './components/IncidentPanel.jsx';
import ObservabilityPanel from './components/ObservabilityPanel.jsx';
import RagPanel from './components/RagPanel.jsx';
import TasksPanel from './components/TasksPanel.jsx';
import ToolsPanel from './components/ToolsPanel.jsx';
import VoicePanel from './components/VoicePanel.jsx';
import { useLabData } from './hooks/useLabData.js';

export default function App() {
  const {
    session, health, tasks, events, tools, documents, examples, observability,
    error, loading, refresh, setError,
  } = useLabData();

  const onActivity = useCallback(() => refresh().catch((err) => setError(err.message)), [refresh, setError]);

  return (
    <main className="shell">
      <header className="hero">
        <div>
          <p className="eyebrow">Prototype open source · Python + React</p>
          <h1>agentique-lab</h1>
          <p className="hero-text">
            Incidents data, harness vocal asynchrone, RAG cité et outils contrôlés,
            réunis dans une démonstration locale sans clé API obligatoire.
          </p>
        </div>
        <aside className="status-card" aria-label="État du backend">
          <span className={`status-dot ${health ? 'online' : ''}`} />
          <div>
            <strong>{health ? 'Backend connecté' : 'Backend indisponible'}</strong>
            <p>
              LLM actif : {health?.llm?.active_provider || 'inconnu'}
              {health?.llm?.mistral_configured ? ` · ${health.llm.mistral_model}` : ' · mode local'}
            </p>
            <p>Session : <code>{session?.id || 'création…'}</code></p>
          </div>
        </aside>
      </header>

      {loading && <p className="notice">Initialisation de la session et des modules…</p>}
      {error && (
        <div className="notice notice-error" role="alert">
          <strong>Erreur :</strong> {error}
          <button type="button" className="secondary" onClick={() => setError('')}>Fermer</button>
        </div>
      )}

      <Architecture />
      <div className="grid grid-two">
        <VoicePanel session={session} onActivity={onActivity} />
        <TasksPanel tasks={tasks} session={session} onActivity={onActivity} setError={setError} />
        <IncidentPanel session={session} examples={examples} onActivity={onActivity} setError={setError} />
        <RagPanel documents={documents} onActivity={onActivity} setError={setError} />
      </div>
      <ObservabilityPanel data={observability} />
      <ToolsPanel tools={tools} session={session} onActivity={onActivity} setError={setError} />
      <EventLog events={events} />
      <footer>
        Architecture générale et pédagogique — ce prototype ne reproduit pas l’implémentation interne de Muse ou Meta.
      </footer>
    </main>
  );
}
