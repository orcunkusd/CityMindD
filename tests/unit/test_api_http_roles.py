"""Role and routing policy on the real CityMind ASGI application."""

from urllib.parse import urlsplit

import pytest

from api_http_test_support import (
    ANALYZE,
    API,
    INVALID_KEY,
    INVESTIGATIONS,
    MEASURED_AT,
    OPERATOR_HEADERS,
    OPERATOR_KEY,
    POST_PATHS,
    VALID_PM,
    VIEWER_KEY,
    api_http_app,
    api_http_client,
    assert_denied,
    assert_error,
    domain_guard,
    enabled_investigations,
    fixed_measurement_clock,
    measurement_cache,
    no_domain_calls,
)


GET_CASES = (
    ("/measurements", "source", "local_cache"),
    ("/anomalies", "count", 1),
    ("/incidents", "count", 1),
    ("/incidents/{incident_id}", "decision", "no_action_required"),
    ("/investigations", "count", 1),
    ("/investigations/{investigation_id}", "measurement_origin", "user_supplied"),
    ("/metrics", "scope", "available_local_audit_history"),
    ("/evaluations", "live_evaluation", False),
    ("/dashboard/summary", "environment", "local_development"),
)
PUBLIC_CASES = (
    ("/", "CityMind API is running"),
    ("/health", "healthy"),
    ("/ready", "data_directory_accessible"),
    ("/openapi.json", "CityMind API"),
    ("/docs", "Swagger UI"),
    ("/docs/oauth2-redirect", "Swagger UI"),
    ("/redoc", "ReDoc"),
)
KEYS = (
    pytest.param(None, id="absent"),
    pytest.param(INVALID_KEY, id="invalid"),
    pytest.param(VIEWER_KEY, id="viewer"),
    pytest.param(OPERATOR_KEY, id="operator"),
)


@pytest.fixture
def stored_records(api_http_app, tmp_path):
    from citymind.investigation.records import InvestigationRecord
    from citymind.investigation.repository import save_investigation
    from citymind.memory.database import save_incident

    incident_id = save_incident(
        measurement_value=10.0, measured_at=MEASURED_AT.isoformat(),
        data_status="fresh", severity="normal", decision="no_action_required",
        db_path=tmp_path / "incidents.db",
    )
    investigation_id = save_investigation(InvestigationRecord(
        measurement_origin="user_supplied", measurement_value=42.0,
        measured_at=MEASURED_AT, status="insufficient", rounds=2,
        decision="insufficient_evidence", severity="high", data_status="fresh",
        remaining_gaps=("independent_measurement",),
    ))
    return {"incident_id": incident_id, "investigation_id": investigation_id}


@pytest.mark.parametrize("path,field,expected", GET_CASES, ids=[case[0] for case in GET_CASES])
@pytest.mark.parametrize("key", KEYS)
def test_authenticated_gets(
    path, field, expected, key, api_http_client, stored_records, measurement_cache, domain_guard,
):
    allowed = key in {VIEWER_KEY, OPERATOR_KEY}
    headers = {} if key is None else {"X-API-Key": key}
    with domain_guard(analysis=int(allowed and path == "/anomalies")):
        response = api_http_client.get(API + path.format(**stored_records), headers=headers)

    if allowed:
        assert response.status_code == 200, response.text
        assert response.json()[field] == expected
        if path == "/investigations/{investigation_id}":
            assert response.json()["investigation_id"] == stored_records["investigation_id"]
    else:
        assert_denied(response, 401)


@pytest.mark.parametrize("path", POST_PATHS)
@pytest.mark.parametrize("key", KEYS[:3])
@pytest.mark.usefixtures("enabled_investigations", "no_domain_calls")
def test_posts_require_operator(path, key, api_http_client):
    headers = {} if key is None else {"X-API-Key": key}
    response = api_http_client.post(path, headers=headers, json=VALID_PM)
    assert_denied(response, 403 if key == VIEWER_KEY else 401)


def test_operator_can_analyze(api_http_client, fixed_measurement_clock, domain_guard):
    with domain_guard(analysis=1):
        response = api_http_client.post(ANALYZE, headers=OPERATOR_HEADERS, json=VALID_PM)

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["value"] == VALID_PM["value"]
    assert result["severity"] == "high"
    assert result["data_status"] == "fresh"
    assert result["is_anomaly"] is result["eligible_for_live_alert"] is True
    assert result["live_alert_created"] is False


@pytest.mark.parametrize("path,marker", PUBLIC_CASES, ids=[case[0] for case in PUBLIC_CASES])
@pytest.mark.parametrize("key", KEYS[:2])
@pytest.mark.usefixtures("no_domain_calls")
def test_public_routes(path, marker, key, api_http_client):
    headers = {} if key is None else {"X-API-Key": key}
    response = api_http_client.get(path, headers=headers)
    assert response.status_code == 200, response.text
    assert marker in response.text

    if path == "/ready":
        assert response.json()["status"] == "ready"
    if path == "/openapi.json":
        schema = response.json()
        protected = {
            (path, method)
            for path, methods in schema["paths"].items() if path.startswith(API + "/")
            for method in methods
        }
        assert protected == {
            *((API + route, "get") for route, _, _ in GET_CASES),
            *((route, "post") for route in POST_PATHS),
            (API + "/modeled-air-quality", "get"),
            (API + "/workspace/history", "get"),
            (API + "/workspace/requests", "get"),
            (API + "/workspace/traces", "get"),
            (API + "/workspace/reviews/{identifier}", "get"),
            (API + "/workspace/refresh", "post"),
            (API + "/workspace/reviews/{identifier}/{stage}", "post"),
            (API + "/workspace/advisory/{profile}", "post"),
        }


@pytest.mark.parametrize("path", ["/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"])
@pytest.mark.usefixtures("no_domain_calls")
def test_public_documentation_head(path, api_http_client):
    response = api_http_client.head(path)
    assert response.status_code == 200
    assert response.content == b""
    assert response.headers["content-type"].startswith(
        "application/json" if path == "/openapi.json" else "text/html"
    )


@pytest.mark.parametrize(
    "method,path,key,status",
    [
        ("GET", INVESTIGATIONS, None, 401),
        ("GET", INVESTIGATIONS, VIEWER_KEY, 200),
        ("POST", INVESTIGATIONS, VIEWER_KEY, 403),
        ("POST", ANALYZE, VIEWER_KEY, 403),
    ],
)
@pytest.mark.usefixtures("enabled_investigations", "no_domain_calls")
def test_slash_redirect_keeps_canonical_authorization(method, path, key, status, api_http_client):
    headers = {} if key is None else {"X-API-Key": key}
    body = {"json": VALID_PM} if method == "POST" else {}
    redirect = api_http_client.request(method, path + "/", headers=headers, **body)

    assert redirect.status_code == 307
    assert redirect.content == b""
    target = urlsplit(redirect.headers["location"])
    assert target.netloc == api_http_client.base_url.netloc.decode("ascii")
    assert target.path == path

    response = api_http_client.request(method, redirect.headers["location"], headers=headers, **body)
    if status == 200:
        assert response.status_code == 200
        assert response.json() == {"count": 0, "investigations": []}
    else:
        assert_denied(response, status)


@pytest.mark.parametrize(
    "method,path,status,detail",
    [
        ("DELETE", INVESTIGATIONS, 405, "Method Not Allowed"),
        ("HEAD", INVESTIGATIONS, 405, None),
        ("OPTIONS", ANALYZE, 405, "Method Not Allowed"),
        ("GET", f"{API}/unknown-route", 404, "Not Found"),
        ("POST", f"{API}/unknown-route", 404, "Not Found"),
    ],
)
@pytest.mark.usefixtures("no_domain_calls")
def test_unregistered_operations(method, path, status, detail, api_http_client):
    response = api_http_client.request(method, path)
    if method == "HEAD":
        assert response.status_code == status
        assert response.content == b""
    else:
        assert_error(response, status, detail)
