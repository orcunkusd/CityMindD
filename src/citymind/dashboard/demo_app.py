"""Explicit local-only synthetic administration demo."""

from citymind.dashboard.auth import demo_gate_errors

import streamlit as st

from citymind.dashboard.ui import (
    apply_theme,
    brand,
    footer,
)
from citymind.dashboard.views.multi_city import (
    render_demo,
)


st.set_page_config(
    page_title="CITYMIND | Offline Demo",
    page_icon="🌐",
    layout="wide",
)

errors = demo_gate_errors(st.get_option("server.address"))
if errors:
    st.error("Offline demonstration is disabled.")
    for error in errors:
        st.info(error)
    st.code("python scripts/workspace.py demo")
    st.stop()

apply_theme()

with st.sidebar:
    brand()
    st.caption("SYNTHETIC OFFLINE DEMO")
    st.caption("No operational access")

render_demo()
footer()
