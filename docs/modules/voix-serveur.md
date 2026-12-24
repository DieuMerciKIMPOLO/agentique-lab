# Module voix serveur (ASR/TTS)

## Rôle

Servir la partie vocale de la session **côté backend** : transcription
d'un tour audio (ASR) et synthèse de la réponse (TTS), derrière deux
ports interchangeables. Jusqu'à la v0.5.0, la voix reposait sur le
navigateur (Web Speech API) ; la v0.6.0 ajoute le chemin serveur sans
retirer le chemin navigateur.

## Ports et adaptateurs

`backend/app/voice.py` définit `AsrProvider` et `TtsProvider`
(protocoles) et trois familles d'adaptateurs, choisies par
configuration :

| Valeur | Comportement |
|---|---|
| `stub` (défaut) | Double de démonstration **explicitement étiqueté** (`is_stub=True` dans les résultats et les messages WebSocket). L'ASR renvoie une transcription marquée comme fictive ; le TTS produit un WAV de silence valide (bibliothèque standard). Sert à tester le transport et le protocole de bout en bout — ce n'est pas un moteur de parole. |
| `command` | Délègue à une commande externe : l'audio (ASR) ou le texte (TTS) est envoyé sur stdin, le résultat est lu sur stdout, avec timeout (`VOICE_COMMAND_TIMEOUT_SECONDS`). Point d'extension pour un vrai moteur local. |
| `disabled` | Tout appel échoue proprement (`VoiceProviderError`) ; la session vocale reste utilisable en mode texte. |

Brancher un vrai moteur revient à configurer la famille `command`,
par exemple :

```bash
ASR_PROVIDER=command
ASR_COMMAND=whisper-cli -f - --output-txt        # exemple, non fourni
TTS_PROVIDER=command
TTS_COMMAND=piper --model fr_FR.onnx --output_file -   # exemple, non fourni
```

Aucune dépendance lourde n'est ajoutée au backend : les moteurs vivent
hors du processus, derrière le port.

## Protocole WebSocket

En plus des messages texte historiques (`voice_turn`), la session
accepte :

- `audio_turn` : `{type, audio_base64, media_type, launch_task}`. Le
  backend transcrit (ASR), émet `voice.transcript_final` (texte,
  fournisseur, `is_stub`), puis déroule le tour habituel
  (`voice.transcript_partial`, `voice.response_segment`,
  `voice.response_complete`, tâche éventuelle). L'audio est borné par
  `VOICE_AUDIO_MAX_BYTES` (5 Mo par défaut) ; un base64 illisible ou un
  ASR en échec produit un message `error` sans fermer la session.
- `voice.audio` : après `voice.response_complete`, la synthèse TTS de
  la réponse est envoyée en message séparé (`audio_base64`,
  `media_type`, `provider`, `is_stub`). Un TTS désactivé ou en échec
  n'interrompt jamais le tour texte.

`GET /api/health` expose les fournisseurs actifs (`voice.asr`,
`voice.tts`, `voice.transport`).

## Authentification de la WebSocket (durcissement v0.6.0)

Quand `AUTH_REQUIRED=true`, la connexion WebSocket exige un jeton JWT
valide **avant** acceptation : en-tête `Authorization: Bearer …` ou
paramètre d'URL `token` (les navigateurs ne peuvent pas poser
d'en-tête sur une WebSocket ; le frontend ajoute automatiquement le
jeton stocké). Jeton absent ou invalide : fermeture immédiate avec le
code applicatif `4401`, aucun message applicatif n'est échangé.
L'utilisateur résolu positionne le tenant de la session (organisation
des tâches lancées depuis le vocal). Quand `AUTH_REQUIRED=false`
(défaut local), le comportement historique sans jeton est conservé.

## Transport : WebSocket maintenant, WebRTC documenté

Le transport livré est la WebSocket existante (audio encodé en base64
dans des messages JSON) : simple, testable, suffisant pour un
prototype. Une vraie pile WebRTC serveur (aiortc, ICE/TURN, jitter
buffer) est disproportionnée pour cette release ; la conception cible
est consignée dans l'ADR-0007 et le module reste prêt à l'accueillir
derrière le même protocole de messages.
