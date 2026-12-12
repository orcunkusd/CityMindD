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
        height: 100%;
        min-height: 96px;
    }

    [data-testid="stMetricValue"] {
        font-variant-numeric: tabular-nums;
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
        font-size: 0.79rem;
        letter-spacing: 0.04em;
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

    /* Streamlit scopes most typography and calculates column widths at runtime. */
    [data-testid="stMain"] .block-container {padding-top: 3.6rem; padding-bottom: 2rem;}
    [data-testid="stMain"] h1 {font-size: clamp(1.45rem, 2.25vw, 2rem); padding-block: .2rem;}
    [data-testid="stMain"] h2 {font-size: 1.4rem; padding-block: .45rem;}
    [data-testid="stMain"] h3 {font-size: 1.12rem; padding-block: .4rem;}
    [data-testid="stMain"] [data-testid="stVerticalBlock"] {gap: .68rem;}
    [data-testid="stMain"] [data-testid="stMetric"] {
        border-radius: 10px; border-top: 2px solid #287F82; min-height: 84px;
        padding: .68rem .85rem;
    }
    [data-testid="stMain"] [data-testid="stMetricValue"] {color: #F1F5F9;}
    [data-testid="stMain"] [data-testid="stAlertContainer"] {padding: .6rem .85rem;}
    [data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {padding: .12rem .2rem .7rem;}
    [data-testid="stSidebar"] [data-testid="stVerticalBlock"] {gap: .36rem;}
    [data-testid="stSidebar"] button[kind] {justify-content: flex-start; padding-inline: .85rem;}
    [data-testid="stSidebar"] button[kind] p {font-size: .95rem; letter-spacing: .01em;}
    [data-testid="stSidebar"] hr {margin: .5rem 0;}
    [data-testid="stAppViewContainer"] [data-testid="stCaptionContainer"] p,
    [data-testid="stCaptionContainer"] p, [data-testid="stCaptionContainer"],
    [data-testid="stCaptionContainer"] *, [data-testid="stCaption"] p {
        color: #BACBDE !important; font-size: .9rem !important;
    }
    [data-testid="stSidebar"] button[kind] > div {width: 100%; text-align: left;}
    [data-testid="stMain"] p {line-height: 1.45;}
    [data-testid="stMain"] [data-testid="stMarkdownContainer"] p,
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {font-size: .94rem;}
    [data-testid="stMain"] [data-testid="stCaptionContainer"],
    [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {opacity: 1;}
    [data-testid="stMain"] [data-testid="stMetricValue"] p {
        font-size: clamp(1.3rem, 1.8vw, 1.7rem) !important; line-height: 1.35;
    }
    [data-baseweb="tag"], [data-baseweb="tag"] * {color: #080F1C !important;}
    [data-baseweb="tag"] {background-color: #5EEAD4 !important;}
    body :is(button, input, [tabindex], a):focus-visible {
        outline: 3px solid #5EEAD4 !important; outline-offset: 2px !important;
    }
    @media (max-width: 760px) {
        [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) {
            display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .55rem;
        }
        [data-testid="stMain"] [data-testid="stColumn"] {width: 100%; min-width: 0;}
        [data-testid="stMain"] [data-testid="stMetric"] {padding: .55rem;}
        [data-testid="stMain"] [data-testid="stMetricValue"] {font-size: 1.25rem;}
        [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has([data-testid="stSelectbox"]) {
            flex-wrap: wrap; gap: .5rem;
        }
        [data-testid="stMain"] [data-testid="stColumn"]:has([data-testid="stSelectbox"]) {
            flex: 1 1 9rem !important;
        }
    }
</style>
    """, unsafe_allow_html=True)

def brand():

    st.markdown("""
    <div class="cm-brand">
        CITY<span>MIND</span>
    </div>
    <div class="cm-brand-subtitle">
        ENVIRONMENTAL INTELLIGENCE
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

def footer(view=""):
    view = escape(view, quote=True)

    st.markdown(f"""
    <div class="cm-footer" data-view="{view}">
        CITYMIND Intelligence Platform
        &nbsp; · &nbsp; Development Preview
        &nbsp; · &nbsp; Evidence-driven by design
    </div>
    """, unsafe_allow_html=True)
