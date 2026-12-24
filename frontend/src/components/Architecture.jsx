const realtime = ['Micro / texte', 'WebSocket', 'Harness', 'Réponse segmentée', 'TTS navigateur'];
const background = ['File asyncio', 'Workers', 'Incidents / RAG / outils', 'Événements', 'Approbation'];

function Loop({ title, items, tone }) {
  return (
    <div className={`loop loop-${tone}`}>
      <h3>{title}</h3>
      <div className="loop-items">
        {items.map((item, index) => (
          <span className="loop-step" key={item}>
            <span className="loop-box">{item}</span>
            {index < items.length - 1 && <span className="arrow" aria-hidden="true">→</span>}
          </span>
        ))}
      </div>
    </div>
  );
}

export default function Architecture() {
  return (
    <section className="panel architecture" aria-labelledby="architecture-title">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Architecture</p>
          <h2 id="architecture-title">Deux boucles, un seul harness</h2>
        </div>
        <p>La conversation reste réactive pendant que les traitements longs avancent en arrière-plan.</p>
      </div>
      <Loop title="Boucle temps réel" items={realtime} tone="teal" />
      <Loop title="Boucle asynchrone" items={background} tone="violet" />
    </section>
  );
}
