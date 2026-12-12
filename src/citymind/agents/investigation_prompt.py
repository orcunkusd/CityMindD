"""Build bounded prompts for advisory environmental investigations."""

import json

from citymind.agents.evidence import build_investigation_evidence
from citymind.llm.structured import MAX_PROMPT_CHARS
from citymind.rag.context import MAX_CONTEXT_CHARS


def build_investigation_prompt(
    state: dict,
    rag_context: str,
) -> str:
    """Separate measurement evidence from advisory documents."""

    evidence = build_investigation_evidence(state)

    if (
        not isinstance(rag_context, str)
        or len(rag_context) > MAX_CONTEXT_CHARS
    ):
        raise ValueError("Invalid RAG context")

    context = json.loads(rag_context)

    if not isinstance(context, dict):
        raise ValueError("Invalid RAG context structure")

    if context.get("trust_level") != "untrusted_advisory_context":
        raise ValueError("Invalid RAG trust level")

    if not isinstance(context.get("documents"), list):
        raise ValueError("Invalid RAG documents")

    payload = {
        "task": "advisory_environmental_investigation",
        "measurement_evidence": evidence,
        "retrieved_context": context,
    }

    from citymind.agents import rails
    if rails.active.get():
        payload["response_constraints"] = (
            "Return only exact source_reference strings in evidence. Omit numbers, units, dates and station "
            "names from prose. Leave cause unknown and request additional data or human review."
        )

    prompt = json.dumps(
        payload,
        ensure_ascii=False,
        allow_nan=False,
    )

    if len(prompt) > MAX_PROMPT_CHARS:
        raise ValueError("Investigation prompt exceeds size limit")

    prompt.encode("utf-8")

    return prompt
