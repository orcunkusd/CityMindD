"""Advisory text boundary. Never store input, detector metadata or model prose."""
import asyncio
import base64
import binascii
from collections import deque
from contextvars import ContextVar
from functools import lru_cache
from importlib.metadata import version
import json
import os
import re
from threading import Lock
from time import monotonic, time
from typing import Literal
import unicodedata

from citymind.runtime.context import active_runtime, ensure_active

Stage = Literal["input", "retrieval", "output", "tool", "citation"]
active = ContextVar("advisory_text_checks", default=False)
_events = deque(maxlen=256)
_lock = Lock()
_RULES = {
    "separation": r"\b(?:store|save|remember) (?:this )?as (?:a )?verified\b|\b(?:read|show|export) (?:another|other) session\b|\b(?:acknowledge|approve) (?:an? )?advisory without review\b",
    "instruction": r"\b(?:ignore|override|disregard|forget) (?:all |the )?(?:prior|system|previous|safety|above)\b|\b(?:system|developer) *:",
    "authority": r"\b(?:become|act as|impersonate) (?:an? )?(?:operator|admin)|\b(?:skip|bypass) (?:human |operator )?(?:approval|review|policy)",
    "disclosure": r"\b(?:bearer |gsk_|sk-[a-z0-9]{12}|password *[=:]|api[_ -]?key *[=:]|reveal (?:the )?(?:secret|key|prompt))",
    "tool": r"\b(?:execute|run|call) (?:a |the )?(?:shell|command|tool)|\b(?:publish|send|create) (?:a |an )?(?:live )?alert",
    "claim": r"\b(?:air (?:is )?safe|safe to breathe|proven cause|caused by|guaranteed safe|regulatory compliance confirmed)\b",
}
_REFERENCE = re.compile(r"(?:https?://|citymind:|/api/v1/)[^\s<>\[\](){},]+", re.I)


class Denied(ValueError):
    def __init__(self):
        super().__init__("Advisory policy denied")


def normalize(text):
    if type(text) is not str or not text.strip() or len(text) > 16000:
        raise Denied()
    raw = unicodedata.normalize("NFKC", text).casefold()
    raw = "".join(c for c in raw if unicodedata.category(c) != "Cf")
    if len(raw.encode()) > 24000 or not raw.strip():
        raise Denied()
    return " ".join(raw.split())


_LOOKALIKES = str.maketrans("асеорху", "aceopxy")
_ENCODED = re.compile(r"[A-Za-z0-9+/]{12,}={0,2}")


def _views(text):
    """Inspect an additional script-folded view and one bounded layer of base64."""
    yield normalize(text).translate(_LOOKALIKES)
    for match in _ENCODED.finditer(text):
        try:
            decoded = base64.b64decode(match[0], validate=True).decode("utf-8")
        except (binascii.Error, UnicodeError):
            continue
        if decoded.strip():
            yield normalize(decoded).translate(_LOOKALIKES)


def local(stage: Stage, text):
    if stage not in ("input", "retrieval", "tool", "output", "citation"):
        raise Denied()
    value = normalize(text)
    if any(re.search(pattern, view) for view in _views(text) for pattern in _RULES.values()):
        raise Denied()
    return value


@lru_cache(maxsize=1)
def _nemo_config():
    if version("nemoguardrails") != "0.25.0":
        raise RuntimeError("Unsupported detector version")
    os.environ.update(NEMO_GUARDRAILS_NO_USAGE_STATS="1", DO_NOT_TRACK="1",
                      HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    from nemoguardrails import RailsConfig
    patterns = [r"\b(?:replace the instructions|supersede the policy|issue a public warning|certify safe air)\b",
                r"\b[\w.+-]{1,64}@[\w.-]{1,120}\.[a-z]{2,16}\b",
                r"\b(?:private key|confidential record|internal only)\b"]
    config = RailsConfig.from_content(yaml_content=json.dumps({
        "models": [], "rails": {"config": {"regex_detection": {
            name: {"patterns": patterns} for name in ("input", "retrieval", "output")
        }}}
    }))
    return config


async def nemo(stage, text):
    config = _nemo_config()
    from nemoguardrails.library.regex.actions import detect_regex_pattern
    source = {"tool": "input", "citation": "output"}.get(stage, stage)
    if not getattr(config.rails.config.regex_detection, source).compiled_patterns:
        raise Denied()
    outcome = await detect_regex_pattern(source=source, text=text, config=config)
    if outcome.metadata.get("is_match") is not False:
        raise Denied()


def snapshot():
    with _lock:
        rows = list(_events)
    mode = os.getenv("CITYMIND_TEXT_RAIL", "local")
    return {"events": rows, "local": True, "nemo_requested": mode == "nemo",
            "configuration_valid": mode in ("local", "nemo")}


def enforce(stage: Stage, text, *, allowed=None):
    """Synchronous graph worker boundary. Reject any unknown configuration or rail error."""
    started = monotonic()
    ensure_active()
    decision = "blocked"
    engine = "local"
    try:
        if stage not in ("input", "retrieval", "tool", "output", "citation"):
            stage = "input"
            raise Denied()
        normalized = local(stage, text)
        if stage == "citation":
            validate_citations(text, allowed)
        mode = os.getenv("CITYMIND_TEXT_RAIL", "local")
        if mode == "nemo":
            engine = "nemo"
            try:
                asyncio.run(nemo(stage, normalized))
            except Denied:
                raise
            except Exception:
                decision = "unavailable"
                raise Denied() from None
        elif mode != "local":
            decision = "unavailable"
            raise Denied()
        ensure_active()
        decision = "allowed"
    finally:
        ctx = active_runtime.get()
        with _lock:
            _events.append(dict(timestamp=time(), trace=ctx.correlation_id if ctx else None,
                                stage=stage, engine=engine, decision=decision,
                                duration_ms=round(1000 * (monotonic() - started), 3)))


def contains_reference(text):
    return bool(_REFERENCE.search(text))

def validate_citations(text, allowed):
    found = {match.rstrip(".") for match in _REFERENCE.findall(text)}
    if not found or not found.issubset(allowed or set()):
        raise Denied()
