# Module harness vocal

## Rôle

Maintenir une conversation réactive pendant que des tâches longues s'exécutent en arrière-plan.

## Entrées

- session ;
- texte transcrit ou saisi ;
- demande optionnelle de tâche longue ;
- interruption ;
- demande directe de tâche de démonstration.

## Sorties

- transcription partielle simulée ;
- segments de réponse ;
- réponse complète ;
- événement d'interruption ;
- tâche lancée ;
- événements de progression et de résultat.

## Flux

```mermaid
sequenceDiagram
    participant UI as React
    participant WS as WebSocket
    participant H as Harness
    participant Q as Workers
    UI->>WS: voice_turn(launch_task=true)
    WS->>H: voice.turn_received
    WS->>Q: crée la tâche
    WS-->>UI: voice.task_launched
    WS-->>UI: response_segment
    Q-->>H: task.progress
    H-->>UI: event
    Q-->>H: task.completed
    H-->>UI: event
```

## Fichiers

- `backend/app/api/websocket.py` : connexion et protocole.
- `backend/app/services/voice_service.py` : réponse locale ou Mistral.
- `backend/app/orchestrator.py` : workers.
- `frontend/src/hooks/useVoiceSocket.js` : client WebSocket.
- `frontend/src/components/VoicePanel.jsx` : dictée, synthèse et interruption.

## Limites et évolution

La voix navigateur (Web Speech API) reste le chemin par défaut de
l'interface. Depuis la v0.6.0, un pipeline audio **serveur** existe
derrière les ports ASR/TTS (adaptateurs stub étiqueté, commande
externe ou désactivé) et la WebSocket exige le jeton JWT quand
l'authentification est active — voir
[Voix serveur](voix-serveur.md) et l'ADR-0007. Restent pour une
évolution production : WebRTC (conception dans l'ADR-0007), VAD,
ASR/TTS streaming et reprise de session.
