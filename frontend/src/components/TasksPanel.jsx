import { api } from '../services/api.js';
import { statusLabel } from '../lib/format.js';

export default function TasksPanel({ tasks, session, onActivity, setError }) {
  async function launch() {
    try {
      await api.createTask({
        type: 'demo_long',
        session_id: session?.id,
        payload: { duration_seconds: 6, summary: 'Analyse longue lancée depuis le tableau de bord' },
      });
      await onActivity();
    } catch (err) {
      setError(err.message);
    }
  }

  async function cancel(taskId) {
    try {
      await api.cancelTask(taskId);
      await onActivity();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="panel" aria-labelledby="tasks-title">
      <div className="panel-heading">
        <div><p className="eyebrow">Orchestrateur</p><h2 id="tasks-title">File et workers</h2></div>
        <button type="button" onClick={launch}>Lancer une tâche longue</button>
      </div>
      {tasks.length === 0 && <p className="muted">Aucune tâche pour cette session.</p>}
      <div className="task-list">
        {tasks.map((task) => (
          <article className="task" key={task.id}>
            <div className="result-heading">
              <strong>{task.type}</strong>
              <span className="badge">{statusLabel(task.status)}</span>
            </div>
            <progress value={task.progress} max="100" aria-label={`Progression ${task.progress} %`} />
            <p className="muted">{task.message} · tentative {task.attempts} · <code>{task.correlation_id}</code></p>
            {task.result?.summary && <p>{task.result.summary}</p>}
            {task.error && <p className="error-text">{task.error}</p>}
            {['queued', 'running'].includes(task.status) && (
              <button type="button" className="danger" onClick={() => cancel(task.id)}>Annuler</button>
            )}
          </article>
        ))}
      </div>
    </section>
  );
}
