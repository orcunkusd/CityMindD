"""CITYMIND intelligence workspace."""

import os
import streamlit as st

from citymind.dashboard.auth import is_authorized, local_login_allowed

from citymind.dashboard.config import load_dashboard_config

from citymind.dashboard.api_client import (
    CityMindAPIClient,
    DashboardAPIError,
)

from citymind.dashboard.views import (
    overview,
    air_quality,
    anomalies,
    incidents,
    investigations,
    observability,
    multi_city,
)

from citymind.dashboard.ui import (
    apply_theme,
    brand,
    footer,
)

st.set_page_config(
    page_title="CITYMIND | Urban Intelligence",
    page_icon="🌐",
    layout="wide",
    initial_sidebar_state="expanded",
)

try:
    config = load_dashboard_config()

except ValueError:
    st.error("Workspace configuration is unavailable.")
    st.stop()

if os.getenv("CITYMIND_DASHBOARD_AUTH_MODE") == "azure":
    if os.getenv("CITYMIND_TRUSTED_IDENTITY_PROXY") != "1":
        st.error("Trusted identity proxy required.")
        st.stop()
else:
    password = st.sidebar.text_input("Workspace password", type="password", max_chars=128)
    address = st.get_option("server.address")
    if not local_login_allowed(address, password):
        st.info("Enter your workspace password on the private dashboard port.")
        st.stop()

if not is_authorized(st.context.headers):
    st.error("Access denied.")
    st.stop()

apply_theme()

client = CityMindAPIClient(config)

with st.sidebar:

    brand()

    try:
        if client.health().get("status") != "healthy":
            raise DashboardAPIError("Health check failed")


    except DashboardAPIError:
        st.error("Backend unavailable")
        st.button("Retry connection")
        st.stop()

    try:
        if client.readiness().get("status") != "ready":
            raise DashboardAPIError("Readiness failed")
        st.success("Backend connected · Ready")
    except DashboardAPIError:
        st.warning("Connected, but backend is not ready.")
        st.button("Retry readiness")
        st.stop()

    st.caption("WORKSPACE")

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

    st.caption("MONITORING REGION")
    st.markdown("**İzmir, Türkiye**")
    st.caption("Read-only workspace")

    st.button(
        "↻ Refresh data",
        width="stretch",
    )

    st.caption("CITYMIND · Development Preview")


pages = {
    "Overview": overview.render,
    "Air Quality": air_quality.render,
    "Anomalies": anomalies.render,
    "Incidents": incidents.render,
    "Investigations": investigations.render,
    "Observability": observability.render,
    "Multi-City": multi_city.render,
}

with st.spinner("Loading workspace…"):
    try:
        pages[page](client)
    except DashboardAPIError as error:
        st.error(str(error))
    except (ValueError, KeyError, TypeError, IndexError):
        st.error("Unexpected backend data. Refresh or check the API.")

footer()
