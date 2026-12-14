"""Streamlit Community Cloud entrypoint · Public operational preview.

Renders the existing operational workspace (workspace.render) with a read-only synthetic
client. There is no backend, no credential and no owner data, so the private workspace
login is not involved: the original app.py and its authentication remain unchanged.
"""
import sys
from pathlib import Path

if "public_runtime" not in sys.modules:
    _root = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(_root / "deployment"), str(_root / "src")]

import streamlit as st

import public_runtime as runtime

st.set_page_config(page_title="CITYMIND | Urban Intelligence", page_icon="🌐", layout="wide",
                   initial_sidebar_state="auto")

if reason := runtime.refusal(runtime.secrets_present(st)):
    st.error(reason)
    st.stop()
runtime.prepare(demo=False)

from citymind.dashboard.ui import apply_theme, brand  # noqa: E402
from citymind.dashboard.workspace import render  # noqa: E402

apply_theme()

with runtime.PreviewClient(st.session_state.get("selected_Izmir")) as client:
    with st.sidebar:
        brand()
        st.caption("OPERATIONAL  ·  Viewer")
        st.caption("PUBLIC PREVIEW · Synthetic fixture")
        st.badge("Synthetic fixture · No backend", color="orange")
    st.warning("PUBLIC PREVIEW · Synthetic İzmir fixture · Not operational data · "
               "Operator actions, providers and AI inference are disabled")
    render(client)
