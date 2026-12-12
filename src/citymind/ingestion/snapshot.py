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

    def __post_init__(self):
        for value, maximum in ((self.hours, 168), (self.cycles, 4), (self.provider, 10**9),
                               (self.license_id, 10**9)):
            if type(value) is not int or not 1 <= value <= maximum:
                raise ValueError("Invalid snapshot configuration")


def _parameter(item):
    param = item["parameter"]
    if param["name"] != "pm25" or param["units"] != "µg/m³":
        raise ValueError("Incompatible parameter")


def _station(payload, approval, start, end):
    station, = payload["results"]
    coords = station["coordinates"]
    lat, lon = coords["latitude"], coords["longitude"]
    if (station["id"] != 2946 or station["country"]["code"] != "TR"
            or station["timezone"] != "Europe/Istanbul" or station["isMobile"] is not False
            or type(station["provider"]["id"]) is not int or station["provider"]["id"] != approval.provider
            or not 38.2 <= lat <= 38.65 or not 26.85 <= lon <= 27.45):
        raise ValueError("Unverified location")
    sensor, = [s for s in station["sensors"] if s["id"] == 2078778]
    _parameter(sensor)
    if not any(type(item["id"]) is int and item["id"] == approval.license_id
               and date.fromisoformat(item["dateFrom"]) <= start.date()
               and (item["dateTo"] is None or end.date() < date.fromisoformat(item["dateTo"]))
               for item in station["licenses"]):
        raise ValueError("License window unverified")
    return lat, lon


def _reading(item, start, end):
    _parameter(item)
    period = item["period"]
    stop = parse_utc_datetime(period["datetimeTo"]["utc"])
    begin = parse_utc_datetime(period["datetimeFrom"]["utc"])
    if (period["interval"] != "01:00:00" or stop - begin != timedelta(hours=1)
            or not start <= stop <= end or item.get("coordinates") is not None
            or item.get("flagInfo", {}).get("hasFlags", False) is not False
            or item["coverage"]["percentComplete"] != 100):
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
    start = now - timedelta(hours=approval.hours)
    latest = status().get("latest")
    if latest:
        watermark = parse_utc_datetime(latest)
        if watermark > now:
            raise ValueError("Clock rollback")
        start = max(start, watermark - timedelta(hours=2))
    raw = get(LOCATION, Window(start, now))
    lat, lon = _station(decode(raw, limit=131072), approval, start, now)
    station_hash = hashlib.sha256(raw).hexdigest()
    rows = {}
    total = None
    for page in range(1, 5):
        raw = get(READINGS, Window(start, now, page))
        payload = decode(raw, limit=131072)
        meta, batch = payload["meta"], payload["results"]
        found = meta["found"]
        if (type(found) is not int or not 0 <= found <= 200 or total not in (None, found)
                or type(meta["page"]) is not int or meta["page"] != page or meta["limit"] != 50
                or type(batch) is not list or len(batch) != min(50, found - len(rows))):
            raise ValueError("Incomplete pagination")
        total = found
        digest = hashlib.sha256(raw).hexdigest()
        for item in batch:
            stamp, value = _reading(item, start, now)
            if stamp in rows:
                raise ValueError("Repeated timestamp in response")
            rows[stamp] = value, digest
        if len(rows) == total:
            break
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
            db.execute("INSERT OR IGNORE INTO snapshot_source VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (stamp, *source, station_hash, digest, now.isoformat()))
        latest = db.execute("SELECT max(utc) FROM snapshot_source").fetchone()[0]
        db.execute("INSERT INTO snapshot_runs VALUES (?,?,?,?,?)",
                   (now.isoformat(), len(rows), inserted, page, latest))
        db.execute("DELETE FROM snapshot_runs WHERE rowid NOT IN "
                   "(SELECT rowid FROM snapshot_runs ORDER BY rowid DESC LIMIT 128)")
    return dict(accepted=len(rows), inserted=inserted, pages=page)


def run():
    env = os.environ
    if (env.get("CITYMIND_OPENAQ_PROFILE") != "approved-free-izmir-hourly"
            or env.get("CITYMIND_OFFLINE_DEMO") == "1"):
        raise PermissionError("Inactive provider profile")
    key = env.get("OPENAQ_API_KEY", "")
    if not key or len(key) > 256 or not key.isascii() or not key.isprintable() or " " in key:
        raise PermissionError("Missing or invalid provider credential")
    approval = Approval(int(env["CITYMIND_OPENAQ_PROVIDER"]), int(env["CITYMIND_OPENAQ_LICENSE"]),
                        int(env.get("CITYMIND_OPENAQ_HOURS", "24")), int(env.get("CITYMIND_OPENAQ_CYCLES", "1")))
    with SecureHTTPClient("openaq", timeout=12) as client:
        def get(path, window):
            return client.get("https://api.openaq.org" + path, params=window,
                              headers={"X-API-Key": key}).content

        for cycle in range(approval.cycles):
            if cycle:
                sleep(3600)
            print(collect(approval, get, datetime.now(UTC)))


if __name__ == "__main__":
    try:
        run()
    except (RuntimeError, ValueError, TypeError, LookupError, OSError, sqlite3.Error, OverflowError, AttributeError):
        raise SystemExit("OpenAQ refresh stopped. Verify authorization, source health and archive integrity.") from None
