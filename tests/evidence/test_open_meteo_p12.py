"""Offline modeled data, transport, storage and review acceptance."""

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest

from citymind.ingestion import open_meteo as provider
from citymind.ingestion.modeled_store import advisory_context, read_evidence, save_snapshot

NOW = datetime(2026, 12, 12, 12, 15, tzinfo=UTC)


def payload(city="izmir", now=NOW):
    latitude, longitude = provider.CITIES[city]
    first = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=3)
    return {
        "latitude": latitude + 0.1, "longitude": longitude, "timezone": "GMT", "utc_offset_seconds": 0,
        "hourly_units": dict(time="iso8601", pm2_5=provider.UNIT, pm10=provider.UNIT),
        "hourly": {
            "time": [(first + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(96)],
            "pm2_5": [10 + i % 4 for i in range(96)],
            "pm10": [20 + i % 5 for i in range(96)],
        },
    }


def raw(data):
    return json.dumps(data).encode()


@pytest.mark.parametrize("bad", [None, -1, float("inf"), float("nan"), True])
def test_bad_values(bad):
    data = payload()
    data["hourly"]["pm10"][10] = bad
    with pytest.raises(provider.ModelDataError):
        provider.parse_snapshot("izmir", raw(data), NOW)


@pytest.mark.parametrize("damage", ["length", "units", "duplicate", "swapped", "date", "utc", "grid"])
def test_bad_shape_and_coverage(damage):
    data = payload()
    series = data["hourly"]["time"]
    if damage == "length":
        data["hourly"]["pm2_5"].pop()
    elif damage == "units":
        data["hourly_units"]["pm10"] = "mg/m³"
    elif damage == "duplicate":
        series[1] = series[0]
    elif damage == "swapped":
        series[0], series[1] = series[1], series[0]
    elif damage == "date":
        series[0] = "2026-12-01T00:00"
    elif damage == "utc":
        data["utc_offset_seconds"] = 3600
    else:
        data["latitude"] += 1
    with pytest.raises(provider.ModelDataError):
        provider.parse_snapshot("izmir", raw(data), NOW)


@pytest.mark.parametrize("body", [b'{"hourly":', b'{"a":1,"a":2}', b'[]', b'\xff'])
def test_bad_json(body):
    with pytest.raises(provider.ModelDataError):
        provider.parse_snapshot("izmir", body, NOW)


@pytest.mark.parametrize("failure", [429, 302, 500, "size", "timeout", "ok"])
def test_one_bounded_request(failure):
    now = datetime.now(UTC)
    calls = []

    def respond(request):
        calls.append(request)
        assert request.url.host == "air-quality-api.open-meteo.com"
        assert request.url.scheme == "https"
        assert request.url.params["timezone"] == "GMT"
        assert request.url.params["hourly"] == "pm2_5,pm10"
        if failure == "timeout":
            raise httpx.ReadTimeout("sensitive provider diagnostics")
        body = b"x" * (provider.MAX_BYTES + 1) if failure == "size" else raw(payload(now=now))
        return httpx.Response(failure if isinstance(failure, int) else 200,
                              headers={"Location": "https://example.invalid", "Content-Type": "application/json"},
                              stream=httpx.ByteStream(body))

    transport = httpx.MockTransport(respond)
    if failure == "ok":
        snapshot, _ = provider.fetch_snapshot("izmir", transport=transport)
        assert snapshot["provider"] == "open-meteo"
    else:
        with pytest.raises(provider.ModelDataError) as error:
            provider.fetch_snapshot("izmir", transport=transport)
        assert "sensitive" not in str(error.value)
    assert len(calls) == 1


def test_replay_revision_city_and_time_isolation(tmp_path):
    db = tmp_path / "model.sqlite"
    data = payload()
    data["hourly"]["pm2_5"][83:86] = [80, 999, 999]
    initial = raw(data)
    assert save_snapshot(db, "izmir", initial, NOW)
    assert not save_snapshot(db, "izmir", initial, NOW + timedelta(hours=1))
    first = read_evidence("izmir", path=db, now=NOW)
    assert first["completed_hours"] == 84
    assert first["rows"][-1]["pm2_5"] == 80
    assert first["statistics"]["pm2_5"]["screening_signal"]
    assert first["requested_coordinates"] != first["grid_coordinates"]
    assert first["model_initialization"] is None and first["forecast_issued_at"] is None
    assert not read_evidence("izmir", path=db, now=NOW + timedelta(hours=7))["fresh"]
    assert read_evidence("vienna", path=db, now=NOW) is None
    with pytest.raises(provider.ModelDataError):
        save_snapshot(db, "vienna", initial, NOW)
    assert save_snapshot(db, "vienna", raw(payload("vienna")), NOW)
    data["hourly"]["pm2_5"][83] = 81
    assert save_snapshot(db, "izmir", raw(data), NOW + timedelta(minutes=10))
    revised = read_evidence("izmir", path=db, now=NOW + timedelta(minutes=10))
    assert revised["source_sha256"] != first["source_sha256"]
    assert revised["rows"][-1]["pm2_5"] == 81
    context = json.loads(advisory_context(revised))
    assert context["data_classification"] == "modeled"
    assert context["latest_completed_hour"]["pm2_5"] == 81
    assert "station" not in context and "observation" not in context


def test_mcp_receipt_actual_stdio(tmp_path, monkeypatch):
    from citymind.agents.modeled_advisory import _evidence

    db = tmp_path / "model.sqlite"
    now = datetime.now(UTC)
    save_snapshot(db, "izmir", raw(payload(now=now)), now)
    monkeypatch.setenv("CITYMIND_MODELED_DB_PATH", str(db))
    assert json.loads(_evidence())["data_classification"] == "modeled"


def test_graph_rejects_misrepresentation(tmp_path, monkeypatch):
    from citymind.agents import modeled_advisory as agent
    from citymind.agents import rails
    monkeypatch.setenv("CITYMIND_GROQ_MODELED_ONCE", "approved-free-izmir-modeled-once")

    db = tmp_path / "model.sqlite"
    save_snapshot(db, "izmir", raw(payload()), NOW)
    evidence = advisory_context(read_evidence("izmir", path=db, now=NOW))
    monkeypatch.setattr(agent, "bounded_config", lambda: SimpleNamespace(model="test-model"))
    monkeypatch.setattr(agent, "verified", lambda config: True)
    monkeypatch.setattr(agent, "_evidence", lambda: evidence)
    monkeypatch.setattr(agent, "read_evidence", lambda city: read_evidence(city, path=db, now=NOW))
    monkeypatch.setattr(agent, "_retrieve", lambda: ("Review policy", "citymind:policy:review"))
    monkeypatch.setattr(agent, "reserve", lambda **kw: patch.dict({}))
    monkeypatch.setattr(agent, "generate", lambda *args, **kw: SimpleNamespace(
        summary="Independent observations confirm an incident.", uncertainties=("Unknown.",),
        recommendation="request_human_review"))
    with pytest.raises(rails.Denied):
        agent.run()


def test_modeled_view_uses_city_and_pollutant(tmp_path):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_string("""
from citymind.dashboard.views.modeled_air_quality import render
class Client:
    def modeled_air_quality(self, city):
        return None
render(Client())
""").run()
    assert not app.exception
    assert app.multiselect[0].value == ["izmir"]
    app.multiselect[0].set_value(["barcelona", "vienna"])
    app.selectbox[0].set_value("pm10")
    app.run()
    assert not app.exception
    captions = [item.value for item in app.caption]
    assert any("Barcelona" in text for text in captions)
    assert any("Vienna" in text for text in captions)
    assert not any("Izmir" in text for text in captions)


def test_protected_api_keeps_model_evidence_separate(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from citymind.main import app

    db = tmp_path / "model.sqlite"
    now = datetime.now(UTC)
    save_snapshot(db, "izmir", raw(payload(now=now)), now)
    monkeypatch.setenv("CITYMIND_MODELED_DB_PATH", str(db))
    monkeypatch.setenv("CITYMIND_API_VIEWER_KEY", "fixtureviewer" + "0" * 24)
    monkeypatch.setenv("CITYMIND_API_OPERATOR_KEY", "fixtureoperator" + "1" * 24)
    with TestClient(app) as client:
        url = "/api/v1/modeled-air-quality"
        assert client.get(url, params={"city": "izmir"}).status_code == 401
        headers = {"X-API-Key": "fixtureviewer" + "0" * 24}
        response = client.get(url, params={"city": "izmir"}, headers=headers)
        assert response.status_code == 200
        evidence = response.json()["evidence"]
        assert evidence["data_classification"] == "modeled"
        assert all(row["phase_at_retrieval"] == "completed" for row in evidence["rows"])
        assert client.get(url, params={"city": "barcelona"}, headers=headers).json() == {"evidence": None}
        assert client.get(url, params={"city": "invalid"}, headers=headers).status_code == 422
        assert client.post(url, params={"city": "izmir"}, headers=headers).status_code == 405


@pytest.mark.filterwarnings("ignore:Use 'nim_base_url' instead:DeprecationWarning")
def test_integrated_advisory_simulated_wire(tmp_path, monkeypatch, record_property):
    from pathlib import Path
    from shutil import copytree
    from time import time

    from citymind.agents import modeled_advisory as agent
    from citymind.llm.activation import MODEL, bounded_config, confirm_smoke, reserve
    from citymind.network.bound_transport import BoundTransport

    assets = Path(__file__).resolve().parents[2] / ".local-reports/final"
    if not (assets / "curated/chroma.sqlite3").is_file() or not (assets / "e5").is_dir():
        pytest.skip("Existing offline E5 and curated Chroma assets required")
    copytree(assets / "curated", tmp_path / "curated")
    (tmp_path / ".citymind-local").mkdir(mode=0o700)
    db = tmp_path / "model.sqlite"
    now = datetime.now(UTC)
    save_snapshot(db, "izmir", raw(payload(now=now)), now)
    origin = read_evidence("izmir", path=db)["source_sha256"]
    settings = dict(
        HOME=str(tmp_path), CITYMIND_MODELED_DB_PATH=str(db), CITYMIND_E5_DIR=str(assets / "e5"),
        CITYMIND_CURATED_INDEX=str(tmp_path / "curated"), CITYMIND_GROQ_MODELED_ONCE="approved-free-izmir-modeled-once",
        CITYMIND_TEXT_RAIL="nemo", CITYMIND_LOCAL_OTEL="1", GROQ_API_KEY="test-only", LLM_ENABLED="true", LLM_PROVIDER="groq",
        LLM_MODEL=MODEL, LLM_TIMEOUT_SECONDS="15", LLM_MAX_OUTPUT_TOKENS="256",
        CITYMIND_MAX_LLM_CALLS="1", CITYMIND_MAX_RETRIES="0", CITYMIND_MAX_TOTAL_TOKENS="6000",
    )
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    with reserve(smoke=True) as receipt, patch("citymind.llm.activation.time", return_value=time() - 61):
        confirm_smoke(receipt, bounded_config())
    calls = []

    def wire(_transport, request):
        assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == MODEL and body["max_completion_tokens"] == 256
        prompt = body["messages"][-1]["content"]
        references = prompt.split("References: ", 1)[1].splitlines()[0].split()
        assert references[0] == "citymind:open-meteo:izmir:" + origin
        assert references[1].startswith("citymind:policy:")
        assert '"data_classification": "modeled"' in prompt
        calls.append(references)
        reply = json.dumps(dict(
            summary="Open-Meteo modeled estimates require human review.",
            uncertainties=["Model uncertainty is unquantified."],
            recommendation="request_human_review", evidence=references,
        ))
        return httpx.Response(200, json=dict(
            id="fixture", object="chat.completion", created=1, model=MODEL,
            choices=[dict(index=0, finish_reason="stop", message=dict(role="assistant", content=reply))],
            usage=dict(prompt_tokens=111, completion_tokens=40, total_tokens=151),
        ))

    monkeypatch.setattr(BoundTransport, "handle_request", wire)
    receipt = agent.run()
    assert receipt["references"] == tuple(calls[0])
    assert receipt["evidence"]["source_sha256"] == origin
    assert receipt["review_required"]
    assert receipt["total_tokens"] == 151
    assert receipt["llm_calls"] == receipt["tool_calls"] == 1
    assert receipt["agent_steps"] == 3 and receipt["retries"] == 0
    assert [row["stage"] for row in receipt["local_stages"]] == [
        "MCP quality", "semantic retrieval", "model and schema", "graph execution",
    ]
    assert all(row["engine"] == "nemo" and row["decision"] == "allowed" for row in receipt["guardrail_checks"])
    record_property("simulated_advisory_receipt", json.dumps(receipt, sort_keys=True))
    with pytest.raises(PermissionError):
        agent.run()
    assert len(calls) == 1


def test_modeled_view_plots_only_shared_fresh_hours():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_string("""
from citymind.dashboard.views.modeled_air_quality import render
class Client:
    def modeled_air_quality(self, city):
        start = 10 if city == "izmir" else 11
        return {
            "fresh": city != "vienna",
            "rows": [
                {"valid_at": f"2026-12-12T{hour:02d}:00:00+00:00", "pm2_5": 12, "pm10": 16}
                for hour in range(start, 13)
            ],
            "retrieved_at": "2026-12-12T13:00:00+00:00",
            "attribution": "Open-Meteo / CAMS",
            "statistics": {"pm10": {"latest": 16, "change_from_previous_hour": 0, "screening_signal": True}},
        }
render(Client())
""").run()
    app.multiselect[0].set_value(["izmir", "barcelona", "vienna"])
    app.selectbox[0].set_value("pm10")
    app.run()
    assert not app.exception
    assert len(app.get("vega_lite_chart")) == 1
    assert any("Vienna · Stale" in item.value for item in app.caption)
    assert any("screening signal" in item.value for item in app.warning)


def test_owner_scope_reservation_stops_after_provider_failure(tmp_path, monkeypatch):
    from scripts import open_meteo_once as cli

    db = tmp_path / "model.sqlite"
    attempts = []

    def fail(city):
        attempts.append(city)
        raise provider.ModelDataError("Open-Meteo rate limited the attempt")

    monkeypatch.setattr(cli, "fetch_snapshot", fail)
    with pytest.raises(PermissionError, match="Izmir must be ingested first"):
        cli.ingest(tmp_path, db, "barcelona", "0" * 64)
    assert not attempts
    with pytest.raises(provider.ModelDataError, match="rate limited"):
        cli.ingest(tmp_path, db, "izmir", "0" * 64)
    reservation = json.loads((tmp_path / "p12-open-meteo-izmir.attempt").read_text())
    assert reservation["request_budget"] == 1
    with pytest.raises(FileExistsError):
        cli.ingest(tmp_path, db, "izmir", "0" * 64)
    assert attempts == ["izmir"]


def test_activation_window_and_freshness():
    from citymind.ingestion.modeled_store import summarize

    for hour in range(24):
        retrieved = NOW.replace(hour=hour, minute=0)
        snapshot = provider.parse_snapshot("izmir", raw(payload(now=retrieved)), retrieved)
        result = summarize(snapshot, now=retrieved)
        assert result["completed_hours"] == 72 + hour
        assert result["fresh"]
        assert provider.NOTICE in json.loads(advisory_context(result))["rights_notice"]
        boundary = retrieved + timedelta(hours=6)
        assert summarize(snapshot, now=boundary)["fresh"]
        assert not summarize(snapshot, now=boundary + timedelta(seconds=1))["fresh"]
        assert not summarize(snapshot, now=retrieved - timedelta(seconds=1))["fresh"]


def test_private_database_and_provenance(tmp_path):
    import sqlite3
    from contextlib import closing

    db = tmp_path / "model.sqlite"
    save_snapshot(db, "izmir", raw(payload()), NOW)
    assert db.stat().st_mode & 0o777 == 0o600
    db.chmod(0o644)
    with pytest.raises(PermissionError):
        read_evidence("izmir", path=db)
    db.chmod(0o600)
    alias = tmp_path / "alias"
    alias.symlink_to(db)
    with pytest.raises(PermissionError):
        save_snapshot(alias, "izmir", raw(payload()), NOW)
    with closing(sqlite3.connect(db)) as connection, connection:
        connection.execute("UPDATE modeled_snapshots SET manifest='{}'")
    with pytest.raises(ValueError, match="provenance"):
        read_evidence("izmir", path=db)


def test_review_integrity_and_duplicate_receipt_fields(tmp_path):
    from citymind.ingestion.model_rights import review_digest, terms

    review = tmp_path / "p12-open-meteo-review.md"
    review.write_text("substituted review")
    review.chmod(0o600)
    with pytest.raises(PermissionError, match="differs"):
        review_digest(tmp_path)
    receipt = tmp_path / "p12-open-meteo-terms.json"
    receipt.write_text('{"attribution":false,"attribution":true}')
    receipt.chmod(0o600)
    with pytest.raises(ValueError, match="Duplicate"):
        terms(tmp_path)


def test_auto_domain_attribution_and_information_years(tmp_path):
    import sqlite3
    from contextlib import closing

    db = tmp_path / "model.sqlite"
    for stamp, years in [(NOW, "2026"), (NOW.replace(year=2027, month=1, day=2), "2026–2027")]:
        save_snapshot(db, "izmir", raw(payload(now=stamp)), stamp)
        evidence = read_evidence("izmir", path=db, now=stamp)
        with closing(sqlite3.connect(db)) as connection:
            manifest = connection.execute(
                "SELECT manifest FROM modeled_snapshots WHERE digest=?", (evidence["source_sha256"],)
            ).fetchone()[0]
        for record in (json.loads(manifest), evidence, json.loads(advisory_context(evidence))):
            assert f"Information {years}." in record["rights_notice"]
            assert "European Commission nor ECMWF" in record["rights_notice"]
            assert "CC BY 4.0" in record["rights_notice"]
            assert "ENSEMBLE" in record["attribution"]
            assert "Individual contributors unknown" in record["attribution"]
            assert all(doi in record["attribution"] for doi in ("a4005cee", "04a0b097", "7cc0465a"))
        assert "domains" not in evidence["query"]
