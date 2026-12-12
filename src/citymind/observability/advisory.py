"""Bounded current-process stage timings. Only typed fields cross this boundary."""
from collections import deque
from contextlib import contextmanager
from threading import Lock
from time import monotonic_ns, time
from uuid import UUID

from citymind.observability.request import active_request_id
from citymind.runtime.context import active_runtime

_STAGES = frozenset({"validate sample", "assemble graph", "graph execution", "MCP quality",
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


def summary():
    import resource
    from citymind.agents.rails import snapshot
    from citymind.evaluation.policy_cases import evaluate
    from citymind.ingestion.snapshot import status

    with _lock:
        rows = list(_recent)
    return dict(stages=rows, policy=snapshot(), synthetic_evaluation=evaluate(),
                process_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                last_snapshot=status())
