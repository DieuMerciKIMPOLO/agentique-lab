# Template `temporal-workflow` — orchestration Temporal de l'analyse d'incidents

Adaptateur **optionnel** pour les équipes qui veulent une orchestration
durable et rejouable : le diagnostic reste produit par le cœur
agentique-lab (API REST), Temporal apporte la persistance de
l'exécution, l'attente longue de l'approbation humaine par signal, et
la reprise automatique en cas de panne du worker.

```
analyze_incident → attente du signal human_approval → record_decision
```

## Contenu

| Fichier | Rôle |
|---|---|
| `workflow.py` | Le workflow Temporal : déterministe, signal `human_approval`, délai d'attente 24 h. |
| `activities.py` | Les deux activités : seuls appels au monde réel (API du cœur). |
| `worker.py` | Le worker : file `agentique-incident-analysis`, workflow + activités enregistrés. |
| `docker-compose.yml` | Serveur Temporal local minimal + interface web (développement). |
| `.env.example` | Configuration exemple (adresses, jeton vide). |
| `requirements.txt` | SDK Temporal Python + httpx. |
| `tests/` | Test de structure du squelette (compilation + contrat, bibliothèque standard). |

## Branchement pas à pas

1. **Démarrer Temporal** (ou pointer vers un cluster existant) :

   ```bash
   cd templates/temporal-workflow
   docker compose up -d     # interface : http://localhost:8233
   ```

2. **Démarrer le cœur** (pile principale du dépôt) et vérifier
   `GET http://localhost:8000/api/health`.

3. **Installer et lancer le worker** :

   ```bash
   python3 -m venv .venv && . .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env     # adapter si besoin, puis charger l'environnement
   python worker.py
   ```

4. **Démarrer une exécution** (depuis un client Temporal) avec
   `{"title": "...", "logs": "..."}` sur la file
   `agentique-incident-analysis`, puis **signaler la décision** :
   signal `human_approval`, argument `{"approved": true}`. Le résultat
   final indique `external_action_applied: false`, comme dans le cœur.

## Tests

```bash
python3 -m unittest discover -s templates/temporal-workflow/tests -v
```

## Limites

- Le `docker-compose.yml` est un montage de développement (SQLite
  embarquée, images non épinglées) : la production suit la
  documentation officielle de Temporal.
- Le délai d'approbation (24 h) est une constante du squelette
  (`APPROVAL_TIMEOUT`) ; l'expiration termine en `approval_timeout`,
  sans décision par défaut.
