"""Strict JSON for untrusted API bodies and stored configuration."""
import json
import math


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def decode(raw: bytes, *, limit=16384, depth=16):
    if type(raw) is not bytes or len(raw) > limit:
        raise ValueError("Invalid JSON buffer")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except RecursionError as exc:
        raise ValueError("Too deeply nested") from exc
    pending = [(value, 0)]
    while pending:
        item, level = pending.pop()
        if level > depth:
            raise ValueError("Too deeply nested")
        if isinstance(item, (list, dict)):
            pending.extend((child, level + 1) for child in item)
            if isinstance(item, dict):
                pending.extend((child, level + 1) for child in item.values())
        elif isinstance(item, float) and not math.isfinite(item):
            raise ValueError("Non-finite number")
        elif isinstance(item, str):
            item.encode("utf-8")
    return value
