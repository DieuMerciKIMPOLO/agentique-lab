import { useEffect, useState } from 'react';
import { api } from '../services/api.js';
import { percent, statusLabel } from '../lib/format.js';

export default function IncidentPanel({ session, examples, onActivity, setError }) {
  const [title, setTitle] = useState('Incident PySpark');
  const [logs, setLogs] = useState('');
  const [enrich, setEnrich] = useState(false);
  const [incident, setIncident] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (examples[0] && !logs) {
      setTitle(examples[0].title);
      setLogs(examples[0].logs);
    }
  }, [examples, logs]);

  async function analyze(event) {
    event.preventDefault();
    setBusy(true);
    try {
      const result = await api.analyzeIncident({
        title,
        logs,
        session_id: session?.id,
        enrich_with_llm: enrich,
      });
      setIncident(result);
      await onActivity();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function decide(approved) {
    try {
      setIncident(await api.approveIncident(incident.id, approved));
      await onActivity();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="panel" aria-labelledby="incident-title">
      <div className="panel-heading">
        <div><p className="eyebrow">Incidents data</p><h2 id="incident-title">Diagnostic avec preuves</h2></div>
        <span className="badge">Approbation humaine</span>
      </div>
      <form onSubmit={analyze} className="stack">
        <label htmlFor="example">Exemple</label>
        <select
          id="example"
          onChange={(event) => {
            const example = examples.find((item) => item.id === event.target.value);
            if (example) { setTitle(example.title); setLogs(example.logs); }
          }}
        >
          {examples.map((example) => <option key={example.id} value={example.id}>{example.title}</option>)}
        </select>
        <label htmlFor="incident-name">Titre</label>
        <input id="incident-name" value={title} onChange={(event) => setTitle(event.target.value)} />
        <label htmlFor="logs">Logs</label>
        <textarea id="logs" className="code" rows="7" value={logs} onChange={(event) => setLogs(event.target.value)} />
        <label className="checkbox">
          <input type="checkbox" checked={enrich} onChange={(event) => setEnrich(event.target.checked)} />
          Enrichir avec Mistral si configuré (repli local explicite sinon)
        </label>
        <button type="submit" disabled={busy}>{busy ? 'Analyse…' : 'Analyser l’incident'}</button>
      </form>
      {incident && (
        <article className="result">
          <div className="result-heading">
            <h3>{incident.diagnosis}</h3>
            <span className="badge">{statusLabel(incident.status)} · confiance {percent(incident.confidence)}</span>
          </div>
          <p><strong>Cause probable :</strong> {incident.probable_cause}</p>
          <p><strong>Correctif proposé :</strong> {incident.proposed_fix}</p>
          <h4>Preuves</h4>
          <ul>{incident.evidence.map((line) => <li key={line}><code>{line}</code></li>)}</ul>
          <h4>Plan de validation</h4>
          <ol>{incident.validation_plan.map((step) => <li key={step}>{step}</li>)}</ol>
          {incident.llm_enrichment && (
            <div className="callout">
              <strong>Enrichissement {incident.llm_enrichment.provider}</strong>
              <p>{incident.llm_enrichment.text}</p>
              {incident.llm_enrichment.fallback_used && <p className="muted">Repli local : {incident.llm_enrichment.fallback_reason}</p>}
            </div>
          )}
          <div className="actions">
            <button type="button" onClick={() => decide(true)}>Approuver le correctif</button>
            <button type="button" className="secondary" onClick={() => decide(false)}>Rejeter</button>
          </div>
          <p className="muted">Identifiant : <code>{incident.id}</code>. Aucune action externe n’est exécutée.</p>
        </article>
      )}
    </section>
  );
}
