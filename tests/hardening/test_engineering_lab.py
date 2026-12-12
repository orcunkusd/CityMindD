"""The Lab is a sealed offline reader, shared by both modes."""
import csv
import hashlib
import io
import json
from pathlib import Path
import socket

import pytest
from pydantic import ValidationError

from citymind.dashboard.lab import evidence as lab


def test_snapshot_identity_and_source_coverage():
    data = lab.load()
    assert data is not None and lab.canonical(data) == lab.RESOURCE.read_bytes()
    assert hashlib.sha256(lab.canonical(data)).hexdigest() == lab.PIN
    assert data.baseline != data.measured_revision
    root = Path(__file__).resolve().parents[2]
    manifest = json.loads((root / "scripts/lab_sources.json").read_bytes())
    for name, row in data.sources.items():
        assert row.model_dump(exclude_none=True) == manifest[name]
        if name.startswith("scripts/"):
            assert hashlib.sha256((root / name).read_bytes()).hexdigest() == row.sha256
        else:
            assert row.recorded_utc.endswith("Z")


def test_schema_refuses_extra_incomplete_or_inconsistent_records():
    for change in (
        lambda d: d.update(raw_log="unexpected"),
        lambda d: d["vectors"].pop(),
        lambda d: d["vectors"][0].update(precision=1.0),
        lambda d: d["vectors"][0].update(peak_kib=-1),
        lambda d: d["vectors"][0].update(p95_ms=1000000.),
        lambda d: d["vectors"][0].update(build_ms="NaN"),
        lambda d: d["embedding"].update(dimensions=768),
        lambda d: d["sources"]["replicates"].update(recorded_utc="unknown"),
        lambda d: d["replicates"]["default"].pop(),
        lambda d: d["workflows"]["baseline"][0].update(rounds=0),
        lambda d: d["workflows"]["assessed"].reverse(),
        lambda d: d["security"]["combined"].update(nemo_checks=0),
    ):
        raw = json.loads(lab.RESOURCE.read_bytes())
        change(raw)
        with pytest.raises(ValidationError):
            lab.Evidence.model_validate_json(json.dumps(raw))


def test_absent_malformed_oversized_and_unreviewed_bytes(tmp_path):
    p = tmp_path / "input"
    assert lab.load(p) is None
    for payload in [b"{", b" " * 65537, lab.RESOURCE.read_bytes().replace(b"Apache-2.0", b"unreviewed")]:
        p.write_bytes(payload)
        assert lab.load(p) is None
    alias = tmp_path / "link"
    alias.symlink_to(lab.RESOURCE)
    assert lab.load(alias) is None


def test_corpus_metric_mapping_and_units():
    data = lab.load()
    assert len(lab.METRICS) == 14
    assert set(lab.Vector.model_fields) - {"engine", "n"} == set(lab.METRICS)
    for k, (_, unit, up) in lab.METRICS.items():
        assert unit == ("ms" if k.endswith("_ms") else {"peak_kib": "KiB", "disk_bytes": "bytes"}.get(k, "ratio"))
        assert up == (unit == "ratio")
    for n in lab.SIZES:
        rows = data.corpus(n)
        assert tuple(r.engine for r in rows) == lab.ENGINES
        assert all(r.n == n for r in rows)
    small, large = (data.corpus(n)[0] for n in lab.SIZES)
    assert small.recall == 1 and large.recall == 7/8 and large.precision == 7/24
    assert large.disk_bytes == 659620 and large.peak_kib == 118520
    assert (large.open_ms, large.build_ms, large.p50_ms, large.p95_ms, large.p99_ms) == pytest.approx(
        [1191.30776, 36.695777, 0.9878595, 1.25509225, 1.45454472])
    assert (large.restart_ms, large.restore_ms) == pytest.approx([1255.544483, 1268.696528])
    assert all(r.recall == 1 for runs in data.replicates.values() for r in runs)
    with pytest.raises(ValueError):
        data.corpus(256)


def test_exports_are_deterministic_historical_and_safe(monkeypatch):
    data = lab.load()
    monkeypatch.setenv("OPENAQ_API_KEY", "unused-fixture")
    current = "a" * 40
    doc, raw = lab.exports(data, current)
    assert (doc, raw) == lab.exports(data, current)
    obj = json.loads(doc)
    assert obj["historical"] and obj["application_revision"] == current
    assert obj["evidence"]["measured_revision"] == lab.MEASURED
    assert json.loads(lab.exports(data, "/tmp/unused-fixture")[0])["application_revision"] is None
    for forbidden in (b"/home/", b"/workspaces/", b"/tmp/", b"unused-fixture", b"homoglyph_", b"base64_", b"password"):
        assert forbidden not in (raw + doc).lower()
    rows = list(csv.DictReader(io.StringIO(raw.decode())))
    assert len(rows) == 18 and all(row["application_revision"] == current for row in rows)
    assert all(not val.startswith(("=", "+", "-", "@")) for row in rows for val in row.values())
    assert len([r for r in rows if r["run"] == "original"]) == 12
    assert all(not row["restore_ms"] for row in rows[12:])
    data.versions["secret"] = "unused-fixture"
    with pytest.raises(ValueError):
        lab.exports(data, current)


def test_evaluations_preserve_distinct_denominators_and_unrecorded_fields():
    data = lab.load()
    assert all(r.rounds is None and r.actual is None for r in data.workflows["baseline"])
    gap = data.workflows["assessed"][2]
    assert gap.actual == "insufficient_evidence" and gap.missing == 22 and gap.llm_calls == 0
    checks = data.security
    assert [checks[k].cases for k in lab.SECURITY] == [16, 25, 25, 36, 36]
    assert checks["before"].miss_rate == 22/24 and checks["after"].miss_rate == 0
    assert checks["combined"].nemo_checks == 15
    assert checks["original"].max_ms == pytest.approx(.932871999)
    assert data.embedding.rag[0] == "knowledge-weather"
    assert {edge[3] for edge in data.graph.links} == {"observed", "inferred", "hypothesis"}
    assert data.conflict.distinct_provenances == 2 and not data.conflict.agreement


def test_offline_read_only_tabs_and_selection(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    from citymind.dashboard.lab.view import TABS

    def unexpected(*args, **kwargs):
        raise AssertionError("Unexpected network or storage access")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(socket.socket, "connect", unexpected)
    monkeypatch.setattr("sqlite3.connect", unexpected)
    monkeypatch.setenv("CITYMIND_UI_REVISION", "a" * 40)
    app = AppTest.from_string("from citymind.dashboard.lab.view import render\nrender()", default_timeout=20).run()
    assert not app.exception and not app.error
    assert tuple(t.label for t in app.tabs) == TABS
    assert not app.button and not app.text_input and len(app.get("download_button")) == 2
    assert any("Historical evidence" in str(item.proto) for item in app.get("html"))
    assert len(app.dataframe[0].value) == 6 and app.dataframe[0].value.iloc[0].recall == .875
    app.selectbox(key="lab_size").select(32).run()
    assert not app.exception and app.dataframe[0].value.iloc[0].recall == 1
    for metric, (label, unit, up) in lab.METRICS.items():
        app.selectbox(key="lab_metric").select(metric).run()
        figure, = [el.proto.body for el in app.get("html") if el.proto.body.startswith('<figure class="lab-figure"')]
        assert not app.exception and f"{label} · 32 vectors" in figure and unit in figure
        assert ("Higher is better" if up else "Lower is better") in figure
        assert figure.count('class="lab-bar ') == len(lab.ENGINES)
    app.selectbox(key="lab_case").select(0).run()
    app.selectbox(key="lab_adr").select("Qdrant · Migration candidate").run()
    assert not app.exception and any("Qdrant" in t.value for t in app.subheader)
    assert not (tmp_path / "data").exists()


def test_unavailable_screen_disables_exports(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr("citymind.dashboard.lab.view.load", lambda: None)
    app = AppTest.from_string("from citymind.dashboard.lab.view import render\nrender()").run()
    assert not app.exception and "unavailable" in app.warning[0].value
    assert not app.tabs and not app.get("download_button")
