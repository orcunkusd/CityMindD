"""Owner-authorized modeled evidence review through local MCP, RAG and LangGraph."""

import asyncio
import json
import os
import sys
from pathlib import Path
from time import monotonic
from typing import TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from citymind.agents import rails
from citymind.agents.assessment import embedding_provider
from citymind.ingestion.modeled_store import advisory_context, read_evidence
from citymind.llm.activation import bounded_config, generate, reserve, verified
from citymind.llm.usage_context import advisory_usage
from citymind.observability.advisory import stage, stage_events, workflow_trace
from citymind.observability.request import active_request_id
from citymind.rag.retriever import retrieve_rag_context
from citymind.runtime.context import get_active_budget, operation_scope


class State(TypedDict, total=False):
    context: str
    policy: str
    policy_reference: str
    receipt: dict


def _evidence():
    evidence = read_evidence("izmir")
    if not evidence or not evidence["fresh"] or evidence["completed_hours"] < 72:
        raise ValueError("Fresh completed Izmir coverage is required")
    context = advisory_context(evidence)
    env = {key: os.environ[key] for key in ("PATH", "HOME", "LANG", "LC_ALL") if key in os.environ}
    env.update(PYTHONPATH=str(Path(__file__).resolve().parents[2]), PYTHONDONTWRITEBYTECODE="1",
               CITYMIND_MODELED_DB_PATH=os.environ["CITYMIND_MODELED_DB_PATH"])
    params = StdioServerParameters(command=sys.executable, args=["-B", "-m", "citymind.mcp.modeled"], env=env)

    async def call():
        async with asyncio.timeout(5):
            async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool("modeled_evidence", {"city": "izmir"})
                if result.isError:
                    raise ValueError("MCP model evidence unavailable")
                return result.structuredContent

    result = asyncio.run(call())
    if result != {"context": context}:
        raise ValueError("MCP model evidence mismatch")
    return context


def _retrieve():
    provider = embedding_provider(os.environ["CITYMIND_E5_DIR"])
    documents = json.loads(retrieve_rag_context(
        "air quality uncertainty human review and advisory limits", provider,
        os.environ["CITYMIND_CURATED_INDEX"], city_id="izmir",
    ))["documents"]
    for document in documents:
        reference = document["source_reference"]
        if document["source_type"] == "knowledge" and reference.startswith("citymind:policy:"):
            rails.enforce("retrieval", document["content"])
            return document["content"][:600], reference
    raise ValueError("No verified policy context")


def run():
    if os.getenv("CITYMIND_GROQ_MODELED_ONCE") != "approved-free-izmir-modeled-once":
        raise PermissionError("Modeled advisory approval required")
    config = bounded_config()
    if not verified(config):
        raise PermissionError("Existing synthetic smoke receipt required")

    def evidence_node(_state):
        budget = get_active_budget()
        budget.consume_agent_step()
        budget.consume_tool_call()
        with stage("MCP quality"):
            rails.enforce("tool", "modeled_evidence")
            return {"context": _evidence()}

    def retrieval_node(_state):
        get_active_budget().consume_agent_step()
        with stage("semantic retrieval"):
            policy, reference = _retrieve()
        return {"policy": policy, "policy_reference": reference}

    def advisory_node(state):
        get_active_budget().consume_agent_step()
        facts = json.loads(state["context"])
        source = "citymind:open-meteo:izmir:" + facts["source_sha256"]
        citations = (source, state["policy_reference"])
        prompt = (
            "Use the supplied Open-Meteo atmospheric model estimates and review policy. "
            "Return summary exactly 'Open-Meteo modeled estimates require human review.' "
            "Return the single uncertainty exactly 'Model uncertainty is unquantified.' "
            "Use recommendation request_human_review and cite only the two exact references in order. "
            f"References: {' '.join(citations)}\nEvidence: {state['context']}\nPolicy: {state['policy']}"
        )
        current = read_evidence("izmir")
        if not current or not current["fresh"] or current["completed_hours"] < 72:
            raise rails.Denied()
        if advisory_context(current) != state["context"] or not verified(config):
            raise rails.Denied()
        with stage("model and schema"), reserve(smoke=False):
            result = generate(config, prompt, citations, fresh=True)
            if (result.summary != "Open-Meteo modeled estimates require human review."
                    or result.uncertainties != ("Model uncertainty is unquantified.",)
                    or result.recommendation != "request_human_review"):
                raise rails.Denied()
        return {"receipt": {"evidence": facts, "references": citations, "recommendation": result.recommendation,
                            "review_required": True, "disclosure": result.summary,
                            "uncertainty": result.uncertainties, "model": config.model}}

    graph = StateGraph(State)
    graph.add_node("modeled_mcp", evidence_node)
    graph.add_node("curated_rag", retrieval_node)
    graph.add_node("guarded_advisory", advisory_node)
    graph.add_edge(START, "modeled_mcp")
    graph.add_edge("modeled_mcp", "curated_rag")
    graph.add_edge("curated_rag", "guarded_advisory")
    graph.add_edge("guarded_advisory", END)
    usage = []
    token = advisory_usage.set(usage)
    rail_token = rails.active.set(True)
    request = str(uuid4())
    request_token = active_request_id.set(request)
    started = monotonic()
    try:
        with operation_scope() as budget, workflow_trace():
            with stage("graph execution"):
                result = graph.compile().invoke({}, config={"recursion_limit": 6})
                budget.ensure_active()
            counts = budget.snapshot()
        stages = stage_events(request)
        trace = stages[-1]["trace"]
        checks = [event for event in rails.snapshot()["events"] if event["trace"] == trace]
        return dict(result["receipt"], total_tokens=usage[0][1], llm_calls=counts["llm_calls"],
                    retries=counts["retries"], agent_steps=counts["agent_steps"], tool_calls=counts["tool_calls"],
                    local_stages=stages, guardrail_checks=checks,
                    latency_ms=round((monotonic() - started) * 1000))
    finally:
        active_request_id.reset(request_token)
        rails.active.reset(rail_token)
        advisory_usage.reset(token)


if __name__ == "__main__":
    try:
        from citymind.ingestion.model_rights import private_root, terms
        root = private_root()
        terms(root)
        if Path(os.environ["CITYMIND_MODELED_DB_PATH"]) != root / "p12-open-meteo.sqlite3":
            raise PermissionError("Unexpected model archive")
        print(json.dumps(run(), sort_keys=True))
    except Exception:
        raise SystemExit("P12 advisory blocked or failed. Reconcile any reserved attempt before reauthorization.") from None
