"""Offline-only local authorization tests. No Owner state or provider needed."""
from datetime import UTC, datetime, timedelta
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts.provider_session import session
from citymind.agents import groq_retrospective as adapter
from citymind.agents import retrospective_authorization as auth

HEAD = "b" * 40
NOW = datetime(2026, 12, 13, 12, 30, tzinfo=UTC)
KEY = "synthetic-credential-for-unit-test"
ANSWER = "APPROVE " + HEAD[:12]


@pytest.fixture
def local(tmp_path, monkeypatch):
    root = tmp_path / ".citymind-local"
    root.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CITYMIND_OFFLINE_DEMO", raising=False)
    monkeypatch.setattr(auth, "revision", lambda: HEAD)
    monkeypatch.setattr(auth, "_now", lambda: NOW)
    monkeypatch.setattr(auth.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(auth.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: ANSWER)
    prompt = "p" * 710
    pair = auth.sha256(json.dumps([adapter.SYSTEM, prompt]).encode()).hexdigest()
    monkeypatch.setattr(auth, "PAIR_SHA256", pair)
    facts = auth.binding("1" * 64, "2" * 64, "3" * 64, adapter.SYSTEM, prompt)
    return root, facts


def test_confirmation_is_local_only(local, monkeypatch):
    root, facts = local
    env, key, command = session("authorize-retrospective", 1)
    assert key == "GROQ_API_KEY" and command == ["-m", "citymind.agents.groq_retrospective", "--authorize"]
    assert "CITYMIND_GROQ_RETROSPECTIVE_ONCE" not in env
    monkeypatch.setattr(adapter, "bounded_config", lambda: SimpleNamespace(api_key=KEY))
    monkeypatch.setattr(adapter, "_prepare", lambda _: (None, None, None, facts))
    provider = Mock(side_effect=AssertionError)
    monkeypatch.setattr(adapter, "create_llm_provider", provider)
    adapter.authorize()
    provider.assert_not_called()
    assert list(root.iterdir()) == [root / auth.RECORD]
    path = root / auth.RECORD
    assert path.stat().st_mode & 0o777 == 0o600
    raw = path.read_text()
    assert KEY not in raw
    record = json.loads(raw)
    assert record["created_utc"] == NOW.isoformat()
    assert record["revision"] == HEAD
    assert record["attempts"] == 1 and record["report_retention_days"] == 90
    assert record["global_zdr"] and record["free_tier"] and not record["paid_fallback"]
    assert auth.verify(root, KEY, facts) == NOW + timedelta(hours=2)
    with pytest.raises(FileExistsError):
        adapter.authorize()
    assert path.read_text() == raw


@pytest.mark.parametrize("reason", ["stdin", "stdout", "demo", "declined", "changed"])
def test_no_implicit_consent(local, monkeypatch, reason):
    root, facts = local
    if reason == "demo":
        monkeypatch.setenv("CITYMIND_OFFLINE_DEMO", "1")
    elif reason == "declined":
        monkeypatch.setattr("builtins.input", lambda _: "yes")
    elif reason == "changed":
        monkeypatch.setattr(auth, "revision", Mock(side_effect=[HEAD, "a" * 40]))
    else:
        monkeypatch.setattr(getattr(auth.sys, reason), "isatty", lambda: False)
    with pytest.raises(PermissionError):
        auth.confirm(root, KEY, facts)
    assert not list(root.iterdir())


@pytest.mark.parametrize("case", [
    "missing", "malformed", "permission", "symlink", "link", "wrong_key", "expired",
    "future", "revision", "implementation", "scope", "version", "model", "provider", "source_sha256",
    "baseline_sha256", "prompt_sha256", "global_zdr", "attempts", "report_retention_days",
    "reformatted", "tampered", "duplicate", "extra",
])
def test_fail_closed(local, monkeypatch, case):
    root, facts = local
    auth.confirm(root, KEY, facts)
    path = root / auth.RECORD
    raw = path.read_bytes()
    if case == "missing":
        path.unlink()
    elif case == "malformed":
        path.write_bytes(b"{")
    elif case == "permission":
        path.chmod(0o644)
    elif case in ("symlink", "link"):
        target = path.rename(root / "target")
        if case == "link":
            path.hardlink_to(target)
        else:
            path.symlink_to(target)
    elif case == "expired":
        monkeypatch.setattr(auth, "_now", lambda: NOW + timedelta(hours=2))
    elif case == "future":
        monkeypatch.setattr(auth, "_now", lambda: NOW - timedelta(seconds=1))
    elif case == "revision":
        monkeypatch.setattr(auth, "revision", lambda: "c" * 40)
    elif case == "implementation":
        monkeypatch.setattr(auth, "_implementation_digest", lambda: "0" * 64)
    elif case == "reformatted":
        path.write_bytes(raw + b" ")
    elif case == "tampered":
        path.write_bytes(raw.replace(b"12:30", b"12:31").replace(b"14:30", b"14:31"))
        monkeypatch.setattr(auth, "_now", lambda: NOW + timedelta(minutes=5))
    elif case == "duplicate":
        path.write_bytes(b'{"attempts":1,' + raw[1:])
    elif case != "wrong_key":
        # Even a valid MAC for a different policy must be rejected.
        path.write_bytes(auth._record(KEY, {**facts, case: "changed"}, HEAD, NOW))
    with pytest.raises((ValueError, OSError)):
        auth.verify(root, "other" if case == "wrong_key" else KEY, facts)


def test_midnight_and_message_binding(local):
    assert auth._expiry(NOW.replace(hour=23)) == datetime(2026, 12, 14, tzinfo=UTC)
    for system, prompt in [(adapter.SYSTEM, "q" * 710), ("s" * 391, "p" * 710)]:
        with pytest.raises(PermissionError):
            auth.binding("1", "2", "3", system, prompt)


@pytest.mark.parametrize("bad", ["status", "branch", "merge-base"])
def test_trust_base(monkeypatch, bad):
    replies = {"rev-parse": HEAD, "branch": "successor/p07-p11", "status": "",
               "merge-base": auth.TRUSTED_BASE}
    monkeypatch.setattr(auth, "_git", lambda cmd, *_: replies[cmd])
    assert auth.revision() == HEAD
    replies[bad] = "unexpected"
    with pytest.raises(PermissionError):
        auth.revision()
