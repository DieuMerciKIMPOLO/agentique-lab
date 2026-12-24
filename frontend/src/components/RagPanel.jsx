import { useState } from 'react';
import { api } from '../services/api.js';

export default function RagPanel({ documents, onActivity, setError }) {
  const [query, setQuery] = useState('Comment les workers asynchrones renvoient-ils leurs résultats ?');
  const [useLlm, setUseLlm] = useState(false);
  const [answer, setAnswer] = useState(null);
  const [title, setTitle] = useState('Note de projet');
  const [content, setContent] = useState('Les approbations humaines protègent les actions sensibles des agents.');
  const [busy, setBusy] = useState(false);

  async function ask(event) {
    event.preventDefault();
    setBusy(true);
    try {
      setAnswer(await api.ragAnswer({ query, limit: 5, use_llm: useLlm }));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function add(event) {
    event.preventDefault();
    try {
      await api.addDocument({ title, content, source: 'saisie frontend' });
      await onActivity();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="panel" aria-labelledby="rag-title">
      <div className="panel-heading">
        <div><p className="eyebrow">RAG local</p><h2 id="rag-title">Réponses avec citations</h2></div>
        <span className="badge">{documents.length} documents</span>
      </div>
      <form onSubmit={ask} className="stack">
        <label htmlFor="rag-query">Question</label>
        <textarea id="rag-query" rows="3" value={query} onChange={(event) => setQuery(event.target.value)} />
        <label className="checkbox">
          <input type="checkbox" checked={useLlm} onChange={(event) => setUseLlm(event.target.checked)} />
          Synthétiser avec Mistral si configuré
        </label>
        <button type="submit" disabled={busy}>{busy ? 'Recherche…' : 'Interroger les documents'}</button>
      </form>
      {answer && (
        <article className="result">
          <p>{answer.answer}</p>
          <p className="muted">Fournisseur : {answer.provider}{answer.fallback_used ? ` · repli local (${answer.fallback_reason})` : ''}</p>
          <h3>Citations</h3>
          {answer.citations.map((citation, index) => (
            <blockquote key={citation.chunk_id}>
              <strong>[{index + 1}] {citation.title}</strong> · score {citation.score}
              <p>{citation.excerpt}</p>
              <small>{citation.source} · {citation.chunk_id}</small>
            </blockquote>
          ))}
        </article>
      )}
      <details className="details">
        <summary>Ajouter un document Markdown ou texte</summary>
        <form onSubmit={add} className="stack">
          <label htmlFor="doc-title">Titre</label>
          <input id="doc-title" value={title} onChange={(event) => setTitle(event.target.value)} />
          <label htmlFor="doc-content">Contenu</label>
          <textarea id="doc-content" rows="5" value={content} onChange={(event) => setContent(event.target.value)} />
          <button type="submit" className="secondary">Indexer le document</button>
        </form>
      </details>
      <ul className="compact-list">
        {documents.map((document) => (
          <li key={document.id}><strong>{document.title}</strong> — {document.chunk_count} fragment(s)</li>
        ))}
      </ul>
    </section>
  );
}
