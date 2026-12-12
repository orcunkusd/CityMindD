"""CITYMIND dashboard access control."""

import os
import hmac
from collections.abc import Mapping


def is_authorized(
    headers: Mapping[str, str],
) -> bool:
    """Fail closed unless the configured identity matches."""

    mode = os.getenv(
        "CITYMIND_DASHBOARD_AUTH_MODE",
        "local",
    )

    api_url = os.getenv(
        "CITYMIND_DASHBOARD_API_URL",
        "http://127.0.0.1:8000",
    ).rstrip("/")

    if mode == "local":
        return api_url in {
            "http://localhost:8000",
            "http://127.0.0.1:8000",
            "http://api:8000",
        }

    if mode != "azure":
        return False

    expected = os.getenv(
        "CITYMIND_ALLOWED_PRINCIPAL_ID",
        "",
    )

    normalized = {
        key.lower(): value
        for key, value in headers.items()
    }

    provider = normalized.get(
        "x-ms-client-principal-idp",
        "",
    )

    principal = normalized.get(
        "x-ms-client-principal-id",
        "",
    )

    if provider.lower() != "google":
        return False

    if not expected or not principal:
        return False

    if not expected.isascii() or not principal.isascii():
        return False

    return hmac.compare_digest(
        expected,
        principal,
    )


def local_login_allowed(address: str, password: str) -> bool:
    """Require a separate high-entropy workspace secret even behind port forwarding."""
    expected = os.getenv("CITYMIND_WORKSPACE_PASSWORD", "")
    container = (
        os.getenv("CITYMIND_CONTAINER_BIND") == "1"
        and os.getenv("CITYMIND_DASHBOARD_API_URL") == "http://api:8000"
        and address == "0.0.0.0"
    )
    return (
        (address in {"127.0.0.1", "::1", "localhost"} or container)
        and 32 <= len(expected) <= 128 and expected.isascii() and expected.isalnum()
        and expected not in (os.getenv("CITYMIND_API_VIEWER_KEY"), os.getenv("CITYMIND_API_OPERATOR_KEY"))
        and password.isascii() and hmac.compare_digest(expected, password)
    )


def demo_gate_errors(address: str) -> list[str]:
    """Explain configuration requirements without reflecting environment values."""
    errors = []
    if os.getenv("CITYMIND_OFFLINE_DEMO") != "1":
        errors.append("Enable synthetic mode with the demo launcher.")
    if os.getenv("CITYMIND_DASHBOARD_AUTH_MODE") != "local":
        errors.append("The demonstration requires local authentication mode.")
    if address not in {"127.0.0.1", "::1", "localhost"}:
        errors.append("Bind the demonstration to loopback only.")
    return errors


def session_proof(address, password, now):
    """Server-only proof bound to this configured credential and listener."""
    if not local_login_allowed(address, password):
        return None
    return now, now, hmac.digest(password.encode("ascii"), address.encode(), "sha256")


def valid_session(proof, address, now):
    if not proof:
        return False
    started, last, signature = proof
    expected = session_proof(address, os.getenv("CITYMIND_WORKSPACE_PASSWORD", ""), now)
    return bool(expected and started <= last <= now and now - started < 3600
                and now - last < 900 and hmac.compare_digest(signature, expected[2]))
