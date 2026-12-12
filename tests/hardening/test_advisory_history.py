from datetime import datetime, timezone
from uuid import uuid4

import pytest

from citymind.api.schemas import PM25Measurement
from citymind.api.services import advisories, archive


@pytest.fixture
def sample(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CITYMIND_CHROMA_PATH", str(tmp_path / "chroma"))
    (tmp_path / "data").mkdir()
    return PM25Measurement(value=74., measured_at=datetime.now(timezone.utc))


def output(**changes):
    return dict(dict(correlation_id=str(uuid4()), freshness="fresh", severity="high",
                     retrieved_references=[]), **changes)


def test_model_cannot_promote_uncited_claims(sample):
    result = output(advisory_only={"summary": "untrusted marker", "recommendation": "no_additional_review"})
    row = advisories.record("groq", sample, result, uuid4(), "operator")
    assert row["recommendation"] == "request_additional_data"
    assert row["external_action"] is False and row["review_required"] is True
    assert row["outcome"] == "insufficient_evidence"
    assert b"untrusted marker" not in archive.DB.read_bytes()
    assert advisories.summaries() == [row]


def test_mcp_unavailable_and_review_order(sample):
    result = output(freshness="unavailable", severity="unknown")
    row = advisories.record("mcp", sample, result, uuid4(), "operator")
    assert row["outcome"] == "insufficient_evidence"
    key = advisories.review_key(row["id"])
    with pytest.raises(ValueError):
        archive.review(key, "acknowledged", str(uuid4()))
    assert archive.review(key, "reviewed", str(uuid4()))[0]["stage"] == "reviewed"
    assert len(archive.review(key, "acknowledged", str(uuid4()))) == 2
    with pytest.raises(LookupError):
        advisories.review_key(row["id"]+1)


def test_mismatched_index_cannot_supply_a_reference(sample, monkeypatch, tmp_path):
    from citymind.memory import database, vector_store
    (tmp_path / "chroma").mkdir()
    (tmp_path / "chroma/chroma.sqlite3").touch()
    hit = dict(vector_id="incident-1", distance=0., metadata=dict(incident_id=1,
               measurement_value=74., data_status="fresh", severity="high", decision="requires_investigation"))
    monkeypatch.setattr(vector_store, "search_similar_incidents", lambda *args: [hit])
    monkeypatch.setattr(database, "get_incident", lambda *args: dict(hit["metadata"], measurement_value=62.))
    assert advisories.related(sample, "fresh", "high") == []


def test_advisory_detects_trace_damage(sample):
    advisories.record("mcp", sample, output(), uuid4(), "operator")
    with archive.connection(True) as db:
        db.execute("UPDATE advisories SET trace='bad'")
    with pytest.raises(ValueError, match="Broken trace"):
        advisories.summaries()


def test_conflicting_input_rejected_before_provider(sample):
    with archive.connection(True) as db:
        db.execute("INSERT INTO pm25 VALUES(?,?)", (sample.measured_at.isoformat(timespec="microseconds"), 22.))
    with pytest.raises(ValueError, match="Contradictory"):
        advisories.provenance(sample)


def test_scoped_synthetic_city_diagnostics(sample):
    from citymind.dashboard.multi_city import OfflineDashboardDemo
    demo = OfflineDashboardDemo()
    try:
        for city in ("barcelona", "vienna"):
            demo.activate(city, 120, now=sample.measured_at)
        report = demo.run(now=sample.measured_at)
        assert not report["operational_use_authorized"] and not report["persistence_allowed"]
        assert {city["city_id"] for city in report["cities"]} == {"izmir", "barcelona", "vienna"}
        for row in report["cities"]:
            assert 0 < row["validated"] <= row["examined"]
            assert not row["live_alert_allowed"] and not row["exact_measurement_time_verified"]
    finally:
        demo.close()


def test_real_graph_semantic_receipts_with_provider_doubles(sample, monkeypatch):
    import asyncio
    from contextlib import nullcontext
    from citymind.agents.profiles import run
    from citymind.embeddings import onnx_provider
    from citymind.knowledge.indexer import index_knowledge_base
    from citymind.llm import factory

    class Embedding:
        model_id = "synthetic-only"
        dimension = 384

        def embed_query(self, text):
            return [1.0] + [0.0] * 383

        embed_document = embed_query

    class Provider:
        def generate(self, prompt, *, system_prompt):
            assert "untrusted_advisory_context" in prompt
            assert "no authority" in system_prompt
            import json
            reference = json.loads(prompt)["retrieved_context"]["documents"][0]["source_reference"]
            return json.dumps(dict(summary="Synthetic marker", evidence=[reference],
                                   uncertainties=["No independent source"], recommendation="request_human_review"))

    assert index_knowledge_base(Embedding())
    for name, value in dict(CITYMIND_ALLOW_LIVE_ADVISORY="true", LLM_ENABLED="true",
                            LLM_PROVIDER="groq", GROQ_API_KEY="test-only", LLM_MODEL="test-only").items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(onnx_provider, "ONNXEmbeddingProvider", Embedding)
    monkeypatch.setattr(factory, "create_llm_provider", lambda config: nullcontext(Provider()))
    historical = PM25Measurement(value=43., measured_at="2022-01-01T00:00:00Z")
    result = asyncio.run(run("groq", historical))
    assert result["llm_status"] == "completed", result
    assert "Synthetic marker" not in repr(result)
    assert result["advisory_only"] == {"recommendation": "request_human_review"}
    assert 1 <= len(result["retrieved_references"]) <= 5
    assert any(r["source_type"] == "knowledge" for r in result["retrieved_references"])
    run_summary = advisories.record("groq", historical, result, uuid4(), "operator")
    assert run_summary["outcome"] == "historical_only" and run_summary["review_required"]
