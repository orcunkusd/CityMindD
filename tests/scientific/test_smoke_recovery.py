"""Synthetic boundary tests. Never use an operator's home, audit sink or network."""
import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from scripts.provider_session import session
from citymind.agents import rails
from citymind.audit.logger import close_audit_logger, configure_audit_logger
from citymind.llm import smoke_recovery as recovery
from citymind.llm import smoke_diagnostics as diag
from citymind.llm.activation import MODEL, SYSTEM_PROMPT, _receipt, bounded_config
from citymind.network import rate_limiter, transport
from citymind.network.bound_transport import BoundTransport, BoundTransportError

REAL_NEMO = rails.nemo
HEAD = "a" * 40
SECRET = "fixture-secret-never-log"


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / ".citymind-local"
    root.mkdir(mode=0o700)
    original = root / "groq-smoke-v1"
    original.touch(mode=0o600)
    old = root / "groq-retrospective-authorization-v1.json"
    old.write_bytes(b"untouched")
    before = [(p.read_bytes(), p.stat().st_mtime_ns) for p in (original, old)]
    env, key, command = session("smoke-recovery", 1)
    assert command == ["-m", "citymind.llm.smoke_recovery"]
    assert "CITYMIND_GROQ_SMOKE" not in env and "CITYMIND_GROQ_RETROSPECTIVE_ONCE" not in env
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv(key, SECRET)
    monkeypatch.setattr(recovery.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(recovery.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "RECOVER V2 ONCE")
    monkeypatch.setattr(recovery, "revision", lambda: HEAD)
    monkeypatch.setattr(recovery, "time", lambda: 1000)
    monkeypatch.setattr(rails, "nemo", AsyncMock())
    monkeypatch.setitem(rate_limiter._LIMITERS, "groq", rate_limiter.SlidingWindowRateLimiter(
        rate_limiter.get_provider_policy("groq")))
    wire = Mock()
    monkeypatch.setattr(BoundTransport, "handle_request", wire)
    configure_audit_logger(tmp_path / "events")
    try:
        yield root, wire
    finally:
        close_audit_logger()
        assert before == [(p.read_bytes(), p.stat().st_mtime_ns) for p in (original, old)]
        assert diag.active.get() is None
        for log in (tmp_path / "events").glob("*.jsonl"):
            assert SECRET not in log.read_text()
            assert diag.PROMPT not in log.read_text()


def response(case):
    answer = dict(summary="Review coverage.", uncertainties=["Unknown coverage."],
                  evidence=[diag.SOURCE], recommendation="request_additional_data")
    if case == "OUTPUT_RAIL":
        answer["summary"] = "Air is safe."
    if case == "SCHEMA_INVALID":
        answer["extra"] = SECRET
    if case == "DISPOSITION":
        answer["recommendation"] = "request_human_review"
    text = {"EMPTY_CONTENT": " ", "FINISH_LENGTH": None, "JSON_INVALID": SECRET}.get(
        case, json.dumps(answer))
    finish = {"FINISH_LENGTH": "length", "FINISH_OTHER": SECRET}.get(case, "stop")
    choice = dict(index=0, finish_reason=finish,
                  message=dict(role="assistant", content=text, reasoning=SECRET))
    n = 256 if case == "FINISH_LENGTH" else 48
    return httpx.Response(200, headers={"x-fixture": SECRET}, json=dict(
        id=SECRET, object="chat.completion", created=1, model=SECRET if case == "MODEL_MISMATCH" else MODEL,
        choices=[] if case == "CHOICE_COUNT" else [choice],
        usage=dict(prompt_tokens=500, completion_tokens=n, total_tokens=0 if case == "USAGE_INVALID" else 500+n)))


def fail(code):
    with pytest.raises(SystemExit) as exc:
        recovery.main()
    event = json.loads(exc.value.code)
    assert event["code"] == code
    assert SECRET not in exc.value.code and diag.PROMPT not in exc.value.code
    assert set(event) <= {"code", "utc", "stage", "elapsed_ms", "correlation_id", "http_status",
                          "content_present", "finish", "input_tokens", "output_tokens", "total_tokens"}
    return event


@pytest.mark.parametrize("case", [
    "FINISH_LENGTH", "FINISH_OTHER", "EMPTY_CONTENT", "CHOICE_COUNT", "MODEL_MISMATCH",
    "USAGE_INVALID", "JSON_INVALID", "SCHEMA_INVALID", "OUTPUT_RAIL", "DISPOSITION",
    "TRANSPORT_TIMEOUT", "HTTP_RATE_LIMIT", "RESPONSE_READ", "RECEIPT_WRITE",
])
def test_failure(isolated, monkeypatch, case):
    root, wire = isolated
    if case == "TRANSPORT_TIMEOUT":
        wire.side_effect = httpx.ReadTimeout(SECRET)
    elif case == "HTTP_RATE_LIMIT":
        wire.return_value = httpx.Response(429)
    elif case == "RESPONSE_READ":
        wire.return_value = httpx.Response(200, content=SECRET.encode(), headers={"content-type":"application/json"})
    else:
        wire.return_value = response(case)
    if case == "RECEIPT_WRITE":
        monkeypatch.setattr(recovery.os, "link", Mock(side_effect=OSError(SECRET)))
    event = fail(case)
    assert json.loads((root / recovery.FAILURE).read_text()) == event
    assert (root / recovery.MARKER).read_text() == event["correlation_id"]
    assert not (root / recovery.RECEIPT).exists()
    assert not recovery.verified_recovery(bounded_config())
    if case == "FINISH_LENGTH":
        assert event["finish"] == "length" and event["http_status"] == 200
        assert event["content_present"] is False and event["output_tokens"] == 256
    if case == "USAGE_INVALID":
        assert "total_tokens" not in event
    fail("AUTHORIZATION")
    wire.assert_called_once()


def test_success_and_binding(isolated, monkeypatch):
    root, wire = isolated
    wire.return_value = response("success")
    recovery.main()
    wire.assert_called_once()
    request = json.loads(wire.call_args.args[0].content)
    assert request == envelope()
    assert (root / recovery.MARKER).stat().st_mode & 0o777 == 0o600
    assert (root / recovery.RECEIPT).stat().st_mode & 0o777 == 0o600
    assert (Path.cwd() / "events/audit.jsonl").stat().st_size
    assert not (Path.cwd() / "data/audit").exists()
    config = bounded_config()
    for now, expected in [(1059, False), (1060, True), (4599, True), (4600, False)]:
        monkeypatch.setattr(recovery, "time", lambda: now)
        assert recovery.verified_recovery(config) is expected
    monkeypatch.setattr(recovery, "time", lambda: 1100)
    monkeypatch.setenv("GROQ_API_KEY", "wrong")
    assert not recovery.verified_recovery(bounded_config())
    monkeypatch.setattr(recovery, "revision", lambda: "b"*40)
    assert not recovery.verified_recovery(config)
    monkeypatch.setattr(recovery, "revision", lambda: HEAD)
    (root / recovery.RECEIPT).write_text(f"1000 {_receipt(config, 1000)}")
    assert not recovery.verified_recovery(config)
    fail("AUTHORIZATION")
    wire.assert_called_once()


def envelope():
    return dict(model=MODEL, temperature=0, max_completion_tokens=256, stream=False, n=1,
                reasoning_effort="low", messages=[dict(role="system", content=SYSTEM_PROMPT),
                                                dict(role="user", content=diag.PROMPT)])


@pytest.mark.parametrize("change", ["high", "medium", "missing", "unknown", "message", "general"])
def test_envelope_rejects(change):
    fields = envelope()
    if change == "missing":
        del fields["reasoning_effort"]
    elif change == "unknown":
        fields["include_reasoning"] = False
    elif change == "message":
        fields["messages"][1]["content"] = "other"
    elif change != "general":
        fields["reasoning_effort"] = change
    token = diag.active.set(None if change == "general" else diag.Diagnostic())
    try:
        with pytest.raises(BoundTransportError):
            transport._validate_body(httpx.Request("POST", transport.GROQ_BASE_URL, json=fields), MODEL, 256)
    finally:
        diag.active.reset(token)


@pytest.mark.parametrize("gate", ["scope", "tty", "permission", "missing", "spent", "sync"])
def test_no_dispatch(isolated, monkeypatch, gate):
    root, wire = isolated
    if gate == "scope":
        monkeypatch.delenv("CITYMIND_GROQ_RECOVERY")
    elif gate == "tty":
        monkeypatch.setattr(recovery.sys.stdin, "isatty", lambda: False)
    elif gate == "permission":
        monkeypatch.setattr("builtins.input", lambda _: "no")
    elif gate == "missing":
        monkeypatch.setattr(recovery, "_eligible", lambda _: False)
    elif gate == "spent":
        (root / recovery.MARKER).touch()
    else:
        monkeypatch.setattr(recovery, "_sync", Mock(side_effect=OSError(SECRET)))
    fail("RESERVATION_BLOCKED" if gate == "sync" else "AUTHORIZATION")
    assert (root / recovery.MARKER).exists() == (gate in ("spent", "sync"))
    wire.assert_not_called()


def test_unknown_is_sanitized():
    event = diag.Diagnostic().failure(RuntimeError(SECRET))
    assert event["code"] == "UNKNOWN" and SECRET not in json.dumps(event)


def test_interrupted_receipt_publication(isolated, monkeypatch):
    root, wire = isolated
    wire.return_value = response("success")
    monkeypatch.setattr(recovery, "_sync", Mock(side_effect=[None, OSError(SECRET)]))
    fail("RECEIPT_WRITE")
    monkeypatch.setattr(recovery, "time", lambda: 1100)
    assert (root / recovery.PENDING).exists()
    assert (root / recovery.RECEIPT).stat().st_nlink == 2
    assert not recovery.verified_recovery(bounded_config())
    fail("AUTHORIZATION")
    wire.assert_called_once()


def test_exclusive_reservation_race(isolated, monkeypatch):
    root, wire = isolated
    def race(_):
        (root / recovery.MARKER).write_text("winner")
        return "RECOVER V2 ONCE"
    monkeypatch.setattr("builtins.input", race)
    fail("RESERVATION_BLOCKED")
    assert (root / recovery.MARKER).read_text() == "winner"
    assert not (root / recovery.FAILURE).exists()
    wire.assert_not_called()


def test_fresh_scope_uses_separate_generation():
    from citymind.agents import retrospective_authorization as auth
    assert auth.RECORD == "groq-retrospective-authorization-v2.json"
    assert auth.PAIR_SHA256 == "e54e4735b398cdf744502f95cee72344aed58a837c67a871682a8e78df46ea7a"


def test_recovery_runs_real_local_rails_when_installed(isolated, monkeypatch):
    import importlib.util
    if importlib.util.find_spec("nemoguardrails") is None:
        pytest.skip("NeMo exercised with the private runtime")
    _, wire = isolated
    # Reuse the installed detector in an isolated offline process.
    monkeypatch.setattr(rails, "nemo", REAL_NEMO)
    wire.return_value = response("success")
    recovery.main()
    checks = rails.snapshot()["events"][-5:]
    assert [row["stage"] for row in checks] == ["input", "output", "output", "output", "citation"]
    assert all(row["engine"] == "nemo" and row["decision"] == "allowed" for row in checks)
    wire.assert_called_once()
