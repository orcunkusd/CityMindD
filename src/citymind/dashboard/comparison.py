"""Compare hourly station observations on a common UTC grid, never fill gaps."""
import pandas as pd
import streamlit as st
from zoneinfo import ZoneInfo
from citymind.ingestion.city_archive import REGIONS


def align(frame, hours):
    if (hours not in (24, 168, 720) or frame.empty or set(frame.period) != {"1h"}
            or set(frame.unit) != {"µg/m³"} or frame.pollutant.nunique() != 1
            or frame.source.nunique() != 1 or frame.duplicated(["city", "measured_at"]).any()):
        raise ValueError("Incompatible series")
    from math import isfinite
    if (frame.measured_at.isna().any() or str(frame.measured_at.dt.tz) != "UTC"
            or not frame.measured_at.dt.floor("h").equals(frame.measured_at)
            or not frame.value.map(lambda n: type(n) in (float, int) and isfinite(n) and n >= 0).all()
            or frame[["city", "pollutant", "source"]].isna().any().any()
            or ("station" in frame and (frame.station.isna().any()
                or frame.groupby("city").station.nunique().max() != 1))):
        raise ValueError("Non-comparable hourly values")
    end = frame.measured_at.max()
    grid = pd.date_range(end=end, periods=hours * 2, freq="h")
    table = frame.pivot(index="measured_at", columns="city", values="value").reindex(grid)
    return table.iloc[hours:], table.iloc[:hours]


def render(rows, demo):
    if not rows:
        st.info("No approved hourly station archive. City coverage and current conditions are unknown.")
        return
    frame = pd.DataFrame(rows)
    frame["measured_at"] = pd.to_datetime(frame.measured_at, utc=True, format="ISO8601")
    if not demo:
        available = list(frame.city.unique())
        cities = st.multiselect("Archive cities", available, default=available)
        frame = frame[frame.city.isin(cities)]
        for city in REGIONS:
            if city not in available:
                st.caption(city + " · No approved observations")
    if frame.empty:
        st.info("Choose at least one city.")
        return
    sites = frame.drop_duplicates("station")
    if len(sites) > 1:
        with st.expander("Geographic filter"):
            for field in ("latitude", "longitude"):
                lo, hi = float(sites[field].min()), float(sites[field].max())
                if hi > lo:
                    bounds = st.slider(field.title() + " (degrees)", lo, hi, (lo, hi), step=.001, format="%.3f")
                    frame = frame[frame[field].between(*bounds)]
    if frame.empty:
        st.info("No stations within these bounds.")
        return
    selected = []
    cities = list(frame.city.unique())
    selector = st.expander("Station selection")
    for name, card in zip(cities, selector.columns(len(cities))):
        options = list(frame[frame.city == name].station.unique())
        key = "station_" + name
        previous = st.session_state.get(key)
        site = card.selectbox(name + " station", options, index=options.index(previous) if previous in options else 0)
        if demo and previous != "All":
            st.session_state[key] = site
        selected.append(site)
    frame = frame[frame.station.isin(selected)]
    hours = st.radio("Comparison window", [24, 168, 720], horizontal=True, format_func=lambda h: f"{h} h")
    current, prior = align(frame, hours)
    end = current.index[-1]
    for name, card in zip(cities, st.columns(len(cities))):
        recent, earlier = current[name], prior[name]
        latest = recent.iloc[-1]
        complete = recent.notna().all() and earlier.notna().all()
        delta = f"{recent.mean() - earlier.mean():+.2f} mean vs prior" if complete else None
        card.metric(name, "—" if pd.isna(latest) else f"{latest:.2f}", delta, delta_color="off")
        card.caption(f"{recent.count()}/{hours} hours · " + end.tz_convert(ZoneInfo(REGIONS[name][1])).strftime("%d %b %H:%M %Z"))
    st.caption(f"{frame.pollutant.iloc[0]} · µg/m³ · End of hour · {end} · One station per city · "
               f"{len(current.dropna())} shared hours · No gap filling")
    if current.dropna().empty:
        st.warning("No common hours. No comparative trend available.")
    else:
        st.line_chart(current, x_label="Hour ending (UTC)", y_label="µg/m³", height=265)
        shared = current.dropna()
        if len(cities) > 1:
            st.caption("Mean concentration during the same observed hours · µg/m³ · No population ranking")
            st.dataframe(shared.agg(["mean", "min", "max"]).round(2), width="stretch")
    with st.expander("Hourly values and gaps"):
        st.dataframe(current.iloc[::-1], height=300)
    st.subheader("Station locations")
    points = frame.drop_duplicates("station")
    st.scatter_chart(points, x="longitude", y="latitude", color="station", height=245,
                     x_label="Longitude (°)", y_label="Latitude (°)")
    st.caption(("Simulated locations" if demo else "Reviewed archive coordinates") + " · Offline coordinate plot")
    st.dataframe(points.drop(columns=["value", "measured_at"]), hide_index=True)
