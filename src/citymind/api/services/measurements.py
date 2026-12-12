"""Bounded local OpenAQ measurement reader."""

import json
from datetime import timezone
from heapq import nlargest
import os
import stat

from pathlib import Path

from citymind.api.schemas import StoredMeasurement


RAW_DIRECTORY = Path("data/raw")

MAX_FILES = 30
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_RECORDS_PER_FILE = 100


def list_measurements(
    limit: int = 20,
    directory: Path = RAW_DIRECTORY,
) -> list[StoredMeasurement]:

    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Invalid measurement limit")

    if directory == RAW_DIRECTORY:
        from citymind.api.services.archive import history
        return history(limit)
    return read_cache(limit, directory)


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Ambiguous cache record")
        result[key] = value
    return result


def read_cache(limit, directory=RAW_DIRECTORY, diagnostics=None):
    info = diagnostics if diagnostics is not None else {}
    info.update(files=0, usable_files=0, examined=0, validated=0, unique=0, truncated=False)
    if directory.parent.is_symlink() or directory.is_symlink() or not directory.is_dir():
        return []

    candidates = []
    for index, path in enumerate(directory.iterdir()):
        if index >= 5000:
            raise ValueError("Cache directory limit exceeded")
        if path.match("openaq_pm25_*.json"):
            candidates.append(path)
    files = nlargest(MAX_FILES, candidates)

    info.update(files=len(files), truncated=len(candidates) > MAX_FILES)
    records = {}

    for path in files:
        try:
            if path.is_symlink() or not path.is_file():
                continue

            with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
                info_stat = os.fstat(stream.fileno())
                if not stat.S_ISREG(info_stat.st_mode) or info_stat.st_nlink != 1:
                    continue
                content = stream.read(MAX_FILE_BYTES + 1)

            if len(content) > MAX_FILE_BYTES:
                continue

            document = json.loads(content, object_pairs_hook=_unique_fields)

            if not isinstance(document, dict):
                continue

            if (
                document.get("source") != "OpenAQ"
                or document.get("station_id") != 2946
                or document.get("sensor_id") != 2078778
                or document.get("pollutant") != "pm25"
                or document.get("unit") != "µg/m³"
            ):
                continue

            data = document.get("data")

            if not isinstance(data, dict):
                continue

            results = data.get("results")

            if not isinstance(results, list):
                continue

            info["usable_files"] += 1
            info["truncated"] |= len(results) > MAX_RECORDS_PER_FILE
            for item in results[:MAX_RECORDS_PER_FILE]:
                info["examined"] += 1
                try:
                    param = item.get("parameter", {})
                    if (not isinstance(param, dict) or param.get("name", "pm25") != "pm25"
                            or param.get("units", "µg/m³") != "µg/m³"
                            or not isinstance(item["period"]["datetimeTo"]["utc"], str)):
                        continue
                    measurement = StoredMeasurement(
                        value=item["value"],
                        measured_at=item["period"][
                            "datetimeTo"
                        ]["utc"],
                    )

                    utc = measurement.measured_at.astimezone(timezone.utc)
                    if not 1900 <= utc.year <= 2200:
                        continue
                    key = (
                        measurement.measured_at,
                        measurement.value,
                    )

                    info["validated"] += 1
                    records[key] = measurement

                except (OverflowError, AttributeError, KeyError, TypeError, ValueError):
                    continue

        except (OSError, RecursionError, ValueError, TypeError):
            continue

    info["unique"] = len(records)
    return sorted(
        records.values(),
        key=lambda item: item.measured_at,
        reverse=True,
    )[:limit]
