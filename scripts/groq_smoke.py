"""One approved synthetic-only check of the existing Groq adapter. No fallback or storage."""
import json
import os

from citymind.agents import rails
from citymind.llm.config import load_llm_config
from citymind.llm.factory import create_llm_provider
from citymind.llm.structured import generate_investigation_output
from citymind.llm.usage_context import advisory_usage
from citymind.runtime.context import operation_scope


def main():
    if (os.getenv("CITYMIND_GROQ_SMOKE") != "approved-free-synthetic-once"
            or os.getenv("CITYMIND_OFFLINE_DEMO") == "1"):
        raise PermissionError("No approval")
    config = load_llm_config()
    if (not config.enabled or config.model != "openai/gpt-oss-120b" or config.max_output_tokens > 512
            or config.timeout_seconds > 30):
        raise ValueError("Invalid smoke configuration")
    source = "citymind:synthetic:sample"
    prompt = ("Synthetic historical PM2.5 sample with unknown coverage. Request more data. "
              "Return only this exact reference as the single evidence item. " + source)
    usage = []
    token = advisory_usage.set(usage)
    try:
        with operation_scope(), create_llm_provider(config) as provider:
            rails.enforce("input", prompt)
            result = generate_investigation_output(provider, prompt)
            rails.enforce("output", result.model_dump_json())
            rails.enforce("citation", " ".join(result.evidence), allowed={source})
            if (result.evidence != (source,) or result.recommendation != "request_additional_data"
                    or len(usage) != 1 or not usage[0][1]):
                raise ValueError("Incomplete receipt")
            print(json.dumps(dict(model=config.model, total_tokens=usage[0][1], synthetic=True)))
    finally:
        advisory_usage.reset(token)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Groq smoke blocked or failed. Check authorization and provider health.") from None
