import asyncio
from datetime import datetime, timezone

import pytest

from scripts.agent_run import run
from citymind.api.schemas import PM25Measurement


def test_live_profile_requires_separate_permission(monkeypatch):
    monkeypatch.delenv("CITYMIND_ALLOW_LIVE_ADVISORY", raising=False)
    sample = PM25Measurement(value=95.0, measured_at=datetime.now(timezone.utc))
    with pytest.raises(ValueError, match="not authorized"):
        asyncio.run(run("groq", sample))


def test_live_composition_controls(monkeypatch):
    from contextlib import contextmanager
    from citymind.agents import graph
    from citymind.llm import factory
    from citymind.embeddings import onnx_provider

    monkeypatch.setenv("CITYMIND_ALLOW_LIVE_ADVISORY", "true")
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-only")
    monkeypatch.setenv("LLM_MODEL", "test-only")
    monkeypatch.delenv("CITYMIND_ALLOW_ADVISORY_TOOLS", raising=False)
    closed = []

    @contextmanager
    def provider(config):
        try:
            yield object()
        finally:
            closed.append(True)

    class Graph:
        async def ainvoke(self, state):
            assert state["measurement"]["value"] == 95.0
            return {"decision": "insufficient_evidence", "private_field": "unpublished"}

    def build(**kwargs):
        assert kwargs["enable_actions"] is False
        assert kwargs["enable_tools"] is False
        assert kwargs["enable_replanning"] is True
        assert kwargs["llm_provider"] and kwargs["embedding_provider"]
        return Graph()

    monkeypatch.setattr(onnx_provider, "ONNXEmbeddingProvider", object)
    monkeypatch.setattr(factory, "create_llm_provider", provider)
    monkeypatch.setattr(graph, "build_citymind_graph", build)
    sample = PM25Measurement(value=95.0, measured_at=datetime.now(timezone.utc))
    output = asyncio.run(run("groq", sample))
    assert output["decision"] == "insufficient_evidence"
    assert "private_field" not in output
    assert closed == [True]
