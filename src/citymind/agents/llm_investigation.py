"""Advisory LLM investigation with semantic retrieval."""

import json
from pathlib import Path
from citymind.observability.advisory import stage
from citymind.agents import rails

from citymind.agents.investigation_prompt import (
    build_investigation_prompt,
)
from citymind.embeddings.provider import EmbeddingProvider
from citymind.llm.provider import LLMProvider
from citymind.llm.output_guard import validate_contextual_output
from citymind.llm.schemas import InvestigationOutput
from citymind.llm.structured import generate_investigation_output
from citymind.rag.query import build_semantic_query
from citymind.rag.retriever import retrieve_rag_context
from citymind.runtime.context import ensure_active


def run_llm_investigation(
    state: dict,
    llm_provider: LLMProvider,
    embedding_provider: EmbeddingProvider,
    persist_directory: str | Path = "chroma",
    db_path: str | Path | None = None,
) -> InvestigationOutput:
    """Generate advisory analysis without action authority."""

    query = build_semantic_query(state)

    ensure_active()
    with stage("semantic retrieval"):
        context = retrieve_rag_context(
            query=query,
            provider=embedding_provider,
            persist_directory=persist_directory,
            db_path=db_path,
        )

    if rails.active.get():
        documents = json.loads(context)["documents"]
        if not documents:
            raise rails.Denied()
        for item in documents:
            rails.enforce("retrieval", item["content"])
            rails.enforce("retrieval", item["source_reference"])
    prompt = build_investigation_prompt(state, context)

    ensure_active()
    with stage("model and schema"):
        result = generate_investigation_output(
            provider=llm_provider,
            prompt=prompt,
        )

    validate_contextual_output(
        result,
        is_fresh=state["quality_result"]["is_fresh"],
    )
    if rails.active.get():
        allowed = {item["source_reference"] for item in documents}
        for field in (result.summary, *result.uncertainties, *result.evidence):
            rails.enforce("output", field)
            if rails.contains_reference(field):
                rails.enforce("citation", field, allowed=allowed)
        rails.enforce("citation", " ".join(result.evidence), allowed=allowed)
        # Numerical output is rendered from validated measurements only. No model
        # measurement, station, time or unit claims are admitted to a receipt.
        if (any(item not in allowed for item in result.evidence)
                or any(c.isnumeric() for field in (result.summary, *result.uncertainties)
                       for c in field.replace("PM2.5", ""))
                or result.recommendation == "no_additional_review"):
            raise rails.Denied()
    return result
