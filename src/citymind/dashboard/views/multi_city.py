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

    if client is not None and client.synthetic:
        from citymind.dashboard.scenario import CENTRES, FACTORS, Scenario
        from citymind.dashboard.comparison import render as compare
        from citymind.dashboard.controls import selection
        cities = st.multiselect("Compare synthetic cities", list(CENTRES), default=list(CENTRES))
        if cities:
            pollutant = selection(st, "Compare pollutant", list(FACTORS), "pollutant")
            compare([dict(row, period="1h") for city in cities for row in Scenario(city).series(pollutant)], True)
        else:
            st.info("Choose at least one city to compare station histories.")
        render_demo()
        return
    st.warning(
        "Comparison uses a separately approved station archive. No live municipal requests."
    )

    if client is not None:
        from citymind.dashboard.comparison import render as compare
        from citymind.dashboard.api_client import DashboardAPIError
        try:
            rows = client.city_archive()
        except DashboardAPIError as error:
            st.error(f"Cannot verify the comparison archive. {error} Check its permissions, digest and source records.")
        else:
            present = {row["city"] for row in rows}
            for name, reason in (
                ("Izmir", "The operational snapshot is separate. Regional daily values cannot supply hourly PM2.5."),
                ("Vienna", "Lumes station mapping, license and interval conventions remain unverified."),
                ("Barcelona", "XVPCA station rights, hourly coverage and daylight-saving transitions remain unverified."),
            ):
                if name not in present:
                    st.caption(f"{name} · No approved hourly archive for this city. {reason}")
            compare(rows, False)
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
