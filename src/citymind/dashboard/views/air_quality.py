"""Historical air quality visualization."""

import pandas as pd
import streamlit as st

from citymind.dashboard.api_client import DashboardAPIError


def render(client):

    st.title("Air Quality Monitoring")

    st.caption(
        "OpenAQ historical PM2.5 measurements | Izmir"
    )

    limit = st.select_slider(
        "Measurement records",
        options=[10, 20, 50, 100],
        value=50,
    )

    try:
        result = client.measurements(limit=limit)

    except DashboardAPIError as exc:
        st.error(str(exc))
        return

    records = result.get("measurements", [])

    if not records:
        st.info("No historical measurements available.")
        return

    frame = pd.DataFrame(records)

    frame["measured_at"] = pd.to_datetime(
        frame["measured_at"],
        utc=True, format="ISO8601",
    )

    frame = frame.sort_values("measured_at")

    st.caption("OpenAQ · Station 2946 · Sensor 2078778 · All timestamps in UTC")
    columns = st.columns(3)

    columns[0].metric(
        "Average PM2.5",
        f"{frame['value'].mean():.1f}",
    )

    columns[1].metric(
        "Maximum PM2.5",
        f"{frame['value'].max():.1f}",
    )

    columns[2].metric(
        "Minimum PM2.5",
        f"{frame['value'].min():.1f}",
    )

    st.caption(
        "Unit: µg/m³ | Statistics cover returned records only."
    )

    st.line_chart(
        frame,
        x="measured_at",
        y="value",
    )

    st.subheader("Measurement Records")

    st.dataframe(
        frame,
        hide_index=True,
        width="stretch",
    )

    st.caption(
        "Historical measurements are not a live AQI feed."
    )
