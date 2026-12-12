"""One approved synthetic-only check of the existing Groq adapter. No fallback or raw output."""
import json
import os

from citymind.llm.activation import bounded_config, confirm_smoke, generate, reserve
from citymind.llm.usage_context import advisory_usage
from citymind.runtime.context import operation_scope


def main():
    if os.getenv("CITYMIND_GROQ_SMOKE") != "approved-free-synthetic-once":
        raise PermissionError("No approval")
    config = bounded_config()
    source = "citymind:synthetic:sample"
    prompt = ("Synthetic historical PM2.5 sample with unknown coverage. Use recommendation "
              "request_additional_data. State one uncertainty. Keep prose brief with no numbers or links. "
              "Return only this exact reference as the single evidence item. " + source)
    usage = []
    token = advisory_usage.set(usage)
    try:
        with operation_scope() as budget, reserve(smoke=True) as receipt:
            result = generate(config, prompt, (source,), fresh=False)
            budget.ensure_active()
            if result.recommendation != "request_additional_data":
                raise ValueError("Unexpected disposition")
            confirm_smoke(receipt, config)
            print(json.dumps(dict(model=config.model, total_tokens=usage[0][1], synthetic=True)))
    finally:
        advisory_usage.reset(token)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Groq smoke blocked or failed. Reconcile the attempt before any new authorization.") from None
