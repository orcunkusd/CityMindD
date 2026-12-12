"""Run all shared pages without operational credentials or an API."""
import os
from pathlib import Path
from streamlit.testing.v1 import AppTest


def check():
    os.environ.update(CITYMIND_OFFLINE_DEMO="1", CITYMIND_DASHBOARD_AUTH_MODE="local",
                      STREAMLIT_SERVER_ADDRESS="127.0.0.1")
    path = Path(__file__).resolve().parents[1] / "src/citymind/dashboard/demo_app.py"
    app = AppTest.from_file(str(path), default_timeout=20).run()
    for page in ("Overview", "Air Quality", "Anomalies", "Incidents", "Investigations", "Observability", "Multi-City"):
        app.button(key="nav_" + page).click().run()
        print(page, [e.value for e in app.error])
        assert not app.exception and not app.error
        assert any("SYNTHETIC DEMO" in w.value for w in app.warning)
        if page == "Air Quality":
            assert len(app.dataframe[0].value) == 48
            next(box for box in app.selectbox if box.label == "Pollutant").select("CO").run()
            assert set(app.dataframe[0].value.pollutant) == {"CO"}


if __name__ == "__main__":
    check()
