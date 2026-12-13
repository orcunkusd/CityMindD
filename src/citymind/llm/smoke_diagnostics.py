"""Bounded recovery-only metadata. No exception or response serialization."""
from contextvars import ContextVar
from datetime import UTC, datetime
from time import monotonic
from uuid import uuid4

from citymind.llm.errors import LLMRateLimitError, LLMTimeoutError, LLMUnsafeOutputError
from citymind.llm.usage import TokenUsage

SOURCE = "citymind:synthetic:sample"
PROMPT = (
    "Synthetic historical PM2.5, unknown coverage. Brief JSON, no numbers or links in prose. "
    "One uncertainty. recommendation=request_additional_data. Sole evidence: " + SOURCE
)
STAGES = {
    "authorization": {"AUTHORIZATION"},
    "reservation": {"RESERVATION_BLOCKED"},
    "transport": {"TRANSPORT_TIMEOUT", "HTTP_RATE_LIMIT", "HTTP_STATUS", "RESPONSE_READ"},
    "response": {"FINISH_LENGTH", "FINISH_OTHER", "EMPTY_CONTENT", "CHOICE_COUNT",
                 "MODEL_MISMATCH", "USAGE_INVALID"},
    "validation": {"JSON_INVALID", "SCHEMA_INVALID", "INPUT_RAIL", "OUTPUT_RAIL", "DISPOSITION"},
    "receipt": {"RECEIPT_WRITE"},
    "internal": {"UNKNOWN"},
}
active = ContextVar("smoke_recovery_diagnostics", default=None)


def mark(code):
    current = active.get()
    if current is not None:
        current.code = code


class Diagnostic:
    def __init__(self):
        self.started = monotonic()
        self.correlation = str(uuid4())
        self.code = "UNKNOWN"
        self.status = None
        self.finish = None
        self.present = None
        self.counts = {}

    def observe(self, response):
        # Independent validation, even when the provider will reject a length finish.
        try:
            u = response.usage
            usage = TokenUsage(u.prompt_tokens, u.completion_tokens, u.total_tokens)
            if usage.input_tokens and 1 <= usage.output_tokens <= 256 and usage.total_tokens <= 6000:
                self.counts = usage.to_metadata()
        except (AttributeError, TypeError, ValueError):
            pass
        if response.choices and len(response.choices) == 1:
            choice = response.choices[0]
            finish = getattr(choice, "finish_reason", None)
            self.finish = finish if type(finish) is str and finish in ("stop", "length") else "other"
            text = getattr(getattr(choice, "message", None), "content", None)
            self.present = type(text) is str and bool(text.strip())

    def failure(self, error):
        code = self.code
        if isinstance(error, LLMTimeoutError):
            code = "TRANSPORT_TIMEOUT"
        elif isinstance(error, LLMRateLimitError):
            code = "HTTP_RATE_LIMIT"
        elif isinstance(error, LLMUnsafeOutputError):
            code = "OUTPUT_RAIL"
        stage = next((name for name, codes in STAGES.items() if code in codes), "internal")
        result = dict(utc=datetime.now(UTC).isoformat(), correlation_id=self.correlation,
                      stage=stage, code=code if stage != "internal" else "UNKNOWN",
                      elapsed_ms=round((monotonic() - self.started) * 1000), **self.counts)
        if type(self.status) is int and 100 <= self.status <= 599:
            result["http_status"] = self.status
        if self.finish is not None:
            result.update(finish=self.finish, content_present=self.present)
        return result
