"""Reject pinned advisory data outside its publisher update window."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys


def verify(metadata, now):
    updated = datetime.fromisoformat(metadata["UpdatedAt"])
    next_update = datetime.fromisoformat(metadata["NextUpdate"])
    # The approved window ends at the start of the named UTC second.
    cutoff = next_update.replace(microsecond=0)
    if (type(metadata["Version"]) is not int or metadata["Version"] != 2
            or any(t.utcoffset() is None for t in (updated, next_update, now))
            or not updated <= now < cutoff):
        raise ValueError("Trivy database schema or update window is invalid")


if __name__ == "__main__":
    verify(json.loads(Path(sys.argv[1]).read_bytes()), datetime.now(timezone.utc))
