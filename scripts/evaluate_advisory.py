"""Replay against either revision using a disposable synthetic source and real MCP."""
import asyncio
from contextlib import chdir
from datetime import datetime, timedelta, UTC
import json
import os
from pathlib import Path
import tempfile
from uuid import uuid4

from citymind.agents.profiles import run
from citymind.api.schemas import PM25Measurement
from citymind.api.services import advisories
from citymind.ingestion import snapshot


def seed(now, values):
    parameter = dict(name="pm25", units="µg/m³")
    station = dict(id=2946, country=dict(code="TR"), timezone="Europe/Istanbul", isMobile=False,
                   coordinates=dict(latitude=38.4, longitude=27.1), provider=dict(id=7),
                   sensors=[dict(id=2078778, parameter=parameter)],
                   licenses=[dict(id=8, dateFrom="2020-01-01", dateTo=None)])
    def get(path, window):
        if path == snapshot.LOCATION:
            return json.dumps(dict(results=[station])).encode()
        batch = []
        for i, value in enumerate(values):
            if value is None:
                continue
            end = now - timedelta(hours=i)
            if end < window.start:
                continue
            batch.append(dict(parameter=parameter, value=value, coverage=dict(percentComplete=100),
                              period=dict(datetimeTo=dict(utc=end.isoformat()), interval="01:00:00",
                                          datetimeFrom=dict(utc=(end-timedelta(hours=1)).isoformat()))))
        return json.dumps(dict(meta=dict(found=len(batch), limit=50, page=1), results=batch)).encode()
    return snapshot.collect(snapshot.Approval(7, 8), get, now)


def main(lab):
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    cases = [
        ("rising", [12., 10., 9.], 0, "continue_monitoring"),
        ("falling", [45.+i for i in range(24)], 0, "review_anomaly"),
        ("insufficient_evidence", [43., None, 12.], 0, "review_anomaly"),
        ("unchanged", [12.]*3, 48, "historical_only"),
    ]
    os.environ.pop("CITYMIND_CHROMA_PATH", None)
    if os.getenv("CITYMIND_E5_DIR"):
        os.environ["CITYMIND_CURATED_INDEX"] = str(Path(lab) / "curated")
        from citymind.agents.assessment import embedding_provider
        from citymind.knowledge.indexer import index_knowledge_base
        index_knowledge_base(embedding_provider(os.environ["CITYMIND_E5_DIR"]), os.environ["CITYMIND_CURATED_INDEX"])
    for expected, values, age, outcome in cases:
        with tempfile.TemporaryDirectory() as work:
            with chdir(work):
                Path("data").mkdir()
                end = now - timedelta(hours=age)
                seed(end, values)
                sample = PM25Measurement(value=values[0], measured_at=end)
                result = asyncio.run(run("mcp", sample))
                receipt = advisories.record("mcp", sample, result, uuid4(), advisories.provenance(sample))
                assert result["tool_status"] == "validated" and receipt["outcome"] == outcome
                assert not receipt["external_action"] and receipt["review_required"]
                assert advisories.summaries() == [receipt]
                assessment = receipt.get("assessment", {})
                print(json.dumps(dict(expected=expected, actual=assessment.get("trend"),
                                      rounds=assessment.get("rounds"), missing=assessment.get("missing_hours"),
                                      outcome=outcome, **result["execution"])), flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as lab:
        main(lab)
