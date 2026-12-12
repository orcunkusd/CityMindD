"""City overview with offline geographic comparison."""
import pandas as pd
import streamlit as st

from citymind.dashboard.scenario import END, Scenario
from citymind.dashboard.controls import observations, open_page
from citymind.ingestion.data_quality import check_measurement_freshness


def geography(cities):
    stations = [row for city in cities for row in Scenario(city).series()[:2]]
    st.scatter_chart(pd.DataFrame(stations), x="longitude", y="latitude", color="station", height=265)
    st.caption("Station coordinates in degrees · Zoom and hover · Offline, no external map tiles")


def render(client):
    st.title("Environmental overview")
    st.caption(f"{client.city}  ·  " + ("Synthetic observations" if client.synthetic else "OpenAQ archive · Remote status unknown"))
    frame = observations(client, overview=True)
    incidents = client.incidents()["incidents"]
    runs = client.investigations(5)["investigations"]
    cols = st.columns(4)
    empty = frame.empty
    cols[0].metric("Latest µg/m³", "—" if empty else f"{frame.value.iloc[0]:.1f}")
    cols[1].metric("Samples", len(frame))
    cols[2].metric("Peak µg/m³", "—" if empty else f"{frame.value.max():.1f}")
    cols[3].metric("Recent incidents", len(incidents))
    if not empty:
        stamp = frame.measured_at.iloc[0].isoformat()
        quality = check_measurement_freshness({"period": {"datetimeTo": {"utc": stamp}}},
                                              now=END if client.synthetic else None)
        if not quality["is_fresh"]:
            st.warning("Latest sample outside the past 24 hours. Historical analysis only.")
        st.caption(f"Latest at {frame.station.iloc[0]} · {stamp} · {quality['status'].title()} "
                   + ("at scenario time" if client.synthetic else "· Coverage unverified"))
        st.line_chart(frame, x="measured_at", y="value", color="station", height=245,
                      x_label="Observation (UTC)", y_label=f"{frame.pollutant.iloc[0]} (µg/m³)")
        with st.expander("Inspect chart readings"):
            st.dataframe(frame, hide_index=True, height=260)
    else:
        st.warning("Risk unknown. No valid measurements in the archive or local OpenAQ cache.")
        st.info("Use Air Quality to import an operator-approved local cache.")
    if st.button("Explore readings" if not empty else "Open Air Quality"):
        open_page("Air Quality")
    st.caption("Workspace activity · PM2.5 across all dates")
    for name, items, fields in [
        ("Recent incidents", incidents[:5], ["id", "severity", "created_at"]),
        ("Recent investigations", runs, ["recorded_at", "decision", "measurement_value"]),
    ]:
        st.subheader(name)
        if items:
            st.dataframe(pd.DataFrame(items)[fields], hide_index=True, width="stretch")
            destination = "Incidents" if "id" in fields else "Investigations"
            if st.button("Open " + destination):
                open_page(destination)
        else:
            st.caption("No records available.")
