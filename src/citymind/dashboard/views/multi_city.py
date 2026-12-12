"""Multi-city catalog and isolated demo interface."""

from datetime import datetime, timezone

import streamlit as st

from citymind.dashboard.multi_city import (
    city_catalog,
    OfflineDashboardDemo,
)


def render(client=None):
    """Read-only city catalog in the existing workspace."""

    st.title("Multi-City Control Center")

    st.caption(
        "İzmir, Barcelona and Vienna · Provider catalog · No live polling"
    )

    st.warning(
        "Live provider access is not authorized "
        "by this workspace."
    )

    if client is not None and client.synthetic:
        from citymind.dashboard.scenario import CENTRES, FACTORS, Scenario
        from citymind.dashboard.views.overview import geography
        cities = st.multiselect("Compare synthetic cities", list(CENTRES), default=list(CENTRES))
        if cities:
            import pandas as pd
            from zoneinfo import ZoneInfo
            from citymind.dashboard.scenario import END
            pollutant = st.selectbox("Compare pollutant", list(FACTORS))
            hours = st.radio("Comparison window", [24, 168, 720], horizontal=True, format_func=lambda h: f"{h} h")
            timeline = []
            zones = {"Izmir": "Europe/Istanbul", "Barcelona": "Europe/Madrid", "Vienna": "Europe/Vienna"}
            for name, card in zip(cities, st.columns(len(cities))):
                rows = Scenario(name).series(pollutant)[:hours * 2:2]
                mean = sum(row["value"] for row in rows) / len(rows)
                card.metric(name, f"{rows[0]['value']:.2f}", f"{rows[0]['value'] - mean:+.2f} vs mean",
                            delta_color="off")
                card.caption(END.astimezone(ZoneInfo(zones[name])).strftime("%d %b %H:%M %Z"))
                timeline.extend(rows)
            st.caption("Station 1 in each simulated city · µg/m³ · Change from window mean · UTC trend")
            frame = pd.DataFrame(timeline)
            frame["measured_at"] = pd.to_datetime(frame.measured_at, utc=True)
            st.line_chart(frame, x="measured_at", y="value", color="city", height=280)
            geography(cities)
            st.dataframe([dict(city=c, stations=2, pollutants=len(FACTORS),
                               latest=Scenario(c).series()[0]["measured_at"],
                               incidents=len(Scenario(c).incidents()["incidents"]),
                               investigations=len(Scenario(c).investigations()["investigations"]))
                          for c in cities], hide_index=True)
        else:
            st.info("Choose at least one city to compare station histories.")
        render_demo()
        return
    catalog = city_catalog()

    for column, city in zip(st.columns(3), catalog):
        with column:
            with st.container(border=True):
                st.subheader(city["city_id"].title())
                st.metric("Role", city["role"].title())
                st.caption(city["provider_id"])
                st.write(
                    ", ".join(city["supported_pollutants"])
                )
                st.caption("Live access: Blocked")

    st.subheader("Provider capabilities")

    st.dataframe(
        [{
            "City": city["city_id"],
            "Provider": city["provider_id"],
            "Timezone": city["timezone"],
            "Source": city["source_type"],
            "Temporal profile": city["temporal_profile"],
            "License verified": city["license_verified"],
        } for city in catalog],
        hide_index=True,
        width="stretch",
    )

    from citymind.ingestion.provider_interface import ProviderId
    from citymind.ingestion.provider_license import get_provider_license_policy
    selected = st.selectbox("Provider assessment", [row["provider_id"] for row in catalog])
    policy = get_provider_license_policy(ProviderId(selected))
    st.write(policy.attribution.attribution_text)
    st.caption(f"Documented license: {policy.license_identifier or 'Unverified'} · {policy.attribution.evidence_document}")
    st.write("Pending checks")
    for requirement in policy.unresolved_requirements:
        st.caption("• " + requirement.replace("_", " ").capitalize())
    st.subheader("Security boundaries")

    st.write("Live municipal ingestion: Disabled")
    st.write("Live alerts: Disabled")
    st.write("Public redistribution: Disabled")
    st.write("Automatic activation: Disabled")

    st.info(
        "Activation and quota administration are available "
        "only in the separate local synthetic demo."
    )


def render_demo():

    st.title("Multi-City Administration")

    st.warning(
        "SYNTHETIC OFFLINE DEMO. "
        "No real measurements or operational permissions."
    )

    key = "citymind_isolated_demo"

    if key not in st.session_state:
        st.session_state[key] = OfflineDashboardDemo()

    demo = st.session_state[key]
    now = datetime.now(timezone.utc)

    try:
        city = st.selectbox(
            "Optional city",
            ["vienna", "barcelona"],
        )

        minutes = st.select_slider(
            "Activation duration (minutes)",
            options=[120, 180, 240, 360, 720, 1440],
            value=120,
        )

        left, right = st.columns(2)

        with left:
            if st.button("Activate offline city"):
                demo.activate(city, minutes, now=now)
                st.session_state.pop(
                    "citymind_demo_result", None
                )
                st.success("Offline activation recorded.")

        with right:
            if st.button("Deactivate offline city"):
                demo.deactivate(city, now=now)
                st.session_state.pop(
                    "citymind_demo_result", None
                )
                st.info("Offline activation removed.")

        if st.button("Run synthetic demonstration"):
            st.session_state["citymind_demo_result"] = (
                demo.run(now=now)
            )

        rows = demo.snapshot(now=now)

    except (ValueError, RuntimeError, PermissionError):
        st.error("Offline operation blocked or unavailable.")
        return

    st.subheader("Activation and quota")

    st.metric(
        "Synthetic daily global quota",
        f"{rows[0]['global_used']} / "
        f"{rows[0]['global_limit']}",
    )

    st.dataframe(
        [{
            "City": row["city_id"],
            "Activation": row["activation_status"],
            "Remaining seconds": row["remaining_seconds"],
            "Used": row["city_used"],
            "Daily limit": row["city_limit"],
            "Available": row["available"],
        } for row in rows],
        hide_index=True,
        width="stretch",
    )

    result = st.session_state.get(
        "citymind_demo_result"
    )

    if result is not None:
        st.subheader("Last synthetic execution")

        st.caption(
            "Execution snapshot, not current provider status."
        )

        st.write("Execution status:", result["status"])

        st.dataframe(
            result["cities"],
            hide_index=True,
            width="stretch",
        )

    st.caption(
        "Quota is isolated to this demo session. "
        "No actual billing or provider quota is represented."
    )
