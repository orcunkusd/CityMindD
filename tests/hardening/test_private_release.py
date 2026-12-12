from datetime import datetime, timezone
from uuid import uuid4

from citymind.api.schemas import PM25Measurement
from citymind.api.services import advisories, archive
from scripts.sqlite_copy import copy_set


def test_recover_advisory_review_and_legacy_workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    archive.DB.parent.mkdir()
    with archive.connection(True) as db:
        db.execute("INSERT INTO pm25 VALUES(?, ?)", ("2026-01-01T10:00:00.000000+00:00", 17.))
    assert advisories.summaries() == []
    sample = PM25Measurement(value=17., measured_at=datetime(2026, 1, 1, 10, tzinfo=timezone.utc))
    run = advisories.record("mcp", sample, dict(freshness="stale", severity="review",
                            correlation_id=str(uuid4()), retrieved_references=[]),
                            uuid4(), advisories.provenance(sample))
    key = advisories.review_key(run["id"])
    events = archive.review(key, "reviewed", str(uuid4()))
    copy_set(archive.DB.parent, tmp_path / "backup")
    copy_set(tmp_path / "backup", tmp_path / "recovery")
    target = tmp_path / "recovery" / archive.DB.name
    for module in (archive, advisories):
        monkeypatch.setattr(module, "DB", target)
    assert advisories.summaries() == [run]
    assert advisories.review_key(run["id"]) == key and archive.review(key) == events
    assert archive.history(1)[0].measured_at == sample.measured_at


def test_lock_inventory_and_license_coverage():
    from pathlib import Path
    from scripts.license_inventory import inventory
    rows = (Path(__file__).resolve().parents[2] / "docs/DEPENDENCIES.md").read_text().splitlines()
    expected = inventory()
    assert len(rows[6:]) == len(expected)
    for (name, version), profiles in expected.items():
        assert any(row.startswith(f"| {name} | {version} | {', '.join(profiles)} | ") for row in rows)
