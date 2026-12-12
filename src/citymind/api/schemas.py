"""Public API response contracts."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class HealthResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    status: Literal["healthy"] = "healthy"
    service: Literal["citymind-api"] = "citymind-api"


class ReadinessResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    status: Literal["ready", "not_ready"]
    service: Literal["citymind"] = "citymind"
    checks: dict[str, bool]


class IncidentResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
    )

    id: int
    measurement_value: float
    measured_at: str
    data_status: str
    severity: str
    decision: str
    created_at: str


class IncidentListResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    count: int
    incidents: list[IncidentResponse]


from datetime import datetime
from pydantic import Field, AwareDatetime


class PM25Measurement(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
    )

    value: float = Field(
        ge=0,
        strict=True,
    )
    measured_at: AwareDatetime

    def to_core_measurement(self) -> dict:
        return {
            "value": self.value,
            "period": {
                "datetimeTo": {
                    "utc": self.measured_at.isoformat(),
                },
            },
        }


class StoredMeasurement(PM25Measurement):
    source: Literal["OpenAQ"] = "OpenAQ"
    station_id: Literal[2946] = 2946
    sensor_id: Literal[2078778] = 2078778
    unit: Literal["µg/m³"] = "µg/m³"


class MeasurementListResponse(BaseModel):
    count: int
    source: Literal["local_cache"] = "local_cache"
    measurements: list[StoredMeasurement]


class AnomalyResponse(BaseModel):
    pollutant: Literal["pm25"]
    value: float
    unit: Literal["µg/m³"]
    severity: Literal["normal", "review", "high"]
    data_status: Literal["fresh", "stale"]
    is_anomaly: bool
    eligible_for_live_alert: bool
    reason: str
    live_alert_created: Literal[False] = False
