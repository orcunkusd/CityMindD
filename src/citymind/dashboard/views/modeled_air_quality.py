"""Operational dashboard view of local Open-Meteo grid estimates."""

import pandas as pd
import streamlit as st

from citymind.dashboard.api_client import DashboardAPIError
from citymind.ingestion.open_meteo import CITIES, NOTICE, UNIT

LABELS = {"izmir": "Izmir", "barcelona": "Barcelona", "vienna": "Vienna"}


def render(client):
    st.subheader("Modeled air quality")
    st.caption("Open-Meteo / CAMS · Grid estimates · Completed UTC hours")
    cities = st.multiselect("Cities", list(CITIES), default=["izmir"], format_func=LABELS.__getitem__)
    pollutant = st.selectbox("Modeled pollutant", ["pm2_5", "pm10"],
                            format_func={"pm2_5": "PM2.5", "pm10": "PM10"}.__getitem__)
    series = []
    for city in cities:
        try:
            evidence = client.modeled_air_quality(city)
        except DashboardAPIError:
            st.warning(f"{LABELS[city]} · Modeled evidence unavailable")
            continue
        if not evidence:
            st.caption(f"{LABELS[city]} · No approved Open-Meteo snapshot")
            continue
        rows = evidence["rows"]
        if not rows:
            continue
        freshness = "Fresh" if evidence["fresh"] else "Stale"
        st.caption(f"{LABELS[city]} · {freshness} · {len(rows)} completed hours · "
                   f"{rows[0]['valid_at']} through {rows[-1]['valid_at']} · "
                   f"Retrieved {evidence['retrieved_at']} · {evidence['attribution']}")
        st.caption(evidence.get("rights_notice", NOTICE))
        if stats := evidence["statistics"].get(pollutant):
            st.metric(f"{LABELS[city]} latest modeled concentration",
                      f"{stats['latest']:.2f} {UNIT}",
                      f"{stats['change_from_previous_hour']:+.2f} {UNIT} from previous hour",
                      delta_color="off")
            if stats["screening_signal"]:
                st.warning(f"{LABELS[city]} · Model-based screening signal requires human review")
        if evidence["fresh"]:
            frame = pd.DataFrame(rows)
            frame["valid_at"] = pd.to_datetime(frame["valid_at"], utc=True)
            series.append(frame.set_index("valid_at")[pollutant].rename(LABELS[city]))
    if series:
        overlap = pd.concat(series, axis=1, join="inner")
        if overlap.empty:
            st.info("The selected fresh snapshots have no shared completed hours.")
        else:
            st.line_chart(overlap, x_label="Valid time (UTC)", y_label=UNIT, height=260)
