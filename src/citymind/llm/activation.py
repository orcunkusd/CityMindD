"""One private Groq verification and one separately approved snapshot disclosure."""
import hashlib
import hmac
import os
from pathlib import Path
import stat
from time import time

from citymind.agents import rails
from citymind.llm.smoke_diagnostics import mark
from citymind.llm.config import load_llm_config
from citymind.llm.errors import LLMConfigurationError
from citymind.llm.output_guard import validate_contextual_output
from citymind.llm.structured import SYSTEM_PROMPT, generate_investigation_output
from citymind.llm.usage_context import advisory_usage, strict_receipt
from citymind.runtime.context import get_active_budget

MODEL = "openai/gpt-oss-120b"


def bounded_config():
    config = load_llm_config()
    if (os.getenv("CITYMIND_OFFLINE_DEMO") == "1" or not config.enabled
            or config.provider != "groq" or config.model != MODEL or config.max_output_tokens > 256
            or config.timeout_seconds > 15 or os.getenv("CITYMIND_TEXT_RAIL") != "nemo"
            or not config.api_key.isascii() or not config.api_key.isprintable()
            or " " in config.api_key or len(config.api_key) > 256):
        raise LLMConfigurationError("Invalid private verification configuration")
    return config


def _directory():
    root = Path.home() / ".citymind-local"
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("Private credential directory required")
    return root


def reserve(*, smoke):
    """Charge before provider access. Crashes, timeouts and invalid responses burn the attempt."""
    path = _directory() / ("groq-smoke-v1" if smoke else "groq-advisory-v1")
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600)
    return os.fdopen(fd, "wb")


def _receipt(config, stamp):
    message = f"citymind/smoke/v1/{MODEL}/{stamp}".encode()
    return hmac.new(config.api_key.encode(), message, hashlib.sha256).hexdigest()


def confirm_smoke(stream, config):
    stamp = int(time())
    stream.write(f"{stamp} {_receipt(config, stamp)}".encode("ascii"))
    stream.flush()
    os.fsync(stream.fileno())


def verified(config):
    root = _directory()
    if os.path.lexists(root / "groq-advisory-v1"):
        return False
    fd = os.open(root / "groq-smoke-v1", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or info.st_mode & 0o077 or info.st_size > 96):
            return False
        stamp, signature = stream.read(97).decode("ascii").split()
        return (60 <= time() - int(stamp) < 3600
                and hmac.compare_digest(_receipt(config, stamp), signature))


def generate(config, prompt, citations, *, fresh):
    """Only exact supplied evidence and a non-executing disposition can leave this boundary."""
    from citymind.llm.factory import create_llm_provider
    budget = get_active_budget()
    if (budget is None or budget.snapshot()["llm_calls"] or advisory_usage.get() != []
            or len((SYSTEM_PROMPT + prompt).encode()) + 128 + config.max_output_tokens > 6000):
        raise PermissionError("Generation budget unavailable")
    mark("INPUT_RAIL")
    rails.enforce("input", prompt)
    mark("UNKNOWN")
    token = strict_receipt.set(True)
    try:
        with create_llm_provider(config) as provider:
            result = generate_investigation_output(provider, prompt)
    finally:
        strict_receipt.reset(token)
    mark("OUTPUT_RAIL")
    validate_contextual_output(result, is_fresh=fresh)
    for field in (result.summary, *result.uncertainties, *result.evidence):
        rails.enforce("output", field)
    if (result.evidence != citations or not result.uncertainties or result.recommendation == "no_additional_review"
            or any(rails.contains_reference(field) or any(c.isnumeric() for c in field.replace("PM2.5", ""))
                   for field in (result.summary, *result.uncertainties))):
        raise rails.Denied()
    rails.enforce("citation", " ".join(result.evidence), allowed=set(citations))
    mark("USAGE_INVALID")
    usage = advisory_usage.get()
    if (len(usage) != 1 or usage[0][0] != MODEL or not usage[0][1] or usage[0][1] > 6000
            or budget.snapshot()["llm_calls"] != 1):
        raise rails.Denied()
    mark("UNKNOWN")
    return result
