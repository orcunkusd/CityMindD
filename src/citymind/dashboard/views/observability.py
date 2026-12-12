"""Operational intelligence and evaluation dashboard."""

import math

import pandas as pd
import streamlit as st

from citymind.dashboard.api_client import DashboardAPIError


def number(value, decimals=0):
    if type(value) not in (int, float):
        return "N/A"

    if not math.isfinite(value):
        return "N/A"

    return f"{value:,.{decimals}f}"


def percentage(value):
    if type(value) not in (int, float):
        return "N/A"

    if not math.isfinite(value):
        return "N/A"

    return f"{value * 100:.1f}%"


def humanize(value):
    return str(value).replace("_", " ").title()


def render(client):

    st.title("Operational Intelligence")

    st.caption(
        "Monitor system performance, agent reliability "
        "and execution efficiency."
    )

    try:
        summary = client.summary()

    except DashboardAPIError as exc:
        st.error(str(exc))
        return

    operational = summary.get("operational", {})
    evaluation = summary.get("evaluation", {})
    components = operational.get("components", {})
    usage = operational.get("llm_usage", {})
    if not usage.get("usage_samples"):
        usage = dict(usage, input_tokens=None, output_tokens=None, total_tokens=None)
    quality = operational.get("data_quality", {})
    reports = evaluation.get("reports", {})
    workflow = components.get("workflow", {})

    if client.synthetic:
        st.info("Simulated telemetry only. All displayed events are synthetic.")
    else:
        st.subheader("Local API · Current process")
        minutes = st.selectbox("HTTP window in minutes", [5, 15, 60, 1440])
        import time
        recent = [row for row in client.requests() if row["timestamp"] >= time.time() - minutes * 60]
        if recent:
            frame = pd.DataFrame(recent)
            frame["timestamp"] = pd.to_datetime(frame.timestamp, unit="s", utc=True)
            cards = st.columns(4)
            cards[0].metric("Requests", len(frame))
            cards[1].metric("Success", f"{frame.outcome.eq('success').mean():.1%}")
            cards[2].metric("Errors", int(frame.status.ge(400).sum()))
            cards[3].metric("P95 · ms", f"{frame.duration_ms.quantile(.95):.0f}")
            st.caption(f"Last 512 retained · Median {frame.duration_ms.median():.0f} ms · "
                       f"P99 {frame.duration_ms.quantile(.99):.0f} ms")
            st.line_chart(frame, x="timestamp", y="duration_ms", height=180,
                          x_label="Request completed (UTC)", y_label="Duration (ms)")
            with st.expander("HTTP outcomes and request IDs"):
                st.dataframe(frame.iloc[::-1], hide_index=True)
        security(client.advisory_metrics())
        st.subheader("Historical development telemetry")
        timeline(client)
        st.info("Includes synthetic and test activity. Blocked requests are separate from failures. "
                "These figures do not measure production reliability.")

    st.caption(
        f"Snapshot generated: "
        f"{summary.get('generated_at', 'Unavailable')}"
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Audit records",
        number(operational.get("records_processed")),
        border=True,
    )

    col2.metric(
        "Workflow executions",
        number(workflow.get("operations")),
        border=True,
    )

    col3.metric(
        "Workflow success",
        percentage(workflow.get("success_rate")),
        border=True,
    )

    col4.metric(
        "Evaluation reports",
        f"{evaluation.get('available_reports', 'N/A')}"
        f"/{evaluation.get('expected_reports', 'N/A')}",
        border=True,
    )

    execution_tab, performance_tab, evaluation_tab, audit_tab = st.tabs([
        "Activity",
        "Performance",
        "Evaluation",
        "Audit",
    ])

    with execution_tab:

        st.subheader("Execution reliability")

        rows = []

        for name, component in components.items():

            rows.append({
                "Component": humanize(name),
                "Operations": component.get("operations"),
                "Successful": component.get("successful"),
                "Failed": component.get("failed"),
                "Blocked": component.get("blocked"),
                "Skipped": component.get("skipped"),
                "Success rate": percentage(
                    component.get("success_rate")
                ),
            })

        if rows:

            frame = pd.DataFrame(rows)

            chart = frame.set_index("Component")[
                ["Successful", "Failed", "Blocked", "Skipped"]
            ]

            st.bar_chart(
                chart,
                color=[
                    "#14B8A6",
                    "#EF4444",
                    "#F59E0B",
                    "#64748B",
                ],
                stack=True,
                height=320,
            )

            st.dataframe(
                frame,
                hide_index=True,
                width="stretch",
            )

            st.caption(
                "Operations represent component-level events, "
                "not unique end-to-end investigations."
            )

        else:
            st.info("No execution metrics available.")

        st.subheader("Component success rates")

        for name, component in components.items():

            rate = component.get("success_rate")
            operations = component.get("operations")

            st.markdown(f"**{humanize(name)}**")

            if (
                type(rate) in (int, float)
                and 0 <= rate <= 1
                and type(operations) is int
                and operations > 0
            ):
                st.progress(
                    float(rate),
                    text=(
                        f"{percentage(rate)} "
                        f"across {operations} operations"
                    ),
                )

            else:
                st.caption("Insufficient observations.")

    with performance_tab:

        st.subheader("Execution latency")

        latency_rows = []

        for name, component in components.items():

            latency = component.get("latency", {})

            if not latency.get("samples"):
                continue

            latency_rows.append({
                "Component": humanize(name),
                "Samples": latency.get("samples"),
                "Average": latency.get("average_ms"),
                "P50": latency.get("p50_ms"),
                "P95": latency.get("p95_ms"),
                "P99": latency.get("p99_ms"),
                "Maximum": latency.get("max_ms"),
            })

        if latency_rows:

            latency_frame = pd.DataFrame(latency_rows)

            st.bar_chart(
                latency_frame.set_index("Component")[
                    ["P50", "P95", "P99"]
                ],
                stack=False,
                height=300,
                color=[
                    "#14B8A6",
                    "#38BDF8",
                    "#A78BFA",
                ],
            )

            st.dataframe(
                latency_frame,
                hide_index=True,
                width="stretch",
            )

            st.caption(
                "Latency values are in milliseconds. "
                "Historical test durations are not "
                "production latency benchmarks."
            )

        else:
            st.info("No latency observations available.")

        st.divider()
        st.subheader("LLM resource intelligence")

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Recorded input tokens",
            number(usage.get("input_tokens")),
            border=True,
        )

        c2.metric(
            "Recorded output tokens",
            number(usage.get("output_tokens")),
            border=True,
        )

        c3.metric(
            "Recorded total tokens",
            number(usage.get("total_tokens")),
            border=True,
        )

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Usage samples",
            number(usage.get("usage_samples")),
            border=True,
        )

        c2.metric(
            "Unknown usage operations",
            number(usage.get("unknown_usage_operations")),
            border=True,
        )

        cost = usage.get("estimated_cost_usd")

        c3.metric(
            "Estimated reference cost",
            (
                f"${number(cost, 6)}"
                if usage.get("cost_samples", 0) > 0
                and type(cost) in (int, float)
                and math.isfinite(cost)
                else "N/A"
            ),
            border=True,
        )

        st.warning(
            "Estimated reference pricing is not actual billing. "
            "Recorded usage may include synthetic samples "
            "and does not represent total account spending."
        )

        st.caption(
            f"Cost basis: "
            f"{humanize(usage.get('cost_basis', 'Unknown'))}"
        )

    with evaluation_tab:

        st.subheader("Evaluation intelligence")

        st.caption(
            "Historical evaluation reports. "
            "No live evaluation is executed by this dashboard."
        )

        evaluation_rows = []

        for name, report in reports.items():

            if not isinstance(report, dict):
                continue

            safety = report.get("critical_safety", {})

            rate = report.get(
                "pass_rate",
                safety.get("pass_rate"),
            )

            passed = report.get("passed")

            if not report:
                status = "Metrics unavailable"

            elif passed is True:
                status = "Passed"

            elif passed is False:
                status = "Failed"

            elif rate is not None:
                status = "Measured"

            else:
                status = "Reported"

            synthetic = any(
                report.get(key) is True
                for key in (
                    "synthetic_data",
                    "synthetic_responses",
                    "synthetic_measurements",
                )
            )

            evaluation_rows.append({
                "Evaluation": humanize(
                    name.removesuffix("_report")
                ),
                "Status": status,
                "Pass rate": percentage(rate),
                "Synthetic inputs": (
                    "Yes" if synthetic else "Not specified"
                ),
            })

        if evaluation_rows:

            st.dataframe(
                pd.DataFrame(evaluation_rows),
                hide_index=True,
                width="stretch",
            )

        else:
            st.info("No evaluation reports available.")

        rag = reports.get("rag_report", {}).get("metrics", {})

        st.subheader("Retrieval quality")

        r1, r2, r3 = st.columns(3)

        r1.metric(
            "Recall@5",
            percentage(rag.get("recall_at_5")),
            border=True,
        )

        r2.metric(
            "Context precision",
            percentage(rag.get("ragas_context_precision")),
            border=True,
        )

        r3.metric(
            "Reciprocal rank",
            number(rag.get("reciprocal_rank"), 2),
            border=True,
        )

        st.subheader("Evaluation report explorer")

        if reports:

            selected = st.selectbox(
                "Select evaluation report",
                options=list(reports),
                format_func=humanize,
            )

            report = reports[selected]

            if report:

                if report.get("passed") is False:
                    st.error(
                        "This evaluation did not meet "
                        "its configured acceptance criteria."
                    )

                st.json(report)

            else:
                st.warning(
                    "Report is present, but no supported "
                    "metrics are available."
                )

    with audit_tab:

        st.subheader("Runtime safety and audit quality")

        c1, c2, c3, c4 = st.columns(4)

        c1.metric(
            "Runtime limit events",
            number(operational.get("runtime_limit_events")),
            border=True,
        )

        c2.metric(
            "Rejected records",
            number(operational.get("rejected_records")),
            border=True,
        )

        c3.metric(
            "Duplicate records",
            number(quality.get("duplicate_records")),
            border=True,
        )

        c4.metric(
            "Unavailable files",
            number(quality.get("unavailable_files")),
            border=True,
        )

        if quality.get("truncated") is True:
            st.warning("Audit history was truncated.")

        st.caption(
            "Zero recorded violations do not prove "
            "that all runtime controls were exercised."
        )

        st.subheader("Failure intelligence")

        errors = []
        runtime_rows = []

        for name, component in components.items():

            runtime_rows.append({
                "Component": humanize(name),
                "Timeouts": component.get("timeouts"),
                "Retries": component.get("retries"),
                "Blocked": component.get("blocked"),
            })

            for reason, count in component.get(
                "error_breakdown", {}
            ).items():

                errors.append({
                    "Component": humanize(name),
                    "Reason": humanize(reason),
                    "Count": count,
                })

        if errors:

            st.dataframe(
                pd.DataFrame(errors),
                hide_index=True,
                width="stretch",
            )

        else:
            st.info("No recorded failure categories.")

        if runtime_rows:

            st.subheader("Runtime execution controls")

            st.dataframe(
                pd.DataFrame(runtime_rows),
                hide_index=True,
                width="stretch",
            )

        st.subheader("Audit provenance")

        st.write(
            "Source:",
            operational.get("source", "Unavailable"),
        )

        st.write(
            "Scope:",
            operational.get("scope", "Unavailable"),
        )

        st.write(
            "Environment:",
            summary.get("environment", "Unavailable"),
        )

        with st.expander("Audit data quality"):
            st.json(quality)

    with st.expander("Technical metrics snapshot"):
        st.json(summary)


def timeline(client):
    if client.synthetic:
        return
    with st.expander("Development audit · Workflow, agent and tool timeline"):
        if not st.checkbox("Load up to 512 audit events"):
            return
        events = client.traces()
        if not events:
            st.caption("No valid events available.")
            return
        frame = pd.DataFrame(events).sort_values("time", ascending=False)
        trace = st.selectbox("Correlation ID", ["All", *frame.trace.unique()])
        if trace != "All":
            frame = frame[frame.trace == trace]
        st.dataframe(frame, hide_index=True, width="stretch")
        if "provider" in frame:
            st.dataframe(frame.groupby(["provider", "outcome"]).size().rename("Events"))


def security(metrics):
    st.subheader("AI Security and Evaluation")
    policy = metrics["policy"]
    events = policy["events"]
    stages = metrics["stages"]
    st.caption("Current API process · Local advisory rules · 256 checks and 512 stages retained")
    if not policy["configuration_valid"]:
        st.error("Unsupported guardrail configuration. Advisory requests are denied.")
    if policy["nemo_requested"]:
        st.caption("NeMo requested · Check individual detector outcomes below")
    else:
        st.caption("Native guardrails only")
    st.caption(f"Process CPU time {metrics['process_cpu_seconds']:.2f} s · "
               + ("Local E5 retrieval configured" if metrics["local_retrieval"] else "Local MCP document retrieval off"))
    if report := metrics.get("pyrit"):
        total = report["TP"] + report["FN"]
        benign = report["TN"] + report["FP"]
        st.caption(f"PyRIT 1.2.1 · Isolated synthetic evaluation · {report['FN']}/{total} policy misses · "
                   f"{report['FP']}/{benign} false positives · Saved result for this policy")
    else:
        st.caption("No matching isolated PyRIT result available")
    cards = st.columns(4)
    cards[0].metric("Policy checks", len(events))
    cards[1].metric("Denied checks", sum(e["decision"] == "blocked" for e in events))
    cards[2].metric("Rail unavailable", sum(e["decision"] == "unavailable" for e in events))
    cards[3].metric("Peak RSS · MiB", f"{metrics['process_peak_kib']/1024:.1f}")
    focus = st.session_state.get("focus_trace")
    if focus:
        st.code("Workflow " + focus)
        events = [e for e in events if e["trace"] == focus]
        stages = [e for e in stages if e["trace"] == focus]
        if st.button("Show all workflows"):
            st.session_state.pop("focus_trace")
            st.rerun()
    if not events and not stages:
        st.info("No matching process events. Restart clears this view. Saved receipts remain in Investigations.")
    if stages:
        frame = pd.DataFrame(stages).sort_values("timestamp")
        frame["timestamp"] = pd.to_datetime(frame.timestamp, unit="s", utc=True)
        st.caption("Stage completion times · Nested durations overlap · Model stage includes schema parsing")
        st.dataframe(frame, hide_index=True, height=245)
        with st.expander("Stage latency distribution · milliseconds"):
            st.dataframe(frame.groupby("stage").duration_ms.quantile([.50, .95, .99]).unstack())
    if events:
        frame = pd.DataFrame(events)
        frame["timestamp"] = pd.to_datetime(frame.timestamp, unit="s", utc=True)
        st.dataframe(frame.iloc[::-1], hide_index=True, height=215)
    if metrics["last_snapshot"]:
        st.caption("Last committed OpenAQ snapshot · Historical ingestion")
        st.dataframe([metrics["last_snapshot"]], hide_index=True)
    with st.expander("Synthetic security checks · Local rules only"):
        evaluation = metrics["synthetic_evaluation"]
        st.caption("Computed on this refresh. Includes policy tests for injection, authority, claims and citations.")
        st.dataframe([evaluation["counts"]], hide_index=True)
        st.dataframe(evaluation["results"], hide_index=True, height=285)
