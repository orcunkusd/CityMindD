"""Build bounded, source-attributed RAG context."""

import json
from contextvars import ContextVar
from pathlib import Path

from citymind.memory.incident_integrity import verify_incident_integrity

from citymind.knowledge.integrity import verify_knowledge_integrity
from citymind.memory.semantic_store import MAX_SEMANTIC_SEARCH_LIMIT, validate_retrieval_result

# Request-local reference receipt. Never capture prompts or document bodies.
reference_receipt: ContextVar[list | None] = ContextVar("rag_references", default=None)

MAX_CONTEXT_CHARS = 6000
MAX_CONTEXT_DOCUMENTS = 5
MAX_RETRIEVAL_CANDIDATES = MAX_SEMANTIC_SEARCH_LIMIT

def build_rag_context(
    results: list[dict],
    db_path: str | Path | None = None,
    *,
    city_id: str | None = None,
) -> str:
    """Serialize retrieved documents as untrusted context."""

    if not isinstance(results, list):
        raise ValueError("Invalid retrieval results")

    context = {
        "trust_level": "untrusted_advisory_context",
        "documents": [],
    }

    seen = set()
    for result in results[:MAX_RETRIEVAL_CANDIDATES]:
        if len(context["documents"]) >= MAX_CONTEXT_DOCUMENTS:
            break
        validate_retrieval_result(result)

        from citymind.agents.rails import active
        if active.get() and result["distance"] >= 1.0:
            # Exclude orthogonal or negatively aligned vectors from live advisory context.
            continue
        metadata = result["metadata"]

        if metadata["source_type"] == "knowledge":
            if not verify_knowledge_integrity(result, city_id=city_id):
                continue

        if metadata["source_type"] == "incident":
            if (
                db_path is None or city_id is not None or "city_id" in metadata
                or not verify_incident_integrity(result, db_path)
            ):
                continue

        if result["vector_id"] in seen:
            continue

        entry = {
            "document_id": result["vector_id"],
            "source_type": metadata["source_type"],
            "source_id": metadata["source_id"],
            "source_reference": metadata["source_reference"],
            "historical": metadata["source_type"] == "incident",
            "content": result["document"],
            "distance": result["distance"],
        }
        if "city_id" in metadata:
            entry["city_id"] = metadata["city_id"]

        context["documents"].append(entry)

        if len(json.dumps(context, ensure_ascii=False)) > MAX_CONTEXT_CHARS:
            context["documents"].pop()
            continue
        seen.add(result["vector_id"])

    receipt = reference_receipt.get()
    if receipt is not None:
        receipt[:] = [{key: entry[key] for key in ("document_id", "source_type", "source_reference",
                                                   "historical", "distance")}
                      for entry in context["documents"]]
    return json.dumps(context, ensure_ascii=False)
