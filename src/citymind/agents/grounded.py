"""Private, one-shot synthesis of an MCP-validated OpenAQ assessment."""
import json
import os

from citymind.agents import rails
from citymind.api.services import archive
from citymind.knowledge.dataset import KNOWLEDGE_DOCUMENTS
from citymind.llm.activation import bounded_config, generate, reserve, verified
from citymind.llm.errors import LLMError, LLMRateLimitError, LLMTimeoutError
from citymind.observability.advisory import stage
from citymind.runtime.context import ensure_active


def available():
    try:
        return (os.getenv("CITYMIND_GROQ_ONCE") == "approved-free-snapshot-once"
                and os.getenv("CITYMIND_LOCAL_AI_PROBED") == "1"
                and os.getenv("CITYMIND_API_ADVISORY_PROFILE") == "mcp"
                and verified(bounded_config()))
    except (LLMError, OSError, ValueError):
        return False


def _policy(references):
    for ref in references:
        for doc in KNOWLEDGE_DOCUMENTS:
            if (ref["source_type"] == "knowledge" and ref["document_id"] == doc.document_id
                    and ref["source_reference"] == doc.source_reference
                    and doc.source_reference.startswith("citymind:policy:")):
                rails.enforce("retrieval", doc.content)
                rails.enforce("retrieval", doc.source_reference)
                return doc
    return None


def synthesize(assessment, references, severity, freshness):
    """Run inside the final assessment node. Never submit cache, operator or historical input."""
    if not available() or not rails.active.get():
        raise PermissionError("Unapproved inference")
    if (freshness != "fresh" or assessment.verification != "snapshot_match"
            or assessment.missing_hours or len({r.license_id for r in assessment.observations}) != 1):
        return {"llm_status": "not_run", "model_stop": "evidence_gap"}
    doc = _policy(references)
    if doc is None:
        return {"llm_status": "not_run", "model_stop": "evidence_gap"}
    latest = assessment.observations[0]
    with archive.connection() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='snapshot_attribution'").fetchone():
            return {"llm_status": "not_run", "model_stop": "evidence_gap"}
        if not all(db.execute("SELECT 1 FROM snapshot_attribution WHERE station_hash=?",
                              (row.station_record,)).fetchone() for row in assessment.observations):
            return {"llm_status": "not_run", "model_stop": "evidence_gap"}
    citations = ("citymind:openaq:2946:2078778", doc.source_reference)
    facts = dict(source="OpenAQ", station=2946, sensor=2078778, pm25_ug_m3=latest.value,
                 hour_ending_utc=latest.observed.isoformat(), hours=assessment.hours, trend=assessment.trend,
                 severity=severity, freshness=freshness, independent_confirmation=False,
                 policy=doc.content, references=citations)
    prompt = ("Assess a single station. State uncertainty about cause. Use no numbers or links in prose. "
              "Copy both references in order as the only evidence. Request human review for a flag. "
              "Never infer safety. " + json.dumps(facts, allow_nan=False))
    config = bounded_config()
    ensure_active()
    try:
        with stage("model and schema"), reserve(smoke=False):
            result = generate(config, prompt, citations, fresh=True)
            if result.recommendation == "continue_monitoring" and severity != "normal":
                raise rails.Denied()
            return dict(llm_status="completed", advisory_only=dict(
                recommendation=result.recommendation, citations=list(citations)))
    except LLMTimeoutError:
        reason = "timeout"
    except LLMRateLimitError:
        reason = "rate_limit"
    except (LLMError, rails.Denied):
        reason = "rejected_or_unavailable"
    ensure_active()
    return dict(llm_status="unavailable", model_stop=reason)
