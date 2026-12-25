"""Classification des logs par bloc — LLM Mistral d'abord, repli local.

Le cas d'usage met l'analyse **LLM** en avant : chaque bloc de log
(suite de lignes rattachée à un même événement) est classé par Mistral —
niveau (`error`, `warning`, `info`), type d'erreur aligné sur les
catégories du cœur agentique-lab, et correctif proposé.

Sans clé `MISTRAL_API_KEY` (ou si l'appel échoue), un **repli local**
déterministe, fondé sur des signatures explicites, produit la même
structure de résultat : la démonstration reste complète hors ligne.
Le moteur réellement utilisé est toujours indiqué (`engine`).

Aucune action n'est appliquée : la classification alimente un diagnostic
qui reste soumis à l'approbation humaine dans le cœur.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field

MAX_BLOCKS = 40
MAX_BLOCK_CHARS = 4_000

# Début d'un bloc : ligne horodatée Spark (yy/MM/dd HH:mm:ss NIVEAU …) ou
# ligne commençant par un niveau explicite. Les autres lignes (pile
# d'appels, messages multi-lignes) se rattachent au bloc courant.
_BLOCK_START = re.compile(
    r"^(\d{2}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2}\s+)?(ERROR|WARN|WARNING|INFO|FATAL|DEBUG)\b"
)

# Signatures du repli local : mêmes codes de catégories que le cœur
# (`backend/app/incidents.py`), plus `shuffle_spill` propre aux warnings.
_LOCAL_RULES: tuple[tuple[str, tuple[str, ...], str], ...] = (
    (
        "spark_executor_oom",
        (r"OutOfMemoryError", r"GC overhead", r"executor.*lost"),
        "Réduire les partitions et les collect(), augmenter prudemment spark.executor.memory et spark.executor.memoryOverhead, vérifier le skew.",
    ),
    (
        "missing_path",
        (r"Path does not exist", r"FileNotFound", r"No such file"),
        "Vérifier le chemin d'entrée, la fenêtre de partitionnement et le marqueur de fin d'écriture de l'étape amont.",
    ),
    (
        "schema_mismatch",
        (r"cannot resolve", r"AnalysisException.*schema", r"schema mismatch"),
        "Comparer le schéma réel de la source au contrat attendu et versionner le contrat de données.",
    ),
    (
        "permission_denied",
        (r"AccessDenied", r"Permission denied", r"403 Forbidden"),
        "Vérifier l'identité d'exécution et les droits sur la ressource visée, au moindre privilège.",
    ),
    (
        "connection_timeout",
        (r"timed out", r"ConnectException", r"Connection reset"),
        "Ajouter timeouts explicites et retries bornés ; vérifier la santé et les quotas du service dépendant.",
    ),
    (
        "data_skew",
        (r"skew", r"hot partition", r"one task.*much longer"),
        "Activer l'Adaptive Query Execution, saler les clés chaudes et pré-agréger avant la jointure.",
    ),
    (
        "shuffle_spill",
        (r"[Ss]pilling", r"shuffle.*spill", r"disk spill"),
        "Augmenter la mémoire d'exécution ou réduire la taille des partitions de shuffle ; surveiller le volume de spill dans la Spark UI.",
    ),
)


@dataclass(frozen=True)
class BlockClassification:
    index: int
    level: str  # error | warning | info
    error_type: str | None
    summary: str
    proposed_fix: str | None


@dataclass(frozen=True)
class ClassificationResult:
    blocks: list[BlockClassification] = field(default_factory=list)
    engine: str = "local-rules"  # ou "mistral"
    fallback_used: bool = False
    fallback_reason: str | None = None

    def counts(self) -> dict[str, int]:
        result = {"error": 0, "warning": 0, "info": 0}
        for block in self.blocks:
            result[block.level] = result.get(block.level, 0) + 1
        return result


def split_blocks(text: str) -> list[str]:
    """Découpe un journal en blocs rattachés à un même événement."""
    blocks: list[list[str]] = []
    for line in text.splitlines():
        if _BLOCK_START.match(line.strip()) or not blocks:
            blocks.append([line])
        else:
            blocks[-1].append(line)
    merged = ["\n".join(lines)[:MAX_BLOCK_CHARS] for lines in blocks if any(line.strip() for line in lines)]
    return merged[:MAX_BLOCKS]


def _local_level(block: str) -> str:
    if re.search(r"\b(ERROR|FATAL)\b", block) or "Exception" in block:
        return "error"
    if re.search(r"\b(WARN|WARNING)\b", block):
        return "warning"
    return "info"


def classify_local(text: str) -> ClassificationResult:
    """Repli déterministe : niveau par mot-clé, type par signatures."""
    results = []
    for index, block in enumerate(split_blocks(text)):
        level = _local_level(block)
        error_type: str | None = None
        fix: str | None = None
        for code, patterns, suggestion in _LOCAL_RULES:
            if any(re.search(pattern, block, flags=re.IGNORECASE) for pattern in patterns):
                error_type = code
                fix = suggestion
                if level == "info" and code == "shuffle_spill":
                    level = "warning"
                break
        first_line = next((line.strip() for line in block.splitlines() if line.strip()), "")
        results.append(
            BlockClassification(
                index=index,
                level=level,
                error_type=error_type,
                summary=first_line[:200],
                proposed_fix=fix,
            )
        )
    return ClassificationResult(blocks=results, engine="local-rules")


_SYSTEM_PROMPT = (
    "Tu es un expert Spark et data engineering. On te donne des blocs de logs numérotés. "
    "Pour chaque bloc, réponds uniquement par un objet JSON de la forme "
    '{"blocks": [{"index": 0, "level": "error|warning|info", "error_type": "...", '
    '"summary": "...", "proposed_fix": "..."}]}. '
    "error_type vaut null pour un bloc informatif ; sinon utilise de préférence les codes : "
    "spark_executor_oom, missing_path, schema_mismatch, permission_denied, "
    "connection_timeout, data_skew, shuffle_spill, ou un code court explicite. "
    "summary reformule le bloc en une phrase, en français. proposed_fix propose un "
    "correctif concret et prudent, sans action destructive."
)


def _mistral_classify(text: str, *, api_key: str, model: str, base_url: str, timeout: float) -> ClassificationResult:
    blocks = split_blocks(text)
    user_prompt = "\n\n".join(f"[Bloc {i}]\n{block}" for i, block in enumerate(blocks))
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.1,
    }
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - URL Mistral de configuration
        data = json.loads(response.read().decode("utf-8"))
    content = data["choices"][0]["message"]["content"]
    start, end = content.find("{"), content.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("Réponse Mistral sans JSON exploitable")
    parsed = json.loads(content[start : end + 1])
    results = []
    for item in parsed.get("blocks", []):
        index = int(item.get("index", len(results)))
        level = str(item.get("level", "info")).lower()
        if level not in {"error", "warning", "info"}:
            level = "info"
        error_type = item.get("error_type") or None
        fix = item.get("proposed_fix") or None
        results.append(
            BlockClassification(
                index=index,
                level=level,
                error_type=str(error_type) if error_type else None,
                summary=str(item.get("summary", ""))[:200],
                proposed_fix=str(fix)[:500] if fix else None,
            )
        )
    if not results:
        raise ValueError("Réponse Mistral sans bloc classé")
    return ClassificationResult(blocks=results, engine="mistral")


def classify_document(text: str, env: Mapping[str, str] | None = None) -> ClassificationResult:
    """Classifie un journal : Mistral si une clé est configurée, sinon repli local."""
    config = os.environ if env is None else env
    api_key = config.get("MISTRAL_API_KEY", "").strip()
    if not api_key:
        result = classify_local(text)
        return ClassificationResult(
            blocks=result.blocks,
            engine=result.engine,
            fallback_used=True,
            fallback_reason="MISTRAL_API_KEY absente",
        )
    try:
        return _mistral_classify(
            text,
            api_key=api_key,
            model=config.get("MISTRAL_MODEL", "mistral-small-latest"),
            base_url=config.get("MISTRAL_BASE_URL", "https://api.mistral.ai/v1"),
            timeout=float(config.get("MISTRAL_TIMEOUT_SECONDS", "30")),
        )
    except Exception as exc:  # repli explicite, jamais d'échec silencieux
        result = classify_local(text)
        return ClassificationResult(
            blocks=result.blocks,
            engine=result.engine,
            fallback_used=True,
            fallback_reason=f"Appel Mistral impossible : {type(exc).__name__}",
        )
