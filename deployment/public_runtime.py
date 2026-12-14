"""Public portfolio runtime for Streamlit Community Cloud. Synthetic data only.

Shared by the two thin entrypoints in deployment/demo and deployment/operational.
It never opens a network connection, never reads the owner's workspace and holds
no credentials. The original dashboards, launcher and authentication are untouched.
"""
from __future__ import annotations

import atexit
import os
import resource
import shutil
import threading
from datetime import timedelta
from pathlib import Path
from tempfile import mkdtemp
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]

# Any of these means the deployment was given private configuration. Refuse to start.
FORBIDDEN_ENV = frozenset({
    "CITYMIND_API_VIEWER_KEY", "CITYMIND_API_OPERATOR_KEY", "CITYMIND_WORKSPACE_PASSWORD",
    "CITYMIND_GROQ_ONCE", "CITYMIND_ALLOWED_PRINCIPAL_ID", "CITYMIND_TRUSTED_IDENTITY_PROXY",
    "CITYMIND_DASHBOARD_API_URL", "CITYMIND_E5_DIR", "CITYMIND_CURATED_INDEX", "CITYMIND_PYRIT_RECEIPT",
    "CITYMIND_MODELED_DB_PATH", "CITYMIND_APPROVED_CITY_ARCHIVE_SHA256", "CITYMIND_API_INVESTIGATIONS_ENABLED",
    "GROQ_API_KEY", "OPENAQ_API_KEY", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGSMITH_API_KEY",
    "LANGCHAIN_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "HF_TOKEN", "HUGGING_FACE_HUB_TOKEN",
    "GITHUB_TOKEN", "GH_TOKEN",
})

# Applied once per process. Disables providers, telemetry, tracing and dotenv loading.
SAFE_ENV = dict(
    PYTHON_DOTENV_DISABLED="1", LLM_ENABLED="false", CITYMIND_OBSERVABILITY_ENABLED="false",
    CITYMIND_TEXT_RAIL="local", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
    ANONYMIZED_TELEMETRY="False", ORT_DISABLE_TELEMETRY="1", DO_NOT_TRACK="1",
    LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false",
    OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
)

_lock = threading.Lock()
_sandbox: Path | None = None


def refusal(secrets_present: bool) -> str | None:
    """Fail closed without reflecting any configured value."""
    if secrets_present or FORBIDDEN_ENV.intersection(os.environ):
        return ("Public preview refused: credentials or private configuration are present. "
                "Remove every secret and private setting from this deployment.")
    return None


def _revision() -> str:
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("_citymind_launcher", ROOT / "scripts/workspace.py")
        launcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(launcher)
        return launcher.source_revision()
    except Exception:
        return ""


def prepare(demo: bool) -> Path:
    """Once per process: isolate HOME, audit output and provider settings."""
    global _sandbox
    with _lock:
        if _sandbox is not None:
            return _sandbox
        os.umask(0o077)
        for key in FORBIDDEN_ENV:
            os.environ.pop(key, None)
        os.environ.update(SAFE_ENV)
        if demo:
            os.environ.update(CITYMIND_OFFLINE_DEMO="1", CITYMIND_DASHBOARD_AUTH_MODE="local")
        os.environ.setdefault("CITYMIND_UI_REVISION", _revision())
        sandbox = Path(mkdtemp(prefix="citymind-public-"))
        atexit.register(shutil.rmtree, sandbox, True)
        # Path.home() now resolves to an empty folder: no private archive or report is reachable.
        (sandbox / ".streamlit").mkdir(mode=0o700)
        shutil.copyfile(ROOT / ".streamlit/config.toml", sandbox / ".streamlit/config.toml")
        os.environ["HOME"] = str(sandbox)
        from citymind.audit.logger import configure_audit_logger
        configure_audit_logger(sandbox / "audit")  # Rotating, 5 MiB per file. Never displayed.
        _sandbox = sandbox
        return sandbox


def secrets_present(st) -> bool:
    try:
        return bool(st.secrets.to_dict())
    except Exception:  # No secrets file configured.
        return False


# --------------------------------------------------------------------------- #
# Read-only synthetic operational client
# --------------------------------------------------------------------------- #

from citymind.dashboard.api_client import CityMindAPIClient, DashboardAPIError  # noqa: E402
from citymind.dashboard.config import DashboardConfig  # noqa: E402
from citymind.dashboard.scenario import CENTRES, END, Scenario  # noqa: E402

PREVIEW_URL = "preview://synthetic-fixture"
SOURCE = "Synthetic preview fixture"
LICENSE = "Synthetic · demo only"


def _uuid(n: int) -> str:
    return str(UUID(int=0xC17D_0000_0000_0000_0000_0000_0000_0000 + n))


class PreviewClient(CityMindAPIClient):
    """Operational viewer client backed by deterministic synthetic fixtures.

    The API URL is deliberately not loopback, so the existing UI hides every operator
    form and shows its built-in "Viewer only" states. No HTTP session is ever opened.
    """

    def __init__(self, selected=None):
        super().__init__(DashboardConfig(api_url=PREVIEW_URL, api_key=""))
        self._scenario = Scenario("Izmir", selected)
        self.profiles: list[str] = []
        self.cache_status = dict(preview=SOURCE, snapshot={}, worker=None, profiles=[],
                                 local_ai_probe=False, files=0, usable_files=0, validated=0,
                                 examined=0, truncated=False)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def _get(self, path, params=None):
        raise DashboardAPIError("Not available in the public preview")

    def command(self, key, action, body=None, identifier=None):
        raise DashboardAPIError("Operator commands are disabled in the public preview")

    def health(self):
        return {"status": "healthy", "service": "citymind-public-preview"}

    def readiness(self):
        return {"status": "ready", "checks": {"synthetic_fixture": True}}

    def series(self, pollutant="PM2.5"):
        if pollutant != "PM2.5":
            return []
        return [dict(row, source=SOURCE, license=LICENSE, sensor="synthetic-" + row["station"][-1])
                for row in self._scenario.series(pollutant)]

    def measurements(self, limit=100):
        rows = self._scenario.measurements(limit)["measurements"]
        return {"measurements": [dict(row, source=SOURCE) for row in rows]}

    def anomalies(self):
        result = self._scenario.anomalies()
        for item in result["anomalies"]:
            item["measurement"] = dict(item["measurement"], source=SOURCE)
        return result

    def incidents(self, limit=20):
        return self._scenario.incidents(limit)

    def incident(self, incident_id):
        try:
            return self._scenario.incident(incident_id)
        except StopIteration:
            raise DashboardAPIError("Requested record not found") from None

    def investigations(self, limit=20):
        rows = self._scenario.investigations(limit)["investigations"]
        return {"investigations": [dict(row, incident_id=row["id"]) for row in rows]}

    def investigation(self, investigation_id):
        for row in self.investigations(100)["investigations"]:
            if row["investigation_id"] == str(investigation_id):
                return row
        raise DashboardAPIError("Requested record not found")

    def summary(self):
        result = self._scenario.summary()
        result["environment"] = "public-preview"
        result["operational"].update(source=SOURCE, scope="Synthetic fixture · No audit log")
        result["evaluation"] = {}
        return result

    def metrics(self):
        return self.summary()["operational"]

    def evaluations(self):
        return {}

    def modeled_air_quality(self, city):
        return {}

    def city_archive(self):
        return [dict(row, source=SOURCE, period="1h") for city in CENTRES
                for row in Scenario(city).series("PM2.5") if row["station"].endswith(" 1")]

    # Advisory review queue, telemetry and audit timeline ---------------------- #

    def _flagged(self):
        return [r["measurement"] for r in self._scenario.anomalies()["anomalies"]][:2]

    def advisory_history(self):
        self.profiles = []
        runs = []
        for index, sample in enumerate(self._flagged(), start=1):
            high = sample["value"] > 35
            runs.append(dict(
                id=index, trace=_uuid(index), request=_uuid(100 + index),
                recorded=(END - timedelta(hours=3 * index)).isoformat(), profile="mcp",
                sample=dict(value=sample["value"], measured_at=sample["measured_at"]),
                origin="operator", freshness="stale", severity="high" if high else "review",
                outcome="historical_only" if high else "insufficient_evidence",
                recommendation="request_human_review" if high else "request_additional_data",
                references=[dict(document_id="policy-data-quality", source_type="knowledge",
                                 source_reference="citymind:policy:data-quality:v1",
                                 historical=False, distance=0.18)] if high else [],
                review_required=True, external_action=False,
                execution=dict(duration_ms=380 + 40 * index, tool_status="validated", model_status="not_run",
                               semantic_references=1 if high else 0, agent_steps=4, tool_calls=1,
                               llm_calls=0, retries=0),
                assessment=dict(rounds=1, hours=3, observations=[], missing_hours=3,
                                verification="unverified_origin", trend="insufficient_evidence",
                                previous_runs=[], reviewed_runs=[])))
        return sorted(runs, key=lambda run: run["id"], reverse=True)

    def reviews(self, identifier, *, advisory=False):
        if type(identifier) is not int or identifier <= 0:
            raise DashboardAPIError("Invalid incident")
        if advisory and identifier == 1:
            return [dict(stage="reviewed", recorded=(END - timedelta(hours=1)).isoformat(),
                         request_id=_uuid(200))]
        return []

    def advisory_metrics(self):
        from citymind.evaluation.policy_cases import evaluate
        base = END.timestamp()
        stages, events = [], []
        for index in (1, 2):
            trace, request = _uuid(index), _uuid(100 + index)
            start = base - 3 * 3600 * index
            for offset, (name, ms) in enumerate((("validate sample", 3.1), ("MCP quality", 41.7),
                                                 ("policy and recommendation", 6.4),
                                                 ("store advisory", 4.2))):
                stages.append(dict(timestamp=start + offset * .2, request=request, trace=trace,
                                   stage=name, status="ok", duration_ms=ms))
            for offset, stage in enumerate(("input", "retrieval", "output", "citation")):
                events.append(dict(timestamp=start + offset * .1, trace=trace, stage=stage,
                                   engine="local", decision="allowed", duration_ms=0.4))
        usage = resource.getrusage(resource.RUSAGE_SELF)
        return dict(pyrit=None, process_cpu_seconds=round(usage.ru_utime + usage.ru_stime, 3),
                    local_retrieval=False, stages=stages,
                    policy=dict(events=events, local=True, nemo_requested=False, configuration_valid=True),
                    synthetic_evaluation=evaluate(), process_peak_kib=usage.ru_maxrss, last_snapshot={})

    def requests(self):
        import time
        now = time.time()
        paths = ("/health", "/ready", "/api/v1/workspace/history", "/api/v1/incidents",
                 "/api/v1/investigations", "/api/v1/dashboard/summary")
        return [dict(timestamp=now - 30 * i, method="GET", path=paths[i % len(paths)], status=200,
                     outcome="success", duration_ms=round(8 + (i * 7) % 23, 1),
                     request_id=_uuid(300 + i), origin="synthetic preview") for i in range(24)]

    def traces(self):
        rows = []
        for index in (1, 2):
            start = END - timedelta(hours=3 * index)
            for offset, (event, tool) in enumerate((("workflow_started", None), ("tool_invoked", "check_measurement_quality"),
                                                    ("workflow_completed", None))):
                row = dict(time=(start + timedelta(milliseconds=150 * offset)).isoformat(), trace=_uuid(index),
                           event=event, outcome="success", duration_ms=40.0 * (offset + 1), provider="local")
                if tool:
                    row["tool_name"] = tool
                rows.append(row)
        return rows
