# Module évaluation qualité

## Rôle

Mesurer, de façon **reproductible et versionnée**, la qualité des deux
moteurs déterministes du prototype : l'analyse d'incidents et la
recherche RAG. Le harnais sert de garde-fou anti-régression entre
releases : un changement qui dégrade la qualité fait échouer le test
d'intégration associé.

## Jeu de scénarios

`evaluation/scenarios.json` (à la racine du dépôt) décrit chaque
scénario :

- `incident` : des logs et la catégorie attendue
  (`spark_executor_oom`, `schema_mismatch`, `permission_denied`,
  `data_skew`, `connection_timeout`, `unknown`…), avec une confiance
  minimale optionnelle ;
- `rag` : une question et le ou les titres de documents attendus dans
  les premiers résultats (documents amorcés de la démonstration).

Ajouter un scénario = ajouter une entrée JSON ; aucun code à toucher.

## Métriques

Le rapport (`backend/app/evaluation.py`) contient :

- `success_rate` : part de scénarios réussis ;
- `incident_accuracy` : catégories d'incidents correctement identifiées ;
- `rag_relevance` : document attendu présent dans les résultats
  (pertinence des citations : chaque résultat porte titre et source) ;
- `latency_mean_ms` / `latency_p95_ms` : latences par scénario.

Seuils planchers par défaut : 0,9 pour les trois taux. Le harnais
tourne en processus, contre les services locaux — aucun réseau, aucun
fournisseur externe, résultats rejouables à l'identique.

## Utilisation

```bash
python3 scripts/evaluate.py                 # rapport evaluation-report.json
python3 scripts/evaluate.py --min-success-rate 0.95 --output /tmp/rapport.json
```

Code de sortie non nul si un seuil n'est pas atteint. Le test
d'intégration `backend/tests/integration/test_evaluation.py` exécute
le même jeu de scénarios dans la CI : le jeu versionné doit passer en
entier (moteurs déterministes).

## Limites

- Le jeu couvre les documents amorcés et les signatures d'incidents
  connues ; il ne mesure pas la qualité d'un LLM externe (les réponses
  Mistral restent évaluées par le repli local et la revue humaine).
- Les latences mesurent le coût en processus (moteurs locaux), pas un
  temps de réponse réseau.
