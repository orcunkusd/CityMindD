"""Offline smoke with isolated working data, real HTTP and Streamlit AppTest."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

import httpx
from streamlit.testing.v1 import AppTest


def check():
    root = Path(__file__).resolve().parents[1]
    viewer, operator, password = [secrets.token_hex(32) for _ in range(3)]
    os.environ.update(CITYMIND_API_VIEWER_KEY=viewer, CITYMIND_WORKSPACE_PASSWORD=password,
                      CITYMIND_DASHBOARD_AUTH_MODE="local", CITYMIND_DASHBOARD_API_URL="http://127.0.0.1:8000",
                      PYTHON_DOTENV_DISABLED="1", STREAMLIT_SERVER_ADDRESS="127.0.0.1")
    with tempfile.TemporaryDirectory() as work:
        Path(work, "data").mkdir()
        env = dict(PATH=os.environ["PATH"], HOME=work, PYTHONPATH=str(root / "src"),
                   CITYMIND_API_VIEWER_KEY=viewer, CITYMIND_API_OPERATOR_KEY=operator, CITYMIND_API_INVESTIGATIONS_ENABLED="true", CITYMIND_API_ADVISORY_PROFILE="mcp",
                   PYTHON_DOTENV_DISABLED="1", OPENBLAS_NUM_THREADS="1")
        api = subprocess.Popen([sys.executable, "-B", "-m", "uvicorn", "citymind.main:app",
                                "--host", "127.0.0.1", "--port", "8000"], cwd=work, env=env)
        try:
            with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=30) as client:
                for _ in range(100):
                    assert api.poll() is None
                    try:
                        if client.get("/ready").is_success:
                            break
                    except httpx.ConnectError:
                        time.sleep(.1)
                else:
                    raise RuntimeError("API startup failed")
                app = AppTest.from_file(str(root / "src/citymind/dashboard/app.py"), default_timeout=20).run()
                assert not app.button
                app.text_input[0].set_value("wrong").run()
                assert not app.button
                app.text_input[0].set_value(password).run()
                assert not app.text_input
                next(b for b in app.button if b.label == "Sign out").click().run()
                assert not app.button and not app.text_input[0].value
                app.text_input[0].set_value(password).run()
                for page in ("Overview", "Air Quality", "Anomalies", "Incidents", "Investigations", "Observability", "Multi-City", "AI Engineering Lab"):
                    app.button(key="nav_" + page).click().run()
                    print("Empty", page, [e.value for e in app.error])
                    assert not app.exception and not app.error
                    assert app.session_state.workspace_page == page
                    if page == "AI Engineering Lab":
                        assert len(app.tabs) == 5 and not app.text_input
                        assert any(m.label == "ChromaDB recall@3" for m in app.metric)
                        assert len(app.get("download_button")) == 2
                url = "/api/v1/investigations"
                assert client.get(url).status_code == 401
                body = dict(value=95.0, measured_at=datetime.now(timezone.utc).isoformat())
                raw = Path(work, "data/raw")
                raw.mkdir(exist_ok=True)
                (raw / "weather_integration.json").write_text(json.dumps({
                    "source": "Open-Meteo", "location": "Izmir, Turkiye", "data_type": "modeled_weather",
                    "retrieved_at": body["measured_at"], "validated_data": {
                        "time": body["measured_at"], "temperature_2m": 14.0, "relative_humidity_2m": 63.,
                        "wind_speed_10m": 8.0}}))
                assert client.post(url, headers={"X-API-Key": viewer}, json=body).status_code == 403
                response = client.post(url, headers={"X-API-Key": operator}, json=body)
                response.raise_for_status()
                result = response.json()
                print(result["result"].get("decision"), result["history_status"])
                assert result["result"]["decision"] == "insufficient_evidence"
                assert result["history_status"] == "saved"
                saved = client.get(url, headers={"X-API-Key": viewer}).json()["investigations"][0]
                assert saved["evidence"][0]["source"] == "Open-Meteo"
                assert "independent_measurement" in saved["remaining_gaps"]
            raw = Path(work, "data/raw")
            raw.mkdir(exist_ok=True)
            samples = [{"value": value, "period": {"datetimeTo": {"utc": stamp}}}
                       for value, stamp in [(12.5, "2020-01-01T10:00:00Z"), (95.0, "2020-01-01T11:00:00.123Z")]]
            (raw / "openaq_pm25_fixture.json").write_text(json.dumps({
                "station_id": 2946, "sensor_id": 2078778, "source": "OpenAQ", "unit": "µg/m³",
                "pollutant": "pm25", "data": {"results": samples},
            }))
            from citymind.memory.database import initialize_database, save_incident
            db = Path(work, "data/citymind_incidents.db")
            initialize_database(db)
            identifier = save_incident(95., "2020-01-01T11:00:00Z", "stale", "high",
                                       "historical_analysis_only", db)
            from citymind.memory.vector_store import save_incident_vector
            save_incident_vector(identifier, 95., "stale", "high", "historical_analysis_only", Path(work, "chroma"))
            with httpx.Client(base_url="http://127.0.0.1:8000/api/v1/workspace/", trust_env=False,
                              headers={"X-API-Key": operator}, timeout=35) as api_client:
                for route in ["refresh", f"reviews/{identifier}/reviewed", "advisory/mcp"]:
                    assert api_client.post(route, headers={"X-API-Key": viewer}, json=body).status_code == 403
                assert api_client.post("refresh").json()["inserted"] == 2
                assert api_client.post("refresh").json()["inserted"] == 0
                prefix = f"reviews/{identifier}/"
                assert api_client.post(prefix+"acknowledged").status_code == 409
                assert api_client.post(prefix+"reviewed").is_success
                assert len(api_client.post(prefix+"acknowledged").json()["events"]) == 2
                assert api_client.post("advisory/groq", json=body).status_code == 403
                mcp = api_client.post("advisory/mcp", json=body)
                assert mcp.is_success, mcp.status_code
                print("MCP", mcp.json())
                assert mcp.json()["monitoring_status"] == "measurement_received"
                receipt = mcp.json()["review"]
                assert receipt["outcome"] == "review_anomaly" and not receipt["external_action"]
                assert receipt["references"][0]["source_reference"] == f"/api/v1/incidents/{identifier}"
                assert receipt["origin"] == "operator"
                assert receipt["execution"]["tool_status"] == "validated"
                assert receipt["execution"]["model_status"] == "not_run"
                assert receipt["execution"]["llm_calls"] == 0
                route = f"reviews/{receipt['id']}/reviewed?subject=advisory"
                assert api_client.post(route, headers={"X-API-Key": viewer}).status_code == 403
                assert not api_client.get(f"reviews/{receipt['id']}?subject=advisory").json()["events"]
                limited = api_client.post("advisory/mcp", json=body)
                assert limited.status_code == 429 and limited.headers["Retry-After"] == "60"
                assert api_client.get("traces").json()["events"]
                assert api_client.get("requests").json()["requests"]
                detail = api_client.get("requests?detail=advisory").json()
                stages = [r for r in detail["stages"] if r["trace"] == receipt["trace"]]
                assert {r["stage"] for r in stages} >= {"validate sample", "MCP quality", "store advisory"}
                assert all(r["request"] == receipt["request"] for r in stages)
                assert any(r["stage"] == "tool" for r in detail["policy"]["events"])
            (raw / "openaq_pm25_fixture.json").unlink()
            for page in ("Overview", "Air Quality", "Anomalies", "Incidents", "Investigations", "Observability", "Multi-City", "AI Engineering Lab"):
                app.button(key="nav_" + page).click().run()
                print(page, [e.value for e in app.error])
                assert not app.exception and not app.error
                assert app.session_state.workspace_page == page
                if page == "AI Engineering Lab":
                    assert len(app.tabs) == 5 and not app.text_input
                    assert any(m.label == "ChromaDB recall@3" for m in app.metric)
                    assert len(app.get("download_button")) == 2
                if page == "Overview":
                    assert any("24 hours" in message.value for message in app.warning)
                if page == "Observability":
                    next(box for box in app.checkbox if box.label.startswith("Load up to")).check().run()
                    assert not app.exception and not app.error
                    traces = next(box for box in app.selectbox if box.label == "Correlation ID")
                    assert receipt["trace"] in traces.options
                    traces.select(receipt["trace"]).run()
                    assert not app.exception and not app.error
                if page == "Investigations":
                    app.text_input(key="key_run_reviewed1").set_value(operator)
                    app.checkbox(key="confirm_run_reviewed1").check()
                    next(f for f in app.button if f.label == "Mark advisory reviewed").click().run()
                    assert not app.error and not app.exception and app.json
                if page == "Air Quality":
                    assert len(app.dataframe[0].value) == 2
                    next(f for f in app.text_input if f.label == "Operator API key").set_value(operator)
                    next(f for f in app.checkbox if f.label.startswith("I authorize")).check()
                    next(f for f in app.button if f.label.startswith("Import approved")).click().run()
                    assert not app.exception and not app.error and app.json
            api.terminate()
            api.wait(timeout=10)
            app.run()
            assert any("Backend unavailable" in message.value for message in app.error)
            api = subprocess.Popen(api.args, cwd=work, env=env)
            with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False,
                              headers={"X-API-Key": viewer}) as restored:
                for _ in range(150):
                    try:
                        if restored.get("/ready").is_success:
                            break
                    except httpx.ConnectError:
                        pass
                    time.sleep(.1)
                else:
                    raise RuntimeError("API restart failed")
                assert len(restored.get("/api/v1/workspace/history").json()["measurements"]) == 2
                workspace = "/api/v1/workspace/"
                next(button for button in app.button if button.label == "Retry connection").click().run()
                app.button(key="nav_Investigations").click().run()
                assert not app.error and not app.exception
                profile = next(f for f in app.selectbox if f.label == "Execution profile")
                assert profile.options == ["offline", "mcp"]
                profile.select("mcp").run()
                app.text_input(key="key_mcpNone").set_value(operator)
                app.checkbox(key="confirm_mcpNone").check()
                next(f for f in app.button if f.label == "Run mcp investigation").click().run()
                assert not app.error and not app.exception and app.json
                runs = restored.get(workspace + "history?kind=advisories").json()["runs"]
                assert runs[1]["execution"] == receipt["execution"]
                assert len(runs) == 2 and runs[0]["outcome"] == "historical_only"
                assert runs[0]["origin"].startswith("matches_local_openaq")
                assert restored.get(workspace + "reviews/1?subject=advisory").json()["events"][0]["stage"] == "reviewed"
                assert restored.get(url).json()["investigations"]
                assert len(restored.get("/api/v1/workspace/" + prefix.rstrip("/")).json()["events"]) == 2
            app.run()
            assert not app.error and not app.exception
            print("Restart and persisted history verified")
        finally:
            api.terminate()
            api.wait(timeout=10)


if __name__ == "__main__":
    check()
