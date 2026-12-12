from dotenv import load_dotenv
from citymind.api.schemas import HealthResponse

from citymind.api.correlation import CorrelatedFastAPI

load_dotenv(override=False)

app = CorrelatedFastAPI(
    title="CityMind API",
    description="Private environmental investigation and review",
    version="1.0.0-rc.1",
)


@app.get("/")
def home():
    return {
        "project": "CityMind",
        "message": "CityMind API is running",
        "version": "1.0.0-rc.1",
    }


@app.get("/health", response_model=HealthResponse)
def health():
    return {
        "status": "healthy",
        "service": "citymind-api",
    }


from citymind.api.router import api_router
from citymind.api.routers.health import router as health_router

app.include_router(health_router)
app.include_router(api_router)


from fastapi.exceptions import RequestValidationError

from citymind.api.middleware import APISecurityMiddleware

from citymind.api.error_handlers import (
    validation_error_handler,
    internal_error_handler,
)

app.add_middleware(APISecurityMiddleware)

app.add_exception_handler(
    RequestValidationError,
    validation_error_handler,
)

app.add_exception_handler(
    Exception,
    internal_error_handler,
)
