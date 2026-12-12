"""Shared CITYMIND visual design system."""

from html import escape

import streamlit as st

def apply_theme():

    st.markdown("""
    <style>

    [data-testid="stMetricValue"] > div, [data-testid="stMetricLabel"] p {
        white-space: normal;
        overflow-wrap: anywhere;
    }
    [data-testid="stColumn"] {min-width: 0;}
    [data-testid="stDataFrame"], [data-testid="stVegaLiteChart"] {max-width: 100%;}
    [data-testid="stMetricDelta"] {font-variant-numeric: tabular-nums;}
    [data-testid="stSidebar"] button {min-height: 2.45rem;}
    [data-testid="stForm"] {border-color: #36506A;}
        :focus-visible {outline: 3px solid #5EEAD4; outline-offset: 3px;}
    [data-testid="stCaptionContainer"] p, label p {font-size: .9rem; color: #BACBDE; line-height: 1.5;}
    [data-testid="stSidebar"] [data-testid="stVerticalBlock"] {gap: .45rem;}
    [data-testid="stSidebar"] .stButton button {justify-content: flex-start; padding-inline: 1rem;}
    h1 {font-size: clamp(1.65rem, 3vw, 2.3rem); line-height: 1.18;}
    h2 {font-size: clamp(1.4rem, 2.2vw, 1.75rem);}
    h3 {font-size: 1.18rem;}
    [data-testid="stMetricValue"] {font-variant-numeric: tabular-nums;}
    [data-testid="stMetric"] {height:100%;}
    @media (max-width: 1000px) {
        [data-testid="stHorizontalBlock"] {flex-wrap: wrap;}
        [data-testid="stColumn"] {flex: 1 1 12rem;}
    }
    @media (max-width: 760px) {
        .block-container {padding-inline: 1rem;}
        [data-testid="stColumn"] {min-width: min(100%, 9rem);}
    }
    .block-container {
        max-width: 1440px;
        padding-top: 4rem; padding-inline: clamp(1rem, 3vw, 3rem);
        padding-bottom: 3rem;
    }

    [data-testid="stSidebar"] {
        background: #0D1726;
        border-right: 1px solid #223247;
    }



    h1, h2, h3 {
        letter-spacing: -0.035em;
    }

    [data-testid="stMetric"] {
        background: #111E2E;
        border: 1px solid #26374B;
        border-radius: 14px;
        padding: clamp(9px, 1.2vw, 18px);
        min-height: 96px;
    }

    [data-testid="stMetricValue"] {
        font-weight: 650;
        font-size: clamp(1.15rem, 2vw, 1.8rem);
    }

    [data-testid="stMetricLabel"] {
        color: #B3C2D5;
    }

    .cm-brand {
        font-size: clamp(1.15rem, 2vw, 1.8rem);
        font-weight: 800;
        letter-spacing: -0.05em;
        color: #F1F5F9;
    }

    .cm-brand span {
        color: #2DD4BF;
    }

    .cm-brand-subtitle {
        font-size: 0.875rem;
        letter-spacing: 0.045em;
        color: #94A3B8;
        margin-bottom: 0.55rem;
    }

    .cm-empty {
        border: 1px dashed #33465B;
        border-radius: 14px;
        padding: 1.25rem;
        text-align: center;
        background: #0D1726;
        margin: 0.7rem 0;
    }

    .cm-empty-icon {
        color: #5EEAD4;
        font-size: 2rem;
        margin-bottom: 0.8rem;
    }

    .cm-empty-title {
        font-weight: 650;
        font-size: 1.05rem;
        color: #E2E8F0;
        margin-bottom: 0.5rem;
    }

    .cm-empty-description {
        color: #94A3B8;
        font-size: 0.9rem;
        line-height: 1.6;
    }

    .stButton button {
        border-radius: 10px;
        font-weight: 600;
    }

    .cm-footer {
        border-top: 1px solid #26374B;
        padding-top: 1rem;
        margin-top: 2rem;
        color: #94A3B8;
        font-size: 0.875rem;
    }

    [data-testid="stVerticalBlock"] {gap: 0.8rem;}
    hr {margin: 0.6rem 0;}
    .stButton button p {white-space: normal; overflow-wrap: anywhere;}
    /* CITYMIND navigation contrast */

    [data-testid="stSidebar"] button[kind="primary"] {
        background: #153D43;
        color: #5EEAD4;
        border: 1px solid #2DD4BF;
    }

    [data-testid="stSidebar"] button[kind="primary"] p {
        color: #5EEAD4;
    }

</style>
    """, unsafe_allow_html=True)

def brand():

    st.markdown("""
    <div class="cm-brand">
        CITY<span>MIND</span>
    </div>
    <div class="cm-brand-subtitle">
        URBAN INTELLIGENCE PLATFORM
    </div>
    """, unsafe_allow_html=True)

def empty_state(title, description):

    st.markdown(f"""
    <div class="cm-empty">
        <div class="cm-empty-icon">◎</div>
        <div class="cm-empty-title">
            {escape(title)}
        </div>
        <div class="cm-empty-description">
            {escape(description)}
        </div>
    </div>
    """, unsafe_allow_html=True)

def footer():

    st.markdown("""
    <div class="cm-footer">
        CITYMIND Intelligence Platform
        &nbsp; · &nbsp; Development Preview
        &nbsp; · &nbsp; Evidence-driven by design
    </div>
    """, unsafe_allow_html=True)
