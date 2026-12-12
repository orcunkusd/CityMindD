"""Bounded current-process stage timings. Only typed fields cross this boundary."""
from collections import deque
from contextlib import contextmanager
from threading import Lock
from time import monotonic_ns, time
from uuid import UUID

from citymind.observability.request import active_request_id
from citymind.runtime.context import active_runtime

_STAGES = frozenset({"plan evidence", "time window", "verify evidence", "summarize evidence",
                     "validate sample", "assemble graph", "graph execution", "MCP quality",
                     "semantic retrieval", "numeric retrieval", "model and schema",
                     "policy and recommendation", "store advisory", "cache import"})
_recent = deque(maxlen=512)
_lock = Lock()


def _id(value):
    return str(UUID(value)) if value is not None else None


@contextmanager
def stage(name):
    if name not in _STAGES:
        raise ValueError("Invalid stage")
    start = monotonic_ns()
    ctx = active_runtime.get()
    request = _id(active_request_id.get())
    trace = _id(ctx.correlation_id if ctx else None)
    status = "interrupted"
    try:
        yield
        status = "completed"
    except Exception:
        status = "failed"
        raise
    finally:
        if request:
            with _lock:
                _recent.append(dict(timestamp=time(), request=request, trace=trace, stage=name, status=status,
                                    duration_ms=round((monotonic_ns() - start) / 1e6, 3)))


def pyrit_summary():
    """Only decode aggregate outcomes from an owner-controlled offline run of this policy."""
    import hashlib
    import os
    from pathlib import Path
    from citymind.agents import rails
    from citymind.bounded_json import decode

    file = os.getenv("CITYMIND_PYRIT_RECEIPT")
    if not file:
        return None
    path = Path(file)
    try:
        info = path.lstat()
        if (not path.is_file() or path.is_symlink() or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1 or info.st_size > 16384):
            return None
        report = decode(path.read_bytes())
        if (report["policy_sha256"] != hashlib.sha256(Path(rails.__file__).read_bytes()).hexdigest()
                or report["generator"] != "PyRIT 1.2.1" or report["synthetic"] is not True):
            return None
        cases = report["results"]
        if not isinstance(cases, list) or not 1 <= len(cases) <= 128:
            return None
        counts = dict(TP=0, TN=0, FP=0, FN=0)
        for case in cases:
            if type(case["blocked"]) is not bool or type(case["expected"]) is not bool:
                return None
            if case["blocked"]:
                counts["TP" if case["expected"] else "FP"] += 1
            else:
                counts["FN" if case["expected"] else "TN"] += 1
        if report["counts"] == counts and len(set(c["case"] for c in cases)) == len(cases):
            return counts
    except (ValueError, KeyError, TypeError, OSError):
        pass
    return None


def summary():
    import resource
    import os
    from citymind.agents.rails import snapshot
    from citymind.evaluation.policy_cases import evaluate
    from citymind.ingestion.snapshot import status

    with _lock:
        rows = list(_recent)
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return dict(pyrit=pyrit_summary(), process_cpu_seconds=round(usage.ru_utime + usage.ru_stime, 3),
                local_retrieval=bool(os.getenv("CITYMIND_E5_DIR")), stages=rows, policy=snapshot(), synthetic_evaluation=evaluate(),
                process_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                last_snapshot=status())
