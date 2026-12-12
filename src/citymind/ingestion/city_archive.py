"""Read-only, separately pinned OpenAQ station archives. No municipal activation."""
from datetime import datetime, timedelta, UTC
import hashlib
import os
from pathlib import Path
import stat

from citymind.bounded_json import decode

REGIONS = {
    "Izmir": ("TR", "Europe/Istanbul", 38.2, 38.65, 26.85, 27.45),
    "Barcelona": ("ES", "Europe/Madrid", 41.30, 41.49, 2.04, 2.24),
    "Vienna": ("AT", "Europe/Vienna", 48.10, 48.33, 16.18, 16.58),
}


def normalize(document, now):
    """The operator pins reviewed raw responses, including station, license and timestamps."""
    from datetime import date
    from citymind.ingestion.snapshot import _parameter, _reading
    from citymind.ingestion.data_quality import parse_utc_datetime
    if set(document) != {"source", "stations"} or document["source"] != "OpenAQ v3":
        raise ValueError("Source mismatch")
    stations = document["stations"]
    if type(stations) is not list or not 1 <= len(stations) <= 6:
        raise ValueError("Invalid station count")
    rows, seen, sensors = [], set(), set()
    for entry in stations:
        if set(entry) != {"city", "location", "sensor", "license", "retrieved", "measurements"}:
            raise ValueError("Unexpected archive fields")
        city = entry["city"]
        country, zone, south, north, west, east = REGIONS[city]
        loc = entry["location"]
        sensor, station, license_id, provider = entry["sensor"], loc["id"], entry["license"], loc["provider"]["id"]
        lat, lon = loc["coordinates"]["latitude"], loc["coordinates"]["longitude"]
        if (any(type(i) is not int or not 1 <= i <= 10**9 for i in (sensor, station, license_id, provider))
                or sensor in sensors or station in seen or loc["country"]["code"] != country
                or loc["timezone"] != zone or loc["isMobile"] is not False
                or not south <= lat <= north or not west <= lon <= east):
            raise ValueError("Station mismatch")
        seen.add(station)
        sensors.add(sensor)
        instrument, = [s for s in loc["sensors"] if type(s["id"]) is int and s["id"] == sensor]
        _parameter(instrument)
        license_row, = [lic for lic in loc["licenses"] if type(lic["id"]) is int and lic["id"] == license_id]
        retrieved = parse_utc_datetime(entry["retrieved"])
        batch = entry["measurements"]
        if retrieved > now or type(batch) is not list or not 1 <= len(batch) <= 1440:
            raise ValueError("Invalid archive window")
        unique = set()
        for item in batch:
            stamp, value = _reading(item, retrieved - timedelta(days=366), retrieved)
            end = datetime.fromisoformat(stamp)
            if (stamp in unique or end.minute or end.second or end.microsecond
                    or (end - timedelta(hours=1)).date() < date.fromisoformat(license_row["dateFrom"])
                    or license_row["dateTo"] is not None and end.date() >= date.fromisoformat(license_row["dateTo"])):
                raise ValueError("Duplicate, off-grid or unlicensed period")
            unique.add(stamp)
            rows.append(dict(city=city, station=str(station), latitude=lat, longitude=lon, pollutant="PM2.5",
                             unit="µg/m³", measured_at=stamp, value=value, source="OpenAQ",
                             period="1h", license=license_id, provider=provider, sensor=sensor,
                             retrieved=retrieved.isoformat()))
    return rows


def load():
    digest = os.getenv("CITYMIND_APPROVED_CITY_ARCHIVE_SHA256")
    if not digest:
        return []
    if os.getenv("CITYMIND_OFFLINE_DEMO") == "1":
        raise PermissionError("Demo access denied")
    path = Path("data/raw/approved-city-archive.json")
    if path.parent.is_symlink() or path.parent.parent.is_symlink():
        raise ValueError("Unexpected directory")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1 or info.st_mode & 0o077):
            raise ValueError("Unsafe archive")
        limit = 8 * 1024**2
        raw = stream.read(limit + 1)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Unapproved archive")
    return normalize(decode(raw, limit=limit), datetime.now(UTC))
