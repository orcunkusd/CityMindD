from concurrent.futures import ThreadPoolExecutor
import json

import pytest

from citymind.api.services.archive import history, ingest, review
from citymind.dashboard.scenario import Scenario


def cache(tmp_path, monkeypatch, samples):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "data/raw"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "openaq_pm25_local.json").write_text(json.dumps({
        "source": "OpenAQ", "station_id": 2946, "sensor_id": 2078778, "pollutant": "pm25",
        "unit": "µg/m³", "data": {"results": [
            {"value": value, "period": {"datetimeTo": {"utc": stamp}}, "parameter": {"units": unit}}
            for value, stamp, unit in samples]}}))


def test_concurrent_import_and_rollback(tmp_path, monkeypatch):
    stamp = "2026-01-01T10:00:00Z"
    cache(tmp_path, monkeypatch, [(1., stamp, "µg/m³"), (1., "2026-01-01T13:00:00+03:00", "µg/m³"),
                                  (-1., stamp, "µg/m³"), (2., stamp, "ppm"),
                                  (9., "2026-01-01T13:00:00", "µg/m³")])
    with ThreadPoolExecutor(4) as pool:
        assert sum(r["inserted"] for r in pool.map(lambda _: ingest(), range(4))) == 1
    cache(tmp_path, monkeypatch, [(2., "2026-01-02T10:00:00Z", "µg/m³"), (4., stamp, "µg/m³")])
    with pytest.raises(ValueError):
        ingest()
    cache(tmp_path, monkeypatch, [])
    assert [row.value for row in history(30)] == [1.]


def test_review_order_and_replay(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    with pytest.raises(ValueError):
        review("one", "acknowledged", "a")
    review("one", "reviewed", "b")
    with pytest.raises(ValueError):
        review("one", "reviewed", "c")
    assert len(review("one", "acknowledged", "d")) == 2
    assert review("two") == []


def test_city_isolation_and_source_identity(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ids = set()
    for city in ("Vienna", "Barcelona", "Izmir"):
        client = Scenario(city)
        assert {r["city"] for r in client.series()} == {city}
        for row in client.investigations()["investigations"]:
            assert row["investigation_id"] not in ids
            ids.add(row["investigation_id"])
            assert row["remaining_gaps"] == ["independent_measurement"]
    assert not list(tmp_path.iterdir())


def test_trace_redaction(tmp_path, monkeypatch):
    from citymind.api.routers.workspace import traces
    from citymind.audit.schemas import AuditEvent, AuditComponent, AuditEventType, AuditOutcome, new_identifier
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "data/audit"
    folder.mkdir(parents=True)
    event = AuditEvent(AuditEventType("network.failed"), AuditComponent("network"),
                       AuditOutcome("failure"), new_identifier()).to_dict()
    event["metadata"] = {"error_code": "timeout", "provider": "private", "payload": "private"}
    (folder / "audit.jsonl").write_text(json.dumps(event) + "\n")
    (folder / "audit.jsonl").chmod(0o600)
    result = traces()
    assert result["events"][0]["error_code"] == "timeout"
    assert "private" not in str(result)


def test_workspace_requires_authentication(monkeypatch, tmp_path):
    from citymind.main import app
    from fastapi.testclient import TestClient
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CITYMIND_API_VIEWER_KEY", "a" * 64)
    monkeypatch.setenv("CITYMIND_API_OPERATOR_KEY", "b" * 64)
    with TestClient(app) as client:
        for path in ["history", "requests", "traces", "reviews/1"]:
            assert client.get("/api/v1/workspace/" + path).status_code == 401


def test_retrieval_receipt_is_scoped(monkeypatch):
    from citymind.rag import context
    monkeypatch.setattr(context, "validate_retrieval_result", lambda row: None)
    monkeypatch.setattr(context, "verify_knowledge_integrity", lambda *a, **k: True)
    refs = []
    token = context.reference_receipt.set(refs)
    try:
        row = dict(vector_id="k1", metadata=dict(source_type="knowledge", source_id="k",
                   source_reference="local"), document="private", distance=.1)
        context.build_rag_context([row, row])
        assert len(refs) == 1 and "private" not in repr(refs)
    finally:
        context.reference_receipt.reset(token)
    assert context.reference_receipt.get() is None


def test_rebuild_refuses_existing_target(tmp_path):
    from citymind.memory.database import initialize_database, save_incident
    from scripts.rebuild_memory import rebuild
    source = tmp_path / "source.db"
    initialize_database(source)
    save_incident(35., "2020-01-02T00:00:00Z", "stale", "review", "historical_analysis_only", source)
    target = tmp_path / "indexes"
    assert rebuild(source, target)["incidents"] == 1
    with pytest.raises(FileExistsError):
        rebuild(source, target)


def test_invalid_cache_diagnostics(tmp_path, monkeypatch):
    cache(tmp_path, monkeypatch, [(5., "2026-01-02T03:04:05Z", "ppm")])
    (tmp_path / "data/raw/openaq_pm25_invalid.json").write_text("{")
    info = {}
    assert history(100, info) == []
    assert (info["files"], info["usable_files"], info["examined"], info["validated"]) == (2, 1, 1, 0)


def test_archive_rejects_conflict_outside_page(tmp_path, monkeypatch):
    stamp = "2026-01-01T10:00:00Z"
    cache(tmp_path, monkeypatch, [(1., stamp, "µg/m³"), (3., "2026-01-02T10:00:00Z", "µg/m³")])
    ingest()
    cache(tmp_path, monkeypatch, [(2., stamp, "µg/m³")])
    with pytest.raises(ValueError):
        history(1)


def test_archive_requires_private_file(tmp_path, monkeypatch):
    cache(tmp_path, monkeypatch, [(1., "2026-01-01T10:00:00Z", "µg/m³")])
    ingest()
    db = tmp_path / "data/workspace.db"
    db.chmod(0o644)
    with pytest.raises(ValueError):
        history(10)
    db.unlink()
    db.symlink_to(tmp_path / "absent")
    with pytest.raises(ValueError):
        history(10)


def test_cache_ambiguous_source(tmp_path, monkeypatch):
    cache(tmp_path, monkeypatch, [(1., "2026-01-01T10:00:00Z", "µg/m³")])
    path = tmp_path / "data/raw/openaq_pm25_local.json"
    path.write_text('{"source":"other",' + path.read_text()[1:])
    assert history(1) == []


def test_viewer_cannot_mutate_workspace(monkeypatch, tmp_path):
    from citymind.main import app
    from fastapi.testclient import TestClient
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CITYMIND_API_VIEWER_KEY", "a" * 64)
    monkeypatch.setenv("CITYMIND_API_OPERATOR_KEY", "b" * 64)
    with TestClient(app) as client:
        for path in ["reviews/1/reviewed", "refresh", "advisory/mcp"]:
            response = client.post("/api/v1/workspace/" + path, headers={"X-API-Key": "a" * 64},
                                   json={"value": 1., "measured_at": "2026-01-01T10:00:00Z"})
            assert response.status_code == 403
    assert not (tmp_path / "data/workspace.db").exists()
