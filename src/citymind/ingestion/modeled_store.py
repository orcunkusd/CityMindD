"""Immutable SQLite evidence snapshots for modeled air quality."""

import json
import os
import sqlite3
import stat
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median

from citymind.ingestion.open_meteo import CITIES, HOUR, MAX_BYTES, POLLUTANTS, PROVIDER, parse_snapshot


def _manifest(snapshot):
    return json.dumps({key: value for key, value in snapshot.items() if key != "rows"},
                      ensure_ascii=True, sort_keys=True)


def check_database(path):
    path = Path(path).absolute()
    parent = path.parent.lstat()
    info = path.lstat()
    if (path.resolve() != path or not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid()
            or parent.st_mode & 0o077 or not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600):
        raise PermissionError("Private modeled database required")


def save_snapshot(path, city, raw, retrieved_at):
    snapshot = parse_snapshot(city, raw, retrieved_at)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_RDWR, 0o600)
    except FileExistsError:
        pass
    else:
        os.close(fd)
    check_database(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS modeled_snapshots (
                provider TEXT NOT NULL, city TEXT NOT NULL, digest TEXT NOT NULL,
                retrieved TEXT NOT NULL, body BLOB NOT NULL, manifest TEXT NOT NULL,
                PRIMARY KEY (provider, city, digest)
            )
        """)
        cursor = db.execute("""INSERT INTO modeled_snapshots VALUES (?, ?, ?, ?, ?, ?)
                      ON CONFLICT(provider, city, digest) DO NOTHING""",
                   (PROVIDER, city, snapshot["source_sha256"], snapshot["retrieved_at"], raw, _manifest(snapshot)))
    return cursor.rowcount == 1


def read_evidence(city, *, path=None, now=None):
    """Read one coherent revision, with no backfill across snapshots."""
    if city not in CITIES:
        raise ValueError("Unknown city")
    path = path or os.getenv("CITYMIND_MODELED_DB_PATH")
    if not path:
        return None
    check_database(path)
    with closing(sqlite3.connect(Path(path).absolute().as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute("""SELECT digest, retrieved,
                                CASE WHEN length(body) <= ? THEN body END,
                                CASE WHEN length(manifest) <= 8192 THEN manifest END
                            FROM modeled_snapshots WHERE provider=? AND city=?
                            ORDER BY retrieved DESC, digest DESC LIMIT 1""",
                         (MAX_BYTES, PROVIDER, city)).fetchone()
    if row is None:
        return None
    digest, retrieved, raw, manifest = row
    if not isinstance(raw, bytes) or not isinstance(manifest, str):
        raise ValueError("Invalid stored snapshot")
    snapshot = parse_snapshot(city, raw, datetime.fromisoformat(retrieved))
    if digest != snapshot["source_sha256"] or manifest != _manifest(snapshot):
        raise ValueError("Model evidence provenance mismatch")
    return summarize(snapshot, now=now)


def summarize(snapshot, *, now=None):
    now = now or datetime.now(UTC)
    retrieved = datetime.fromisoformat(snapshot["retrieved_at"])
    rows = [row for row in snapshot["rows"]
            if row["phase_at_retrieval"] == "completed" and datetime.fromisoformat(row["valid_at"]) + HOUR <= now]
    series = {}
    for key in POLLUTANTS:
        values = [row[key] for row in rows]
        if len(values) >= 24:
            previous = values[-24:-1]
            baseline = median(previous)
            deviation = median(abs(value - baseline) for value in previous)
            series[key] = dict(latest=values[-1], change_from_previous_hour=values[-1] - values[-2],
                               screening_signal=deviation > 0 and abs(values[-1] - baseline) > 6 * deviation)
    latest_end = datetime.fromisoformat(rows[-1]["valid_at"]) + HOUR if rows else None
    return {
        **snapshot, "rows": rows, "completed_hours": len(rows), "statistics": series,
        "fresh": bool(latest_end and timedelta(0) <= now - retrieved <= 6 * HOUR
                      and timedelta(0) <= now - latest_end <= 6 * HOUR),
        "interpretation": "Modeled estimates. Screening signals require human review. Model uncertainty is unquantified.",
    }


def advisory_context(evidence):
    """Bounded deterministic context for human review and downstream retrieval."""
    row = evidence["rows"][-1]
    return json.dumps({
        key: evidence[key] for key in ("city", "provider", "data_classification", "attribution",
                                       "rights_notice", "source_sha256", "retrieved_at", "units", "fresh", "interpretation")
    } | {"latest_completed_hour": row}, ensure_ascii=True, sort_keys=True)
