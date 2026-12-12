"""Authenticated bounded workspace queries and explicit operator commands."""
import hashlib
import os
import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path

from citymind.observability.advisory import stage, workflow_trace
from citymind.api.correlation import recent_http
from citymind.api.routers.incidents import incident_detail
from citymind.api.routers.investigations import _execution_slot
from citymind.api.schemas import PM25Measurement
from citymind.api.security import require_operator
from citymind.api.services import advisories
from citymind.api.services.archive import history, ingest, review
from citymind.observability.request import active_request_id

router = APIRouter(prefix="/workspace")
operator = [Depends(require_operator)]


def available_profiles():
    if os.getenv("CITYMIND_API_INVESTIGATIONS_ENABLED") != "true":
        return []
    profiles = ["offline"]
    if os.getenv("CITYMIND_API_ADVISORY_PROFILE") == "mcp":
        profiles.append("mcp")
        if os.getenv("CITYMIND_GROQ_ONCE") == "approved-free-snapshot-once":
            from citymind.agents.grounded import available
            if available():
                profiles.append("groq")
    return profiles


@router.get("/history")
def archive_history(kind: Literal["measurements", "advisories", "cities"] = "measurements"):
    try:
        if kind == "cities":
            from citymind.ingestion.city_archive import load
            try:
                return {"stations": load()}
            except (TypeError, LookupError, AttributeError):
                raise ValueError("Invalid city archive") from None
        if kind == "advisories":
            return {"runs": advisories.summaries(), "profiles": available_profiles()}
        diagnostics = {}
        from citymind.ingestion.snapshot import status, worker_status
        diagnostics["snapshot"] = status()
        diagnostics["worker"] = worker_status()
        diagnostics["profiles"] = available_profiles()
        diagnostics["local_ai_probe"] = os.getenv("CITYMIND_LOCAL_AI_PROBED") == "1"
        sources = {}
        samples = history(3000, diagnostics, sources)
        return {"measurements": [dict(row.model_dump(), snapshot=sources.get(
            row.measured_at.isoformat(timespec="microseconds"))) for row in samples], "cache": diagnostics}
    except (ValueError, OverflowError, sqlite3.Error, OSError):
        raise HTTPException(503, "Archive unavailable or conflicting") from None


@router.get("/requests")
def requests(detail: Literal["http", "advisory"] = "http"):
    if detail == "advisory":
        from citymind.observability.advisory import summary
        try:
            return summary()
        except (ValueError, sqlite3.Error, OSError):
            raise HTTPException(503, "Advisory metrics unavailable") from None
    return {"requests": list(recent_http)}


@router.post("/refresh", dependencies=operator)
def refresh():
    try:
        with stage("cache import"):
            return ingest()
    except (ValueError, OverflowError, sqlite3.Error, OSError):
        raise HTTPException(409, "Archive import rejected") from None


def fingerprint(identifier, subject):
    if subject == "advisory":
        try:
            return advisories.review_key(identifier)
        except LookupError:
            raise HTTPException(404, "Advisory not found") from None
        except (ValueError, sqlite3.Error, OSError):
            raise HTTPException(503, "Advisory unavailable") from None
    return hashlib.sha256(incident_detail(identifier).model_dump_json().encode()).hexdigest()


@router.get("/reviews/{identifier}")
def receipts(identifier: int = Path(ge=1, le=2**63-1),
             subject: Literal["incident", "advisory"] = "incident"):
    return {"events": review(fingerprint(identifier, subject))}


@router.post("/reviews/{identifier}/{stage}", dependencies=operator)
def transition(stage: Literal["reviewed", "acknowledged"], identifier: int = Path(ge=1, le=2**63-1),
             subject: Literal["incident", "advisory"] = "incident"):
    try:
        return {"events": review(fingerprint(identifier, subject), stage, active_request_id.get())}
    except ValueError:
        raise HTTPException(409, "Invalid review transition") from None


@router.post("/advisory/{profile}", dependencies=operator)
async def advisory(profile: Literal["mcp", "groq"], measurement: PM25Measurement):
    from citymind.agents.profiles import run
    if profile not in available_profiles():
        raise HTTPException(403, "Profile disabled")
    if not _execution_slot.acquire(blocking=False):
        raise HTTPException(429, "Investigation busy")
    try:
        from anyio.to_thread import run_sync
        from citymind.runtime.context import operation_scope
        with operation_scope() as budget, workflow_trace():
            with stage("validate sample"):
                origin = await run_sync(advisories.provenance, measurement)
                if profile == "groq" and origin == "operator":
                    raise HTTPException(409, "Snapshot required")
            budget.ensure_active()
            result = await run(profile, measurement)
            with stage("store advisory"):
                result["review"] = await run_sync(advisories.record, profile, measurement, result,
                                                  active_request_id.get(), origin)
            return result
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Advisory unavailable") from None
    finally:
        _execution_slot.release()


@router.get("/traces")
def traces():
    from citymind.observability.audit_reader import read_audit_records
    from citymind.observability.metrics import validated_event
    from heapq import nlargest
    events = []
    records = read_audit_records()["records"]
    for record in nlargest(512, records, key=lambda r: str(r.get("timestamp", ""))[:40]):
        try:
            event, meta = validated_event(record)
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
            continue
        events.append(dict(time=event.timestamp, trace=event.correlation_id,
                           event=event.event_type.value, outcome=event.outcome.value,
                           **{key: meta[key] for key in ("duration_ms", "provider", "tool_name",
                               "total_tokens", "error_code", "status_code") if key in meta}))
    return {"events": events}
