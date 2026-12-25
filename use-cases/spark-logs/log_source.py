"""Port `LogSource` et adaptateurs — cas d'usage « logs Spark réels ».

Le pipeline d'analyse ne connaît que l'interface `LogSource` : il reçoit
des `LogDocument` (un titre, un texte de logs, une provenance, des
étiquettes éventuelles) sans savoir d'où ils viennent. La source par
défaut du cas d'usage est **Spark** (fichiers de logs produits par le
conteneur Jupyter/PySpark, avec leurs étiquettes de scénarios), mais elle
se remplace par configuration — dossier de logs quelconque, service HTTP
d'un autre système — sans toucher au pipeline.

Sélection par l'environnement (voir `.env.example`) :

- `LOG_SOURCE_TYPE` : `spark` (défaut), `file`, `http` ou `stub` ;
- `LOG_SOURCE_PATH` : dossier lu par les adaptateurs `spark` et `file` ;
- `LOG_SOURCE_URL` : URL lue par l'adaptateur `http` ;
- `LOG_SOURCE_TIMEOUT_SECONDS` : délai maximal de l'adaptateur `http`.

Bibliothèque standard uniquement : ce module s'exécute partout, y compris
dans les tests, sans Spark ni réseau (sauf l'adaptateur `http`).
"""

from __future__ import annotations

import json
import os
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

LOG_EXTENSIONS = (".log", ".txt")


@dataclass(frozen=True)
class LogDocument:
    """Un journal récupéré d'une source, prêt pour l'analyse."""

    source_id: str
    title: str
    text: str
    origin: str
    labels: dict = field(default_factory=dict)


class LogSource(Protocol):
    """Contrat minimal d'une source de logs interchangeable."""

    name: str

    def list_documents(self) -> list[LogDocument]:
        """Retourne les journaux disponibles, dans un ordre stable."""
        ...


class DirectoryLogSource:
    """Adaptateur générique : tous les fichiers de logs d'un dossier.

    Convient à n'importe quel service qui écrit des journaux texte dans
    un dossier (exports, montage partagé, collecte par un agent…).
    """

    name = "file"

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def _log_files(self) -> list[Path]:
        if not self.path.is_dir():
            return []
        return sorted(p for p in self.path.iterdir() if p.is_file() and p.suffix in LOG_EXTENSIONS)

    def list_documents(self) -> list[LogDocument]:
        documents = []
        for file_path in self._log_files():
            documents.append(
                LogDocument(
                    source_id=file_path.stem,
                    title=file_path.name,
                    text=file_path.read_text(encoding="utf-8", errors="replace"),
                    origin=str(file_path),
                )
            )
        return documents


class SparkLogSource(DirectoryLogSource):
    """Adaptateur Spark : dossier de logs du conteneur Jupyter/PySpark.

    En plus des fichiers, il lit le fichier `labels.json` produit par le
    lanceur de scénarios (`scenarios/run_scenario.py`) : chaque entrée y
    associe un scénario à l'incident attendu (catégorie, niveau, issue),
    ce qui permet de comparer l'analyse à la vérité terrain.
    """

    name = "spark"

    def _labels(self) -> dict:
        labels_path = self.path / "labels.json"
        if not labels_path.is_file():
            return {}
        try:
            data = json.loads(labels_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def list_documents(self) -> list[LogDocument]:
        labels_by_id = self._labels()
        documents = []
        for document in super().list_documents():
            labels = labels_by_id.get(document.source_id, {})
            title = labels.get("description") or document.title
            documents.append(
                LogDocument(
                    source_id=document.source_id,
                    title=title,
                    text=document.text,
                    origin=document.origin,
                    labels=labels,
                )
            )
        return documents


class HttpLogSource:
    """Adaptateur HTTP : récupère les logs d'un autre service.

    Le service distant peut répondre :

    - un JSON liste d'objets `{"id", "title", "text"}` (ou un objet
      `{"logs": [...]}` de même forme) ;
    - ou du texte brut, traité comme un unique journal.
    """

    name = "http"

    def __init__(self, url: str, *, timeout: float = 15.0) -> None:
        self.url = url
        self.timeout = timeout

    def list_documents(self) -> list[LogDocument]:
        request = urllib.request.Request(self.url, headers={"Accept": "application/json, text/plain"})
        with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310 - URL de configuration explicite
            body = response.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            payload = None
        items: list | None = None
        if isinstance(payload, list):
            items = payload
        elif isinstance(payload, dict) and isinstance(payload.get("logs"), list):
            items = payload["logs"]
        if items is None:
            return [
                LogDocument(
                    source_id="http-0",
                    title=f"Logs distants ({self.url})",
                    text=body,
                    origin=self.url,
                )
            ]
        documents = []
        for index, item in enumerate(items):
            if not isinstance(item, dict) or "text" not in item:
                continue
            documents.append(
                LogDocument(
                    source_id=str(item.get("id", f"http-{index}")),
                    title=str(item.get("title", f"Logs distants {index + 1}")),
                    text=str(item["text"]),
                    origin=self.url,
                    labels=item.get("labels", {}) if isinstance(item.get("labels"), dict) else {},
                )
            )
        return documents


_STUB_LOGS: tuple[LogDocument, ...] = (
    LogDocument(
        source_id="stub-nominal",
        title="Stub — job nominal",
        text=(
            "26/12/25 09:00:01 INFO SparkContext: Running Spark version 3.5.0\n"
            "26/12/25 09:00:04 INFO DAGScheduler: Job 0 finished: collect at jobs.py:42, took 1.204 s\n"
            "26/12/25 09:00:04 INFO SparkContext: Successfully stopped SparkContext"
        ),
        origin="stub",
        labels={"expected_outcome": "success", "expected_level": "none"},
    ),
    LogDocument(
        source_id="stub-oom",
        title="Stub — dépassement mémoire executor",
        text=(
            "26/12/25 09:05:11 ERROR YarnClusterScheduler: Lost executor 7 on worker-03\n"
            "java.lang.OutOfMemoryError: Java heap space\n"
            "org.apache.spark.shuffle.FetchFailedException: Error in opening FileSegmentManagedBuffer"
        ),
        origin="stub",
        labels={"expected_outcome": "error", "expected_category": "spark_executor_oom", "expected_level": "error"},
    ),
)


class StubLogSource:
    """Double de démonstration : journaux en mémoire, aucun accès disque/réseau."""

    name = "stub"

    def __init__(self, documents: tuple[LogDocument, ...] = _STUB_LOGS) -> None:
        self._documents = documents

    def list_documents(self) -> list[LogDocument]:
        return list(self._documents)


def build_log_source(env: Mapping[str, str] | None = None) -> LogSource:
    """Construit la source de logs désignée par la configuration."""
    config = os.environ if env is None else env
    kind = config.get("LOG_SOURCE_TYPE", "spark").strip().lower()
    if kind == "spark":
        return SparkLogSource(config.get("LOG_SOURCE_PATH", "logs"))
    if kind == "file":
        return DirectoryLogSource(config.get("LOG_SOURCE_PATH", "logs"))
    if kind == "http":
        url = config.get("LOG_SOURCE_URL", "").strip()
        if not url:
            raise ValueError("LOG_SOURCE_URL est requis pour LOG_SOURCE_TYPE=http")
        timeout = float(config.get("LOG_SOURCE_TIMEOUT_SECONDS", "15"))
        return HttpLogSource(url, timeout=timeout)
    if kind == "stub":
        return StubLogSource()
    raise ValueError(f"LOG_SOURCE_TYPE inconnu : {kind!r} (attendu : spark, file, http ou stub)")
