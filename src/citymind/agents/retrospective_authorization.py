"""Private, credential-bound scope confirmation. This module cannot call a provider."""
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import hmac
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

from citymind.bounded_json import decode
from citymind.llm.activation import MODEL

RECORD = "groq-retrospective-authorization-v2.json"
SCOPE = "izmir-stale-retrospective"
TRUSTED_BASE = "c3f64b27e2d56587a1f198834fd49fea7566cadf"
ROOT = Path(__file__).resolve().parents[3]
PAIR_SHA256 = "e54e4735b398cdf744502f95cee72344aed58a837c67a871682a8e78df46ea7a"


def _git(*args):
    # Never pass the provider credential or inherited Git overrides to subprocesses.
    return subprocess.check_output(
        ["/usr/bin/git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
        cwd=ROOT, env={"PATH": "/usr/bin:/bin", "GIT_NO_LAZY_FETCH": "1",
                       "GIT_ALLOW_PROTOCOL": "", "GIT_NO_REPLACE_OBJECTS": "1"},
        timeout=5, stderr=subprocess.DEVNULL,
    ).decode().strip()


def revision():
    head = _git("rev-parse", "HEAD")
    if (_git("branch", "--show-current") != "successor/p07-p11"
            or _git("status", "--porcelain", "--untracked-files=normal")
            or _git("merge-base", TRUSTED_BASE, head) != TRUSTED_BASE):
        raise PermissionError("Require a clean successor checkout descended from the trusted base")
    return head


def _implementation_digest():
    paths = (
        "scripts/provider_session.py",
        "src/citymind/llm/smoke_recovery.py",
        "src/citymind/llm/smoke_diagnostics.py",
        "src/citymind/agents/groq_retrospective.py",
        "src/citymind/agents/retrospective_authorization.py",
        "src/citymind/agents/scientific_retrospective.py",
        "src/citymind/scientific/izmir_report.py",
    )
    hashes = {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in paths}
    return sha256(_encode(hashes)).hexdigest()


def binding(source, baseline, rights, system, prompt):
    pair = sha256(json.dumps([system, prompt]).encode()).hexdigest()
    if pair != PAIR_SHA256 or len(prompt.encode()) != 710 or len(system.encode()) != 391:
        raise PermissionError("Unreviewed retrospective messages")
    return dict(
        scope=SCOPE, version=2, smoke_generation="recovery-v2", provider="groq", model=MODEL, attempts=1, retries=0,
        source_sha256=source, baseline_sha256=baseline, rights_sha256=rights,
        system_sha256=sha256(system.encode()).hexdigest(),
        projection_sha256=sha256(prompt.encode()).hexdigest(), prompt_sha256=pair,
        G1_transmission_processing_inference=True, G2_stale_archive_exception=True,
        G3_private_local_retention=True, C1_noncommercial_research_education_only=True,
        free_tier=True, global_zdr=True, paid_fallback=False, report_retention_days=90,
        max_completion_tokens=256, timeout_seconds=15, workflow_seconds=30, total_tokens=6000,
    )


def _now():
    return datetime.now(UTC)


def _expiry(created):
    tomorrow = (created + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return min(created + timedelta(hours=2), tomorrow)


def _encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _record(key, facts, head, created):
    body = dict(facts, revision=head, implementation_sha256=_implementation_digest(),
                created_utc=created.isoformat(),
                expires_utc=_expiry(created).isoformat())
    # Possession of this credential is not proof of Owner identity or independent review.
    tag = hmac.new(key.encode(), b"citymind/retrospective/v2\0" + _encode(body), sha256)
    return _encode(dict(body, hmac_sha256=tag.hexdigest())) + b"\n"


def confirm(root, key, facts):
    if (not sys.stdin.isatty() or not sys.stdout.isatty()
            or os.getenv("CITYMIND_OFFLINE_DEMO") == "1"):
        raise PermissionError("Private interactive terminal required")
    if os.path.lexists(root / RECORD):
        raise FileExistsError("Authorization already exists")
    head = revision()
    phrase = "APPROVE " + head[:12]
    print(f"Review clean revision {head}\nMessage pair SHA-256 {facts['prompt_sha256']}\n"
          f"One private İzmir retrospective via Groq {MODEL}. No request now.\n"
          "G1: permit processing and inference of the reviewed 710-byte summary and 391-byte instruction.\n"
          "G2: allow stale CAMS estimates for this retrospective only.\n"
          "G3: private PDF and receipt for 90 days. Preserve the replay marker.\n"
          "C1: non-commercial research and education only. No sharing, portfolio or job use.\n"
          "Confirm reviewed revision, rights, terms, single free developer account, Global ZDR,\n"
          "model access, quota and no paid fallback. Expires in two hours or at UTC midnight.\n"
          "Smoke and retrospective execution each need separate permission.")
    if input(f"Type {phrase} to confirm scope only: ") != phrase or revision() != head:
        raise PermissionError("Scope confirmation declined or checkout changed")
    raw = _record(key, facts, head, _now())
    fd = os.open(root / RECORD, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    print("Scope recorded. No request executed. Expires", decode(raw)["expires_utc"])


def verify(root, key, facts):
    fd = os.open(root / RECORD, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600):
            raise PermissionError("Invalid authorization file")
        raw = stream.read(4097)
    body = decode(raw, limit=4096, depth=2)
    if type(body) is not dict or type(body.get("created_utc")) is not str:
        raise ValueError("Malformed authorization")
    created = datetime.fromisoformat(body["created_utc"])
    if created.tzinfo != UTC:
        raise ValueError("Expected UTC authorization")
    # Reconstruct every field and the exact canonical bytes, including expiry and HMAC.
    expected = _record(key, facts, revision(), created)
    if not hmac.compare_digest(raw, expected) or not created <= _now() < _expiry(created):
        raise PermissionError("Authorization invalid or expired")
    return _expiry(created)
