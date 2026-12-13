"""Download and inspect the archived scientific Izmir report."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import streamlit as st

from citymind.agents.scientific_retrospective import run as run_retrospective
from citymind.dashboard.api_client import DashboardAPIError
from citymind.scientific.izmir_report import generate_pdf


def compare_means(analysis: dict, rows: list[dict]) -> dict:
    result = {}
    for pollutant in ("pm2_5", "pm10"):
        values = [row[pollutant] for row in rows if row.get(pollutant) is not None]
        observed = sum(values) / len(values) if values else None
        expected = analysis["statistics"][pollutant]["mean"]
        result[pollutant] = {"analysis_mean": expected, "dashboard_mean": observed,
                             "matches": observed is not None and len(values) == analysis["statistics"][pollutant]["sample_count"] and abs(observed - expected) < 1e-10}
    return result


def render(client):
    st.subheader("Izmir scientific report")
    st.caption("Archived · stale · CAMS modeled · retrospective analysis")
    path = Path.home() / ".citymind-local/reports/p12-4/izmir_analysis.json"
    if not path.is_file():
        st.info("The validated local scientific analysis is unavailable.")
        return
    analysis = json.loads(path.read_text(encoding="utf-8"))
    advisory = run_retrospective(analysis)
    st.warning(advisory["disclosure"])
    for title, key in (("Executive summary", "executive_summary"), ("Environmental trend interpretation", "trend_interpretation"), ("Statistical findings", "statistical_findings"), ("Anomaly screening interpretation", "anomaly_interpretation"), ("Evidence references", "evidence_references"), ("Uncertainty and limitations", "uncertainty_and_limitations"), ("Recommended next analytical steps", "recommended_next_steps")):
        st.markdown(f"#### {title}")
        value = advisory[key]
        if isinstance(value, dict):
            for label, finding in value.items(): st.write(f"{label}: {finding}")
        elif isinstance(value, list):
            for item in value: st.write(f"• {item}")
        else: st.write(value)

    rows = analysis["hourly_series_utc"]
    try:
        dashboard_evidence = client.modeled_air_quality("izmir")
    except DashboardAPIError:
        dashboard_evidence = None
    if dashboard_evidence and dashboard_evidence.get("rows"):
        compared = compare_means(analysis, dashboard_evidence["rows"])
        st.markdown("#### Dashboard statistics comparison")
        for pollutant, values in compared.items():
            status = "match" if values["matches"] else "different coverage or values"
            st.write(f"{pollutant}: independent mean {values['analysis_mean']:.4f}, dashboard mean "
                     f"{values['dashboard_mean'] if values['dashboard_mean'] is not None else 'unavailable'} · {status}")
    else:
        st.caption("Dashboard comparison is unavailable. The independent analysis remains archived.")

    with TemporaryDirectory() as directory:
        output = Path(directory) / "izmir_air_quality_report.pdf"
        generate_pdf(analysis, rows, output, advisory=advisory)
        pdf = output.read_bytes()
    st.download_button("Download scientific report PDF", pdf,
                       file_name="izmir_air_quality_report.pdf", mime="application/pdf")
