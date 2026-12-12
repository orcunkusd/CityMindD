"""Investigation intelligence and evidence explorer."""

import streamlit as st

from citymind.dashboard.controls import command
from citymind.dashboard.api_client import DashboardAPIError
from citymind.dashboard.ui import empty_state


def humanize(value):

    return str(value or "Unavailable").replace(
        "_", " "
    ).capitalize()


def review_queue(client):
    runs = client.advisory_history()
    if not runs:
        st.caption("MCP and Groq review records will appear here after an authorized run.")
        return
    by_id = {run["id"]: run for run in runs}
    key = st.selectbox("Advisory history · latest 50", list(by_id),
                       format_func=lambda k: f"#{k} · {by_id[k]['profile'].upper()} · {by_id[k]['recorded']}")
    run = by_id[key]
    with st.container(border=True):
        st.subheader(humanize(run["outcome"]))
        st.write("Suggested next step", humanize(run["recommendation"]))
        st.caption(f"PM2.5 · {run['sample']['value']} µg/m³ · {run['sample']['measured_at']} · "
                   f"{humanize(run['freshness'])} · {humanize(run['origin'])}")
        st.caption("Operator review required. Historical evidence cannot establish a current cause.")
        if execution := run.get("execution"):
            st.caption(f"Graph and setup · {execution['duration_ms']} ms · Tool {humanize(execution['tool_status'])}"
                       f" · Model {humanize(execution['model_status'])} · {execution['retries']} retries")
            with st.expander("Execution counters"):
                st.dataframe([{k: v for k, v in execution.items() if k != "model_advice"}], hide_index=True)
            if execution.get("model"):
                st.caption(f"Groq · {execution['model']} · Reported tokens {execution.get('reported_tokens', 'unknown')}")
            if advice := execution.get("model_advice"):
                st.write("Model suggestion · " + humanize(advice["recommendation"]))
                st.caption("Model citations · " + " · ".join(advice["citations"]))
            elif reason := execution.get("model_stop"):
                st.caption("No model advice · " + humanize(reason))
        if assessment := run.get("assessment"):
            cards = st.columns(3)
            cards[0].metric("Evidence rounds", assessment["rounds"])
            cards[1].metric("Missing hours", f"{assessment['missing_hours']} / {assessment['hours']}")
            cards[2].metric("Window change", f"{assessment['change']:+.2f}" if "change" in assessment else "—")
            st.caption(f"{humanize(assessment['verification'])} · {humanize(assessment['trend'])} · "
                       "Change in µg/m³ from first to last reading. Independent confirmation missing. Cause unknown.")
            if assessment["observations"]:
                with st.expander("OpenAQ evidence · Station 2946 · Sensor 2078778"):
                    st.caption("Hourly PM2.5 in µg/m³ · UTC period end · Acquisition time · Source SHA-256 digests")
                    st.dataframe(assessment["observations"], hide_index=True)
            if assessment["previous_runs"]:
                st.caption("Earlier advisory IDs in this window · " + ", ".join(
                    f"#{i}" + (" reviewed" if i in assessment["reviewed_runs"] else " pending")
                    for i in assessment["previous_runs"]))
        with st.expander("Agent stages, tools and guardrail decisions"):
            telemetry = client.advisory_metrics()
            stages = [row for row in telemetry["stages"] if row["trace"] == run["trace"]]
            checks = [row for row in telemetry["policy"]["events"] if row["trace"] == run["trace"]]
            if stages:
                st.dataframe(stages, hide_index=True)
            if checks:
                st.dataframe(checks, hide_index=True)
            if not (stages or checks):
                st.caption("Process timeline expired. The saved receipt is still available.")
        if run["references"]:
            st.dataframe(run["references"], hide_index=True)
        else:
            st.caption("No additional document or incident reference.")
        st.code(f"Workflow {run['trace']}\nHTTP {run['request']}")
        events = client.reviews(key, advisory=True)
        st.caption("Human review · " + (events[-1]["stage"].title() if events else "Pending"))
        if st.button("Inspect execution timeline"):
            st.session_state["focus_trace"] = run["trace"]
            st.session_state.workspace_page = "Observability"
            st.rerun()
        if events:
            st.dataframe(events, hide_index=True)
        if len(events) < 2:
            stage = ("reviewed", "acknowledged")[len(events)]
            command(client, "run_" + stage, "Mark advisory " + stage, identifier=key)
        else:
            st.success("Review acknowledged. No action dispatched.")


def render(client):

    st.title("Investigation Intelligence")

    st.caption(
        "Objective · Verify a PM2.5 reading, examine its history and identify missing evidence."
    )

    from citymind.dashboard.views.observability import timeline
    timeline(client)
    with st.expander("LangGraph · Workflow and stop conditions"):
        st.caption("Local MCP checks measurement quality. The supervisor retrieves up to 24 hourly observations "
                   "in two rounds. Missing hours block a trend. A single station cannot establish cause.")
        st.code("Coordinator → Monitoring → Investigation\n"
                "                             ↓\n"
                "                Bounded evidence collection ↺\n"
                "                   ↙                    ↘\n"
                "        Insufficient evidence      Decision / historical\n"
                "             Safe stop                  ↓\n"
                "                                    Local memory")
        st.caption("Offline graph structure. Repeated readings and modeled weather cannot independently confirm a source.")
    if client.synthetic:
        st.caption("Simulated scenario · No model calls or live graph execution. Freshness uses the scenario clock.")
    if not client.synthetic:
        review_queue(client)
        st.caption("Available profiles · " + (" · ".join(client.profiles) or "Viewer only"))
        samples = client.measurements()["measurements"]
        if client.config.api_url != "http://127.0.0.1:8000" or not client.profiles:
            st.info("Viewer only. Investigation submission is disabled in this workspace.")
        elif samples:
            choices = [(s["value"], s["measured_at"]) for s in samples]
            target = st.session_state.get("selected_" + client.city)
            choice = st.selectbox("PM2.5 input · µg/m³ and observation time", choices,
                                  index=choices.index(target) if target in choices else 0)
            body = dict(zip(("value", "measured_at"), choice))
            profile = st.selectbox("Execution profile", client.profiles)
            if profile == "groq":
                st.warning("One Groq request. Sends a validated OpenAQ reading, timestamp, station and sensor IDs, "
                           "window summary and one policy excerpt. Incomplete or stale evidence blocks inference.")
            command(client, profile, "Run " + profile + " investigation", body)
        else:
            st.caption("Import an approved PM2.5 sample to enable investigation submission.")
    try:
        result = client.investigations(limit=50)

    except DashboardAPIError as exc:
        st.error(str(exc))
        return

    records = result.get("investigations", [])

    columns = st.columns(3)

    columns[0].metric(
        "Investigations",
        len(records),
    )

    columns[1].metric(
        "Evidence records",
        sum(
            len(item.get("evidence", []))
            for item in records
        ),
    )

    columns[2].metric(
        "Access mode",
        "Demo" if client.synthetic else "Viewer",
    )

    st.caption(
        "Counts reflect the latest returned records."
    )

    if not records:

        empty_state(
            "Awaiting investigation records",
            "Environmental findings will appear after "
            "a local investigation has been completed.",
        )

        st.info("Viewer access is read only. Confirm individual operator commands above. "
                "External actions and live alerts remain disabled.")

        return

    lookup = {
        item["investigation_id"]: item
        for item in records
    }

    linked = st.session_state.pop("linked_" + client.city, None)
    if linked and linked not in lookup:
        st.info("Linked record outside the latest investigation window.")
    selected = st.selectbox(
        "Select investigation",
        list(lookup),
        index=list(lookup).index(linked) if linked in lookup else 0,
        format_func=lambda key: (
            f"{key[:8].upper()} | "
            f"{lookup[key]['measurement_value']:.1f} µg/m³ | "
            f"{humanize(lookup[key]['status'])}"
        ),
    )

    try:
        record = client.investigation(selected)

    except DashboardAPIError as exc:
        st.error(str(exc))
        return

    st.caption(
        f"Recorded: {record['recorded_at']}"
    )

    overview, evidence, decision = st.tabs([
        "Investigation",
        "Evidence Explorer",
        "Decision Intelligence",
    ])

    with overview:

        cards = st.columns(3)

        cards[0].metric(
            "PM2.5 (µg/m³)",
            f"{record['measurement_value']:.1f}",
        )

        cards[1].metric(
            "Investigation rounds",
            record["rounds"],
        )

        cards[2].metric(
            "Supporting evidence",
            len(record["evidence"]),
        )

        with st.container(border=True):

            st.subheader("Investigation outcome")

            st.write(
                "**Status:**",
                humanize(record["status"]),
            )

            st.write(
                "**Measurement origin:**",
                humanize(record["measurement_origin"]),
            )

            st.write(
                "**Measurement time:**",
                record["measured_at"],
            )

            st.write(
                "**Data freshness:**",
                humanize(record["data_status"]),
            )

        st.subheader("Evidence collection sequence")

        sources = record.get("attempted_sources", [])

        if not sources:
            st.info("No additional source attempts recorded.")

        for index, source in enumerate(sources, start=1):

            with st.container(border=True):

                st.write(
                    f"**Round {index:02d}** — "
                    f"{humanize(source)}"
                )

                st.caption("Source attempt recorded")

        st.caption(
            "Ordered source attempts, not a "
            "timestamped execution trace."
        )

    with evidence:

        st.subheader("Supporting evidence")

        items = record.get("evidence", [])

        if not items:

            empty_state(
                "No additional evidence collected",
                "Review the decision and remaining "
                "information gaps.",
            )

        for item in items:

            with st.container(border=True):

                st.markdown(
                    f"**{item['source']}**"
                )

                st.caption(
                    humanize(item["kind"])
                )

                st.write(
                    "Observed:",
                    item["observed_at"],
                )

                values = {
                    "Temperature (°C)":
                        item.get("temperature_c"),

                    "Humidity (%)":
                        item.get("humidity_percent"),

                    "Wind speed (km/h)":
                        item.get("wind_speed_kmh"),

                    "PM2.5 (µg/m³)":
                        item.get("pm25_value"),
                }

                available = {
                    key: value
                    for key, value in values.items()
                    if value is not None
                }

                if available:

                    columns = st.columns(len(available))

                    for column, (label, value) in zip(
                        columns,
                        available.items(),
                    ):
                        column.metric(
                            label,
                            f"{value:.1f}",
                        )

                with st.expander("Evidence identifier"):
                    st.code(item["evidence_id"])

    with decision:

        st.subheader("Decision transparency")

        if record["decision"] == "insufficient_evidence":

            st.warning(
                "Insufficient evidence. "
                "A reliable conclusion cannot be established."
            )

        else:

            st.info(
                humanize(record["decision"])
            )

        st.write(
            "**Stop reason:**",
            humanize(record.get("stop_reason")),
        )

        st.subheader("Remaining information gaps")

        gaps = record.get("remaining_gaps", [])

        if gaps:

            for gap in gaps:
                st.write("•", humanize(gap))

        else:
            st.caption("No remaining gaps recorded.")

        st.subheader("Safety controls")

        st.write("LLM execution: Disabled for this record")
        st.write("Live alert created: No")
        st.write("External execution requires separate authorization")

        if record["data_status"] == "stale":

            st.warning(
                "Historical measurement. "
                "Not a current environmental alert."
            )

        with st.expander("Technical investigation record"):
            st.json(record)
