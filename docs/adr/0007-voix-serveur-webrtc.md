# ADR-0007 — Voix serveur : ports ASR/TTS, transport WebSocket maintenant, WebRTC conçu mais différé

- Statut : Accepté
- Date : 2026-12-25
- Version concernée : v0.6.0

## Contexte

Jusqu'à la v0.5.0, la voix reposait entièrement sur le navigateur
(Web Speech API) et la WebSocket de session ne transportait que du
texte, sans authentification. La v0.6.0 doit : (1) offrir une voie
vocale côté serveur pour les clients sans Web Speech API ; (2) fermer
la limite connue « WebSocket vocale sans jeton » ; (3) rester légère —
pas de dépendance native lourde (modèles Whisper, aiortc) dans le
backend par défaut.

## Décision

- Deux **ports** dans le backend, `AsrProvider` et `TtsProvider`
  (`backend/app/voice.py`), avec trois familles d'adaptateurs :
  `stub` (double de démonstration explicitement étiqueté), `command`
  (moteur externe par stdin/stdout : point d'extension pour
  whisper/piper), `disabled`. Aucun moteur de parole n'est embarqué.
- Le **transport reste la WebSocket** existante : nouveau message
  `audio_turn` (audio en base64, borné en taille), transcription
  renvoyée en `voice.transcript_final`, synthèse renvoyée en
  `voice.audio` après la réponse texte. Le protocole texte historique
  est inchangé.
- La WebSocket exige le **JWT avant acceptation** quand
  `AUTH_REQUIRED=true` (en-tête ou paramètre `token`, fermeture
  `4401` sinon), au même niveau que l'API REST.

## Conception WebRTC cible (différée)

Une pile WebRTC serveur (aiortc) apporterait audio bidirectionnel à
faible latence, mais exige : gestion ICE/STUN/TURN et NAT, jitter
buffer et codecs (Opus), supervision de pairs — un sous-système
complet, disproportionné pour un prototype dont le besoin immédiat est
la transcription et la synthèse côté serveur. Le jour où elle sera
entreprise : un service média séparé négociera les flux (SDP/ICE),
convertira l'audio en tours discrets et réutilisera **les mêmes
ports ASR/TTS et le même protocole de messages métier** (transcription,
segments, événements, interruptions) ; seul le transport changera.
Cette conception est la raison pour laquelle les ports sont définis
sur des tours audio discrets plutôt que sur le flux WebSocket.

## Conséquences

- La session vocale fonctionne de bout en bout côté serveur dès la
  v0.6.0, y compris en CI, sans dépendance externe ; la qualité réelle
  de transcription/synthèse dépend du moteur branché derrière
  `command`, explicitement hors du périmètre du cœur.
- Le stub étiqueté évite tout faux semblant : un client voit
  `is_stub=True` dans chaque résultat concerné.
- La fermeture de la WebSocket sans jeton peut casser des clients
  tiers qui se connectaient anonymement à un backend
  `AUTH_REQUIRED=true` : c'est le durcissement voulu, documenté dans
  le module voix serveur.
