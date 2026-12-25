# Cas d'usage

Les **cas d'usage** sont des paquets concrets construits **par-dessus**
agentique-lab, séparés du cœur : le cœur reste agnostique, chaque cas
d'usage vit dans son dossier, avec sa documentation, sa configuration et
ses tests. Ils ne font **pas** partie du générateur de projet
(`scripts/generate-project.py`), qui reste générique.

| Cas d'usage | Contenu | Version |
|---|---|---|
| [`spark-logs/`](spark-logs/README.md) | Logs Spark **réels** produits par des jobs PySpark dans un conteneur Jupyter, accès aux logs interchangeable (`LogSource`), classification LLM des logs et analyse d'incidents du cœur, avec approbation humaine | v0.8.0 |

Pour la vue d'ensemble architecturale, voir le module
[Cas d'usage spark-logs](../docs/modules/cas-usage-spark-logs.md) et
l'[ADR-0009](../docs/adr/0009-cas-usage-spark-logs-source-interchangeable.md).
