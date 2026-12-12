"""Controlled offline multi-city agent integration."""

from datetime import datetime

from citymind.audit.lifecycle import audit_scope
from citymind.audit.schemas import (
    AuditComponent,
    AuditEventType,
    AuditOutcome,
    AuditSeverity,
)
from citymind.audit.integration import record_audit_event
from citymind.audit.context import resolve_correlation_id
from citymind.runtime.context import get_active_budget

from citymind.city_execution import (
    MultiCityExecutionManager,
    CityExecutionInput,
)

from citymind.ingestion.provider_license import (
    DataOrigin,
    DataUsagePurpose,
)


def run_multi_city_agent(
    manager: MultiCityExecutionManager,
    inputs: tuple[CityExecutionInput, ...],
    *,
    now: datetime,
    origin: DataOrigin,
    purpose: DataUsagePurpose,
) -> dict:
    """Process trusted synthetic fixtures only."""

    if type(manager) is not MultiCityExecutionManager:
        raise TypeError("Invalid execution manager")

    if origin is not DataOrigin.SYNTHETIC_FIXTURE:
        raise PermissionError("Data origin blocked")

    if purpose is not DataUsagePurpose.OFFLINE_TEST:
        raise PermissionError("Data purpose blocked")

    budget = get_active_budget()

    if budget is not None:
        budget.ensure_active()
        budget.consume_agent_step()

    with audit_scope(
        AuditComponent.AGENT,
        metadata={"simulated": True},
    ):
        report = manager.execute(inputs, now=now)

        if budget is not None:
            budget.ensure_active()

        record_audit_event(
            AuditEventType.AGENT_EXECUTION_RESULT,
            AuditComponent.AGENT,
            (
                AuditOutcome.FAILURE
                if report.status.value == "failed"
                else AuditOutcome.SUCCESS
            ),
            severity=(
                AuditSeverity.ERROR
                if report.status.value == "failed"
                else AuditSeverity.WARNING
                if report.status.value == "degraded"
                else AuditSeverity.INFO
            ),
            correlation_id=resolve_correlation_id(),
            metadata={
                "simulated": True,
                "status": report.status.value,
            },
        )

        cities = []

        for outcome in report.outcomes:
            assessment = outcome.assessment

            quality = assessment.result.quality if assessment is not None else None
            cities.append({
                "city_id": outcome.city_id,
                "provider_id": outcome.provider_id.value,
                "status": outcome.status.value,
                "reason": outcome.reason.value,
                "quota_reserved": outcome.quota_reserved,
                "unit": quality.unit.value if quality else None,
                "validated": quality.valid if quality else None,
                "examined": quality.total if quality else None,
                "duplicates": quality.duplicates if quality else None,
                "conflicts": quality.conflicts if quality else None,
                "truncation_possible": assessment.result.possible_truncation if assessment else None,
                "quality_status": (
                    assessment.result.quality.status.value
                    if assessment is not None
                    else None
                ),
                "freshness_status": (
                    assessment.freshness.status.value
                    if assessment is not None
                    else None
                ),
                "exact_measurement_time_verified": False,
                "live_alert_allowed": False,
            })

        return {
            "schema_version": 1,
            "mode": "synthetic_offline",
            "status": report.status.value,
            "core_available": report.core_available,
            "reserved_units": report.reserved_units,
            "cities": cities,
            "network_authorized": False,
            "operational_use_authorized": False,
            "historical_use_authorized": False,
            "persistence_allowed": False,
            "redistribution_allowed": False,
            "paid_fallback_allowed": False,
            "live_alert_created": False,
        }
