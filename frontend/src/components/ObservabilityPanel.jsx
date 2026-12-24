function seconds(value) {
  return value == null ? '—' : `${Math.round(value * 1000)} ms`;
}

function Kpi({ label, value, detail }) {
  return (
    <article className="kpi-card">
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{detail}</small>
    </article>
  );
}

export default function ObservabilityPanel({ data }) {
  const http = data?.http || {};
  const tasks = data?.tasks || {};
  const llm = data?.llm || {};
  const tools = data?.tools || {};
  const runtime = data?.runtime || {};
  const errors = data?.recent_errors || [];

  return (
    <section className="panel" aria-labelledby="observability-title">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Observabilité</p>
          <h2 id="observability-title">Santé du harness</h2>
        </div>
        <span className={`badge ${data ? 'badge-ok' : 'badge-warning'}`}>
          {data ? `Traces ${data.tracing?.enabled ? 'OpenTelemetry actives' : 'désactivées'}` : 'Chargement…'}
        </span>
      </div>
      <p className="muted">
        Vue immédiate des signaux du prototype. Pour l’historique, les graphiques et les alertes,
        utilisez Grafana avec Prometheus, Loki et Tempo via la stack Docker par défaut.
      </p>
      <div className="kpi-grid">
        <Kpi label="Requêtes HTTP" value={http.requests ?? '—'} detail={`${http.errors ?? 0} erreurs · p95 ${seconds(http.latency?.p95_seconds)}`} />
        <Kpi label="Latence HTTP moyenne" value={seconds(http.latency?.average_seconds)} detail={`${http.latency?.count ?? 0} mesures`} />
        <Kpi label="Tâches terminées" value={tasks.completed ?? '—'} detail={`${tasks.failed ?? 0} échecs · ${tasks.retries ?? 0} retries`} />
        <Kpi label="Appels LLM" value={llm.calls ?? '—'} detail={`${llm.fallbacks ?? 0} replis · p95 ${seconds(llm.latency?.p95_seconds)}`} />
        <Kpi label="Appels d’outils" value={tools.calls ?? '—'} detail={`${tools.errors ?? 0} refus ou erreurs`} />
        <Kpi
          label="Workers / file"
          value={`${runtime.workers_active ?? '—'} / ${runtime.queue_depth ?? '—'}`}
          detail={`${runtime.tasks_running ?? 0} tâches en cours · ${data?.websocket?.active_connections ?? 0} WebSocket`}
        />
      </div>
      <div className="observability-errors">
        <h3>Erreurs récentes agrégées</h3>
        {errors.length ? (
          <ul className="compact-list">
            {errors.slice(0, 5).map((error, index) => (
              <li key={`${error.timestamp}-${index}`}>
                <code>{error.source}</code> · {error.error_type} · statut {String(error.status ?? '—')}
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">Aucune erreur récente enregistrée.</p>
        )}
      </div>
    </section>
  );
}
