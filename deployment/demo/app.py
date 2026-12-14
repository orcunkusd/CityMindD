"""Streamlit Community Cloud entrypoint · Public synthetic demo.

Reuses the existing demo dashboard composition (theme, brand, workspace.render) unchanged.
Replaces only the loopback-only launcher gate with a fail-closed public gate.
"""
import sys
from pathlib import Path

if "public_runtime" not in sys.modules:
    _root = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(_root / "deployment"), str(_root / "src")]

import streamlit as st

import public_runtime as runtime

st.set_page_config(page_title="CITYMIND | Offline Demo", page_icon="🌐", layout="wide")

if reason := runtime.refusal(runtime.secrets_present(st)):
    st.error(reason)
    st.stop()
runtime.prepare(demo=True)

from citymind.dashboard.ui import apply_theme, brand  # noqa: E402
from citymind.dashboard.workspace import render  # noqa: E402

apply_theme()

with st.sidebar:
    brand()
    st.caption("SYNTHETIC OFFLINE DEMO")
    st.caption("No operational access")

render()
