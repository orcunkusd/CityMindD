"""Local operational metrics derived from audit events."""

import math

from collections import Counter
from decimal import Decimal

from citymind.audit.metadata import sanitize_audit_metadata
from citymind.audit.schemas import (
    AUDIT_SCHEMA_VERSION,
    AuditEvent,
    AuditEventType,
    AuditComponent,
    AuditOutcome,
    AuditSeverity,
)
from citymind.llm.usage import TokenUsage


COMPONENTS = (
    "workflow",
    "agent",
    "tool",
    "llm",
    "network",
)


def percentile(values: list, fraction: float):
    """Return a nearest-rank percentile."""

    if not values:
        return None

    ordered = sorted(values)

    index = max(
        0,
        math.ceil(len(ordered) * fraction) - 1,
    )

    return ordered[index]


def latency_summary(values: list) -> dict:
    """Summarize observed operation durations."""

    if not values:
        return {
            "samples": 0,
            "average_ms": None,
            "p50_ms": None,
            "p95_ms": None,
            "p99_ms": None,
            "max_ms": None,
        }

    return {
        "samples": len(values),
        "average_ms": round(
            sum(values) / len(values), 2
        ),
        "p50_ms": percentile(values, 0.50),
        "p95_ms": percentile(values, 0.95),
        "p99_ms": percentile(values, 0.99),
        "max_ms": max(values),
    }


def new_bucket() -> dict:
    return {
        "success": 0,
        "failure": 0,
        "blocked": 0,
        "skipped": 0,
        "retries": 0,
        "durations": [],
        "errors": Counter(),
    }


def validated_event(record):
    if (
        record.get("schema_version")
        != AUDIT_SCHEMA_VERSION
    ):
        raise ValueError

    event = AuditEvent(
        event_type=AuditEventType(
            record["event_type"]
        ),
        component=AuditComponent(
            record["component"]
        ),
        outcome=AuditOutcome(
            record["outcome"]
        ),
        severity=AuditSeverity(
            record["severity"]
        ),
        correlation_id=record["correlation_id"],
        event_id=record["event_id"],
        timestamp=record["timestamp"],
    )

    metadata = sanitize_audit_metadata(
        record.get("metadata")
    )

    return event, metadata


def aggregate_metrics(records: list[dict]) -> dict:
    """Aggregate validated operational audit events."""

    buckets = {
        name: new_bucket()
        for name in COMPONENTS
    }

    rejected = 0
    runtime_limits = 0

    input_tokens = 0
    output_tokens = 0
    total_tokens = 0

    usage_samples = 0
    unknown_usage = 0

    estimated_cost = Decimal("0")
    cost_samples = 0

    for record in records:
        try:
            event, metadata = validated_event(record)

        except (
            KeyError,
            ValueError,
            TypeError,
            AttributeError,
        ):
            rejected += 1
            continue

        component = event.component.value
        outcome = event.outcome.value
        event_type = event.event_type.value

        if event_type == "runtime.limit_exceeded":
            runtime_limits += 1

            if component != "workflow":
                continue

        if component not in buckets:
            continue

        bucket = buckets[component]

        if outcome == "started":
            continue

        if (
            event_type == "network.retry"
            and outcome == "retry"
        ):
            bucket["retries"] += 1
            continue

        allowed = {
            f"{component}.completed": "success",
            f"{component}.failed": "failure",
            f"{component}.blocked": "blocked",
        }

        if event_type == "runtime.limit_exceeded":
            if outcome not in ("failure", "blocked"):
                rejected += 1
                continue
        elif allowed.get(event_type) != outcome:
            rejected += 1
            continue

        if (
            component == "tool"
            and outcome == "success"
            and metadata.get("status") == "not_required"
        ):
            bucket["skipped"] += 1
            continue

        if outcome not in (
            "success",
            "failure",
            "blocked",
        ):
            continue

        bucket[outcome] += 1

        duration = metadata.get("duration_ms")

        if type(duration) in (int, float):
            bucket["durations"].append(duration)

        if outcome in ("failure", "blocked"):
            code = metadata.get(
                "error_code",
                "operation_failed",
            )

            bucket["errors"][code] += 1

        if component != "llm":
            continue

        try:
            usage = TokenUsage(
                input_tokens=metadata.get("input_tokens"),
                output_tokens=metadata.get("output_tokens"),
                total_tokens=metadata.get("total_tokens"),
            )

        except (ValueError, TypeError):
            unknown_usage += 1
            continue

        usage_samples += 1
        input_tokens += usage.input_tokens
        output_tokens += usage.output_tokens
        total_tokens += usage.total_tokens

        cost = metadata.get("estimated_cost_usd")

        if type(cost) in (int, float):
            estimated_cost += Decimal(str(cost))
            cost_samples += 1

    components = {}

    for name, bucket in buckets.items():
        success = bucket["success"]
        failure = bucket["failure"]
        blocked = bucket["blocked"]

        total = success + failure + blocked

        components[name] = {
            "operations": total,
            "successful": success,
            "failed": failure,
            "blocked": blocked,
            "skipped": bucket["skipped"],
            "retries": bucket["retries"],
            "success_rate": (
                round(success / total, 4)
                if total else None
            ),
            "error_rate": (
                round(failure / total, 4)
                if total else None
            ),
            "blocked_rate": (
                round(blocked / total, 4)
                if total else None
            ),
            "timeouts": bucket["errors"].get(
                "timeout", 0
            ),
            "error_breakdown": dict(bucket["errors"]),
            "latency": latency_summary(
                bucket["durations"]
            ),
        }

    return {
        "schema_version": "1.0",
        "source": "local_audit",
        "records_processed": len(records),
        "rejected_records": rejected,
        "runtime_limit_events": runtime_limits,
        "components": components,
        "llm_usage": {
            "usage_samples": usage_samples,
            "unknown_usage_operations": unknown_usage,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "cost_samples": cost_samples,
            "estimated_cost_usd": (
                float(estimated_cost)
                if cost_samples else None
            ),
            "cost_basis": "reference_list_price",
        },
    }
