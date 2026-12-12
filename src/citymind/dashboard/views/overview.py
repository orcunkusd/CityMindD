"""City overview with offline geographic comparison."""
import pandas as pd
import streamlit as st

from citymind.dashboard.scenario import END, FACTORS, Scenario
from citymind.ingestion.data_quality import check_measurement_freshness


def geography(cities):
    stations = [row for city in cities for row in Scenario(city).series()[:2]]
    st.scatter_chart(pd.DataFrame(stations), x="longitude", y="latitude", color="station", height=265)
    st.caption("Station coordinates in degrees · Zoom and hover · Offline, no external map tiles")


def render(client):
    st.title("Environmental overview")
    st.caption(f"{client.city} · PM2.5 · Station " + ("1 · Synthetic" if client.synthetic else "2946 · OpenAQ"))
    rows = client.measurements()["measurements"]
    anomalies = client.anomalies()["anomalies"]
    incidents = client.incidents()["incidents"]
    runs = client.investigations(5)["investigations"]
    cols = st.columns(4)
    cols[0].metric("Latest µg/m³", f"{rows[0]['value']:.1f}" if rows else "—")
    cols[1].metric("Samples", len(rows))
    cols[2].metric("Flagged in response", len(anomalies) if rows else "—")
    cols[3].metric("Recent incidents", len(incidents))
    if rows:
        stamp = rows[0]["measured_at"]
        if not check_measurement_freshness({"period": {"datetimeTo": {"utc": stamp}}}, now=END if client.synthetic else None)["is_fresh"]:
            st.warning("Latest sample outside the past 24 hours. Historical analysis only.")
        st.caption(f"Latest timestamp {stamp} · Prototype flags above 15 and 35 µg/m³ · No live alerts")
        frame = pd.DataFrame(rows)
        frame["measured_at"] = pd.to_datetime(frame.measured_at, utc=True, format="ISO8601")
        st.line_chart(frame, x="measured_at", y="value", color="#2DD4BF", height=245)
        if client.synthetic:
            st.subheader("Latest concentrations · µg/m³")
            st.dataframe([{p: client.series(p)[0]["value"] for p in FACTORS}], hide_index=True)
            geography([client.city])
        else:
            st.caption("Station coordinates unavailable in the legacy cache.")
    else:
        st.warning("Risk unknown. No valid measurements in the archive or local OpenAQ cache.")
        st.info("Live polling is disabled. Air Quality accepts an operator-approved local cache import.")
    for name, items, fields in [
        ("Recent incidents", incidents[:5], ["id", "severity", "created_at"]),
        ("Recent investigations", runs, ["recorded_at", "decision", "measurement_value"]),
    ]:
        st.subheader(name)
        if items:
            st.dataframe(pd.DataFrame(items)[fields], hide_index=True, width="stretch")
        else:
            st.caption("No records available.")
