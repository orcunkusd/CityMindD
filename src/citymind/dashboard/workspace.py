"""Shared navigation for strictly separate data sources."""
import streamlit as st
from citymind.dashboard.api_client import DashboardAPIError
from citymind.dashboard.ui import footer
from citymind.dashboard.views import (
    overview, air_quality, anomalies, incidents, investigations, observability, multi_city, scientific_report,
)


def render(client=None):
    demo = client is None
    with st.sidebar:
        if "workspace_page" not in st.session_state:
            st.session_state.workspace_page = "Overview"

        navigation = {
            "Overview": "▦  Overview",
            "Air Quality": "◉  Air Quality",
            "Anomalies": "◇  Anomalies",
            "Incidents": "▤  Incidents",
            "Investigations": "◎  AI Investigations",
            "Observability": "◈  Observability",
            "Multi-City": "◎  Multi-City",
            "AI Engineering Lab": "◫  AI Engineering Lab",
            "Scientific Report": "▤  Izmir Scientific Report",
        }

        def select_page(name):
            st.session_state.workspace_page = name

        for name, label in navigation.items():

            st.button(
                label,
                on_click=select_page,
                args=(name,),
                key=f"nav_{name}",
                type=(
                    "primary"
                    if st.session_state.workspace_page == name
                    else "secondary"
                ),
                width="stretch",
            )

        page = st.session_state.workspace_page

        st.divider()

        if demo:
            from citymind.dashboard.scenario import CENTRES, Scenario
            city = st.selectbox("Scenario city", list(CENTRES))
            client = Scenario(city, st.session_state.get("selected_" + city))
        else:
            st.caption("İzmir · PM2.5")
            st.caption("Local archive · No automatic polling")
            st.button("↻ Reload workspace", width="stretch")
    if demo:
        st.warning("SYNTHETIC DEMO · " + client.city + " · January 2026 UTC · No operational access")

    pages = {
        "Overview": overview.render,
        "Air Quality": air_quality.render,
        "Anomalies": anomalies.render,
        "Incidents": incidents.render,
        "Investigations": investigations.render,
        "Observability": observability.render,
        "Multi-City": multi_city.render,
        "Scientific Report": scientific_report.render,
    }

    with st.spinner("Loading workspace…"):
        try:
            if page == "AI Engineering Lab":
                from citymind.dashboard.lab.view import render as render_lab
                render_lab()
            else:
                pages[page](client)
        except DashboardAPIError as error:
            st.error(str(error))
            return
        except (ValueError, KeyError, TypeError, IndexError):
            st.error("Unexpected backend data. Refresh or check the API.")
            return

    from datetime import UTC, datetime
    st.caption("View refreshed " + datetime.now(UTC).strftime("%d %b %Y · %H:%M:%S UTC"))
    footer("AI Investigations" if page == "Investigations" else page)
