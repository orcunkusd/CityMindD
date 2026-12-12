"""Viewer client with separately authenticated loopback commands."""

from uuid import UUID

import httpx

from citymind.dashboard.config import DashboardConfig


class DashboardAPIError(RuntimeError):
    """Safe dashboard API error."""


class CityMindAPIClient:

    ALLOWED_ENDPOINTS = frozenset({
        "/health",
        "/ready",
        "/api/v1/measurements",
        "/api/v1/modeled-air-quality",
        "/api/v1/anomalies",
        "/api/v1/incidents",
        "/api/v1/investigations",
        "/api/v1/metrics",
        "/api/v1/evaluations",
        "/api/v1/dashboard/summary",
        "/api/v1/workspace/history",
        "/api/v1/workspace/traces",
        "/api/v1/workspace/requests",
    })

    def __init__(self, config: DashboardConfig):
        self.config = config
        self._session = None

    def __enter__(self):
        self._session = httpx.Client(base_url=self.config.api_url, timeout=self.config.timeout_seconds,
                                     headers={"X-API-Key": self.config.api_key, "Accept": "application/json"},
                                     trust_env=False, follow_redirects=False)
        return self

    def __exit__(self, *exc):
        self._session.close()
        self._session = None

    def traces(self):
        return self._get("/api/v1/workspace/traces")["events"]

    def _get(self, path: str, params=None) -> dict:

        incident_prefix = "/api/v1/incidents/"

        incident_id = (
            path.removeprefix(incident_prefix)
            if path.startswith(incident_prefix)
            else ""
        )

        valid_incident_path = (
            incident_id.isascii()
            and incident_id.isdecimal()
            and 1 <= len(incident_id) <= 19
            and 1 <= int(incident_id) <= 2**63 - 1
        )

        valid_investigation_path = False

        prefix = "/api/v1/investigations/"

        if path.startswith(prefix):

            identifier = path.removeprefix(prefix)

            try:
                valid_investigation_path = (
                    len(identifier) == 36
                    and str(UUID(identifier)) == identifier
                )

            except ValueError:
                pass

        if (
            path not in self.ALLOWED_ENDPOINTS
            and not (path.startswith("/api/v1/workspace/reviews/") and path.split("/")[-1].isascii()
                     and path.split("/")[-1].isdigit() and path.count("/") == 5)
            and not valid_incident_path
            and not valid_investigation_path
        ):
            raise DashboardAPIError(
                "API endpoint is not permitted"
            )

        try:

            if self._session is None:
                with self:
                    response = self._session.get(path, params=params)
            else:
                response = self._session.get(path, params=params)

        except httpx.RequestError:
            raise DashboardAPIError(
                "CITYMIND backend is unavailable"
            ) from None

        errors = {
            401: "Dashboard authentication failed",
            403: "Dashboard permission denied",
            404: "Requested record not found",
            429: "API rate limit reached",
            503: "CITYMIND service unavailable",
        }

        if response.status_code != 200:
            raise DashboardAPIError(
                errors.get(
                    response.status_code,
                    "CITYMIND API request failed",
                )
            )

        try:
            result = response.json()

        except ValueError:
            raise DashboardAPIError(
                "Invalid API response"
            ) from None

        if not isinstance(result, dict):
            raise DashboardAPIError(
                "Unexpected API response format"
            )

        return result

    def modeled_air_quality(self, city):
        return self._get("/api/v1/modeled-air-quality", {"city": city})["evidence"]

    def health(self):
        return self._get("/health")

    def readiness(self):
        return self._get("/ready")

    def measurements(self, limit=100):
        return self._get(
            "/api/v1/measurements",
            {"limit": limit},
        )

    def anomalies(self):
        return self._get("/api/v1/anomalies", {"limit": 100})

    def incidents(self, limit=20):
        return self._get(
            "/api/v1/incidents",
            {"limit": limit},
        )

    def metrics(self):
        return self._get("/api/v1/metrics")

    def evaluations(self):
        return self._get("/api/v1/evaluations")

    def summary(self):
        return self._get(
            "/api/v1/dashboard/summary"
        )


    def incident(self, incident_id: int):

        if (
            type(incident_id) is not int
            or not 1 <= incident_id <= 2**63 - 1
        ):
            raise DashboardAPIError(
                "Invalid incident identifier"
            )

        return self._get(
            f"/api/v1/incidents/{incident_id}"
        )


    def investigations(self, limit=20):

        return self._get(
            "/api/v1/investigations",
            {"limit": limit},
        )

    def investigation(self, investigation_id):

        try:
            identifier = str(UUID(str(investigation_id)))

        except ValueError:
            raise DashboardAPIError(
                "Invalid investigation identifier"
            ) from None

        return self._get(
            f"/api/v1/investigations/{identifier}"
        )

    synthetic = False
    city = "Izmir"

    def series(self, pollutant="PM2.5"):
        if pollutant != "PM2.5":
            return []
        result = self._get("/api/v1/workspace/history")
        self.cache_status = result["cache"]
        rows = result["measurements"]
        result = []
        for row in rows:
            origin = row.get("snapshot")
            fields = dict(city=self.city, station=str(row["station_id"]), pollutant=pollutant,
                          source=row["source"], unit=row["unit"], sensor=row["sensor_id"],
                          value=row["value"], measured_at=row["measured_at"])
            if origin:
                fields.update(origin, license="ID " + str(origin["license"]), source="OpenAQ v3")
            else:
                fields.update(license="Unverified", source="Local OpenAQ cache")
            result.append(fields)
        return result

    def advisory_metrics(self):
        return self._get("/api/v1/workspace/requests", {"detail": "advisory"})

    def requests(self):
        return self._get("/api/v1/workspace/requests")["requests"]

    def city_archive(self):
        return self._get("/api/v1/workspace/history", {"kind": "cities"})["stations"]

    def advisory_history(self):
        history = self._get("/api/v1/workspace/history", {"kind": "advisories"})
        self.profiles = [p for p in ("offline", "mcp", "groq") if p in history.get("profiles", [])]
        return history["runs"]

    def reviews(self, identifier, *, advisory=False):
        if type(identifier) is not int or identifier <= 0:
            raise DashboardAPIError("Invalid incident")
        return self._get(f"/api/v1/workspace/reviews/{identifier}", {"subject": "advisory"} if advisory else None)["events"]

    def command(self, key, action, body=None, identifier=None):
        if self.config.api_url != "http://127.0.0.1:8000" or not (
                32 <= len(key) <= 256 and key.isascii() and key.isalnum()):
            raise DashboardAPIError("A local operator credential is required")
        routes = {"refresh": "workspace/refresh", "offline": "investigations",
                  "mcp": "workspace/advisory/mcp", "groq": "workspace/advisory/groq"}
        if action in ("reviewed", "acknowledged") and type(identifier) is int and identifier > 0:
            route = f"workspace/reviews/{identifier}/{action}"
        elif action in ("run_reviewed", "run_acknowledged") and type(identifier) is int and identifier > 0:
            route = f"workspace/reviews/{identifier}/{action[4:]}?subject=advisory"
        elif action in routes:
            route = routes[action]
        else:
            raise DashboardAPIError("Unknown command")
        try:
            with httpx.Client(trust_env=False, timeout=45, follow_redirects=False) as client:
                response = client.post(self.config.api_url + "/api/v1/" + route,
                                       headers={"X-API-Key": key}, json=body)
                if response.status_code == 429:
                    raise DashboardAPIError("Operation busy or rate limited. Check history and wait one minute.")
                response.raise_for_status()
                return response.json()
        except (ValueError, httpx.HTTPError):
            raise DashboardAPIError("Command denied or unavailable. Check history before retrying.") from None
