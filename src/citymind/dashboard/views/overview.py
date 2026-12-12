"""Executive environmental intelligence overview."""

import pandas as pd
import streamlit as st

from citymind.ingestion.data_quality import check_measurement_freshness
from citymind.dashboard.api_client import DashboardAPIError

from citymind.dashboard.ui import (
    hero,
    empty_state,
    pipeline,
)

def render(client):

    hero()

    try:
        measurements = client.measurements()
        anomalies = client.anomalies()
        incidents = client.incidents()

    except DashboardAPIError as exc:
        st.error(str(exc))
        return

    records = measurements.get("measurements", [])
    latest = records[0] if records else None

    st.subheader("Environmental snapshot")

    st.caption(
        "A snapshot of available environmental "
        "data and investigation records."
    )

    columns = st.columns(4)

    columns[0].metric(
        "PM2.5 (µg/m³)",
        f"{latest['value']:.1f}" if latest else "—",
        help="Latest cached measurement in µg/m³. "
             "This is not a live AQI reading.",
    )

    columns[1].metric(
        "Measurements",
        len(records),
        help="Number of measurement records returned by the API.",
    )

    columns[2].metric(
        "Detected anomalies",
        anomalies.get("count", 0) if records else "—",
        help="Anomalies detected in the available measurement cache.",
    )

    columns[3].metric(
        "Recent incidents",
        incidents.get("count", 0),
        help="Recent incident records returned by the API.",
    )

    if latest:
        freshness = check_measurement_freshness({"period": {"datetimeTo": {"utc": latest["measured_at"]}}})
        if not freshness["is_fresh"]:
            st.warning("The latest timestamp is outside the past 24 hours. Historical analysis only.")
        st.caption(
            f"Latest cached measurement: "
            f"{latest['measured_at']} | Source: OpenAQ"
        )
    else:
        st.caption(
            "No measurement data available. "
            "Zero detected anomalies does not establish safe air quality."
        )

    

    main, status = st.columns([2.2, 1])

    with main:

        with st.container(border=True):

            st.subheader("Environmental trends")

            st.caption(
                "Historical PM2.5 concentrations · µg/m³"
            )

            if records:

                frame = pd.DataFrame(records)

                frame["measured_at"] = pd.to_datetime(
                    frame["measured_at"],
                    utc=True, format="ISO8601",
                )

                frame = frame.sort_values("measured_at")

                st.line_chart(
                    frame,
                    x="measured_at",
                    y="value",
                    color="#2DD4BF",
                    height=220,
                )

            else:

                empty_state(
                    "Waiting for environmental data",
                    "Historical measurements will appear "
                    "here once data ingestion is available.",
                )

    with status:

        with st.container(border=True):

            st.subheader("Workspace status")

            st.success("Backend connected")

            st.write("**Environmental data**")

            if records:
                st.caption("Historical records available")
            else:
                st.caption("Awaiting measurement records")

            st.write("**AI investigation**")
            st.caption("Operator runs via API · View saved evidence here")

            st.write("**Autonomous actions**")
            st.caption("Live alerts disabled")

            st.write("**Access level**")
            st.caption("Read-only viewer")

    

    st.subheader("From signals to decisions")

    st.caption(
        "How CITYMIND turns environmental data "
        "into understandable intelligence."
    )

    pipeline()

    st.caption(
        "Illustration of the investigation architecture. "
        "No active execution is implied."
    )
