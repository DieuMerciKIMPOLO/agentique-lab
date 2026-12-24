# Module LLM et Mistral

## Rôle

Fournir une interface unique pour le mode local déterministe et un fournisseur externe optionnel.

## Interface

`LlmService.generate()` reçoit un prompt système, un prompt utilisateur et un texte de repli local. Il retourne le texte, le fournisseur, le modèle éventuel et l'état de repli.

## Fournisseurs

- `LocalLlmProvider` : aucun réseau, aucune clé, comportement déterministe.
- `MistralLlmProvider` : appel HTTPS backend vers `/chat/completions`, timeout, retries limités sur erreurs transitoires.

## Configuration

```dotenv
LLM_PROVIDER=mistral
MISTRAL_API_KEY=votre_cle_locale
MISTRAL_MODEL=mistral-small-latest
MISTRAL_BASE_URL=https://api.mistral.ai/v1
MISTRAL_TIMEOUT_SECONDS=20
```

La clé ne doit jamais être exposée au frontend, aux logs, aux tests ou au dépôt.

## Repli

Clé absente, timeout ou erreur fournisseur : le service retourne le texte local avec `fallback_used=true` et une raison non sensible. L'utilisateur voit donc explicitement qu'il ne lit pas une réponse Mistral.

## Tests

Les tests injectent `httpx.MockTransport`. Ils vérifient l'en-tête d'autorisation, le parsing de la réponse et le repli sans clé, sans réseau réel.
