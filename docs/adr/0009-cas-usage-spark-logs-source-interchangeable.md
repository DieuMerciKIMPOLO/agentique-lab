# ADR-0009 — Cas d'usage spark-logs : paquet séparé et source de logs interchangeable

- Statut : Accepté
- Date : 2026-12-25
- Version concernée : v0.8.0

## Contexte

La démonstration d'analyse d'incidents du cœur repose sur des logs
d'exemple écrits à la main (`examples/pyspark-oom.log`, exemples de
l'API) : propres et stables, mais ils ne prouvent rien sur des journaux
réels. Il faut un cas d'usage qui produise de **vrais logs Spark** —
jobs PySpark exécutés dans un conteneur Jupyter, échecs réels,
signatures réelles — et les donne à analyser au pipeline existant.

Deux contraintes structurantes :

1. le cas d'usage est **métier** (Spark, Jupyter, scénarios
   d'incidents) : l'ADR-0008 le place hors du cœur et hors du
   générateur, par-dessus le projet ;
2. les logs ne doivent pas être couplés à Spark : demain, la même
   analyse doit pouvoir consommer les journaux d'un autre service
   (dossier d'export, endpoint HTTP) sans réécrire le pipeline.

## Décision

1. **Un dossier `use-cases/spark-logs/` autonome** : notebooks,
   scénarios Spark, configuration, pipeline, tests — sur le modèle des
   templates (bibliothèque standard partout où c'est possible, aucun
   secret réel, README pas à pas). Le cœur ne connaît pas le cas
   d'usage ; le cas d'usage consomme le cœur par son API REST publique
   (`POST /api/incidents/analyze`).
2. **Un port `LogSource`** dans le cas d'usage : une méthode
   `list_documents()` retournant des `LogDocument` (titre, texte,
   provenance, étiquettes). Quatre adaptateurs livrés : `spark`
   (défaut : journaux du conteneur + étiquettes des scénarios),
   `file` (dossier quelconque), `http` (journaux exposés par un autre
   service), `stub` (démonstration sans infrastructure). Sélection par
   `LOG_SOURCE_TYPE` et variables associées — le pipeline ne connaît
   que le port.
3. **La production des logs est un conteneur dédié** : service Compose
   `jupyter-spark` sous **profil `usecase`** (image officielle
   `jupyter/pyspark-notebook:spark-3.5.0`), jamais démarré par défaut ;
   un **Spark History Server** (même profil) rejoue la Spark UI depuis
   les event logs après la fin des jobs. Chaque scénario tourne dans
   son propre processus Spark et connaît son issue : l'**étiquette**
   (`labels.json`) qui alimente la comparaison d'évaluation.
4. **L'analyse LLM est mise en avant sans devenir obligatoire** : la
   classification par bloc utilise Mistral dès qu'une clé est
   configurée, avec un **repli local déterministe explicite** sinon ;
   l'incident créé dans le cœur reste en attente d'**approbation
   humaine**, aucune action externe n'est appliquée.

## Conséquences

- La frontière de l'ADR-0008 est étendue aux cas d'usage : ils se
  testent (contrats sur fixtures, bibliothèque standard) et se
  suppriment sans toucher au cœur.
- Remplacer Spark par une autre source de logs est un changement de
  configuration, ou un adaptateur de quelques lignes couvert par un
  test de contrat — jamais une modification du pipeline.
- Les scénarios étiquetés fournissent une vérité terrain reproductible
  pour l'évaluation des diagnostics, sur des logs réels plutôt que sur
  des exemples recopiés.
- Limite assumée : Spark tourne en mode `local[*]` dans un conteneur
  unique ; l'exécution réelle des scénarios reste une étape manuelle
  documentée, hors CI (image ~1,7 Go).

## Alternatives écartées

- **Un adaptateur Spark dans le cœur** (`backend/app/`) : aurait fait
  entrer un cas d'usage métier dans le périmètre agnostique, contraire
  à l'ADR-0008.
- **Lire les logs depuis Loki** (déjà dans la pile d'observabilité) :
  couplerait le cas d'usage à l'infrastructure d'observabilité et
  mélangerait les journaux du produit avec ceux des jobs analysés.
- **Un template de plus dans `templates/`** : un template est un
  squelette à brancher ; ce cas d'usage est un paquet complet et
  exécutable (conteneur, notebooks, scénarios, pipeline), d'où le
  dossier `use-cases/` distinct.
