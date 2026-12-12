"""CITYMIND intelligence workspace."""

import os
import streamlit as st

from citymind.dashboard.auth import is_authorized, local_login_allowed

from citymind.dashboard.config import load_dashboard_config

from citymind.dashboard.api_client import (
    CityMindAPIClient,
    DashboardAPIError,
)

from citymind.dashboard.ui import (
    apply_theme,
    brand,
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

from citymind.dashboard.workspace import render

with CityMindAPIClient(config) as client:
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

    render(client)
