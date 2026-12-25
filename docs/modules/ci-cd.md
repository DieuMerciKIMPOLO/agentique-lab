# CI/CD GitHub Actions

## Objectif

Vérifier chaque changement, publier des images reproductibles et préparer des releases, sans déployer vers une cible inconnue.

## Pipeline

```mermaid
flowchart LR
    PR["Pull request"] --> CI["CI"]
    Push["Push main"] --> CI
    Push --> GHCR["Images GHCR"]
    Tag["Tag vX.Y.Z"] --> GHCR
    Tag --> Release["Release + checksum"]
    CI --> Backend["Ruff, mypy, unitaires, intégration, couverture"]
    CI --> Frontend["ESLint, npm audit, unitaires, composants, build"]
    CI --> Docker["Smoke test : Compose, API health, frontend"]
    CI --> MCP["Serveur MCP : Ruff, tests du protocole"]
    CI --> Secu["Sécurité : pip-audit, bandit, gitleaks"]
```

## Workflows

- `.github/workflows/ci.yml` : lint, types, tests unitaires, tests d'intégration API/WebSocket, couverture backend, tests frontend unitaires/de composants, build et smoke test Docker. Jobs dédiés : serveur MCP (lint + tests) et sécurité (v0.6.0, voir ci-dessous).
- `.github/workflows/docker-publish.yml` : images backend/frontend vers GHCR sur `main`, tag ou lancement manuel.
- `.github/workflows/release.yml` : archive source et `SHA256SUMS.txt` sur tag.

## Permissions

| Workflow | Permissions |
|---|---|
| CI | `contents: read` |
| GHCR | `contents: read`, `packages: write` |
| Release | `contents: write` |

Le `GITHUB_TOKEN` suffit pour GHCR et la release. Aucun secret Mistral n'est utilisé en CI.

## Scans de sécurité (v0.6.0)

Le job « Sécurité » de la CI exécute, sans casser les jobs existants :

- `pip-audit` sur `backend/requirements.txt` et `mcp-server/requirements.txt` ;
- `npm audit --audit-level=high` dans le job frontend (après `npm ci`) ;
- `bandit` sur `backend/app` et `mcp-server/server.py` ;
- `gitleaks` sur l'historique, avec `.gitleaks.toml` : seule allowlist,
  les valeurs de développement fictives marquées « fictif » (défauts
  documentés, pas des secrets).

Tout finding réel doit être corrigé ou documenté comme accepté avec
justification dans le CHANGELOG de la release. L'analyse CodeQL n'est
pas activée : bandit + les audits de dépendances couvrent le périmètre
Python/JS du prototype, avec moins de bruit ; à réévaluer en v1.0.0.

## CI, publication et déploiement

- **CI** vérifie le code.
- **Publication** met des images à disposition dans GHCR.
- **Déploiement** installerait ces images sur une plateforme réelle. Il n'est pas configuré faute de cible et de secrets fournis.

## Vérifier localement

```bash
cd backend && ruff check . && ruff format --check . && mypy app && pytest -q -m unit && pytest -q -m integration && pytest -q --cov=app --cov-report=term-missing
cd ../frontend && npm ci && npm run lint && npm run test:unit && npm run test:components && npm run build
cd .. && bash scripts/smoke-test.sh
```

## Niveaux de test en CI

1. **Backend unitaire** : `pytest -q -m unit`.
2. **Backend intégration** : `pytest -q -m integration`.
3. **Couverture backend** : `pytest -q --cov=app --cov-report=term-missing`, seuil de 80 %.
4. **Frontend unitaire/services** : `npm run test:unit`.
5. **Frontend composants** : `npm run test:components`.
6. **Smoke test Docker** : `bash scripts/smoke-test.sh` démarre la stack complète par défaut, vérifie API, métriques, frontend, Prometheus, Grafana, Loki, Tempo, Alloy, Collector et scrape Prometheus, affiche état/logs en cas d’échec et arrête les conteneurs.

Aucun E2E navigateur complet n'est encore configuré ; les interactions sont testées au niveau composants et le démarrage réel au niveau smoke test.

## Processus de release et scans de sécurité

Le cycle complet — branche `release/vX.Y.Z`, milestone, pull request, CI verte, fusion, tag, release GitHub et changelog — est décrit dans [docs/processus-release.md](../processus-release.md).

Dependabot surveille déjà pip, npm, GitHub Actions et les images Docker de base. Les scans supplémentaires proposés (`pip-audit`, `npm audit`, CodeQL, secret scanning, scan d'images) y sont planifiés un par un, dans des pull requests dédiées, pour ne pas perturber une release en cours de validation.
