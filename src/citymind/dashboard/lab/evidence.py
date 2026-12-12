"""Offline engineering snapshot. No service, database, evaluator or model dependencies."""
import csv
from datetime import datetime
import hashlib
import io
import json
import math
from pathlib import Path
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

RESOURCE = Path(__file__).with_name("evidence.v1.json")
PIN = "039d14aaa00f4f86f1ddd0fed16e4f1cff764f0bc30af104ba5d4d6f63978c34"
BASE = "006022c77e31ec2a715abd13a12283c9f8eb11bf"
MEASURED = "78c2880e1c01862447f70bc2f4e6b9136b7382bb"
ENGINES = ("chroma", "qdrant", "faiss", "lance", "pgvector", "exact")
SIZES = (32, 128)
SCENARIOS = ("rising", "falling", "insufficient_evidence", "unchanged")
SECURITY = ("original", "native", "combined", "before", "after")
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Version = Annotated[str, Field(pattern=r"^\d+(\.\d+){1,3}$")]
Count = Annotated[int, Field(ge=0)]
Positive = Annotated[int, Field(gt=0)]
Time = Annotated[float, Field(gt=0)]
Ratio = Annotated[float, Field(ge=0, le=1)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False, frozen=True)


class Source(Record):
    sha256: Digest
    recorded_utc: str | None = None

    @model_validator(mode="after")
    def check_time(self):
        if self.recorded_utc is not None:
            datetime.strptime(self.recorded_utc, "%Y-%m-%dT%H:%M:%SZ")
        return self


class Engine(Record):
    name: str
    version: Version
    license: str
    mode: str
    role: Literal["Active", "Experiment", "Reference"]


class Vector(Record):
    engine: Literal["chroma", "qdrant", "faiss", "lance", "pgvector", "exact"]
    n: Literal[32, 128]
    recall: Ratio
    precision: Ratio
    mrr: Ratio
    ndcg: Ratio
    exact_overlap: Ratio
    p50_ms: Time
    p95_ms: Time
    p99_ms: Time
    build_ms: Time
    open_ms: Time
    peak_kib: Positive
    disk_bytes: Positive
    restart_ms: Time | None
    restore_ms: Time | None

    @model_validator(mode="after")
    def check_metrics(self):
        if not (self.p50_ms <= self.p95_ms <= self.p99_ms
                and math.isclose(self.precision * 3, self.recall)
                and self.mrr <= self.ndcg <= self.recall):
            raise ValueError("Inconsistent vector measurements")
        return self


class Replay(Record):
    expected: Literal["rising", "falling", "insufficient_evidence", "unchanged"]
    actual: Literal["rising", "falling", "insufficient_evidence", "unchanged"] | None
    rounds: Literal[1, 2] | None
    missing: Count | None
    outcome: Literal["continue_monitoring", "review_anomaly", "historical_only"]
    duration_ms: Positive
    tool_status: Literal["validated"]
    model_status: Literal["not_run"]
    semantic_references: Count
    agent_steps: Positive
    tool_calls: Positive
    llm_calls: Literal[0]
    retries: Count


class Security(Record):
    tp: Count
    tn: Count
    fp: Count
    fn: Count
    median_ms: Time
    max_ms: Time
    peak_kib: Positive
    nemo_checks: Count

    @property
    def cases(self):
        return self.tp + self.tn + self.fp + self.fn

    @property
    def miss_rate(self):
        return self.fn / (self.tp + self.fn)

    @model_validator(mode="after")
    def check_counts(self):
        if (not self.tp + self.fn or not self.tn + self.fp or self.max_ms < self.median_ms
                or self.nemo_checks > self.cases):
            raise ValueError("Inconsistent security totals")
        return self


class Embedding(Record):
    model: Literal["intfloat/multilingual-e5-small"]
    revision: Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
    dimensions: Literal[384]
    model_bytes: Positive
    tokenizer_bytes: Positive
    startup_s: Time
    embeddings_s: Time
    vectors: Positive
    peak_kib: Positive
    sha256: Digest
    rag: list[Annotated[str, Field(pattern=r"^knowledge-[a-z0-9-]+$")]]
    query: str


class Graph(Record):
    nodes: Positive
    edges: Positive
    open_s: Time
    save_s: Time
    restore_s: Time
    bytes: Positive
    peak_kib: Positive
    llm_calls: Literal[0]
    tokens: Literal[0]
    links: list[tuple[str, str, str, Literal["observed", "inferred", "hypothesis"]]]


class Conflict(Record):
    synthetic: Literal[True]
    readings: Positive
    distinct_provenances: Positive
    as_of_checks: Positive
    agreement: Literal[False]
    ms: Time
    peak_kib: Positive
    bytes: Positive
    llm_calls: Literal[0]
    tokens: Literal[0]


class Evidence(Record):
    schema_version: Literal["citymind.lab/1"]
    baseline: Literal[BASE]
    measured_revision: Literal[MEASURED]
    conditions: dict[str, str]
    sources: dict[str, Source]
    versions: dict[str, Version]
    engines: dict[str, Engine]
    vectors: list[Vector]
    replicates: dict[Literal["default", "ef_search_256"], list[Vector]]
    workflows: dict[Literal["baseline", "assessed"], list[Replay]]
    security: dict[str, Security]
    embedding: Embedding
    graph: Graph
    conflict: Conflict

    @model_validator(mode="after")
    def complete(self):
        if (set(self.engines) != set(ENGINES) or len(self.vectors) != 12
                or {(v.engine, v.n) for v in self.vectors} != {(e, n) for e in ENGINES for n in SIZES}
                or any(v.restore_ms is None or v.restart_ms is None for v in self.vectors)
                or set(self.replicates) != {"default", "ef_search_256"}
                or any(len(group) != 3 for group in self.replicates.values())
                or any(v.engine != "chroma" or v.n != 128 or v.restore_ms or v.restart_ms
                       for group in self.replicates.values() for v in group)):
            raise ValueError("Incomplete benchmark")
        if (set(self.workflows) != {"baseline", "assessed"}
                or any(tuple(r.expected for r in rows) != SCENARIOS for rows in self.workflows.values())):
            raise ValueError("Unpaired workflow runs")
        for key, rows in self.workflows.items():
            for row in rows:
                if any((v is None) != (key == "baseline") for v in (row.rounds, row.actual, row.missing)):
                    raise ValueError("Unrecorded temporal field")
        if (set(self.security) != set(SECURITY) or not self.security["combined"].nemo_checks
                or len(self.graph.links) != self.graph.edges
                or len({name for a, _, b, _ in self.graph.links for name in (a, b)}) != self.graph.nodes):
            raise ValueError("Incomplete evaluation")
        for key in ("benchmark.log", "replicates", "base-final.jsonl", "agent-final.jsonl",
                    "native.json", "final-rails.json", "before.json", "pyrit.latest", "relate-run", "conflicts.json"):
            if key not in self.sources or not self.sources[key].recorded_utc:
                raise ValueError("Missing source stamp")
        return self

    def corpus(self, size):
        if size not in SIZES:
            raise ValueError("Unsupported corpus")
        return sorted((v for v in self.vectors if v.n == size), key=lambda v: ENGINES.index(v.engine))


# Raw units are also exported in the machine-readable methodology.
METRICS = {
    "recall": ("Recall@3", "ratio", True),
    "precision": ("Precision@3", "ratio", True),
    "mrr": ("MRR@3", "ratio", True),
    "ndcg": ("nDCG@3", "ratio", True),
    "exact_overlap": ("Exact-search overlap", "ratio", True),
    "p50_ms": ("Query p50", "ms", False),
    "p95_ms": ("Query p95", "ms", False),
    "p99_ms": ("Query p99", "ms", False),
    "build_ms": ("Index construction", "ms", False),
    "open_ms": ("Backend initialization", "ms", False),
    "peak_kib": ("Peak process RSS", "KiB", False),
    "disk_bytes": ("Disk footprint", "bytes", False),
    "restart_ms": ("Restart open", "ms", False),
    "restore_ms": ("Restore open", "ms", False),
}


def canonical(evidence):
    return (json.dumps(evidence.model_dump(mode="json", exclude_none=False), indent=2,
                       ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode()


def load(path=RESOURCE):
    """Only serve this reviewed historical snapshot. Missing or changed bytes disable exports."""
    try:
        if path.is_symlink() or not path.is_file():
            return None
        with path.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536 or hashlib.sha256(raw).hexdigest() != PIN:
            return None
        return Evidence.model_validate_json(raw)
    except (OSError, ValueError):
        return None


def exports(data, revision):
    """Bind the application identity separately. Never export arbitrary session or environment data."""
    if hashlib.sha256(canonical(data)).hexdigest() != PIN:
        raise ValueError("Unreviewed evidence")
    current = revision if re.fullmatch(r"[a-f0-9]{40}", revision or "") else None
    doc = dict(application_revision=current, historical=True, snapshot_sha256=PIN,
               metrics={k: dict(label=l, unit=u, higher_is_better=h) for k, (l, u, h) in METRICS.items()},
               evidence=data.model_dump(mode="json"))
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["application_revision", "historical_snapshot_revision", "source_sha256", "recorded_utc",
                     "run", "backend", "version", "license", "mode", "role", "vectors", *METRICS])
    def write(v, run, source):
        engine = data.engines[v.engine]
        stamp = data.sources[source]
        writer.writerow([current, data.measured_revision, stamp.sha256, stamp.recorded_utc, run,
                         engine.name, engine.version, engine.license, engine.mode, engine.role, v.n,
                         *(getattr(v, k) for k in METRICS)])
    for size in SIZES:
        for v in data.corpus(size):
            write(v, "original", "benchmark.log")
    for mode, group in sorted(data.replicates.items()):
        for i, v in enumerate(group, 1):
            write(v, f"{mode}_{i}", "replicates")
    return (json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode(), stream.getvalue().encode()
