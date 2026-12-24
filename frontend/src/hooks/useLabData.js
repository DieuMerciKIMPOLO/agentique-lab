import { useCallback, useEffect, useState } from 'react';
import { api } from '../services/api.js';

export function useLabData() {
  const [session, setSession] = useState(null);
  const [health, setHealth] = useState(null);
  const [tasks, setTasks] = useState([]);
  const [events, setEvents] = useState([]);
  const [tools, setTools] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [examples, setExamples] = useState([]);
  const [observability, setObservability] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async (activeSession = session) => {
    if (!activeSession) return;
    const [nextTasks, nextEvents, nextDocuments, nextObservability] = await Promise.all([
      api.tasks(activeSession.id),
      api.events(activeSession.id),
      api.documents(),
      api.observability(),
    ]);
    setTasks(nextTasks);
    setEvents(nextEvents);
    setDocuments(nextDocuments);
    setObservability(nextObservability);
  }, [session]);

  useEffect(() => {
    let cancelled = false;
    async function initialise() {
      try {
        const [nextHealth, nextSession, nextTools, nextExamples] = await Promise.all([
          api.health(),
          api.createSession(),
          api.tools(),
          api.incidentExamples(),
        ]);
        if (cancelled) return;
        setHealth(nextHealth);
        setSession(nextSession);
        setTools(nextTools);
        setExamples(nextExamples);
        await refresh(nextSession);
      } catch (err) {
        if (!cancelled) setError(err.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    initialise();
    return () => { cancelled = true; };
    // refresh est stabilisé par session ; l'initialisation ne doit courir qu'une fois.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!session) return undefined;
    const timer = window.setInterval(() => {
      refresh().catch((err) => setError(err.message));
    }, 2000);
    return () => window.clearInterval(timer);
  }, [refresh, session]);

  return {
    session,
    health,
    tasks,
    events,
    tools,
    documents,
    examples,
    observability,
    error,
    loading,
    refresh,
    setError,
  };
}
