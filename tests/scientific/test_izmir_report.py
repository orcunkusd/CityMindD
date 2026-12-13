import json
import hashlib
from pathlib import Path

import pytest

from citymind.scientific import izmir_report
from citymind.scientific.izmir_report import analyze, validate_archive


def metadata():
    return {"retrieved_at":"2024-01-03T00:00:00+00:00"}


def validation():
    return {"status":"PASS"}


def test_known_statistics_and_type7_p95():
    rows=[{"valid_at":f"2024-01-01T{i:02}:00:00+00:00","pm2_5":float(i),"pm10":float(2*i)} for i in range(1,5)]
    result=analyze(metadata(),rows,validation())
    s=result['statistics']['pm2_5']
    assert s['sample_count']==4 and s['mean']==2.5 and s['median']==2.5
    assert s['population_standard_deviation']==pytest.approx(1.11803398875)
    assert s['p95_type7']==pytest.approx(3.85)
    assert result['pollutant_correlation']['value']==pytest.approx(1)


def test_zero_preceding_value_marks_percent_undefined():
    rows=[{"valid_at":f"2024-01-01T{i:02}:00:00+00:00","pm2_5":v,"pm10":1.0} for i,v in enumerate([0.,1.],1)]
    s=analyze(metadata(),rows,validation())['statistics']['pm2_5']
    assert s['hourly_change_absolute'] == 1.0
    assert s['hourly_change_percent'] is None
    assert s['hourly_change_percent_status']=='zero_denominator'


def test_zero_mad_never_flags_and_threshold_is_strict():
    constant=[1.0]*24
    rows=[{"valid_at":f"2024-01-01T{i:02}:00:00+00:00","pm2_5":v,"pm10":v} for i,v in enumerate(constant)]
    assert analyze(metadata(),rows,validation())['statistics']['pm2_5']['anomaly_screen']['flag'] is False
    rows[-1]['pm2_5']=7.0
    assert analyze(metadata(),rows,validation())['statistics']['pm2_5']['anomaly_screen']['flag'] is False


def test_archive_digest_and_sqlite_parity():
    archive=Path.home()/'.citymind-local/izmir-fd2aa94d075fcbb735a746701d8154e7fe63f25b95f5c2b4e851d4e1af4ecf9d'
    manifest, rows, result=validate_archive(archive/'source.json',archive/'manifest.json',Path.home()/'.citymind-local/p12-open-meteo.sqlite3')
    assert result['source_hours']==96 and result['completed_hours']==94
    assert result['completed_pollutant_values']==188
    assert len(rows)==94 and manifest['data_classification']=='modeled'


@pytest.mark.parametrize("invalid", [None, float("inf")])
def test_missing_or_nonfinite_value_rejected(tmp_path, monkeypatch, invalid):
    import sqlite3

    archive = Path.home() / ".citymind-local" / f"izmir-{izmir_report.EXPECTED_SHA256}"
    payload = json.loads((archive / "source.json").read_bytes())
    payload["hourly"]["pm2_5"][0] = invalid
    raw = json.dumps(payload).encode()
    digest = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(izmir_report, "EXPECTED_SHA256", digest)

    manifest = json.loads((archive / "manifest.json").read_bytes())
    manifest["source_sha256"] = digest
    source_path = tmp_path / "source.json"
    manifest_path = tmp_path / "manifest.json"
    database_path = tmp_path / "snapshot.sqlite3"
    source_path.write_bytes(raw)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with sqlite3.connect(database_path) as db:
        db.execute("CREATE TABLE modeled_snapshots (provider, city, digest, retrieved, body, manifest)")
        db.execute(
            "INSERT INTO modeled_snapshots VALUES (?, ?, ?, ?, ?, ?)",
            ("open-meteo", "izmir", digest, manifest["retrieved_at"], raw, json.dumps(manifest)),
        )

    with pytest.raises(ValueError, match="invalid or missing pm2_5 value"):
        validate_archive(source_path, manifest_path, database_path)
