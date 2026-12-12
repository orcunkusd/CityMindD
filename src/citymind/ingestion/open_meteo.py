"""Bounded Open-Meteo modeled air quality ingestion."""

import hashlib
import json
import math
from time import monotonic
from datetime import UTC, datetime, timedelta
from types import MappingProxyType

import httpx

ENDPOINT = "https://air-quality-api.open-meteo.com/v1/air-quality"
CITIES = MappingProxyType({
    "izmir": (38.4237, 27.1428),
    "barcelona": (41.3851, 2.1734),
    "vienna": (48.2082, 16.3738),
})
PROVIDER = "open-meteo"
ATTRIBUTION = (
    "Open-Meteo https://open-meteo.com/en/docs/air-quality-api · EU Copernicus Atmosphere Monitoring "
    "Service (CAMS) · CAMS European air quality ENSEMBLE providers. Auto domain candidates: "
    "European forecast https://doi.org/10.24381/a4005cee, global forecast https://doi.org/10.24381/04a0b097, "
    "European reanalysis https://doi.org/10.24381/7cc0465a. Individual contributors unknown."
)
NOTICE = (
    "CityMind selects completed hours, rounds displayed values and computes changes and screening signals. "
    "Neither the European Commission nor ECMWF is responsible for any use of this information. "
    "Open-Meteo https://open-meteo.com/en/licence · CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ "
    "· CAMS https://apps.ecmwf.int/datasets/licences/cams/"
)
POLLUTANTS = ("pm2_5", "pm10")
UNIT = "μg/m³"
MAX_BYTES = 64 * 1024
HOUR = timedelta(hours=1)
QUERY = {"hourly": ",".join(POLLUTANTS), "past_days": 3, "forecast_days": 1, "timezone": "GMT"}


class ModelDataError(ValueError):
    """Safe error without provider-controlled text."""


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ModelDataError("Duplicate JSON field")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ModelDataError("Non-finite JSON number")


def _number(value, low, high):
    return type(value) in (float, int) and low <= value <= high and math.isfinite(value)


def parse_snapshot(city, raw, retrieved_at):
    if city not in CITIES or retrieved_at.utcoffset() != timedelta(0):
        raise ModelDataError("Unknown city or non-UTC retrieval time")
    if len(raw) > MAX_BYTES:
        raise ModelDataError("Response exceeds size limit")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                          parse_constant=_reject_constant)
        latitude, longitude = data["latitude"], data["longitude"]
        requested_lat, requested_lon = CITIES[city]
        if (not _number(latitude, -90, 90) or not _number(longitude, -180, 180)
                or abs(latitude - requested_lat) > 0.5 or abs(longitude - requested_lon) > 0.5):
            raise ModelDataError("Returned grid coordinates outside city tolerance")
        if type(data["utc_offset_seconds"]) is not int or data["utc_offset_seconds"] != 0:
            raise ModelDataError("Expected UTC offset zero")
        if data["timezone"] not in ("GMT", "UTC", "Etc/GMT", "Etc/UTC"):
            raise ModelDataError("Expected UTC timezone")
        units = data["hourly_units"]
        if units["time"] != "iso8601" or any(units[key] != UNIT for key in POLLUTANTS):
            raise ModelDataError("Unexpected hourly units")
        hourly = data["hourly"]
        arrays = (hourly["time"], *(hourly[key] for key in POLLUTANTS))
        if any(type(array) is not list or len(array) != 96 for array in arrays):
            raise ModelDataError("Expected 96 entries in each hourly array")
        first = retrieved_at.replace(hour=0, minute=0, second=0, microsecond=0) - 72 * HOUR
        rows = []
        for index, (stamp, fine, coarse) in enumerate(zip(*arrays, strict=True)):
            valid = first + index * HOUR
            if stamp != valid.strftime("%Y-%m-%dT%H:%M"):
                raise ModelDataError("Invalid hourly cadence or historical coverage")
            if not all(_number(value, 0, 100000) for value in (fine, coarse)):
                raise ModelDataError("Invalid concentration")
            phase = "completed" if valid + HOUR <= retrieved_at else "future" if valid > retrieved_at else "current"
            rows.append(dict(valid_at=valid.isoformat(), phase_at_retrieval=phase, pm2_5=fine, pm10=coarse))
    except ModelDataError:
        raise
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise ModelDataError("Invalid Open-Meteo response") from None
    years = str(first.year) if first.year == retrieved_at.year else f"{first.year}–{retrieved_at.year}"
    notice = f"Contains modified Copernicus Atmosphere Monitoring Service Information {years}. {NOTICE}"
    return dict(
        city=city, provider=PROVIDER, data_classification="modeled", attribution=ATTRIBUTION,
        rights_notice=notice,
        source_url=ENDPOINT, query=QUERY.copy(), units={key: UNIT for key in POLLUTANTS},
        requested_coordinates=dict(latitude=requested_lat, longitude=requested_lon),
        grid_coordinates=dict(latitude=latitude, longitude=longitude),
        retrieved_at=retrieved_at.isoformat(), source_sha256=hashlib.sha256(raw).hexdigest(),
        model_initialization=None, forecast_issued_at=None, rows=rows,
    )


def fetch_snapshot(city, *, transport=None):
    """Perform one request, with no redirects, retries, or environment proxies."""
    if city not in CITIES:
        raise ModelDataError("Unknown city")
    latitude, longitude = CITIES[city]
    deadline = monotonic() + 15
    try:
        with httpx.Client(transport=transport, timeout=httpx.Timeout(5), follow_redirects=False,
                          trust_env=False, headers={"Accept": "application/json",
                                                    "Accept-Encoding": "identity"}) as client:
            with client.stream("GET", ENDPOINT, params={**QUERY, "latitude": latitude,
                                                        "longitude": longitude}) as response:
                if response.status_code == 429:
                    raise ModelDataError("Open-Meteo rate limited the attempt")
                if response.status_code != 200:
                    raise ModelDataError("Open-Meteo request failed")
                if response.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
                    raise ModelDataError("Expected JSON response")
                if response.headers.get("content-encoding", "identity") != "identity":
                    raise ModelDataError("Unexpected content encoding")
                length = response.headers.get("content-length")
                if length is not None and (len(length) > 8 or not length.isdecimal() or int(length) > MAX_BYTES):
                    raise ModelDataError("Invalid response size")
                raw = bytearray()
                for chunk in response.iter_raw():
                    if monotonic() >= deadline:
                        raise ModelDataError("Open-Meteo response timed out")
                    if len(chunk) > MAX_BYTES - len(raw):
                        raise ModelDataError("Response exceeds size limit")
                    raw.extend(chunk)
                if length is not None and len(raw) != int(length):
                    raise ModelDataError("Incomplete response")
    except httpx.RequestError:
        raise ModelDataError("Open-Meteo transport failed") from None
    snapshot = parse_snapshot(city, bytes(raw), datetime.now(UTC))
    return snapshot, bytes(raw)
