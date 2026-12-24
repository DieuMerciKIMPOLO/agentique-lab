import { useState } from 'react';
import { api } from '../services/api.js';

const defaultArguments = {
  'rag.search': { query: 'approbation humaine', limit: 3 },
  'incident.analyze': { title: 'Exemple outil', logs: 'java.lang.OutOfMemoryError: Java heap space' },
  'tasks.summary': {},
  'incident.approve_fix': { incident_id: 'incident_à_remplacer' },
};

export default function ToolsPanel({ tools, session, onActivity, setError }) {
  const [results, setResults] = useState({});

  async function invoke(tool) {
    const approved = tool.requires_approval
      ? window.confirm(`Approuver explicitement l'outil sensible ${tool.name} ?`)
      : false;
    if (tool.requires_approval && !approved) return;
    try {
      const response = await api.invokeTool(tool.name, {
        arguments: defaultArguments[tool.name] || {},
        approved,
        session_id: session?.id,
      });
      setResults((current) => ({ ...current, [tool.name]: response.result }));
      await onActivity();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="panel" aria-labelledby="tools-title">
      <div className="panel-heading">
        <div><p className="eyebrow">Outils de type MCP</p><h2 id="tools-title">Registre et permissions</h2></div>
        <span className="badge">Interface inspirée MCP</span>
      </div>
      <p className="muted">
        Schémas, permissions et approbations sont réels ; le transport MCP officiel reste une évolution documentée.
      </p>
      <div className="tool-grid">
        {tools.map((tool) => (
          <article className="tool-card" key={tool.name}>
            <div className="result-heading">
              <h3><code>{tool.name}</code></h3>
              <span className={`badge ${tool.permission === 'write' ? 'badge-warning' : 'badge-ok'}`}>
                {tool.permission}{tool.requires_approval ? ' · approbation' : ''}
              </span>
            </div>
            <p>{tool.description}</p>
            <details><summary>Schéma d’entrée</summary><pre>{JSON.stringify(tool.input_schema, null, 2)}</pre></details>
            <button type="button" className="secondary" onClick={() => invoke(tool)}>Invoquer avec l’exemple</button>
            {results[tool.name] && <pre className="tool-result">{JSON.stringify(results[tool.name], null, 2)}</pre>}
          </article>
        ))}
      </div>
    </section>
  );
}
