"""Private local archive of the allowlisted OpenAQ legacy cache and review receipts."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import sqlite3

from citymind.api.schemas import StoredMeasurement

DB = Path("data/workspace.db")


@contextmanager
def connection(write=False):
    if DB.is_symlink() or DB.parent.is_symlink():
        raise ValueError("Invalid archive")
    if write:
        try:
            DB.touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            pass
    info = DB.lstat()
    if (not DB.is_file() or info.st_nlink != 1 or info.st_uid != os.geteuid()
            or info.st_mode & 0o077):
        raise ValueError("Invalid archive")
    with closing(sqlite3.connect(DB.resolve().as_uri() + ("?mode=rw" if write else "?mode=ro"),
                                 uri=True, timeout=2)) as db, db:
        if write:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS pm25(utc TEXT PRIMARY KEY, value REAL NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS reviews(
                fingerprint TEXT, stage TEXT, recorded TEXT, request_id TEXT,
                PRIMARY KEY(fingerprint,stage))""")
        yield db


def ingest():
    from citymind.api.services.measurements import read_cache
    samples = read_cache(3000)
    if not samples:
        return dict(accepted=0, inserted=0)
    with connection(True) as db:
        for sample in samples:
            stamp = sample.measured_at.astimezone(timezone.utc).isoformat(timespec="microseconds")
            prior = db.execute("SELECT value FROM pm25 WHERE utc=?", (stamp,)).fetchone()
            if prior and prior[0] != sample.value:
                raise ValueError("Conflicting observation")
            db.execute("INSERT OR IGNORE INTO pm25 VALUES (?,?)", (stamp, sample.value))
        return dict(accepted=len(samples), inserted=db.total_changes)


def history(limit, diagnostics=None, sources=None):
    from citymind.api.services.measurements import read_cache
    rows = {}
    samples = read_cache(3000, diagnostics=diagnostics)
    if DB.exists() or DB.is_symlink():
        with connection() as db:
            db.execute("BEGIN")
            if sources is not None and db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='snapshot_source'").fetchone():
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='snapshot_attribution'").fetchone():
                    attribution = "LEFT JOIN snapshot_attribution a ON a.station_hash=s.station_hash"
                    name = "a.provider_name"
                else:
                    attribution, name = "", "NULL"
                for stamp, provider, license_id, lat, lon, acquired, label in db.execute(
                        f"""SELECT s.utc, s.provider, s.license, s.latitude, s.longitude, s.refreshed, {name}
                        FROM snapshot_source s JOIN pm25 p ON p.utc=s.utc {attribution}
                        WHERE s.unit='µg/m³' AND s.period='01:00:00' ORDER BY s.utc DESC LIMIT ?""", (limit,)):
                    sources[stamp] = dict(provider=provider, license=license_id, latitude=lat, longitude=lon,
                                          acquired=acquired, attribution=label, period="1h")
            for stamp, value in db.execute("SELECT utc,value FROM pm25 ORDER BY utc DESC LIMIT ?", (limit,)):
                sample = StoredMeasurement(measured_at=stamp, value=value)
                canonical = sample.measured_at.astimezone(timezone.utc).isoformat(timespec="microseconds")
                if stamp != canonical or not 1900 <= sample.measured_at.year <= 2200:
                    raise ValueError("Invalid archive timestamp")
                rows[sample.measured_at] = sample
            # Check older overlaps in the same snapshot, even outside the requested page.
            older = {s.measured_at.astimezone(timezone.utc).isoformat(timespec="microseconds"): s.value
                     for s in samples if s.measured_at not in rows}
            stamps = list(older)
            for offset in range(0, len(stamps), 500):
                batch = stamps[offset:offset + 500]
                query = "SELECT utc,value FROM pm25 WHERE utc IN (SELECT value FROM json_each(?))"
                for stamp, value in db.execute(query, (json.dumps(batch),)):
                    if older[stamp] != value:
                        raise ValueError("Conflicting observation")
    for sample in samples:
        if sample.measured_at in rows and rows[sample.measured_at].value != sample.value:
            raise ValueError("Conflicting observation")
        rows[sample.measured_at] = sample
    return [rows[k] for k in sorted(rows, reverse=True)[:limit]]


def review(fingerprint, stage=None, request_id=None):
    if not stage and not DB.exists() and not DB.is_symlink():
        return []
    with connection(bool(stage)) as db:
        rows = [dict(stage=s, recorded=t, request_id=r) for s, t, r in db.execute(
            "SELECT stage,recorded,request_id FROM reviews WHERE fingerprint=? ORDER BY rowid", (fingerprint,))]
        if stage:
            if [r["stage"] for r in rows] + [stage] not in (["reviewed"], ["reviewed", "acknowledged"]):
                raise ValueError("Invalid transition")
            now = datetime.now(timezone.utc).isoformat()
            db.execute("INSERT INTO reviews VALUES(?,?,?,?)", (fingerprint, stage, now, request_id))
            rows.append(dict(stage=stage, recorded=now, request_id=request_id))
        return rows
