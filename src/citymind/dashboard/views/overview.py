"""City overview with offline geographic comparison."""
import pandas as pd
import streamlit as st

from citymind.dashboard.scenario import END
from citymind.dashboard.controls import observations, open_page
from citymind.ingestion.data_quality import check_measurement_freshness


def render(client):
    st.title("Environmental overview")
    st.caption(f"{client.city}  ·  " + ("Synthetic observations" if client.synthetic else "OpenAQ archive · PM2.5"))
    frame = observations(client, overview=True)
    incidents = client.incidents()["incidents"]
    runs = client.investigations(5)["investigations"]
    cols = st.columns(4)
    empty = frame.empty
    cols[0].metric("Latest µg/m³", "—" if empty else f"{frame.value.iloc[0]:.1f}")
    cols[1].metric("Samples", len(frame))
    cols[2].metric("Peak µg/m³", "—" if empty else f"{frame.value.max():.1f}")
    cols[3].metric("Recent incidents", "—" if empty and not incidents else len(incidents))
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
        st.info("Air Quality shows acquisition attempts and local imports. A connected backend can have an empty archive.")
    if not client.synthetic:
        info = client.cache_status
        worker = info.get("worker") or {}
        status = worker.get("outcome", "no recorded attempt").replace("_", " ")
        profiles = info.get("profiles", [])
        local = "E5 and NeMo startup checks passed" if info.get("local_ai_probe") else "No E5 or NeMo startup check"
        st.subheader("Operational status")
        st.caption(f"OpenAQ · {status.capitalize()} · Remote health unknown between requests")
        st.caption(f"Local AI · {local} · MCP " + ("enabled" if "mcp" in profiles else "disabled"))
        st.caption("Groq · " + ("One operator request available" if "groq" in profiles else "No live request enabled"))
        st.caption("Viewer · Read only. Each operator command needs a separate key and confirmation.")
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
