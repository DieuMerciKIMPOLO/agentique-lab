import { useEffect, useRef, useState } from 'react';
import { websocketUrl } from '../services/api.js';

export function useVoiceSocket(session, onActivity) {
  const socketRef = useRef(null);
  const [status, setStatus] = useState('déconnecté');
  const [messages, setMessages] = useState([]);
  const [partialResponse, setPartialResponse] = useState('');

  useEffect(() => {
    if (!session) return undefined;
    const socket = new WebSocket(websocketUrl(session.id));
    socketRef.current = socket;
    socket.onopen = () => setStatus('connecté');
    socket.onclose = () => setStatus('déconnecté');
    socket.onerror = () => setStatus('erreur');
    socket.onmessage = (event) => {
      const message = JSON.parse(event.data);
      if (message.type === 'voice.response_segment') {
        setPartialResponse((current) => `${current} ${message.text}`.trim());
      }
      if (message.type === 'voice.response_complete') {
        setMessages((current) => [...current, { role: 'assistant', text: message.text }]);
        setPartialResponse('');
        onActivity?.();
      }
      if (message.type === 'event' || message.type === 'voice.task_launched') {
        onActivity?.();
      }
      if (message.type === 'voice.interrupted') {
        setMessages((current) => [...current, { role: 'system', text: 'Réponse interrompue.' }]);
        setPartialResponse('');
      }
    };
    return () => socket.close();
  }, [onActivity, session]);

  function sendTurn(text, launchTask) {
    if (!text.trim() || socketRef.current?.readyState !== WebSocket.OPEN) return false;
    setMessages((current) => [...current, { role: 'user', text }]);
    setPartialResponse('');
    socketRef.current.send(JSON.stringify({ type: 'voice_turn', text, launch_task: launchTask }));
    return true;
  }

  function interrupt() {
    socketRef.current?.send(JSON.stringify({ type: 'interrupt' }));
    window.speechSynthesis?.cancel();
  }

  return { status, messages, partialResponse, sendTurn, interrupt };
}
