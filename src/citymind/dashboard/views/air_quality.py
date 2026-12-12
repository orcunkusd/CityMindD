"""UTC archive browser and local-only import."""
import csv
import pandas as pd
import streamlit as st

from citymind.dashboard.controls import command
from citymind.dashboard.scenario import FACTORS


def render(client):
    st.title("Air Quality")
    st.caption(f"{client.city} · UTC · Concentration in µg/m³")
    command(client, "refresh", "Import approved local OpenAQ cache")
    st.info("AQI unavailable. Hourly coverage, averaging period and applicable regulatory standard "
            "must be verified before an index can be reported.")
    left, middle, right = st.columns(3)
    pollutant = left.selectbox("Pollutant", list(FACTORS) if client.synthetic else ["PM2.5"])
    rows = client.series(pollutant)
    if not client.synthetic:
        info = client.cache_status
        st.caption("OpenAQ · Station 2946 / Sensor 2078778 · Local files only · Remote health unknown")
        if info["files"] != info["usable_files"] or info["validated"] != info["examined"]:
            st.warning("Some cached files or readings failed validation. Inspect local provider diagnostics.")
        if info["truncated"]:
            st.warning("Cache scan reached the file or record limit.")
        with st.expander("Local provider diagnostics"):
            st.json(info)
    if not rows:
        st.warning("No measurements. Check the authorized local archive and OpenAQ sensor 2078778.")
        return
    frame = pd.DataFrame(rows)
    frame["measured_at"] = pd.to_datetime(frame.measured_at, utc=True, format="ISO8601")
    station = middle.selectbox("Station", ["All", *frame.station.unique()])
    window = right.selectbox("History", ["24 hours", "7 days", "30 days", "All available"])
    if station != "All":
        frame = frame[frame.station == station]
    latest = frame.measured_at.max()
    day = st.date_input("Through date (UTC)", latest.date(), min_value=frame.measured_at.min().date(),
                        max_value=latest.date())
    end = min(latest, pd.Timestamp(day, tz="UTC") + pd.Timedelta(days=1) - pd.Timedelta(nanoseconds=1))
    frame = frame[frame.measured_at <= end]
    if window != "All available":
        frame = frame[frame.measured_at > end - pd.Timedelta(window)]
    if frame.empty:
        st.info("No readings in this window.")
        return
    st.caption(f"{len(frame)} samples · Through {end} · {rows[0]['source']} · License {rows[0]['license']}")
    latest_row = frame.sort_values("measured_at", ascending=False).iloc[0]
    cards = st.columns(3)
    cards[0].metric("Stations in view", int(frame.station.nunique()))
    cards[1].metric("Maximum µg/m³", f"{frame.value.max():.2f}")
    cards[2].metric("Readings", len(frame))
    st.caption(f"Last sample in view · {latest_row.measured_at} · UTC timestamps")
    st.line_chart(frame, x="measured_at", y="value", color="station", height=310)
    st.dataframe(frame.sort_values("measured_at", ascending=False), hide_index=True, width="stretch")
    st.subheader("Station comparison")
    st.caption("Descriptive statistics over available samples. Gaps can bias means.")
    if client.synthetic:
        hourly = frame[frame.measured_at > end - pd.Timedelta(hours=24)]
        for site, samples in hourly.groupby("station"):
            expected = pd.date_range(end.floor("h"), periods=24, freq="-1h")
            if len(samples) == 24 and set(samples.measured_at) == set(expected):
                st.caption(f"{site} · Complete 24-hour synthetic mean {samples.value.mean():.2f} µg/m³")
            else:
                st.caption(f"{site} · Insufficient hourly coverage")
    st.dataframe(frame.groupby("station").value.agg(["count", "mean", "max"]), width="stretch")
    if client.synthetic:
        export = frame.map(lambda x: "'" + x if isinstance(x, str) and
                           x.lstrip().startswith(("=", "+", "-", "@")) else x)
        st.download_button("Download synthetic CSV", export.to_csv(index=False, quoting=csv.QUOTE_ALL),
                           "synthetic.csv", "text/csv")
    else:
        st.caption("Export disabled pending license verification. Up to 3,000 recent samples.")
