"""Run all shared pages without operational credentials or an API."""
import os
from pathlib import Path
from streamlit.testing.v1 import AppTest


def check():
    os.environ.update(CITYMIND_OFFLINE_DEMO="1", CITYMIND_DASHBOARD_AUTH_MODE="local",
                      STREAMLIT_SERVER_ADDRESS="127.0.0.1")
    path = Path(__file__).resolve().parents[1] / "src/citymind/dashboard/demo_app.py"
    app = AppTest.from_file(str(path), default_timeout=20).run()
    for page in ("Overview", "Air Quality", "Anomalies", "Incidents", "Investigations", "Observability", "Multi-City", "AI Engineering Lab"):
        app.button(key="nav_" + page).click().run()
        print(page, [e.value for e in app.error])
        assert not app.exception and not app.error
        assert any("SYNTHETIC DEMO" in w.value for w in app.warning)
        if page == "Air Quality":
            assert len(app.dataframe[0].value) == 48
            next(box for box in app.selectbox if box.label == "Pollutant").select("CO").run()
            assert set(app.dataframe[0].value.pollutant) == {"CO"}
            app.button(key="nav_Overview").click().run()
            assert set(app.dataframe[0].value.pollutant) == {"CO"}


    assert len(app.tabs) == 5 and not app.text_input
    assert len(app.get("download_button")) == 2
    app.button(key="nav_Multi-City").click().run()
    next(box for box in app.selectbox if box.label == "Compare pollutant").select("NO2").run()
    app.multiselect[0].set_value(["Vienna", "Barcelona"]).run()
    assert not app.exception and not app.error
    assert {m.label for m in app.metric} >= {"Vienna", "Barcelona"}
    next(b for b in app.button if b.label == "Activate offline city").click().run()
    next(b for b in app.button if b.label == "Run synthetic demonstration").click().run()
    assert not app.exception and not app.error
    assert not app.session_state.citymind_demo_result["network_authorized"]
    next(box for box in app.selectbox if box.label == "Scenario city").select("Barcelona").run()
    app.button(key="nav_Anomalies").click().run()
    next(b for b in app.button if b.label.startswith("Inspect matching incident")).click().run()
    assert app.session_state.workspace_page == "Incidents" and not app.exception
    app.button(key="nav_Anomalies").click().run()
    next(b for b in app.button if b.label == "Open investigation").click().run()
    assert not app.exception and not app.error and app.session_state.workspace_page == "Investigations"
    assert any("Barcelona" in w.value for w in app.warning)
    assert all(field.label != "Operator API key" for field in app.text_input)
    print("Synthetic comparisons, activation and drill-through passed")


if __name__ == "__main__":
    from tempfile import TemporaryDirectory
    from contextlib import chdir
    with TemporaryDirectory() as work, chdir(work):
        from shutil import copyfile
        Path(".streamlit").mkdir()
        copyfile(Path(__file__).resolve().parents[1] / ".streamlit/config.toml", ".streamlit/config.toml")
        check()
        assert not Path("data").exists(), "Demo wrote to the operational data location"
