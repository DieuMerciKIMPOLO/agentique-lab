export default function EventLog({ events }) {
  return (
    <section className="panel" aria-labelledby="events-title">
      <div className="panel-heading">
        <div><p className="eyebrow">Observabilité</p><h2 id="events-title">Journal d’événements</h2></div>
        <span className="badge">{events.length} événements</span>
      </div>
      <ol className="event-list">
        {[...events].reverse().slice(0, 30).map((event) => (
          <li key={event.id}>
            <code>{event.type}</code>
            <span>{new Date(event.created_at).toLocaleTimeString('fr-FR')}</span>
            <small>{event.correlation_id}</small>
          </li>
        ))}
      </ol>
      {events.length === 0 && <p className="muted">Les événements de session, voix et tâches apparaîtront ici.</p>}
    </section>
  );
}
