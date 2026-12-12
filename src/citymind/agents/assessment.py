"""Bounded post-MCP evidence assessment. All facts come from the fixed snapshot profile."""
from datetime import datetime, timedelta, UTC
from functools import lru_cache
import json
import os
from pathlib import Path
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from citymind.agents import rails
from citymind.api.schemas import PM25Measurement
from citymind.api.services import archive
from citymind.observability.advisory import stage
from citymind.runtime.context import ensure_active, get_active_budget
from citymind.runtime.graph import RuntimeGraph
from citymind.runtime.nodes import runtime_node


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)
    observed: AwareDatetime
    acquired: AwareDatetime
    value: float = Field(ge=0)
    page: str = Field(pattern=r"^[a-f0-9]{64}$")
    station_record: str = Field(pattern=r"^[a-f0-9]{64}$")
    provider: int = Field(strict=True, gt=0)
    license_id: int = Field(strict=True, gt=0)


class Assessment(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    rounds: Literal[1, 2]
    hours: Literal[3, 24]
    observations: list[Observation] = Field(max_length=24)
    missing_hours: int = Field(ge=0, le=24)
    change: float | None = None
    verification: Literal["snapshot_match", "unverified_origin", "quality_unavailable"]
    trend: Literal["rising", "falling", "unchanged", "insufficient_evidence"]
    independent_source: Literal[False] = False
    cause: Literal["unknown"] = "unknown"
    previous_runs: list[int] = Field(max_length=3)
    reviewed_runs: list[int] = Field(max_length=3)

    @model_validator(mode="after")
    def consistent(self):
        rows = self.observations
        if (len(rows) + self.missing_hours != self.hours
                or (self.hours == 24) != (self.rounds == 2)
                or (self.verification == "snapshot_match") != bool(rows)
                or not set(self.reviewed_runs).issubset(self.previous_runs)):
            raise ValueError("Inconsistent assessment")
        for index, row in enumerate(rows):
            lag = (rows[0].observed - row.observed).total_seconds()
            if (row.observed > row.acquired or row.provider != rows[0].provider
                    or lag % 3600 or not 0 <= lag < self.hours * 3600
                    or index and rows[index-1].observed <= row.observed):
                raise ValueError("Inconsistent series")
        expected, delta = "insufficient_evidence", None
        if not self.missing_hours:
            delta = rows[0].value - rows[-1].value
            expected = "rising" if delta > 0 else "falling" if delta < 0 else "unchanged"
        if self.change != delta or self.trend != expected:
            raise ValueError("Unsupported trend")
        return self


class State(TypedDict, total=False):
    sample: PM25Measurement
    severity: str
    hours: int
    observations: list[Observation]
    verification: str
    expand: bool
    assessment: Assessment
    references: list[dict]


def window(sample, hours):
    """Only join original OpenAQ v3 hourly provenance, never operator or cache-only facts."""
    if hours not in (3, 24) or os.getenv("CITYMIND_OFFLINE_DEMO") == "1":
        raise ValueError("Invalid snapshot request")
    end = sample.measured_at.astimezone(UTC)
    stamps = [(end - timedelta(hours=i)).isoformat(timespec="microseconds") for i in range(hours)]
    if not archive.DB.exists():
        return []
    with archive.connection() as db:
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='snapshot_source'").fetchone():
            return []
        rows = db.execute("""SELECT p.utc,p.value,s.refreshed,s.page_hash,s.station_hash,s.provider,
                   s.license,s.unit,s.period,s.latitude,s.longitude
            FROM pm25 p JOIN snapshot_source s ON s.utc=p.utc
            WHERE p.utc IN (SELECT value FROM json_each(?)) ORDER BY p.utc DESC LIMIT 25""",
                          (json.dumps(stamps),)).fetchall()
    if not rows or rows[0][0] != stamps[0]:
        return []
    if rows[0][1] != sample.value:
        raise ValueError("Contradictory observation")
    result = []
    seen = set()
    for stamp, value, acquired, page, location, provider, license_id, unit, period, lat, lon in rows:
        ensure_active()
        if (stamp in seen or unit != "µg/m³" or period != "01:00:00"
                or not 38.2 <= lat <= 38.65 or not 26.85 <= lon <= 27.45):
            raise ValueError("Invalid observation provenance")
        seen.add(stamp)
        fact = Observation(observed=stamp, value=value, acquired=acquired, page=page,
                           station_record=location, provider=provider, license_id=license_id)
        if not fact.observed <= fact.acquired <= datetime.now(UTC):
            raise ValueError("Invalid acquisition clock")
        if (provider, lat, lon) == (rows[0][5], rows[0][9], rows[0][10]):
            result.append(fact)
    return result


@lru_cache(maxsize=1)
def embedding_provider(directory):
    from citymind.embeddings.onnx_provider import ONNXEmbeddingProvider
    return ONNXEmbeddingProvider(directory)


def knowledge(freshness):
    """Use two scoped questions. Retain the best copy of each verified curated document."""
    from citymind.rag.retriever import retrieve_rag_context
    directory = os.environ["CITYMIND_E5_DIR"]
    path = Path(os.environ["CITYMIND_CURATED_INDEX"])
    if not (path / "chroma.sqlite3").is_file():
        raise ValueError("Missing curated index")
    provider = embedding_provider(directory)
    topics = ("PM2.5 measurement units timestamps source validation",
              "historical measurement freshness" if freshness == "stale" else "safe decisions live alert authority")
    hits = {}
    for question in topics:
        ensure_active()
        docs = json.loads(retrieve_rag_context(question, provider, path))["documents"]
        for item in docs[:2]:
            if item["source_type"] != "knowledge" or item["distance"] >= 1:
                continue
            rails.enforce("retrieval", item["content"])
            rails.enforce("retrieval", item["source_reference"])
            key = item["document_id"]
            if key not in hits or item["distance"] < hits[key]["distance"]:
                hits[key] = {k: item[k] for k in ("document_id", "source_type", "source_reference",
                                                 "historical", "distance")}
    if not hits:
        raise rails.Denied()
    return sorted(hits.values(), key=lambda hit: hit["distance"])


def assess(sample, severity, freshness, on_verified=None):
    from citymind.api.services.advisories import review_key, summaries

    def plan(state: State):
        with stage("plan evidence"):
            refs = []
            if freshness != "unavailable" and os.getenv("CITYMIND_E5_DIR"):
                with stage("semantic retrieval"):
                    refs = knowledge(freshness)
            return dict(hours=3, references=refs)

    def acquire(state: State):
        with stage("time window"):
            hours = 24 if state.get("expand") else 3
            facts = window(state["sample"], hours) if freshness != "unavailable" else []
            return dict(observations=facts, hours=hours)

    def critique(state: State):
        with stage("verify evidence"):
            rows = state["observations"]
            budget = get_active_budget()
            room = budget.limits.max_agent_steps - budget.snapshot()["agent_steps"]
            expand = (bool(rows) and state["hours"] == 3 and room >= 3 and budget.remaining_seconds() > 2
                      and (state["severity"] == "high" or len(rows) < 3))
            return dict(expand=expand, verification=("quality_unavailable" if freshness == "unavailable"
                        else "snapshot_match" if rows else "unverified_origin"))

    def synthesize(state: State):
        with stage("summarize evidence"):
            rows = state["observations"]
            hours = state["hours"]
            delta, trend = None, "insufficient_evidence"
            if len(rows) == hours:
                delta = rows[0].value - rows[-1].value
                trend = "rising" if delta > 0 else "falling" if delta < 0 else "unchanged"
            previous, reviewed = [], []
            if rows:
                for run in summaries():
                    ensure_active()
                    old = PM25Measurement.model_validate(run["sample"])
                    if (run.get("assessment", {}).get("verification") == "snapshot_match"
                            and old.measured_at in {r.observed for r in rows}):
                        if not any(r.observed == old.measured_at and r.value == old.value for r in rows):
                            raise ValueError("Contradictory history")
                        previous.append(run["id"])
                        if archive.review(review_key(run["id"])):
                            reviewed.append(run["id"])
                        if len(previous) == 3:
                            break
            assessment = Assessment(rounds=1 if hours == 3 else 2, hours=hours,
                                    observations=rows, missing_hours=hours-len(rows), change=delta,
                                    verification=state["verification"], trend=trend,
                                    previous_runs=previous, reviewed_runs=reviewed)
            rails.enforce("output", f"PM2.5 trend {trend}. Independent confirmation missing. Cause unknown.")
            if on_verified is not None:
                on_verified(assessment, state["references"])
            return dict(assessment=assessment)

    graph = StateGraph(State)
    for name, function in (("plan", plan), ("acquire", acquire), ("critique", critique), ("synthesize", synthesize)):
        graph.add_node(name, runtime_node(function))
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "acquire")
    graph.add_edge("acquire", "critique")
    graph.add_conditional_edges("critique", lambda state: "acquire" if state["expand"] else "synthesize")
    graph.add_edge("synthesize", END)
    result = RuntimeGraph(graph.compile()).invoke(dict(sample=sample, severity=severity))
    return result["assessment"].model_dump(mode="json", exclude_none=True), result["references"]
