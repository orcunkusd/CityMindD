"""Append-only advisory summaries. Model prose never becomes an observation."""
import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from citymind.observability.advisory import stage
from citymind.agents.assessment import Assessment
from citymind.api.schemas import PM25Measurement
from citymind.api.services.archive import DB, connection, history
from citymind.bounded_json import decode
from citymind.runtime.context import ensure_active


class Reference(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    document_id: str = Field(max_length=256)
    source_type: Literal["knowledge", "incident"]
    source_reference: str = Field(max_length=512)
    historical: bool
    distance: float


class ModelAdvice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    citations: list[str] = Field(min_length=2, max_length=2)
    recommendation: Literal["request_human_review", "request_additional_data", "continue_monitoring"]


class Execution(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    reported_tokens: int | None = Field(default=None, ge=0)
    model: Literal["openai/gpt-oss-120b"] | None = None
    duration_ms: int = Field(ge=0)
    tool_status: Literal["validated", "skipped", "completed", "unavailable", "not_run"]
    model_status: Literal["completed", "unavailable", "not_run"]
    model_stop: Literal["evidence_gap", "timeout", "rate_limit", "rejected_or_unavailable"] | None = None
    model_advice: ModelAdvice | None = None
    semantic_references: int = Field(ge=0, le=5)
    agent_steps: int = Field(ge=0)
    tool_calls: int = Field(ge=0)
    llm_calls: int = Field(ge=0)
    retries: int = Field(ge=0)


class Advisory(BaseModel):
    model_config = ConfigDict(extra="forbid")
    trace: UUID
    request: UUID
    recorded: AwareDatetime
    profile: Literal["mcp", "groq"]
    sample: PM25Measurement
    origin: Literal["operator", "matches_local_openaq_2946_2078778"]
    freshness: Literal["fresh", "stale", "unavailable"]
    severity: Literal["normal", "review", "high", "unknown"]
    outcome: Literal["insufficient_evidence", "historical_only", "review_anomaly", "continue_monitoring"]
    recommendation: Literal["request_human_review", "request_additional_data", "continue_monitoring"]
    references: list[Reference] = Field(max_length=8)
    review_required: Literal[True] = True
    external_action: Literal[False] = False
    execution: Execution | None = None
    assessment: Assessment | None = None

    @model_validator(mode="after")
    def bind_measurement(self):
        run = self.execution
        if run and run.model_advice:
            source, policy = run.model_advice.citations
            if (self.profile != "groq" or run.model_status != "completed" or run.model_stop is not None
                    or run.llm_calls != 1 or not run.reported_tokens or not run.model or run.tool_status != "validated"
                    or self.freshness != "fresh" or not self.assessment or self.assessment.missing_hours
                    or source != "citymind:openaq:2946:2078778" or not policy.startswith("citymind:policy:")
                    or not any(ref.source_type == "knowledge" and ref.source_reference == policy for ref in self.references)
                    or self.severity != "normal" and run.model_advice.recommendation == "continue_monitoring"):
                raise ValueError("Unbound model disposition")
        if self.assessment and self.assessment.observations:
            current = self.assessment.observations[0]
            if (self.origin == "operator" or current.value != self.sample.value
                    or current.observed != self.sample.measured_at):
                raise ValueError("Unbound evidence")
        return self


def related(sample, freshness, severity):
    """Treat numeric search as candidate IDs only. Cite only matching SQLite facts."""
    directory = Path(os.getenv("CITYMIND_CHROMA_PATH", "chroma"))
    if not (directory / "chroma.sqlite3").is_file():
        return []
    from citymind.memory.database import get_incident
    from citymind.memory.vector_store import search_similar_incidents

    refs = []
    seen = set()
    for hit in search_similar_incidents(sample.value, freshness, severity, 3, directory):
        ensure_active()
        meta = hit["metadata"]
        key = meta.get("incident_id")
        if type(key) is not int or not 1 <= key < 2**63 or hit["vector_id"] != f"incident-{key}":
            continue
        row = get_incident(key, os.getenv("CITYMIND_DB_PATH", "data/citymind_incidents.db"))
        if row and key not in seen and all(meta.get(k) == row[k] for k in ("measurement_value", "severity", "decision", "data_status")):
            seen.add(key)
            refs.append(Reference(document_id=hit["vector_id"], source_type="incident", historical=True,
                                  source_reference=f"/api/v1/incidents/{key}", distance=hit["distance"]))
    return refs


def provenance(sample):
    ensure_active()
    origin = "operator"
    for reading in history(3000):
        if reading.measured_at == sample.measured_at:
            if reading.value != sample.value:
                raise ValueError("Contradictory observation")
            origin = "matches_local_openaq_2946_2078778"
            break
    return origin


def record(profile, sample, result, request, origin):
    ensure_active()
    if os.getenv("CITYMIND_OFFLINE_DEMO") == "1":
        raise PermissionError("Demo cannot write advisory history")
    fresh, severity = result["freshness"], result["severity"]
    refs = list(result["retrieved_references"])
    outcome, advice = "insufficient_evidence", "request_additional_data"
    if fresh in ("stale", "fresh") and severity in ("high", "normal", "review"):
        with stage("numeric retrieval"):
            refs.extend(related(sample, fresh, severity))
        if fresh == "stale":
            outcome, advice = "historical_only", "request_human_review"
        elif severity != "normal":
            outcome, advice = "review_anomaly", "request_human_review"
        else:
            outcome, advice = "continue_monitoring", "continue_monitoring"
    if profile == "groq" and (not result["retrieved_references"] or "advisory_only" not in result):
        outcome, advice = "insufficient_evidence", "request_additional_data"
    with stage("policy and recommendation"):
        summary = Advisory(trace=result["correlation_id"], request=request, recorded=datetime.now(timezone.utc),
                           profile=profile, sample=sample, origin=origin, freshness=fresh, severity=severity,
                           outcome=outcome, recommendation=advice, references=refs,
                           execution=result.get("execution"), assessment=result.get("assessment"))
    payload = summary.model_dump_json(exclude_none=True).encode()
    decode(payload)
    with connection(True) as db:
        ensure_active()
        db.execute("""CREATE TABLE IF NOT EXISTS advisories(
            id INTEGER PRIMARY KEY AUTOINCREMENT, trace TEXT UNIQUE NOT NULL, payload BLOB NOT NULL)""")
        key = db.execute("INSERT INTO advisories(trace,payload) VALUES(?,?)",
                         (str(summary.trace), payload)).lastrowid
        ensure_active()
    return dict(id=key, **summary.model_dump(mode="json", exclude_none=True))


def summaries(identifier=None):
    if not DB.exists() and not DB.is_symlink():
        return []
    with connection() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='advisories'").fetchone():
            return []
        rows = db.execute("SELECT id,trace,substr(payload,1,16385) FROM advisories "
                          "WHERE (? IS NULL OR id=?) ORDER BY id DESC LIMIT 50", (identifier, identifier))
        records = []
        for key, trace, payload in rows:
            summary = Advisory.model_validate(decode(payload))
            if trace != str(summary.trace):
                raise ValueError("Broken trace")
            records.append(dict(id=key, **summary.model_dump(mode="json", exclude_none=True)))
        return records


def review_key(identifier):
    import json
    rows = summaries(identifier)
    if not rows:
        raise LookupError("Unknown advisory")
    return "advisory-" + hashlib.sha256(json.dumps(rows[0], sort_keys=True).encode()).hexdigest()
