"""Public Community Cloud adapters: offline, read-only, isolated and visually identical.

Each AppTest scenario runs in a fresh interpreter, because the public runtime configures
its process once (HOME sandbox, audit output, provider settings), as on a cold start.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "deployment/demo/app.py"
OPERATIONAL = ROOT / "deployment/operational/app.py"
PAGES = ["Overview", "Air Quality", "Anomalies", "Incidents", "Investigations", "Observability",
         "Multi-City", "AI Engineering Lab", "Scientific Report"]

DRIVER = r'''
import json, os, socket, sys
attempts = []
_connect = socket.socket.connect
def guard(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6):
        attempts.append(str(address))
        raise OSError("network blocked by test")
    return _connect(self, address)
socket.socket.connect = guard
sys.path[:0] = [os.environ["T_ROOT"] + "/src", os.environ["T_ROOT"] + "/deployment"]
from streamlit.testing.v1 import AppTest

SKIP = ("View refreshed", "Process CPU time", "Peak RSS")

def walk(node, out):
    kind = type(node).__name__
    if kind not in ("Block", "SpecialBlock", "ElementTree"):
        value = getattr(node, "value", None) if kind not in ("Dataframe", "UnknownElement", "Json") else None
        label = getattr(node, "label", None)
        text = " ".join(str(v) for v in (label, value) if v is not None)[:160]
        if not any(s in text for s in SKIP):
            out.append(kind + ":" + text)
    for child in getattr(node, "children", {}).values() if isinstance(getattr(node, "children", None), dict) else []:
        walk(child, out)
    return out

def signature(at):
    return dict(main=walk(at.main, []), sidebar=walk(at.sidebar, []))

def visit(at, page):
    at.session_state["workspace_page"] = page
    at.run()
    return dict(signature(at), exceptions=[e.value for e in at.exception], errors=[e.value for e in at.error],
                warnings=[w.value for w in at.warning], passwords=[t.label for t in at.text_input if t.type == "password"])

exec(os.environ["T_BODY"])
print("@@" + json.dumps(dict(result=result, network=attempts), default=str))
'''


def run(body, home, **env):
    clean = dict(PATH="/usr/bin:/bin", HOME=str(home), LC_ALL="C.UTF-8", T_ROOT=str(ROOT), T_BODY=body,
                 PYTHONDONTWRITEBYTECODE="1", **env)
    done = subprocess.run([sys.executable, "-B", "-c", DRIVER], cwd=ROOT, env=clean, capture_output=True,
                          text=True, timeout=300)
    line = next((l for l in done.stdout.splitlines() if l.startswith("@@")), None)
    assert line, done.stderr[-3000:]
    return json.loads(line[2:])


@pytest.fixture
def decoy_home(tmp_path):
    """A HOME that holds private-looking artifacts. The public apps must never read them."""
    home = tmp_path / "home"
    report = home / ".citymind-local/reports/p12-4"
    report.mkdir(parents=True)
    (report / "izmir_analysis.json").write_text('{"PRIVATE_MARKER": true}')
    (home / ".citymind-local/CITYMIND_API_OPERATOR_KEY").write_text("PRIVATE_MARKER")
    return home


@pytest.mark.parametrize("app", [DEMO, OPERATIONAL], ids=["demo", "operational"])
def test_every_page_renders_offline_without_credentials(app, decoy_home):
    body = f'''
at = AppTest.from_file({str(app)!r}, default_timeout=90).run()
result = {{page: visit(at, page) for page in {PAGES!r}}}
from pathlib import Path
result["home"] = str(Path.home())
'''
    out = run(body, decoy_home)
    assert out["network"] == []
    pages = out["result"]
    assert Path(pages.pop("home")) != decoy_home
    banner = "SYNTHETIC DEMO" if app == DEMO else "PUBLIC PREVIEW · Synthetic"
    for page, state in pages.items():
        assert state["exceptions"] == [] and state["errors"] == [], page
        assert state["passwords"] == [], page
        assert any(w.startswith(banner) for w in state["warnings"]), page
        assert "PRIVATE_MARKER" not in json.dumps(state), page
        forms = ("Operator API key", "I authorize this operation", "Operator · ")
        assert not any(marker in item for item in state["main"] for marker in forms), page
    assert any("scientific analysis is unavailable" in i for i in pages["Scientific Report"]["main"])
    if app == OPERATIONAL:
        assert any("Viewer only. Investigation submission is disabled" in i for i in pages["Investigations"]["main"])


def test_demo_is_identical_to_the_original_demo_dashboard(decoy_home):
    body = f'''
original = AppTest.from_file({str(ROOT / "src/citymind/dashboard/demo_app.py")!r}, default_timeout=90).run()
public = AppTest.from_file({str(DEMO)!r}, default_timeout=90).run()
result = {{page: [visit(original, page), visit(public, page)] for page in {PAGES!r}}}
'''
    out = run(body, decoy_home, CITYMIND_OFFLINE_DEMO="1", CITYMIND_DASHBOARD_AUTH_MODE="local")
    for page, (original, public) in out["result"].items():
        assert original["exceptions"] == [], page
        assert original["main"] == public["main"], page
        assert original["sidebar"] == public["sidebar"], page


def test_operational_preview_matches_the_original_app_given_the_same_data(tmp_path):
    """Run the unmodified app.py, signed in through its own login, against the preview client.

    Clean HOME: the private app would otherwise read the owner's archive, which the preview never does."""
    clean_home = tmp_path / "clean"
    clean_home.mkdir()
    secret = os.urandom(24).hex()
    body = f'''
from time import monotonic
import streamlit as st
import citymind.dashboard.api_client as api
from citymind.dashboard.auth import session_proof
import public_runtime
api.CityMindAPIClient = lambda config: public_runtime.PreviewClient(st.session_state.get("selected_Izmir"))
original = AppTest.from_file({str(ROOT / "src/citymind/dashboard/app.py")!r}, default_timeout=90)
original.session_state["_viewer"] = session_proof("127.0.0.1", {secret!r}, monotonic())
original.run()
signed_in = not any(t.label == "Workspace password" for t in original.text_input)
before = {{page: visit(original, page) for page in {PAGES!r}}}
for key in ("CITYMIND_API_VIEWER_KEY", "CITYMIND_WORKSPACE_PASSWORD"):
    os.environ.pop(key)
public = AppTest.from_file({str(OPERATIONAL)!r}, default_timeout=90).run()
result = dict(signed_in=signed_in, pages={{page: [before[page], visit(public, page)] for page in {PAGES!r}}})
'''
    revision = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    out = run(body, clean_home, CITYMIND_API_VIEWER_KEY=os.urandom(20).hex(), CITYMIND_WORKSPACE_PASSWORD=secret,
              CITYMIND_UI_REVISION=revision)  # As the private launcher sets it.
    assert out["result"]["signed_in"]
    banner = "Warning:PUBLIC PREVIEW"
    for page, (original, public) in out["result"]["pages"].items():
        assert original["exceptions"] == [], page
        assert [i for i in public["main"] if not i.startswith(banner)] == original["main"], page
        # Sidebar: only the private sign-out and backend badge are replaced by preview labels.
        replaced = {"Button:Sign out", "Markdown::green-badge[Backend connected · Ready]"}
        added = {"Caption:PUBLIC PREVIEW · Synthetic fixture", "Markdown::orange-badge[Synthetic fixture · No backend]"}
        assert [i for i in original["sidebar"] if i.split(" False")[0] not in replaced] == \
               [i for i in public["sidebar"] if i not in added], page


def test_public_apps_refuse_any_private_configuration(decoy_home):
    body = f'''
result = {{}}
for app in ({str(DEMO)!r}, {str(OPERATIONAL)!r}):
    at = AppTest.from_file(app, default_timeout=60).run()
    result[app] = dict(errors=[e.value for e in at.error], elements=len(walk(at.main, [])) + len(walk(at.sidebar, [])))
'''
    out = run(body, decoy_home, GROQ_API_KEY="gsk_PRIVATE_MARKER")
    assert out["network"] == []
    for state in out["result"].values():
        assert state["errors"] and state["errors"][0].startswith("Public preview refused")
        assert state["elements"] == 1
        assert "PRIVATE_MARKER" not in json.dumps(state)


def test_sessions_are_isolated(decoy_home):
    body = f'''
first = AppTest.from_file({str(DEMO)!r}, default_timeout=60).run()
second = AppTest.from_file({str(DEMO)!r}, default_timeout=60).run()
first.sidebar.selectbox[0].select("Vienna").run()
first.session_state["selected_Vienna"] = (99.0, "2026-01-30T00:00:00+00:00")
first.session_state["workspace_page"] = "Investigations"
first.run()
second.run()
preview = AppTest.from_file({str(OPERATIONAL)!r}, default_timeout=60).run()
result = dict(first=first.warning[0].value, second=second.warning[0].value,
              second_page=second.session_state["workspace_page"],
              leaked=[k for k in ("selected_Vienna",) if k in second.session_state or k in preview.session_state])
'''
    out = run(body, decoy_home)["result"]
    assert "Vienna" in out["first"] and "Izmir" in out["second"]
    assert out["second_page"] == "Overview" and out["leaked"] == []


def test_preview_client_is_read_only_and_never_opens_http(monkeypatch):
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "deployment")]
    import httpx
    from public_runtime import PreviewClient
    from citymind.api.services.advisories import Advisory
    from citymind.dashboard.api_client import DashboardAPIError

    def forbidden(*args, **kwargs):
        raise AssertionError("HTTP client constructed")
    monkeypatch.setattr(httpx, "Client", forbidden)
    with PreviewClient() as client:
        assert client.config.api_url != "http://127.0.0.1:8000" and not client.config.api_key
        for call in (lambda: client.command("x" * 40, "refresh"), lambda: client._get("/health")):
            with pytest.raises(DashboardAPIError):
                call()
        assert client.series() and client.anomalies()["count"] and client.city_archive()
        first = client.investigations()
        first["investigations"].clear()
        assert client.investigations()["investigations"], "fixtures must not share mutable state"
        runs = client.advisory_history()
        assert runs and client.profiles == []
        for run in runs:
            Advisory.model_validate({k: v for k, v in run.items() if k != "id"})
        metrics = client.advisory_metrics()
        assert metrics["synthetic_evaluation"]["counts"]["FN"] == 0


def test_manifests_pin_only_what_the_dashboards_import():
    for app in ("demo", "operational"):
        lines = (ROOT / "deployment" / app / "requirements.txt").read_text().splitlines()
        names = {l.split("==")[0].lower() for l in lines if l and not l.startswith("#")}
        assert names == {"streamlit", "httpx", "httpcore", "python-dotenv", "pandas", "numpy", "pydantic", "langgraph"}
        assert all("==" in l for l in lines if l and not l.startswith("#"))
