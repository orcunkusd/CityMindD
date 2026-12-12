"""Dashboard-ready local operational metrics."""

import json
from copy import deepcopy
from threading import Lock
from time import monotonic

from datetime import datetime, timezone
from pathlib import Path

from citymind.audit.storage import BACKUP_COUNT, DEFAULT_AUDIT_DIRECTORY
from citymind.observability.audit_reader import (
    read_audit_records,
)
from citymind.observability.metrics import (
    aggregate_metrics,
)


_snapshot_lock = Lock()
_snapshot = None


def _signature(directory):
    rows = []
    for index in range(BACKUP_COUNT + 1):
        path = directory / ("audit.jsonl" if not index else f"audit.jsonl.{index}")
        try:
            info = path.lstat()
        except FileNotFoundError:
            rows.append(None)
        else:
            rows.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
    return directory.absolute(), tuple(rows)


def get_operational_metrics(directory: Path = DEFAULT_AUDIT_DIRECTORY) -> dict:
    """Reuse only aggregate data while the bounded audit file set is unchanged."""
    global _snapshot
    directory = Path(directory)
    with _snapshot_lock:
        try:
            signature = _signature(directory)
        except OSError:
            return _aggregate(directory)
        now = monotonic()
        if _snapshot and _snapshot[0] == signature and now < _snapshot[1]:
            return deepcopy(_snapshot[2])
        result = _aggregate(directory)
        try:
            if signature == _signature(directory):
                _snapshot = (signature, now + 15, deepcopy(result))
        except OSError:
            _snapshot = None
        return result


def _aggregate(directory):
    source = read_audit_records(directory)

    report = aggregate_metrics(
        source.pop("records")
    )

    report["generated_at"] = (
        datetime.now(timezone.utc).isoformat()
    )

    report["data_quality"] = source

    report["scope"] = (
        "available_local_audit_history"
    )

    return report


def get_dashboard_metrics() -> dict:
    """Combine operational and historical quality metrics."""

    from citymind.observability.evaluation_metrics import (
        load_evaluation_metrics,
    )

    return {
        "schema_version": "1.0",
        "generated_at": (
            datetime.now(timezone.utc).isoformat()
        ),
        "environment": "local_development",
        "operational": get_operational_metrics(),
        "evaluation": load_evaluation_metrics(),
    }


def main() -> None:
    print(
        json.dumps(
            get_dashboard_metrics(),
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
