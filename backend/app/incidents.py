from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    code: str
    title: str
    patterns: tuple[str, ...]
    cause: str
    fix: str
    validation: tuple[str, ...]
    confidence: float


RULES: tuple[Rule, ...] = (
    Rule(
        "spark_executor_oom",
        "Mémoire insuffisante sur un executor Spark",
        (r"OutOfMemoryError", r"java\.lang\.OutOfMemory", r"executor.*lost", r"GC overhead"),
        (
            "Un executor dépasse sa mémoire disponible, souvent à cause d'un shuffle, "
            "d'une jointure déséquilibrée ou d'un collect trop volumineux."
        ),
        (
            "Réduire la taille des partitions, éviter collect(), augmenter prudemment "
            "spark.executor.memory/overhead et vérifier le skew avant d'ajouter des ressources."
        ),
        (
            "Relancer sur un échantillon représentatif",
            "Comparer spill, GC et durée des stages",
            "Vérifier l'absence de perte d'executor",
        ),
        0.92,
    ),
    Rule(
        "data_skew",
        "Déséquilibre de données (skew)",
        (r"skew", r"one task.*much longer", r"hot partition", r"partition.*too large"),
        "Une ou quelques clés concentrent une part disproportionnée des lignes et ralentissent un stage entier.",
        ("Activer l'Adaptive Query Execution, saler les clés chaudes si nécessaire et pré-agréger avant la jointure."),
        ("Mesurer la distribution des clés", "Comparer p50/p95/max des tâches", "Contrôler le volume de shuffle"),
        0.84,
    ),
    Rule(
        "schema_mismatch",
        "Incompatibilité de schéma",
        (
            r"AnalysisException.*schema",
            r"cannot resolve",
            r"column.*not found",
            r"schema mismatch",
            r"incompatible.*type",
        ),
        "Le schéma lu ne correspond plus au schéma attendu par la transformation ou la table cible.",
        (
            "Versionner le contrat de données, ajouter un contrôle de schéma en entrée "
            "et migrer explicitement les colonnes renommées ou retypées."
        ),
        ("Exécuter le test de contrat", "Comparer schéma source et cible", "Rejouer un lot de contrôle"),
        0.88,
    ),
    Rule(
        "permission_denied",
        "Accès refusé au stockage ou au service",
        (r"AccessDenied", r"Permission denied", r"403 Forbidden", r"AuthorizationFailure"),
        "L'identité d'exécution ne possède pas les droits nécessaires sur la ressource visée.",
        ("Vérifier le rôle, le périmètre du conteneur/bucket et l'identité managée ; appliquer le moindre privilège."),
        (
            "Tester lecture et écriture sur un préfixe de contrôle",
            "Vérifier les journaux d'autorisation",
            "Confirmer l'identité utilisée par le job",
        ),
        0.9,
    ),
    Rule(
        "missing_path",
        "Chemin ou fichier introuvable",
        (r"Path does not exist", r"FileNotFound", r"No such file", r"does not exist:"),
        "Le chemin d'entrée est absent, incomplet ou produit par une étape amont en échec.",
        (
            "Contrôler le partitionnement, la fenêtre temporelle et le marqueur "
            "de fin d'écriture avant de lancer le job aval."
        ),
        (
            "Lister le préfixe attendu",
            "Vérifier le marqueur _SUCCESS ou équivalent",
            "Relancer uniquement l'étape amont manquante",
        ),
        0.87,
    ),
    Rule(
        "connection_timeout",
        "Délai de connexion dépassé",
        (r"timed out", r"ConnectException", r"Connection reset", r"temporarily unavailable"),
        "Un service dépendant est lent, inaccessible ou saturé au moment de l'appel.",
        (
            "Ajouter timeouts explicites, retries avec backoff borné et circuit breaker ; "
            "vérifier quotas et santé du service."
        ),
        (
            "Mesurer la latence du service",
            "Tester depuis le même réseau",
            "Vérifier les quotas et limites de connexion",
        ),
        0.8,
    ),
)

EXAMPLES = [
    {
        "id": "pyspark-oom",
        "title": "PySpark — executor perdu (OOM)",
        "logs": """26/12/24 08:14:02 ERROR YarnClusterScheduler: Lost executor 7 on worker-03
java.lang.OutOfMemoryError: Java heap space
org.apache.spark.shuffle.FetchFailedException: Error in opening FileSegmentManagedBuffer
ERROR SparkContext: Error initializing SparkContext.""",
    },
    {
        "id": "schema",
        "title": "PySpark — colonne absente",
        "logs": """pyspark.sql.utils.AnalysisException: cannot resolve 'customer_id'
        given input columns: [id_client, amount, event_date]
Schema mismatch detected between bronze.orders and silver.orders""",
    },
    {
        "id": "permission",
        "title": "Cloud — accès refusé",
        "logs": """com.amazonaws.services.s3.model.AmazonS3Exception: AccessDenied
        (Service: Amazon S3; Status Code: 403)
403 Forbidden while writing s3://demo-bucket/silver/orders/""",
    },
]


def analyze_incident(title: str, logs: str) -> dict:
    lines = [line.strip() for line in logs.splitlines() if line.strip()]
    matches: list[tuple[Rule, list[str]]] = []
    for rule in RULES:
        evidence = [
            line for line in lines if any(re.search(pattern, line, flags=re.IGNORECASE) for pattern in rule.patterns)
        ]
        if evidence:
            matches.append((rule, evidence[:5]))

    if not matches:
        return {
            "title": title,
            "category": "unknown",
            "diagnosis": "Aucune signature connue n'a été reconnue avec assez de certitude.",
            "probable_cause": (
                "Cause indéterminée : il faut corréler les logs avec les métriques du job et les changements récents."
            ),
            "evidence": lines[:5],
            "confidence": 0.35,
            "proposed_fix": (
                "Collecter le stage en échec, les métriques executor, le plan d'exécution "
                "et le dernier changement de schéma ou de configuration."
            ),
            "validation_plan": [
                "Reproduire sur un échantillon",
                "Identifier la première erreur causale",
                "Ajouter un test de non-régression",
            ],
            "requires_human_approval": True,
            "status": "awaiting_approval",
            "engine": "local-rules",
        }

    rule, evidence = max(matches, key=lambda item: (len(item[1]), item[0].confidence))
    alternatives = [
        {"category": other.code, "title": other.title, "confidence": other.confidence}
        for other, _ in matches
        if other.code != rule.code
    ]
    return {
        "title": title,
        "category": rule.code,
        "diagnosis": rule.title,
        "probable_cause": rule.cause,
        "evidence": evidence,
        "confidence": rule.confidence,
        "proposed_fix": rule.fix,
        "validation_plan": list(rule.validation),
        "alternatives": alternatives,
        "requires_human_approval": True,
        "status": "awaiting_approval",
        "engine": "local-rules",
    }
