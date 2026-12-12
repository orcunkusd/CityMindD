from citymind.observability import metrics_service as service


def test_snapshot_isolated_invalidated_and_expired(tmp_path, monkeypatch):
    calls = []
    clock = [0]
    monkeypatch.setattr(service, "monotonic", lambda: clock[0])

    def aggregate(directory):
        calls.append(directory)
        return {"counts": [len(calls)]}

    monkeypatch.setattr(service, "_aggregate", aggregate)
    monkeypatch.setattr(service, "_snapshot", None)
    service.get_operational_metrics(tmp_path)["counts"].clear()
    assert service.get_operational_metrics(tmp_path)["counts"] == [1]
    (tmp_path / "audit.jsonl").write_text("fixture")
    assert service.get_operational_metrics(tmp_path)["counts"] == [2]
    clock[0] = 15
    assert service.get_operational_metrics(tmp_path)["counts"] == [3]
