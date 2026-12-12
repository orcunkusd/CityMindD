"""UTC archive browser and local-only import."""
import csv
import pandas as pd
import streamlit as st

from citymind.dashboard.controls import command, observations, open_page



def render(client):
    st.title("Air Quality")
    st.caption(f"{client.city} · UTC · Concentration in µg/m³")
    if not client.synthetic:
        from citymind.dashboard.views.modeled_air_quality import render as render_modeled
        render_modeled(client)
    command(client, "refresh", "Import approved local OpenAQ cache")
    st.info("AQI unavailable. Hourly coverage, averaging period and applicable regulatory standard "
            "must be verified before an index can be reported.")
    frame = observations(client)
    if not client.synthetic:
        info = client.cache_status
        if run := info.get("snapshot"):
            st.caption(f"Last successful v3 snapshot {run['refreshed']} · {run['accepted']} validated · "
                       f"{run['inserted']} new · {run['pages']} pages · Latest hour ending {run['latest']}")
        if worker := info.get("worker"):
            st.caption(f"Last worker attempt {worker['attempted']} · {worker['outcome'].replace('_', ' ')}")
        else:
            st.caption("No worker attempt recorded. Import reads an approved local cache and never calls OpenAQ.")
        st.caption("OpenAQ · Station 2946 / Sensor 2078778 · Remote health unknown between requests")
        if info["files"] != info["usable_files"] or info["validated"] != info["examined"]:
            st.warning("Some cached files or readings failed validation. Inspect local provider diagnostics.")
        if info["truncated"]:
            st.warning("Cache scan reached the file or record limit.")
        with st.expander("Local provider diagnostics"):
            st.json(info)
    if frame.empty:
        st.metric("Readings in view", 0)
        st.info("No readings in this window. Check the date or import an approved local archive.")
        return
    latest_row = frame.iloc[0]
    end = latest_row.measured_at
    st.caption(f"{len(frame)} samples · Through {end} · {latest_row.source} · License {latest_row.license}")
    if not client.synthetic and latest_row.source == "OpenAQ v3":
        st.text(f"OpenAQ · Provider {latest_row.provider} · {latest_row.attribution or 'Name unavailable'}")
        st.caption(f"Hourly PM2.5 · {latest_row.latitude}° N, {latest_row.longitude}° E · Acquired {latest_row.acquired}")
    cards = st.columns(3)
    cards[0].metric("Stations in view", int(frame.station.nunique()))
    cards[1].metric("Maximum µg/m³", f"{frame.value.max():.2f}")
    cards[2].metric("Readings", len(frame))
    st.caption(f"Last sample in view · {latest_row.measured_at} · UTC timestamps")
    st.line_chart(frame, x="measured_at", y="value", color="station", x_label="Observation (UTC)", y_label="µg/m³", height=280)
    st.dataframe(frame.sort_values("measured_at", ascending=False), hide_index=True, width="stretch", height=330)
    if latest_row.pollutant == "PM2.5" and st.button("Inspect PM2.5 flags · latest 100 at primary station"):
        open_page("Anomalies")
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
