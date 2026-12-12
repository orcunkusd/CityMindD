"""Single-profile, bounded OpenAQ v3 ingestion. Never starts on import."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, UTC
import hashlib
import os
import sqlite3
from time import sleep

from citymind.api.schemas import StoredMeasurement
from citymind.api.services import archive
from citymind.bounded_json import decode
from citymind.ingestion.data_quality import parse_utc_datetime
from citymind.network.client import SecureHTTPClient
from citymind.network.openaq_window import LOCATION, READINGS, Window


@dataclass(frozen=True)
class Approval:
    provider: int
    license_id: int
    hours: int = 24
    cycles: int = 1
    coordinates: tuple[float, float] | None = None

    def __post_init__(self):
        for value, maximum in ((self.hours, 168), (self.cycles, 4), (self.provider, 10**9),
                               (self.license_id, 10**9)):
            if type(value) is not int or not 1 <= value <= maximum:
                raise ValueError("Invalid snapshot configuration")
        if self.coordinates is not None:
            lat, lon = self.coordinates
            if not (38.2 <= lat <= 38.65 and 26.85 <= lon <= 27.45):
                raise ValueError("Unapproved coordinates")


def _parameter(item):
    param = item["parameter"]
    if param["name"] != "pm25" or param["units"] != "µg/m³":
        raise ValueError("Incompatible parameter")


def _station(payload, approval, start, end):
    station, = payload["results"]
    coords = station["coordinates"]
    lat, lon = coords["latitude"], coords["longitude"]
    if (type(station["id"]) is not int or station["id"] != 2946 or station["country"]["code"] != "TR"
            or station["timezone"] != "Europe/Istanbul" or station["isMobile"] is not False
            or type(station["provider"]["id"]) is not int or station["provider"]["id"] != approval.provider
            or approval.coordinates is not None and (lat, lon) != approval.coordinates
            or not 38.2 <= lat <= 38.65 or not 26.85 <= lon <= 27.45):
        raise ValueError("Unverified location")
    sensor, = [s for s in station["sensors"] if type(s["id"]) is int and s["id"] == 2078778]
    _parameter(sensor)
    license_row, = [item for item in station["licenses"]
                    if type(item["id"]) is int and item["id"] == approval.license_id]
    if (date.fromisoformat(license_row["dateFrom"]) > start.date()
            or license_row["dateTo"] is not None and end.date() >= date.fromisoformat(license_row["dateTo"])):
        raise ValueError("License window unverified")
    return lat, lon


def _reading(item, start, end):
    _parameter(item)
    period = item["period"]
    stop = parse_utc_datetime(period["datetimeTo"]["utc"])
    begin = parse_utc_datetime(period["datetimeFrom"]["utc"])
    coverage = item["coverage"]
    if not isinstance(coverage, dict) or coverage.get("percentComplete") != 100:
        raise ValueError("Incomplete observation")
    if "expectedCount" in coverage or "observedCount" in coverage:
        expected, observed = coverage.get("expectedCount"), coverage.get("observedCount")
        if type(expected) is not int or type(observed) is not int or not expected == observed > 0:
            raise ValueError("Inconsistent coverage")
    if (period["interval"] != "01:00:00" or stop - begin != timedelta(hours=1)
            or stop.minute or stop.second or stop.microsecond or not start <= stop <= end or item.get("coordinates") is not None
            or item.get("flagInfo", {}).get("hasFlags", False) is not False
            or coverage.get("percentCoverage", 100) != 100):
        raise ValueError("Invalid coverage or period")
    sample = StoredMeasurement(measured_at=stop, value=item["value"])
    return stop.isoformat(timespec="microseconds"), sample.value


def status():
    if not archive.DB.exists():
        return {}
    with archive.connection() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='snapshot_runs'").fetchone():
            return {}
        row = db.execute("""SELECT refreshed,accepted,inserted,pages,latest
                            FROM snapshot_runs ORDER BY rowid DESC LIMIT 1""").fetchone()
        return dict(zip(("refreshed", "accepted", "inserted", "pages", "latest"), row)) if row else {}


def collect(approval, get, now):
    if now.tzinfo is not UTC:
        raise ValueError("UTC clock required")
    end = now.replace(minute=0, second=0, microsecond=0) if approval.coordinates is not None else now
    start = end - timedelta(hours=approval.hours)
    latest = status().get("latest")
    if latest:
        watermark = parse_utc_datetime(latest)
        if watermark > now:
            raise ValueError("Clock rollback")
        start = max(start, watermark - timedelta(hours=2))
    raw = get(LOCATION, Window(start, end))
    metadata = decode(raw, limit=131072)
    lat, lon = _station(metadata, approval, start, end)
    station = metadata["results"][0]
    provider_name = station["provider"].get("name")
    if approval.coordinates is not None and (
            type(provider_name) is not str or not provider_name.strip()
            or len(provider_name) > 160 or not provider_name.isprintable()):
        raise ValueError("Missing attribution")
    station_hash = hashlib.sha256(raw).hexdigest()
    rows = {}
    total = None
    for page in range(1, 5):
        raw = get(READINGS, Window(start, end, page))
        payload = decode(raw, limit=131072)
        meta, batch = payload["meta"], payload["results"]
        found = meta["found"]
        if (type(found) is not int or not 0 <= found <= 200 or total not in (None, found)
                or type(meta["page"]) is not int or meta["page"] != page or type(meta["limit"]) is not int or meta["limit"] != 50
                or type(batch) is not list or len(batch) != min(50, found - len(rows))):
            raise ValueError("Incomplete pagination")
        total = found
        digest = hashlib.sha256(raw).hexdigest()
        for item in batch:
            if approval.coordinates is not None and item.get("flagInfo", {}).get("hasFlags") is not False:
                raise ValueError("Missing or adverse quality flag")
            stamp, value = _reading(item, start, end)
            if stamp in rows:
                raise ValueError("Repeated timestamp in response")
            rows[stamp] = value, digest
        if len(rows) == total:
            break
    if approval.coordinates is not None:
        # A reading ending at the lower bound belongs to the preceding window.
        rows.pop(start.isoformat(timespec="microseconds"), None)
    if not rows:
        raise ValueError("Missing observations")
    from citymind.api.services.measurements import read_cache
    for sample in read_cache(3000):
        stamp = sample.measured_at.astimezone(UTC).isoformat(timespec="microseconds")
        if stamp in rows and rows[stamp][0] != sample.value:
            raise ValueError("Conflicting local cache")
    with archive.connection(True) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS snapshot_source(
            utc TEXT PRIMARY KEY, provider INTEGER, license INTEGER, latitude REAL, longitude REAL,
            unit TEXT, period TEXT, station_hash TEXT, page_hash TEXT, refreshed TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS snapshot_runs(
            refreshed TEXT, accepted INTEGER, inserted INTEGER, pages INTEGER, latest TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS snapshot_attribution(
            station_hash TEXT PRIMARY KEY, provider_name TEXT NOT NULL)""")
        inserted = 0
        for stamp, (value, digest) in rows.items():
            previous = db.execute("SELECT value FROM pm25 WHERE utc=?", (stamp,)).fetchone()
            if previous and previous[0] != value:
                raise ValueError("Conflicting observation")
            source = (approval.provider, approval.license_id, lat, lon, "µg/m³", "01:00:00")
            prior = db.execute("""SELECT provider,license,latitude,longitude,unit,period
                                  FROM snapshot_source WHERE utc=?""", (stamp,)).fetchone()
            if prior and prior != source:
                raise ValueError("Conflicting provenance")
            inserted += db.execute("INSERT OR IGNORE INTO pm25 VALUES (?,?)", (stamp, value)).rowcount
            added = db.execute("INSERT OR IGNORE INTO snapshot_source VALUES (?,?,?,?,?,?,?,?,?,?)",
                               (stamp, *source, station_hash, digest, now.isoformat())).rowcount
            if added and approval.coordinates is not None:
                db.execute("INSERT OR IGNORE INTO snapshot_attribution VALUES(?,?)", (station_hash, provider_name))
        latest = db.execute("SELECT max(utc) FROM snapshot_source").fetchone()[0]
        db.execute("INSERT INTO snapshot_runs VALUES (?,?,?,?,?)",
                   (now.isoformat(), len(rows), inserted, page, latest))
        db.execute("DELETE FROM snapshot_runs WHERE rowid NOT IN "
                   "(SELECT rowid FROM snapshot_runs ORDER BY rowid DESC LIMIT 128)")
    return dict(accepted=len(rows), inserted=inserted, pages=page)


def worker_status():
    """Last persisted attempt only. Never infer provider availability between requests."""
    if not archive.DB.exists():
        return {}
    with archive.connection() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='snapshot_worker'").fetchone():
            return {}
        row = db.execute("SELECT attempted, outcome FROM snapshot_worker WHERE id=1").fetchone()
        if not row or row[1] not in ("started", "committed", "stopped_on_error"):
            return {}
        return dict(attempted=parse_utc_datetime(row[0]).isoformat(), outcome=row[1])


def _mark(when, outcome):
    with archive.connection(True) as db:
        db.execute("CREATE TABLE IF NOT EXISTS snapshot_worker(id INTEGER PRIMARY KEY, attempted TEXT, outcome TEXT)")
        db.execute("INSERT OR REPLACE INTO snapshot_worker VALUES(1,?,?)", (when.isoformat(), outcome))


def refresh_once(approval, get, now):
    last = worker_status()
    if last:
        elapsed = (now - parse_utc_datetime(last["attempted"])).total_seconds()
        if elapsed < 3600:
            raise PermissionError("Hourly refresh interval has not elapsed")
    _mark(now, "started")
    try:
        result = collect(approval, get, now)
    except Exception:
        _mark(now, "stopped_on_error")
        raise
    _mark(now, "committed")
    return result


def run():
    env = os.environ
    profile = env.get("CITYMIND_OPENAQ_PROFILE")
    if (profile not in ("approved-free-izmir-hourly", "approved-free-izmir-refresh")
            or env.get("CITYMIND_OFFLINE_DEMO") == "1"):
        raise PermissionError("Inactive provider profile")
    key = env.get("OPENAQ_API_KEY", "")
    if not key or len(key) > 256 or not key.isascii() or not key.isprintable() or " " in key:
        raise PermissionError("Missing or invalid provider credential")
    approval = Approval(int(env["CITYMIND_OPENAQ_PROVIDER"]), int(env["CITYMIND_OPENAQ_LICENSE"]),
                        int(env.get("CITYMIND_OPENAQ_HOURS", "24")), int(env.get("CITYMIND_OPENAQ_CYCLES", "1")),
                        (float(env["CITYMIND_OPENAQ_LATITUDE"]), float(env["CITYMIND_OPENAQ_LONGITUDE"])))
    initial = profile == "approved-free-izmir-hourly"
    if approval.hours != 24 or initial and approval.cycles != 1:
        raise PermissionError("Unapproved acquisition scope")
    import fcntl
    # Serialize worker invocations without taking an SQLite write lock across HTTP.
    archive.DB.parent.mkdir(mode=0o700, exist_ok=True)
    with archive.connection(True):
        pass
    with archive.DB.open("rb") as lock, SecureHTTPClient("openaq", timeout=12) as client:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if initial:
            if worker_status() or status():
                raise PermissionError("Initial cycle already attempted")
        else:
            if worker_status().get("outcome") != "committed" or not status():
                raise PermissionError("Review initial acquisition or failed refresh first")
            with archive.connection() as db:
                prior = db.execute("SELECT provider,license,latitude,longitude FROM snapshot_source "
                                   "ORDER BY utc DESC LIMIT 1").fetchone()
                if prior != (approval.provider, approval.license_id, *approval.coordinates):
                    raise PermissionError("Changed source")
        def get(path, window):
            return client.get("https://api.openaq.org" + path, params=window,
                              headers={"X-API-Key": key}).content

        for cycle in range(approval.cycles):
            if cycle:
                sleep(3600)
            print(refresh_once(approval, get, datetime.now(UTC)), flush=True)


if __name__ == "__main__":
    try:
        run()
    except (RuntimeError, ValueError, TypeError, LookupError, OSError, sqlite3.Error, OverflowError, AttributeError):
        raise SystemExit("OpenAQ refresh stopped. Verify authorization, source health and archive integrity.") from None
