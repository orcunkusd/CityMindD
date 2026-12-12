"""Private local archive of the allowlisted OpenAQ legacy cache and review receipts."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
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
    if not DB.is_file() or DB.stat().st_nlink != 1:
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


def history(limit, diagnostics=None):
    from citymind.api.services.measurements import read_cache
    rows = {}
    if DB.exists():
        with connection() as db:
            for stamp, value in db.execute("SELECT utc,value FROM pm25 ORDER BY utc DESC LIMIT ?", (limit,)):
                sample = StoredMeasurement(measured_at=stamp, value=value)
                rows[sample.measured_at] = sample
    for sample in read_cache(3000, diagnostics=diagnostics):
        if sample.measured_at in rows and rows[sample.measured_at].value != sample.value:
            raise ValueError("Conflicting observation")
        rows[sample.measured_at] = sample
    return [rows[k] for k in sorted(rows, reverse=True)[:limit]]


def review(fingerprint, stage=None, request_id=None):
    if not stage and not DB.exists():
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
