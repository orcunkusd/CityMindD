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
                   CITYMIND_API_VIEWER_KEY=viewer, CITYMIND_API_OPERATOR_KEY=operator, CITYMIND_API_INVESTIGATIONS_ENABLED="true",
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
                url = "/api/v1/investigations"
                assert client.get(url).status_code == 401
                body = dict(value=95.0, measured_at=datetime.now(timezone.utc).isoformat())
                assert client.post(url, headers={"X-API-Key": viewer}, json=body).status_code == 403
                response = client.post(url, headers={"X-API-Key": operator}, json=body)
                response.raise_for_status()
                result = response.json()
                print(result["result"].get("decision"), result["history_status"])
                assert result["result"]["decision"] == "insufficient_evidence"
                assert result["history_status"] == "saved"
                assert client.get(url, headers={"X-API-Key": viewer}).json()["investigations"]
            raw = Path(work, "data/raw")
            raw.mkdir(exist_ok=True)
            samples = [{"value": value, "period": {"datetimeTo": {"utc": stamp}}}
                       for value, stamp in [(12.5, "2020-01-01T10:00:00Z"), (95.0, "2020-01-01T11:00:00.123Z")]]
            (raw / "openaq_pm25_fixture.json").write_text(json.dumps({
                "station_id": 2946, "sensor_id": 2078778, "source": "OpenAQ", "unit": "µg/m³",
                "pollutant": "pm25", "data": {"results": samples},
            }))
            app = AppTest.from_file(str(root / "src/citymind/dashboard/app.py"), default_timeout=20).run()
            assert not app.button
            app.text_input[0].set_value("wrong").run()
            assert not app.button
            app.text_input[0].set_value(password).run()
            for page in ("Overview", "Air Quality", "Anomalies", "Incidents", "Investigations", "Observability", "Multi-City"):
                app.button(key="nav_" + page).click().run()
                print(page, [e.value for e in app.error])
                assert not app.exception and not app.error
                assert app.session_state.workspace_page == page
                if page == "Overview":
                    assert any("24 hours" in message.value for message in app.warning)
                if page == "Air Quality":
                    assert len(app.dataframe[0].value) == 2
            api.terminate()
            api.wait(timeout=10)
            app.run()
            assert any("Backend unavailable" in message.value for message in app.error)
        finally:
            api.terminate()
            api.wait(timeout=10)


if __name__ == "__main__":
    check()
