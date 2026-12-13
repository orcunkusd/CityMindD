"""Private one-shot Groq-assisted category selection. No dashboard or operational advisory integration."""
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory

from citymind.agents import rails, retrospective_authorization as authorization
from citymind.agents.scientific_retrospective import _projection, demo_response
from citymind.bounded_json import decode
from citymind.ingestion.model_rights import private_root, terms
from citymind.llm.activation import MODEL, bounded_config
from citymind.llm.smoke_recovery import verified_recovery
from citymind.llm.budgeted_provider import runtime_generate
from citymind.llm.factory import create_llm_provider
from citymind.llm.usage_context import advisory_usage, strict_receipt
from citymind.runtime.context import operation_scope
from citymind.scientific.izmir_report import EXPECTED_SHA256, _render_pdf, analyze, validate_archive

BASELINE = Path("reports/p12-4/izmir_analysis.json")
BASELINE_SHA256 = "377d0893b1d7d1d64c836df9fd57c062d9035ec420bf1c50e534664d679f4c87"
MARKER = "groq-retrospective-v1"
SYSTEM = (
    'Interpret only these stale archived CAMS modeled PM2.5 and PM10 statistics. '
    'Return one JSON object with exactly two string fields, "focus" and "review". '
    'Choose focus "association" only for positive Pearson correlation, or "uncertainty" '
    'to emphasize model limitations. Choose review "stations" for independent comparison '
    'or "domain" for model provenance. No other keys, commentary or numbers.'
)
FOCUS = {
    "association": "The modeled PM2.5 and PM10 series co-vary positively. This does not identify a source.",
    "uncertainty": "The paired model series alone cannot quantify error relative to independent observations.",
}
REVIEW = {
    "stations": "Compare the archived estimates with independent station observations for the same period.",
    "domain": "Check the selected model domain and its provenance before interpreting local variation.",
}


def interpret(analysis, text):
    """No provider string is interpolated into report text."""
    result = decode(text.encode(), limit=128, depth=1)
    if (type(result) is not dict or set(result) != {"focus", "review"}
            or any(type(v) is not str for v in result.values())
            or result["focus"] not in FOCUS or result["review"] not in REVIEW):
        raise ValueError("Invalid interpretation")
    evidence = _projection(analysis)
    if result["focus"] == "association" and (evidence["pollutant_correlation"]["value"] or 0) <= 0:
        raise ValueError("Unsupported association")
    return dict(demo_response(evidence), trend_interpretation=FOCUS[result["focus"]],
                recommended_next_steps=[REVIEW[result["review"]]])


def simulated_pdf(analysis, rows, output):
    """Render a fixed synthetic selection without any credential or provider access."""
    advisory = interpret(analysis, '{"focus":"uncertainty","review":"domain"}')
    advisory.update(advisory_status="simulated_adapter",
                    disclosure="SIMULATED ADAPTER DEMONSTRATION — NOT ACTUAL GROQ OUTPUT")
    _render_pdf(analysis, rows, output, advisory)


def _archive(root):
    folder = root / ("izmir-" + EXPECTED_SHA256)
    manifest, rows, validation = validate_archive(
        folder / "source.json", folder / "manifest.json", root / "p12-open-meteo.sqlite3"
    )
    analysis = analyze(manifest, rows, validation)
    fd = os.open(root / BASELINE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise PermissionError("Private analysis baseline required")
        baseline = stream.read(65537)
    if sha256(baseline).hexdigest() != BASELINE_SHA256 or decode(baseline, limit=65536) != analysis:
        raise ValueError("Archive differs from reviewed analysis")
    return analysis, rows


def _reserve(root, prompt):
    """Persist a minimal attempt receipt before provider access, even if publication fails."""
    attempt = dict(model=MODEL, request_utc=datetime.now(UTC).isoformat(),
                   prompt_sha256=sha256(json.dumps([SYSTEM, prompt]).encode()).hexdigest())
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        flags = os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY
        fd = os.open(MARKER, flags, 0o600, dir_fd=directory)
        with os.fdopen(fd, "wb") as stream:
            stream.write(json.dumps(attempt, sort_keys=True).encode())
            stream.flush()
            os.fsync(stream.fileno())
        os.fsync(directory)
    finally:
        os.close(directory)
    return attempt


def _prepare(root):
    rights = terms(root)
    if os.path.lexists(root / "groq-retrospective-report-v1") or os.path.lexists(root / MARKER):
        raise FileExistsError("Reconcile prior retrospective")
    analysis, rows = _archive(root)
    prompt = json.dumps(_projection(analysis), sort_keys=True)
    facts = authorization.binding(EXPECTED_SHA256, BASELINE_SHA256, rights, SYSTEM, prompt)
    return analysis, rows, prompt, facts


def authorize():
    """Record a terminal decision only. Never reserve or dispatch a request."""
    config = bounded_config()
    root = private_root()
    _, _, _, facts = _prepare(root)
    authorization.confirm(root, config.api_key, facts)


def _execute(budget):
    if os.getenv("CITYMIND_GROQ_RETROSPECTIVE_ONCE") != "approved-free-izmir-retrospective-once":
        raise PermissionError("Missing retrospective scope")
    if not strict_receipt.get() or advisory_usage.get() != [] or not rails.active.get():
        raise PermissionError("Missing request protections")
    config = bounded_config()
    limits = budget.limits
    if (limits.max_llm_calls != 1 or limits.max_retries or limits.max_runtime_seconds > 30
            or limits.max_total_tokens != 6000 or budget.snapshot()["llm_calls"]):
        raise PermissionError("Invalid retrospective budget")
    root = private_root()
    analysis, rows, prompt, facts = _prepare(root)
    destination = root / "groq-retrospective-report-v1"
    reference = "citymind:open-meteo:izmir:" + EXPECTED_SHA256
    rails.enforce("input", SYSTEM + "\n" + prompt)
    rails.enforce("citation", reference, allowed={reference})
    expiry = authorization.verify(root, config.api_key, facts)
    if not verified_recovery(config):
        raise PermissionError("Smoke receipt required")
    budget.ensure_active()
    attempt = _reserve(root, prompt)
    budget.ensure_active()
    with create_llm_provider(config) as provider:
        if datetime.now(UTC) >= expiry:
            raise PermissionError("Authorization expired before dispatch")
        text = runtime_generate(provider, prompt, system_prompt=SYSTEM)
    usage = advisory_usage.get()
    counts = budget.snapshot()
    if (len(usage) != 1 or usage[0][0] != MODEL or type(usage[0][1]) is not int
            or not 0 < usage[0][1] <= 6000 or counts["llm_calls"] != 1 or counts["retries"]):
        raise rails.Denied()
    rails.enforce("output", text)
    advisory = interpret(analysis, text)
    advisory.update(advisory_status="live_groq", disclosure=(
        "LIVE GROQ CATEGORY SELECTION · ARCHIVED · STALE · MODELED · HUMAN REVIEW REQUIRED"))
    receipt = dict(attempt, mode="live_groq", total_tokens=usage[0][1],
                   response_sha256=sha256(text.encode()).hexdigest(), marker=MARKER)
    with TemporaryDirectory(dir=root) as temp:
        stage = Path(temp)
        (stage / "receipt.json").write_text(json.dumps(receipt, sort_keys=True))
        _render_pdf(analysis, rows, stage / "izmir_groq.pdf", advisory, receipt=receipt)
        budget.ensure_active()
        stage.rename(destination)
    return usage[0][1]


def main():
    previous = os.umask(0o077)
    tokens = [(var, var.set(value)) for var, value in
              ((rails.active, True), (strict_receipt, True), (advisory_usage, []))]
    try:
        with operation_scope() as budget:
            return _execute(budget)
    finally:
        os.umask(previous)
        for var, token in reversed(tokens):
            var.reset(token)


if __name__ == "__main__":
    try:
        if not sys.stdin.isatty():
            raise PermissionError("Interactive session required")
        if sys.argv[1:] == ["--authorize"]:
            authorize()
        elif not sys.argv[1:]:
            print("calls=1 retries=0 total_tokens=%d" % main())
        else:
            raise ValueError("Invalid mode")
    except Exception:
        raise SystemExit("Retrospective blocked or failed. Reconcile any reserved attempt.") from None
