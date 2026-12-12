"""CITYMIND intelligence workspace."""

import os
from time import monotonic
import streamlit as st

from citymind.dashboard.auth import is_authorized, session_proof, valid_session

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
    initial_sidebar_state="auto",
)

try:
    config = load_dashboard_config()

except ValueError:
    st.error("Workspace configuration is unavailable.")
    st.stop()

apply_theme()
local = os.getenv("CITYMIND_DASHBOARD_AUTH_MODE", "local") == "local"
if not local:
    if os.getenv("CITYMIND_TRUSTED_IDENTITY_PROXY") != "1":
        st.error("Trusted identity proxy required.")
        st.stop()
else:
    address = st.get_option("server.address")
    state = st.session_state

    def authenticate():
        password = state.pop("_password", "")
        state.clear()
        state["_viewer"] = session_proof(address, password, monotonic())

    def sign_out():
        state.clear()

    now = monotonic()
    proof = state.get("_viewer")
    if not valid_session(proof, address, now):
        sign_out()
        with st.container(border=True):
            brand()
            st.title("Private workspace")
            st.info("Enter your workspace password on the private dashboard port.")
            st.text_input("Workspace password", type="password", max_chars=128,
                          key="_password", on_change=authenticate)
            st.caption("Press Enter to sign in as Viewer. Operator actions require separate confirmation.")
        st.stop()
    state["_viewer"] = (proof[0], now, proof[2])

    @st.fragment(run_every=30)
    def expire():
        if not valid_session(state.get("_viewer"), address, monotonic()):
            sign_out()
            st.rerun()

    expire()

if not is_authorized(st.context.headers):
    st.error("Access denied.")
    st.stop()

from citymind.dashboard.workspace import render

with CityMindAPIClient(config) as client:
    with st.sidebar:

        brand()
        st.caption("OPERATIONAL  ·  Viewer")
        if local:
            st.button("Sign out", on_click=sign_out, width="stretch",
                      help="Session ends after 15 min idle or 1 hour total.")
        else:
            st.caption("Sign out via your identity provider.")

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
            st.badge("Backend connected · Ready", color="green")
        except DashboardAPIError:
            st.warning("Connected, but backend is not ready.")
            st.button("Retry readiness")
            st.stop()

    render(client)
