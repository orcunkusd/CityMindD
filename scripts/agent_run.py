"""Private operator CLI for optional MCP and live advisory execution."""
import argparse
import asyncio
import os
from contextlib import ExitStack

from citymind.api.schemas import PM25Measurement
from citymind.runtime.context import operation_scope


async def run(profile, measurement):
    with ExitStack() as stack:
        budget = stack.enter_context(operation_scope())
        if profile == "mcp":
            from citymind.agents.mcp_graph import build_citymind_mcp_graph
            graph = build_citymind_mcp_graph()
        elif profile == "groq" and os.getenv("CITYMIND_ALLOW_LIVE_ADVISORY") == "true":
            from citymind.llm.config import load_llm_config
            from citymind.llm.factory import create_llm_provider
            from citymind.embeddings.onnx_provider import ONNXEmbeddingProvider
            from citymind.agents.graph import build_citymind_graph
            config = load_llm_config()
            if not config.enabled:
                raise ValueError("LLM disabled")
            embeddings = ONNXEmbeddingProvider()
            provider = stack.enter_context(create_llm_provider(config))
            graph = build_citymind_graph(
                llm_provider=provider, embedding_provider=embeddings,
                persist_directory=os.getenv("CITYMIND_CHROMA_PATH", "chroma"),
                enable_replanning=True, enable_actions=False,
                enable_tools=os.getenv("CITYMIND_ALLOW_ADVISORY_TOOLS") == "true",
            )
        else:
            raise ValueError("Profile not authorized")
        budget.ensure_active()
        state = await graph.ainvoke({"measurement": measurement.to_core_measurement()})
        budget.ensure_active()
        return {key: state.get(key) for key in ("monitoring_status", "decision", "investigation_status",
                                                  "investigation_stop_reason", "llm_status", "tool_status")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["mcp", "groq"])
    parser.add_argument("--value", type=float, required=True)
    parser.add_argument("--measured-at", required=True)
    args = parser.parse_args()
    try:
        sample = PM25Measurement(value=args.value, measured_at=args.measured_at)
        print(asyncio.run(run(args.profile, sample)))
    except Exception:
        raise SystemExit("Investigation unavailable. Check authorization, local assets and runtime limits.") from None
