"""Historical incident intelligence explorer."""

import pandas as pd
import streamlit as st

from citymind.dashboard.controls import command
from citymind.dashboard.api_client import DashboardAPIError
from citymind.dashboard.ui import empty_state


def render(client):

    st.title("Incident Explorer")

    st.caption(
        "Explore recorded environmental events, "
        "classifications and system decisions."
    )

    match_id = st.session_state.pop("incident_" + client.city, None)
    filters = st.columns(2)

    with filters[0]:
        limit = st.selectbox(
            "Recent records",
            [10, 20, 50, 100],
            index=3 if match_id else 1,
        )

    with filters[1]:
        severity = st.selectbox(
            "Severity",
            ["All", "high", "review", "normal"],
        )

    try:
        result = client.incidents(limit=limit)

    except DashboardAPIError as exc:
        st.error(str(exc))
        return

    records = result.get("incidents", [])

    if not records and not client.synthetic:
        if not client.measurements(limit=1)["measurements"]:
            st.metric("Incidents assessed", "—")
            st.warning("No observations or incident records. Incident assessment is unavailable.")
            return
        st.info("Zero recorded incidents. Anomaly flags and operator investigations are separate.")

    columns = st.columns(4)

    columns[0].metric(
        "Returned records",
        len(records),
    )

    columns[1].metric(
        "High severity",
        sum(
            item.get("severity") == "high"
            for item in records
        ),
    )

    columns[2].metric(
        "Requires review",
        sum(
            item.get("severity") == "review"
            for item in records
        ),
    )

    columns[3].metric(
        "Historical data",
        sum(
            item.get("data_status") == "stale"
            for item in records
        ),
    )

    if not records:

        empty_state(
            "No incident records available",
            "Recorded environmental events will appear "
            "here when incident data is available."
        )

        return

    query = st.text_input("Search ID, date or decision").strip().casefold()
    records = [r for r in records if query in f"{r['id']} {r['measured_at']} {r['decision']}".casefold()]
    filtered = [
        item for item in records
        if severity == "All"
        or item.get("severity") == severity
    ]

    if not filtered:
        st.info("No records match the selected filter.")
        return

    st.subheader("Incident history")

    frame = pd.DataFrame(filtered)

    st.dataframe(
        frame,
        hide_index=True,
        width="stretch",
        column_config={
            "id": "Incident ID",
            "measurement_value": st.column_config.NumberColumn(
                "PM2.5 (µg/m³)",
                format="%.1f",
            ),
            "measured_at": "Measurement time",
            "data_status": "Data status",
            "severity": "Severity",
            "decision": "System decision",
            "created_at": "Recorded at",
        },
    )

    st.caption(
        "Counts represent returned records, "
        "not the complete incident database."
    )

    st.divider()

    st.subheader("Incident details")

    lookup = {
        item["id"]: item
        for item in filtered
    }

    selected = st.selectbox(
        "Select an incident",
        options=list(lookup),
        index=list(lookup).index(match_id) if match_id in lookup else 0,
        format_func=lambda incident_id: (
            f"INC-{incident_id} | "
            f"{lookup[incident_id].get('severity', 'unknown').upper()}"
        ),
    )

    try:
        incident = client.incident(selected)
        if not client.synthetic:
            events = client.reviews(selected)
            st.subheader("Review history")
            if events:
                st.dataframe(events, hide_index=True)
            if len(events) < 2:
                stage = ["reviewed", "acknowledged"][len(events)]
                command(client, stage, "Mark " + stage, identifier=selected)
            st.caption("Review receipts do not authorize external actions.")
        related = [r for r in client.investigations(100)["investigations"]
                   if r.get("incident_id") == selected or (client.synthetic and r.get("id") == selected)]
        if related:
            with st.expander("Linked investigations and evidence"):
                st.json(related)
                if st.button("Inspect linked investigation"):
                    st.session_state["linked_" + client.city] = related[0]["investigation_id"]
                    st.session_state.workspace_page = "Investigations"
                    st.rerun()

    except DashboardAPIError as exc:
        st.error(str(exc))
        return

    left, right = st.columns([1.4, 1])

    with left:

        with st.container(border=True):

            st.subheader(f"INC-{selected}")

            value = incident.get("measurement_value")

            st.metric(
                "Recorded PM2.5",
                f"{value:.1f} µg/m³"
                if value is not None else "N/A",
            )

            level = incident.get("severity", "unknown")

            if level == "high":
                st.warning("High severity classification")

            elif level == "review":
                st.warning("Review recommended")

            elif level == "normal":
                st.info("Normal classification")

            else:
                st.info("Classification unavailable")

            st.write(
                "**System decision**",
                incident.get("decision", "Unavailable"),
            )

    with right:

        with st.container(border=True):

            st.subheader("Data context")

            st.write("**Measurement time**")
            st.caption(
                incident.get("measured_at", "Unavailable")
            )

            st.write("**Recorded at**")
            st.caption(
                incident.get("created_at", "Unavailable")
            )

            st.write("**Data status**")
            st.caption(
                incident.get("data_status", "Unknown")
            )

            if incident.get("data_status") == "stale":
                st.warning(
                    "Historical measurement. "
                    "Not a current environmental alert."
                )

    st.info(
        "This page displays recorded incident information. "
        "Supporting evidence and investigation traces "
        "require separate verified records."
    )

    with st.expander("Technical incident record"):
        st.json(incident)
