"""Versioned reference pricing for LLM cost estimation."""

from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType

from citymind.llm.usage import TokenUsage


@dataclass(frozen=True, slots=True)
class ModelPricing:
    input_per_million: Decimal
    output_per_million: Decimal
    verified_at: str
    source: str


MODEL_PRICING = MappingProxyType({
    ("groq", "openai/gpt-oss-120b"): ModelPricing(
        input_per_million=Decimal("0.33"),
        output_per_million=Decimal("0.71"),
        verified_at="2026-12-12",
        source="https://console.groq.com/docs/model/openai/gpt-oss-120b",
    ),
})


def estimate_cost_usd(
    provider: str,
    model: str,
    usage: TokenUsage | None,
) -> Decimal | None:
    """Estimate list-price cost, not actual billing."""

    if type(usage) is not TokenUsage:
        return None

    pricing = MODEL_PRICING.get((provider, model))

    if pricing is None:
        return None

    return (
        Decimal(usage.input_tokens)
        * pricing.input_per_million
        + Decimal(usage.output_tokens)
        * pricing.output_per_million
    ) / Decimal("1000000")
