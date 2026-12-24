import { useState } from 'react';
import { useVoiceSocket } from '../hooks/useVoiceSocket.js';

export default function VoicePanel({ session, onActivity }) {
  const [text, setText] = useState('Recherche dans les documents comment fonctionnent les workers');
  const [launchTask, setLaunchTask] = useState(true);
  const [listening, setListening] = useState(false);
  const { status, messages, partialResponse, sendTurn, interrupt } = useVoiceSocket(session, onActivity);
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

  function submit(event) {
    event.preventDefault();
    sendTurn(text, launchTask);
  }

  function listen() {
    if (!Recognition) return;
    const recognition = new Recognition();
    recognition.lang = 'fr-FR';
    recognition.interimResults = true;
    recognition.onstart = () => setListening(true);
    recognition.onend = () => setListening(false);
    recognition.onresult = (event) => {
      const transcript = Array.from(event.results).map((result) => result[0].transcript).join(' ');
      setText(transcript);
    };
    recognition.start();
  }

  function speakLast() {
    const last = [...messages].reverse().find((message) => message.role === 'assistant');
    if (!last || !window.speechSynthesis) return;
    const utterance = new SpeechSynthesisUtterance(last.text);
    utterance.lang = 'fr-FR';
    window.speechSynthesis.speak(utterance);
  }

  return (
    <section className="panel" aria-labelledby="voice-title">
      <div className="panel-heading">
        <div><p className="eyebrow">Harness vocal</p><h2 id="voice-title">Conversation et tâches</h2></div>
        <span className={`badge ${status === 'connecté' ? 'badge-ok' : ''}`}>WebSocket : {status}</span>
      </div>
      <div className="conversation" aria-live="polite">
        {messages.length === 0 && <p className="muted">Envoie un tour texte ou vocal pour commencer.</p>}
        {messages.map((message, index) => (
          <p className={`message message-${message.role}`} key={`${message.role}-${index}`}>{message.text}</p>
        ))}
        {partialResponse && <p className="message message-assistant streaming">{partialResponse}…</p>}
      </div>
      <form onSubmit={submit} className="stack">
        <label htmlFor="voice-text">Message</label>
        <textarea id="voice-text" value={text} onChange={(event) => setText(event.target.value)} rows="3" />
        <label className="checkbox">
          <input type="checkbox" checked={launchTask} onChange={(event) => setLaunchTask(event.target.checked)} />
          Lancer aussi une tâche longue en arrière-plan
        </label>
        <div className="actions">
          <button type="submit">Envoyer le tour</button>
          <button type="button" className="secondary" onClick={listen} disabled={!Recognition}>
            {listening ? 'Écoute…' : Recognition ? 'Dicter' : 'Dictée non disponible'}
          </button>
          <button type="button" className="secondary" onClick={speakLast}>Écouter la réponse</button>
          <button type="button" className="danger" onClick={interrupt}>Interrompre</button>
        </div>
      </form>
    </section>
  );
}
