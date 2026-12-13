"""One Owner-confirmed synthetic recovery after the spent, empty v1 attempt."""
from hashlib import sha256
import hmac
import json
import os
import stat
import sys
from time import time
from uuid import UUID

from citymind.agents.retrospective_authorization import revision
from citymind.audit.context import resolve_correlation_id
from citymind.ingestion.model_rights import private_root
from citymind.llm import smoke_diagnostics as diag
from citymind.llm.activation import MODEL, bounded_config, generate
from citymind.llm.usage_context import advisory_usage
from citymind.runtime.context import operation_scope

MARKER = "groq-smoke-recovery-v2"
RECEIPT = MARKER + ".receipt"
FAILURE = MARKER + ".failure.json"
PENDING = RECEIPT + ".pending"


def _read(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 256):
            raise PermissionError("Invalid recovery state")
        return stream.read(257)


def _write(path, data):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _sync(root):
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _eligible(root):
    return (_read(root / "groq-smoke-v1") == b""
            and not any(os.path.lexists(root / name) for name in
                        ("groq-advisory-v1", "groq-retrospective-v1", FAILURE, PENDING)))


def _signed(config, marker, head, stamp):
    message = f"citymind/smoke/recovery/v2/{MODEL}/low/{head}/{marker}/{stamp}".encode()
    tag = hmac.new(config.api_key.encode(), message, sha256).hexdigest()
    return f"v2 {stamp} {tag}".encode()


def verified_recovery(config):
    """Only v2 on the same clean revision and credential. No legacy fallback."""
    root = private_root()
    if config.model != MODEL or not _eligible(root):
        return False
    marker = _read(root / MARKER).decode("ascii")
    receipt = _read(root / RECEIPT)
    try:
        if str(UUID(marker)) != marker:
            return False
        stamp = int(receipt.split()[1])
    except (ValueError, IndexError):
        return False
    expected = _signed(config, marker, revision(), stamp)
    return 60 <= time() - stamp < 3600 and hmac.compare_digest(receipt, expected)


def _authorize():
    if (os.getenv("CITYMIND_GROQ_RECOVERY") != "approved-free-synthetic-recovery-v2"
            or not sys.stdin.isatty() or not sys.stdout.isatty()):
        raise PermissionError("Separate recovery authorization required")
    config = bounded_config()
    root = private_root()
    if (config.max_output_tokens != 256 or config.timeout_seconds != 15 or not _eligible(root)
            or os.path.lexists(root / MARKER) or os.path.lexists(root / RECEIPT)):
        raise PermissionError("Recovery unavailable")
    head = revision()
    print(f"Reviewed revision {head}. Confirm v1 reconciliation, free plan, quota, ZDR, "
          "no paid fallback and explicit permission for one synthetic low-effort request only.")
    if input("Type RECOVER V2 ONCE to spend the attempt: ") != "RECOVER V2 ONCE" or revision() != head:
        raise PermissionError("Recovery declined")
    return config, root, head


def _attempt(config, root, head, budget, diagnostic):
    limits = budget.limits
    if (limits.max_llm_calls != 1 or limits.max_retries != 0 or limits.max_total_tokens != 6000
            or limits.max_runtime_seconds != 15 or budget.snapshot()["llm_calls"]):
        raise PermissionError("Incorrect recovery limits")
    diagnostic.correlation = resolve_correlation_id()
    diagnostic.code = "RESERVATION_BLOCKED"
    _write(root / MARKER, diagnostic.correlation.encode())
    _sync(root)
    diagnostic.code = "UNKNOWN"
    token = diag.active.set(diagnostic)
    usage = advisory_usage.set([])
    try:
        result = generate(config, diag.PROMPT, (diag.SOURCE,), fresh=False)
        budget.ensure_active()
        if result.recommendation != "request_additional_data" or len(result.uncertainties) != 1:
            diagnostic.code = "DISPOSITION"
            raise ValueError("Invalid synthetic result")
        total = advisory_usage.get()[0][1]
    finally:
        advisory_usage.reset(usage)
        diag.active.reset(token)
    diagnostic.code = "RECEIPT_WRITE"
    # Pending and multiply-linked receipts never verify, even after an interrupted publish.
    _write(root / PENDING, _signed(config, diagnostic.correlation, head, int(time())))
    os.link(root / PENDING, root / RECEIPT, follow_symlinks=False)
    _sync(root)
    budget.ensure_active()
    os.unlink(root / PENDING)
    return total


def main():
    diagnostic = diag.Diagnostic()
    diagnostic.code = "AUTHORIZATION"
    root = None
    try:
        config, root, head = _authorize()
        with operation_scope() as budget:
            total = _attempt(config, root, head, budget, diagnostic)
    except Exception as error:
        safe = json.dumps(diagnostic.failure(error), sort_keys=True)
        if root is not None and diagnostic.code not in ("AUTHORIZATION", "RESERVATION_BLOCKED"):
            try:
                _write(root / FAILURE, safe.encode())
            except OSError:
                pass
        raise SystemExit(safe) from None
    print(json.dumps(dict(synthetic=True, total_tokens=total, model=MODEL)))


if __name__ == "__main__":
    main()
