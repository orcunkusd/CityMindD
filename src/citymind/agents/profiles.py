"""Explicitly gated advisory profiles shared by API and CLI."""
import os
from time import monotonic
from citymind.observability.advisory import stage
from citymind.agents import rails
from contextlib import ExitStack

from citymind.runtime.context import active_runtime, operation_scope


async def run(profile, measurement):
    with ExitStack() as stack:
        budget = stack.enter_context(operation_scope())
        from citymind.llm.usage_context import advisory_usage
        usage = []
        stack.callback(advisory_usage.reset, advisory_usage.set(usage))
        references = []
        started = monotonic()
        stack.callback(rails.active.reset, rails.active.set(True))
        grounded = profile == "groq" and os.getenv("CITYMIND_GROQ_ONCE") == "approved-free-snapshot-once"
        with stage("assemble graph"):
            if profile == "mcp" or grounded:
                from citymind.agents.mcp_graph import build_citymind_mcp_graph
                graph = build_citymind_mcp_graph()
            elif profile == "groq" and os.getenv("CITYMIND_ALLOW_LIVE_ADVISORY") == "true":
                from citymind.llm.config import load_llm_config
                from citymind.llm.factory import create_llm_provider
                from citymind.embeddings.onnx_provider import ONNXEmbeddingProvider
                from citymind.agents.graph import build_citymind_graph
                from citymind.rag.context import reference_receipt
                stack.callback(reference_receipt.reset, reference_receipt.set(references))
                config = load_llm_config()
                if not config.enabled:
                    raise ValueError("LLM disabled")
                directory = os.getenv("CITYMIND_E5_DIR")
                embeddings = ONNXEmbeddingProvider(directory) if directory else ONNXEmbeddingProvider()
                provider = stack.enter_context(create_llm_provider(config))
                graph = build_citymind_graph(
                    llm_provider=provider, embedding_provider=embeddings,
                    persist_directory=os.getenv("CITYMIND_CURATED_INDEX") or os.getenv("CITYMIND_CHROMA_PATH", "chroma"),
                    enable_replanning=True, enable_actions=False,
                    enable_tools=os.getenv("CITYMIND_ALLOW_ADVISORY_TOOLS") == "true",
                )
            else:
                raise ValueError("Profile not authorized")
        from anyio.to_thread import run_sync
        await run_sync(rails.enforce, "input", measurement.model_dump_json())
        budget.ensure_active()
        with stage("graph execution"):
            state = await graph.ainvoke({"measurement": measurement.to_core_measurement()})
        budget.ensure_active()
        output = {key: state.get(key) for key in ("monitoring_status", "decision", "investigation_status",
                                                  "investigation_stop_reason", "llm_status", "tool_status")}
        assessment = state.get("analysis") or {}
        output["freshness"] = assessment.get("data_status", "unavailable")
        output["severity"] = assessment.get("severity", "unknown")
        output["correlation_id"] = active_runtime.get().correlation_id
        output["retrieved_references"] = references
        if profile == "mcp" or grounded:
            from citymind.agents.assessment import assess
            def on_verified(facts, refs):
                from citymind.agents.grounded import synthesize
                output.update(synthesize(facts, refs, output["severity"], output["freshness"]))

            output["assessment"], curated = await run_sync(
                assess, measurement, output["severity"], output["freshness"], on_verified if grounded else None)
            references.extend(curated)
            output["tool_status"] = ("unavailable" if output["freshness"] == "unavailable"
                                     else "validated")
        if profile == "groq" and not grounded and state.get("llm_status") == "completed":
            from citymind.llm.schemas import InvestigationOutput
            analysis = InvestigationOutput.model_validate(state["llm_investigation"])
            if references:
                output["advisory_only"] = {"recommendation": analysis.recommendation}
        budget.ensure_active()
        output["elapsed_ms"] = round((monotonic() - started) * 1000)
        counters = budget.snapshot()
        output["execution"] = {
            "duration_ms": output["elapsed_ms"],
            "tool_status": output["tool_status"] or "not_run",
            "model_status": output["llm_status"] or "not_run",
            "semantic_references": len(references),
            **{name: counters[name] for name in ("agent_steps", "tool_calls", "llm_calls", "retries")},
        }
        if grounded:
            if "model_stop" in output:
                output["execution"]["model_stop"] = output["model_stop"]
            if "advisory_only" in output:
                output["execution"]["model_advice"] = output["advisory_only"]
        if usage:
            if all(model == "openai/gpt-oss-120b" for model, _ in usage):
                output["execution"]["model"] = "openai/gpt-oss-120b"
            if len(usage) == counters["llm_calls"] and all(n is not None for _, n in usage):
                output["execution"]["reported_tokens"] = sum(n for _, n in usage)
        return output
