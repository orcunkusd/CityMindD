"""Detected anomaly visualization."""

import pandas as pd
import streamlit as st

from citymind.dashboard.api_client import DashboardAPIError


def render(client):

    st.title("Anomaly Monitoring")

    st.caption(
        "PM2.5 · Primary station · Latest 100 observations · All dates"
    )

    try:
        result = client.anomalies()

    except DashboardAPIError as exc:
        st.error(str(exc))
        return

    records = result.get("anomalies", [])

    high = sum(
        item.get("analysis", {}).get("severity") == "high"
        for item in records
    )

    review = sum(
        item.get("analysis", {}).get("severity") == "review"
        for item in records
    )

    samples = client.measurements()["measurements"]
    if not samples:
        st.metric("Observations available", 0)
        st.warning("No observations to classify. Anomaly counts are unavailable.")
        return
    columns = st.columns(3)

    columns[0].metric("Total anomalies", len(records))
    columns[1].metric("High severity", high)
    columns[2].metric("Requires review", review)

    severity = st.selectbox(
        "Severity filter",
        ["All", "high", "review"],
    )

    st.caption("Fixed prototype baseline · Review above 15, high above 35 µg/m³ · Latest 100 samples")
    frame = pd.DataFrame(samples)
    frame["measured_at"] = pd.to_datetime(frame.measured_at, utc=True, format="ISO8601")
    frame["review"] = 15
    frame["high"] = 35
    st.line_chart(frame, x="measured_at", y=["value", "review", "high"], height=230,
                  x_label="Observation (UTC)", y_label="PM2.5 (µg/m³)")
    with st.expander("Inspect readings and prototype thresholds"):
        st.dataframe(frame, hide_index=True, height=270)
    if not records:
        st.info("No anomalies detected in these observations.")
        return

    st.bar_chart(pd.DataFrame({"Count": [high, review]}, index=["High", "Review"]), height=150)
    st.caption("Counts cover returned flags. Select a reading for investigation.")
    if severity != "All" and not any(r.get("analysis", {}).get("severity") == severity for r in records):
        st.info("No flagged readings match this severity. Choose All to see other results.")
    primary = client.incidents(limit=100)["incidents"]
    by_observation = {(r["measurement_value"], pd.Timestamp(r["measured_at"])): r["id"] for r in primary}
    for item in records:

        analysis = item.get("analysis", {})
        measurement = item.get("measurement", {})

        level = analysis.get("severity", "unknown")

        if severity != "All" and severity != level:
            continue

        with st.expander(
            f"{level.upper()} | "
            f"{measurement.get('value', 'N/A')} µg/m³ | "
            f"{measurement.get('measured_at', 'Unknown')}"
        ):

            st.write(
                "Data status:",
                analysis.get("data_status", "unknown"),
            )

            st.write(
                "Classification reason:",
                analysis.get("reason", "Unavailable"),
            )

            st.write(
                "Live alert created:",
                "No",
            )

            st.caption(f"{measurement['source']} · {measurement.get('station', measurement.get('station_id'))}")
            st.json(analysis)
            incident_id = by_observation.get((measurement["value"], pd.Timestamp(measurement["measured_at"])))
            if incident_id and st.button(f"Inspect matching incident #{incident_id}", key=f"match_{incident_id}"):
                st.session_state["incident_" + client.city] = incident_id
                st.session_state.workspace_page = "Incidents"
                st.rerun()
            if st.button("Open investigation", key="investigate_" + measurement["measured_at"]):
                st.session_state["selected_" + client.city] = (measurement["value"], measurement["measured_at"])
                st.session_state.workspace_page = "Investigations"
                st.rerun()

    st.caption(
        "CITYMIND prototype thresholds are not "
        "official regulatory AQI classifications."
    )
