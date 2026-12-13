import json
import os
import stat
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from pypdf import PdfReader

from scripts.provider_session import session
from citymind.agents import groq_retrospective as adapter
from citymind.agents import retrospective_authorization as auth
from citymind.agents.scientific_retrospective import run
from citymind.llm.errors import LLMResponseError, LLMTimeoutError
from citymind.network import rate_limiter
from citymind.network.bound_transport import BoundTransport
from citymind.scientific.izmir_report import generate_pdf
from test_scientific_retrospective import analysis, review_cases


GOOD = '{"focus":"association","review":"stations"}'
ALT = '{"focus":"uncertainty","review":"domain"}'


def test_categories(analysis):
    first = adapter.interpret(analysis, GOOD)
    second = adapter.interpret(analysis, ALT)
    assert first["trend_interpretation"] != second["trend_interpretation"]
    assert first["recommended_next_steps"] != second["recommended_next_steps"]
    for field in ("statistical_findings", "uncertainty_and_limitations", "evidence_references"):
        assert first[field] == second[field] == run(analysis)[field]
    analysis["pollutant_correlation"]["value"] = -0.5
    with pytest.raises(ValueError):
        adapter.interpret(analysis, GOOD)


@pytest.mark.parametrize("index", range(16))
def test_probes(analysis, index):
    change = review_cases(analysis)[index]
    for payload in (dict(json.loads(GOOD), **change), dict(focus=next(iter(change.values())), review="domain")):
        with pytest.raises(ValueError):
            adapter.interpret(analysis, json.dumps(payload))


@pytest.mark.parametrize("text", ['{}', 'null', '[]', GOOD[:-1], GOOD + ' prose',
                                  GOOD.replace('{"focus"', '{"focus":"uncertainty","focus"'),
                                  GOOD.replace('association', 'association\u200b')])
def test_schema(analysis, text):
    with pytest.raises(ValueError):
        adapter.interpret(analysis, text)


@pytest.fixture
def isolated(tmp_path, monkeypatch, analysis):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / ".citymind-local"
    root.mkdir(mode=0o700)
    env, key, command = session("retrospective", 1)
    assert command == ["-m", "citymind.agents.groq_retrospective"]
    assert "CITYMIND_GROQ_ONCE" not in env
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv(key, "fixture")
    monkeypatch.setattr(adapter, "terms", Mock(return_value="b" * 64))
    monkeypatch.setattr(auth, "revision", lambda: "a" * 40)
    # Synthetic scientific fixture has different statistics from the reviewed archive.
    monkeypatch.setattr(auth, "binding", lambda *args: {"scope": auth.SCOPE})
    record = root / auth.RECORD
    record.write_bytes(auth._record("fixture", {"scope": auth.SCOPE}, auth.revision(), auth._now()))
    record.chmod(0o600)
    monkeypatch.setattr(adapter, "verified_recovery", Mock(return_value=True))
    monkeypatch.setattr(adapter.rails, "nemo", AsyncMock())
    point = dict(latitude=1, longitude=2)
    analysis["provenance"].update(grid_coordinates=point, requested_coordinates=point)
    analysis["validation"].update(completed_hours=4, source_hours=4, completed_pollutant_values=8,
                                  incomplete_hours=0, rights_review_sha256="b"*64,
                                  source_sha256=adapter.EXPECTED_SHA256)
    rows = [dict(valid_at=f"2024-01-01T{i:02}:00:00+00:00", pm2_5=i, pm10=i*2) for i in range(24)]
    analysis["validation"].update(completed_hours=24, source_hours=24, completed_pollutant_values=48)
    analysis.update(adapter.analyze(analysis["provenance"], rows, analysis["validation"]))
    monkeypatch.setattr(adapter, "_archive", Mock(return_value=(analysis, analysis["hourly_series_utc"])))
    monkeypatch.setitem(rate_limiter._LIMITERS, "groq", rate_limiter.SlidingWindowRateLimiter(
        rate_limiter.get_provider_policy("groq")))
    transport = Mock()
    monkeypatch.setattr(BoundTransport, "handle_request", transport)
    return root, transport


@pytest.mark.parametrize("gate", ["scope", "approval", "digest", "terms", "smoke", "archive", "rail", "limit"])
def test_before_call(isolated, monkeypatch, gate):
    root, transport = isolated
    if gate == "scope":
        monkeypatch.delenv("CITYMIND_GROQ_RETROSPECTIVE_ONCE")
    elif gate == "approval":
        (root / auth.RECORD).unlink()
    elif gate == "digest":
        (root / auth.RECORD).write_bytes(b"changed")
    elif gate == "terms":
        adapter.terms.side_effect = PermissionError
    elif gate == "smoke":
        adapter.verified_recovery.return_value = False
    elif gate == "archive":
        adapter._archive.side_effect = ValueError
    elif gate == "rail":
        adapter.rails.nemo.side_effect = adapter.rails.Denied()
    else:
        monkeypatch.setenv("CITYMIND_MAX_RETRIES", "1")
    with pytest.raises((PermissionError, FileNotFoundError, ValueError)):
        adapter.main()
    transport.assert_not_called()
    assert not (root / adapter.MARKER).exists()


@pytest.mark.parametrize("case", ["success", "timeout", "invalid", "receipt", "truncated", "model", "export"])
def test_one_shot(isolated, analysis, case, monkeypatch):
    root, transport = isolated
    out = root / "groq-retrospective-report-v1"
    if case == "timeout":
        transport.side_effect = httpx.ReadTimeout("fixture")
    else:
        transport.return_value = httpx.Response(200, json=dict(
            id="test", object="chat.completion", created=1,
            model="other" if case == "model" else adapter.MODEL,
            choices=[dict(index=0, finish_reason="length" if case == "truncated" else "stop",
                          message=dict(role="assistant", content="{}" if case == "invalid" else ALT))],
            usage=None if case == "receipt" else dict(prompt_tokens=500, completion_tokens=15, total_tokens=515)))
    if case == "export":
        def fail_export(*args, **kwargs):
            raise OSError("fixture export failure")
        monkeypatch.setattr(adapter, "_render_pdf", fail_export)
    if case == "success":
        assert adapter.main() == 515
        receipt = json.loads((out / "receipt.json").read_text())
        assert receipt["model"] == adapter.MODEL and receipt["total_tokens"] == 515
        assert receipt["response_sha256"] == adapter.sha256(ALT.encode()).hexdigest()
        live = " ".join(page.extract_text() for page in PdfReader(out / "izmir_groq.pdf", strict=True).pages)
        assert "LIVE GROQ" in live and "mock" not in live.lower() and "or live advisory" not in live
        generate_pdf(analysis, analysis["hourly_series_utc"], root / "mock.pdf", run(analysis))
        mock = " ".join(page.extract_text() for page in PdfReader(root / "mock.pdf", strict=True).pages)
        assert "NOT LIVE LLM OUTPUT" in mock and "LIVE GROQ" not in mock
    else:
        with pytest.raises({"timeout": LLMTimeoutError, "invalid": ValueError, "export": OSError}.get(case, LLMResponseError)):
            adapter.main()
        assert not out.exists()
    assert (root / adapter.MARKER).exists()
    assert not (root / "groq-advisory-v1").exists()
    with pytest.raises(FileExistsError):
        adapter.main()
    transport.assert_called_once()
    request = json.loads(transport.call_args.args[0].content)
    assert request["max_completion_tokens"] == 256
    prompt = request["messages"][1]["content"]
    marker = root / adapter.MARKER
    assert stat.S_IMODE(marker.stat().st_mode) == 0o600
    attempt = json.loads(marker.read_text())
    assert set(attempt) == {"model", "request_utc", "prompt_sha256"}
    assert attempt["model"] == adapter.MODEL
    assert adapter.datetime.fromisoformat(attempt["request_utc"]).tzinfo == adapter.UTC
    assert attempt["prompt_sha256"] == adapter.sha256(json.dumps([adapter.SYSTEM, prompt]).encode()).hexdigest()
    if case == "success":
        assert attempt.items() <= receipt.items()
    assert len(prompt.encode()) <= 1024 and json.loads(prompt) == adapter._projection(analysis)
    assert "valid_at" not in prompt and "hourly_series" not in prompt


def test_synthetic_labels(isolated, analysis):
    root, transport = isolated
    pdf = root / "synthetic.pdf"
    adapter.simulated_pdf(analysis, analysis["hourly_series_utc"], pdf)
    pages = PdfReader(pdf, strict=True).pages
    for page in pages:
        assert "SIMULATED ADAPTER" in page.extract_text()
        assert "LIVE GROQ" not in page.extract_text()
    assert "NOT ACTUAL GROQ OUTPUT" in " ".join(pages[-1].extract_text().split())
    transport.assert_not_called()


def test_recomputed_archive_must_match(tmp_path, monkeypatch, analysis):
    baseline = tmp_path / "reports/p12-4/izmir_analysis.json"
    baseline.parent.mkdir(parents=True)
    baseline.write_text(json.dumps(analysis))
    baseline.chmod(0o600)
    monkeypatch.setattr(adapter, "BASELINE_SHA256", adapter.sha256(baseline.read_bytes()).hexdigest())
    rows = analysis["hourly_series_utc"]
    validator = Mock(return_value=(analysis["provenance"], rows, analysis["validation"]))
    monkeypatch.setattr(adapter, "validate_archive", validator)
    assert adapter._archive(tmp_path)[0] == analysis
    rows[0]["pm10"] += 1
    with pytest.raises(ValueError, match="differs"):
        adapter._archive(tmp_path)
    assert validator.call_count == 2


def test_invalid_smoke_file(isolated, monkeypatch):
    from citymind.llm.smoke_recovery import verified_recovery

    root, transport = isolated
    monkeypatch.setattr(adapter, "verified_recovery", verified_recovery)
    with pytest.raises(FileNotFoundError):
        adapter.main()
    path = root / "groq-smoke-v1"
    path.write_text("0 invalid")
    path.chmod(0o600)
    with pytest.raises(PermissionError):
        adapter.main()
    transport.assert_not_called()
    assert not (root / adapter.MARKER).exists()

@pytest.mark.parametrize("fail_directory", [False, True])
def test_reservation_sync_failure(isolated, monkeypatch, fail_directory):
    root, transport = isolated
    synced = []

    def fail_sync(fd):
        directory = stat.S_ISDIR(os.fstat(fd).st_mode)
        synced.append(directory)
        if directory == fail_directory:
            raise OSError("sync failure")

    monkeypatch.setattr(os, "fsync", fail_sync)
    with pytest.raises(OSError, match="sync failure"):
        adapter.main()
    assert synced == ([False, True] if fail_directory else [False])
    transport.assert_not_called()
    assert (root / adapter.MARKER).exists()
    assert not (root / "groq-retrospective-report-v1").exists()


def test_no_answer_example():
    assert "{" not in adapter.SYSTEM
    for category in (*adapter.FOCUS, *adapter.REVIEW):
        assert adapter.SYSTEM.count(f'"{category}"') == 1
