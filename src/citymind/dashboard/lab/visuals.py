"""Accessible, local-only figures. Every value is also available as text."""
from base64 import b64encode
from html import escape

import streamlit as st

THEME = """
<style>
.st-key-engineering {
    --aqua:#5eead4; --ink:#f1f5f9; --muted:#b6cadd; --rule:#294156;
    container-type:inline-size;
}
.st-key-engineering [role="tablist"] {
    display:grid !important; grid-template-columns:repeat(5,minmax(0,1fr));
    gap:4px; background:#0f1b2b; border:1px solid var(--rule);
    border-radius:12px; height:auto; padding:4px; overflow:visible;
}
.st-key-engineering [role="tab"] {
    height:auto !important; padding:8px 6px; border-radius:8px;
    min-width:0; width:100%; white-space:normal; color:#c8d8e6;
    line-height:1.28; justify-content:center;
}
.st-key-engineering [role="tab"] p {
    font-size:14px !important; white-space:normal; line-height:1.28 !important;
    font-weight:550; text-align:center;
}
.st-key-engineering [role="tab"][aria-selected="true"] {
    color:#91fff0; background:#16444b; box-shadow:inset 0 -2px #43dbc6;
}
.st-key-engineering [role="tab"]:hover {color:white;background:#1f3a4b;}
.st-key-engineering [data-baseweb="tab-highlight"],
.st-key-engineering [data-baseweb="tab-border"] {display:none;}
.st-key-engineering [role="tabpanel"] {padding-top:10px;}
.st-key-engineering [data-testid="stMetric"] {min-height:77px !important;}
.lab-meta,.lab-figure .scale {display:flex;flex-wrap:wrap;align-items:center;gap:6px 16px;
    color:var(--muted);font-size:14px;font-variant-numeric:tabular-nums;}
.lab-meta strong {color:#ffd184;letter-spacing:.04em;font-size:13px;}
.lab-meta b {color:#7fe8df;}
.lab-figure,.lab-net {background:#0d1929;border:1px solid var(--rule);border-radius:12px;
    padding:14px 18px;font-size:15px;margin:0;}
.lab-figure .scale {justify-content:space-between;margin-bottom:8px;}
.lab-figure .scale b {font-weight:620;font-size:16px;color:var(--ink);}
.lab-bar {display:grid;grid-template-columns:8.2rem minmax(0,1fr) 6.6rem;gap:12px;
    align-items:center;min-height:31px;color:#dae7f4;}
.lab-bar .track {background:#1b2c41;border-radius:4px;height:12px;position:relative;
    background-image:linear-gradient(to right,#30455b 1px, transparent 1px);background-size:25% 100%;}
.lab-bar .track > span {display:block;height:100%;background:#7fa8da;border-radius:3px;}
.lab-bar.active .track > span {background:#37d8be;}
.lab-bar.reference .track > span {background:#b4a0f4;}
.lab-bar strong {font-variant-numeric:tabular-nums;text-align:right;font-size:15px;}
.lab-bar.active {color:var(--aqua);font-weight:600;}
.lab-bar.reference {color:#d2c2ff;}
.lab-bar:hover,.lab-bar:focus-visible {background:#192d43;border-radius:4px;}
.lab-steps {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;}
.lab-steps div {border:1px solid var(--rule);background:#101f31;border-radius:10px;padding:12px;}
.lab-steps b {display:block;font-size:15px;color:var(--ink);margin-bottom:5px;}
.lab-steps i {color:var(--aqua);font-style:normal;font-size:14px;padding-right:8px;}
.lab-steps span {color:var(--muted);font-size:14px;line-height:1.45;display:block;}
.lab-net img {width:100%;display:block;max-height:290px;}
.lab-net .triples {display:none;}
.lab-net .edge-key {display:flex;flex-wrap:wrap;gap:6px 20px;font-size:14px;}
.lab-net .triples div {padding:6px 0;border-bottom:1px solid #2e4056;font-size:14px;}
.lab-net .triples b {display:block;}
@container (max-width: 860px) {
    .st-key-engineering [role="tablist"] {grid-template-columns:repeat(3,minmax(0,1fr));}
    .lab-steps {grid-template-columns:repeat(2,minmax(0,1fr));}
    .lab-net img,.lab-net .edge-key {display:none;}
    .lab-net .triples {display:block;}
}
@container (max-width: 575px) {
    .st-key-engineering [role="tablist"] {grid-template-columns:repeat(2,minmax(0,1fr));}
    .st-key-engineering [role="tab"]:last-of-type {grid-column:span 2;}
    .st-key-engineering [role="tab"] {padding:6px 3px;}
    .lab-figure,.lab-net {padding:10px;}
    .lab-bar {grid-template-columns:5.2rem minmax(0,1fr) 5.3rem;gap:6px;font-size:14px;}
    .lab-bar strong {font-size:14px;}
    .lab-meta {gap:3px 10px;}
    .lab-steps div {padding:9px;}
}
</style>
"""


def cards(*items):
    for col, (title, value) in zip(st.columns(len(items)), items, strict=True):
        col.metric(title, value)


def steps(items):
    body = "".join(f"<div><b><i>{i:02}</i>{escape(name)}</b><span>{escape(note)}</span></div>"
                   for i, (name, note) in enumerate(items, 1))
    st.html(f'<div class="lab-steps" role="group" aria-label="Ordered workflow">{body}</div>')


def display(value, unit):
    if unit == "ratio":
        return f"{value:.3f}"
    if unit == "ms":
        return f"{value:,.3f}"
    return f"{value:,}"


def bars(title, unit, higher, rows):
    """Fixed 0–1 for ratios. All cost comparisons use a shared linear scale from zero."""
    top = 1 if unit == "ratio" else max(value for _, value, _ in rows)
    direction = "↑ Higher is better" if higher else "↓ Lower is better"
    label = f"{direction} · 0 – {display(top, unit)} {unit}"
    body = []
    for name, value, role in rows:
        number = display(value, unit)
        hint = escape(f"{name} · {role} · {number} {unit}")
        body.append(f"""<div class="lab-bar {role.lower()}" role="img" aria-label="{hint}" title="{hint}">
            <span>{escape(name)}</span>
            <span class="track"><span style="width:{100 * value / top:.6f}%"></span></span>
            <strong>{number}</strong></div>""")
    st.html(f"""<figure class="lab-figure" aria-label="{escape(title)}">
        <figcaption class="scale"><b>{escape(title)}</b><span>{label}</span></figcaption>
        {''.join(body)}</figure>""")


def network(links):
    """Draw the ten typed fixture edges. Use explicit triples on narrow displays."""
    positions = {
        "City": (84, 37), "Station": (295, 37), "Sensor": (506, 37),
        "Measurement": (733, 37), "Pollutant": (954, 37),
        "Review": (84, 243), "Advisory": (295, 243), "Investigation": (506, 243),
        "Incident": (733, 243), "Evidence": (506, 140),
    }
    colors = {"observed": "#70e3ce", "inferred": "#ffca79", "hypothesis": "#c8acff"}
    patterns = {"observed": "none", "inferred": "8 4", "hypothesis": "2 4"}
    svg, triples = [], []
    for a, verb, b, category in links:
        color = colors[category]
        triples.append(f'<div>{a} → {b}<b style="color:{color}">{verb} · {category}</b></div>')
        x, y = positions[a]
        u, v = positions[b]
        if y == v:
            sign = 1 if u > x else -1
            x, u = x + sign * 67, u - sign * 67
            tx, ty, angle = (x + u) / 2, y - 10, 0 if sign > 0 else 180
            path = f"M{x} {y} H{u}"
        elif x == u:
            sign = 1 if v > y else -1
            y, v = y + sign * 19, v - sign * 19
            tx, ty, angle = x + 47, (y + v) / 2 + 5, 90 if sign > 0 else -90
            if verb == "flagged":
                ty += 33
            path = f"M{x} {y} V{v}"
        else:
            # Evidence documents the measurement via a separate right-hand route.
            u, v, tx, ty, angle = 775, 56, 680, 130, -90
            path = f"M{x+67} {y} H{u} V{v}"
        svg.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2" '
                   f'stroke-dasharray="{patterns[category]}"/>'
                   f'<path transform="translate({u} {v}) rotate({angle})" fill="{color}" d="M0 0 L-8 -5 L-8 5 Z"/>'
                   f'<text x="{tx}" y="{ty}" fill="{color}">{verb}</text>')
    for name, (x, y) in positions.items():
        svg.append(f'<rect x="{x-67}" y="{y-18}" width="134" height="36" rx="8" fill="#192e45" stroke="#41607b"/>'
                   f'<text x="{x}" y="{y+5}" font-size="16" fill="#f3f8ff">{name}</text>')
    key = "".join(f'<span style="color:{colors[k]}">{style}</span>' for k, style in
                  zip(colors, ["Solid · Observed", "Dashed · Inferred", "Dotted · Hypothesis"], strict=True))
    drawing = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 280" font-size="15" '
               f'font-family="sans-serif" text-anchor="middle">{"".join(svg)}</svg>')
    encoded = b64encode(drawing.encode("utf-8")).decode("ascii")
    st.html(f"""<figure class="lab-net"><div class="edge-key">{key}</div>
        <img alt="Synthetic relationships, listed in the edge table" src="data:image/svg+xml;base64,{encoded}">
        <div class="triples">{''.join(triples)}</div></figure>""")
