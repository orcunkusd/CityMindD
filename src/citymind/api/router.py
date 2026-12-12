"""Protected versioned CITYMIND REST API router."""

from fastapi import APIRouter, Depends

from citymind.api.security import authenticate

from citymind.api.routers import (
    measurements,
    anomalies,
    incidents,
    investigations,
    observability,
    workspace,
    modeled_air_quality,
)


api_router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(authenticate)],
)

api_router.include_router(measurements.router)
api_router.include_router(anomalies.router)
api_router.include_router(incidents.router)
api_router.include_router(investigations.router)
api_router.include_router(observability.router)
api_router.include_router(workspace.router)
api_router.include_router(modeled_air_quality.router)
