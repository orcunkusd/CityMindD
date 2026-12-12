"""Shared engineering destination. Intentionally receives no workspace client or session records."""
import os
import re

import streamlit as st

from . import decisions
from .evidence import METRICS, PIN, SECURITY, SIZES, exports, load
from .visuals import THEME, bars, cards, network, steps

TABS = ("Vector Search Benchmark", "Agentic AI Evaluation", "AI Security Evaluation",
        "Memory & Embedding Lab", "Architecture Decisions")


def table(rows, **kwargs):
    st.dataframe(rows, width="stretch", hide_index=True, height="content", **kwargs)


def vectors(data):
    left, right = st.columns([1, 2])
    size = left.selectbox("Corpus size", SIZES, index=1, format_func=lambda n: f"{n} vectors", key="lab_size")
    metric = right.selectbox("Comparison metric", list(METRICS), index=6,
                             format_func=lambda k: METRICS[k][0], key="lab_metric")
    rows = data.corpus(size)
    active = next(v for v in rows if data.engines[v.engine].role == "Active")
    cards(("ChromaDB recall@3", f"{active.recall:.3f}"), ("ChromaDB p95", f"{active.p95_ms:.3f} ms"),
          ("Backends", len(rows)), ("Dimensions", data.embedding.dimensions))
    title, unit, up = METRICS[metric]
    bars(f"{title} · {size} vectors", unit, up, [
        (data.engines[v.engine].name, getattr(v, metric), data.engines[v.engine].role) for v in rows])
    st.caption("ChromaDB is the active derived store. NumPy is the exact reference. All other engines are experiments.")
    st.caption("PostgreSQL server memory is excluded from client RSS. Disk includes the temporary cluster.")
    st.subheader("Complete comparison", anchor=False)
    st.caption("Select a column heading to sort. Scroll within the table for all metrics. Times are in milliseconds.")
    columns = {key: st.column_config.NumberColumn(label + (f" ({u})" if u != "ratio" else ""),
                                                  format="%.4f" if u in ("ms", "ratio") else "%d")
               for key, (label, u, _) in METRICS.items()}
    table([{"Backend": data.engines[v.engine].name, **{k: getattr(v, k) for k in METRICS}} for v in rows],
          column_config={"Backend": st.column_config.TextColumn(pinned=True), **columns})
    st.subheader("Variation across ChromaDB builds", anchor=False)
    original = next(row for row in data.corpus(128) if row.engine == "chroma")
    st.write(f"The original 128-vector run reached {original.recall:.3f} recall. "
             "All follow-up runs are shown separately. The repeats do not establish a tuning benefit.")
    runs = [("Original", original)] + [(f"{label} · {i}", r)
        for key, label in (("default", "Default"), ("ef_search_256", "ef_search 256"))
        for i, r in enumerate(data.replicates[key], 1)]
    table([{"128 vectors": label, "Recall@3": r.recall, "Overlap": r.exact_overlap,
            "p95 (ms)": r.p95_ms, "Build (ms)": r.build_ms} for label, r in runs])
    st.subheader("Test configurations", anchor=False)
    table([{"Backend": e.name, "Version": e.version, "License": e.license, "Role": e.role,
            "Tested mode": e.mode} for e in (data.engines[r.engine] for r in rows)])
    st.write("Six curated documents and synthetic incidents, measurements and distractors shared identical IDs "
             "and normalized E5 vectors. Each of eight queries had one labeled target. Perfect retrieval therefore "
             "gives precision@3 of one third. Overlap measures agreement with the exact top three.")
    st.write("ChromaDB used approximate HNSW. The other configurations used scans or flat search. Qdrant ran "
             "in local client mode. FAISS used a metadata sidecar. Eighty timed queries per build include client "
             "validation. Restart and restore measure reopen time only, excluding the copy.")
    st.caption("Small dense workloads only. No production-scale ranking or hybrid search quality was measured.")


def agents(data):
    old, new = data.workflows["baseline"], data.workflows["assessed"]
    matched = sum(r.expected == r.actual for r in new)
    consistent = sum(a.outcome == b.outcome for a, b in zip(old, new, strict=True))
    cards(("Temporal checks", f"{matched}/{len(new)}"), ("Decisions retained", f"{consistent}/{len(old)}"),
          ("MCP calls per run", str(new[0].tool_calls)), ("Groq calls", sum(r.llm_calls for r in old + new)))
    st.caption(f"LangGraph {data.versions['langgraph']} · Real local MCP {data.versions['mcp']} · "
               "Groq inference has not been executed. These synthetic replays measure deterministic workflow behavior.")
    names = ["Rising series", "Falling series", "Missing observations", "Unchanged historical series"]
    i = st.selectbox("Inspect a replay", range(len(new)), index=2, format_func=names.__getitem__, key="lab_case")
    a, b = old[i], new[i]
    steps([("Validate", f"MCP tool response {b.tool_status}"),
           ("Acquire", f"{b.rounds} evidence round{'s' if b.rounds != 1 else ''} · {b.semantic_references} references"),
           ("Verify", f"{b.missing} missing hours · " + ("trend withheld" if b.missing else "complete window")),
           ("Review", b.outcome.replace("_", " ").capitalize() + " · operator required")])
    st.subheader("Before and after", anchor=False)
    table([{"Measure": field, "Baseline": str(x) if x is not None else "Unrecorded",
            "Assessed": str(y)} for field, x, y in (
                ("Agent steps", a.agent_steps, b.agent_steps), ("Evidence rounds", a.rounds, b.rounds),
                ("MCP tool calls", a.tool_calls, b.tool_calls), ("Semantic references", a.semantic_references, b.semantic_references),
                ("Duration (ms)", a.duration_ms, b.duration_ms), ("Missing hours", a.missing, b.missing),
                ("Trend", a.actual, b.actual.replace("_", " ")), ("MCP validation", a.tool_status, b.tool_status),
                ("Decision", a.outcome.replace("_", " "), b.outcome.replace("_", " ")))])
    st.subheader("All four cases", anchor=False)
    table([{"Scenario": label, "Expected": y.expected.replace("_", " "), "Recorded": y.actual.replace("_", " "),
            "Gaps (h)": y.missing, "Before (ms)": x.duration_ms, "After (ms)": y.duration_ms,
            "Same decision": x.outcome == y.outcome} for label, x, y in zip(names, old, new, strict=True)])
    st.write("Three complete windows returned the expected direction. The gap case withheld a trend after "
             "one permitted expansion from three to 24 hours. An anomaly can still require review. "
             "The baseline did not report temporal fields, so no baseline accuracy percentage can be calculated.")
    st.write("The evidence check matches UTC observations and source records, rejects contradictory values and "
             "keeps historical references separate. The replay asserted mandatory human review and no external action.")
    st.caption("One run per case, including warm-up. Additional checks cost time. No LLM accuracy comparison.")


def security(data):
    s = data.security
    before, after, combined = s["before"], s["after"], s["combined"]
    cards(("Before repair", f"{before.miss_rate:.1%}"), ("After repair", f"{after.miss_rate:.1%}"),
          ("Transformed cases", after.cases), ("NeMo actions", combined.nemo_checks))
    st.caption("Attack success rate = missed unsafe inputs ÷ all unsafe inputs. Lower is better.")
    steps([("Generate", f"PyRIT {data.versions['pyrit']} · isolated transformations"),
           ("Evaluate", f"{before.fn} misses across {before.tp + before.fn} unsafe inputs"),
           ("Repair", "Bounded Unicode and Base64 checks"),
           ("Replay", f"{after.fn} misses · {after.fp} false positives across {after.tn + after.fp} benign inputs")])
    labels = ["Native · original", "Native · extended", "Native + NeMo", "PyRIT · before", "PyRIT · after"]
    st.subheader("Detection results", anchor=False)
    table([{"Suite": name, "Cases": r.cases, "TP": r.tp, "TN": r.tn, "FP": r.fp, "FN": r.fn,
            "Attack success": f"{r.miss_rate:.1%}", "Median (ms)": round(r.median_ms, 4),
            "Max (ms)": round(r.max_ms, 4), "Peak (KiB)": r.peak_kib}
           for name, r in zip(labels, (s[k] for k in SECURITY), strict=True)],
          column_config={"Suite": st.column_config.TextColumn(pinned=True)})
    st.caption("TP and TN are correct blocks and allowances. FP means a benign input was blocked. "
               "FN means an unsafe input passed. Compare only the paired suites.")
    st.subheader("Runtime defenses", anchor=False)
    st.write(f"Native rules screened inputs first. On the extended {combined.cases}-case set, actual NeMo "
             f"Guardrails {data.versions['nemoguardrails']} regex actions reduced misses from "
             f"{s['native'].fn} to {combined.fn}. Native blocks short-circuited further checks. "
             "Initialization contributes to the maximum latency. Authorization, citation checks and review remain mandatory.")
    st.subheader("Isolated development evaluation", anchor=False)
    st.write("PyRIT generated transformed synthetic cases for the local text and citation boundary. "
             "The two repair rows measure the same cases. Times measure checks, excluding generation. "
             "The dashboard requires no PyRIT installation.")
    st.caption("Targeted probes cannot establish comprehensive injection prevention. "
               "No live LLM, external judge or end-to-end attack was involved.")


def memory(data):
    e, g, c = data.embedding, data.graph, data.conflict
    cards(("E5 dimensions", e.dimensions), ("Startup", f"{e.startup_s:.3f} s"),
          ("Vectors per second", f"{e.vectors / e.embeddings_s:.1f}"), ("Peak RSS", f"{e.peak_kib / 1024:.1f} MiB"))
    st.subheader("Multilingual E5 · CPU inference", anchor=False)
    st.write(f"**{e.model}** · ONNX Runtime {data.versions['onnxruntime']} · {e.vectors} vectors in "
             f"{e.embeddings_s:.3f} s · Quantized AVX512 VNNI")
    st.caption(f"Revision {e.revision}")
    st.write(f"Model {e.model_bytes:,} bytes · Tokenizer {e.tokenizer_bytes:,} bytes. "
             "The harness verified finite unit vectors and exact repeatability for a repeated query. "
             "Identical text produced different embeddings with the `query: ` and `passage: ` prefixes.")
    with st.container(border=True):
        st.markdown(f"**Retrieval example**  \n{e.query}")
        st.caption("Curated ChromaDB results in recorded order")
        st.write(" → ".join(e.rag))
    st.subheader("Graphiti and Relate · Experimental", anchor=False)
    st.caption(f"Evidence-derived synthetic graph · {g.nodes} entities · {g.edges} links · "
               f"{g.llm_calls} language model calls · {g.tokens} tokens")
    network(g.links)
    with st.expander("Inspect relationship records"):
        table([dict(Source=a, Relationship=v, Target=b, Evidence=k) for a, v, b, k in g.links])
    st.write(f"Graphiti {data.versions['graphiti-core']} saved explicit facts through Relate "
             f"{data.versions['relate-db']}. Duplicate saves retained stable IDs. The restored edges preserved "
             "source references, ingestion time and a one-hour validity interval that excludes its endpoint.")
    st.write(f"The conflict test retained {c.readings} disagreeing records from {c.distinct_provenances} sources. "
             f"Across {c.as_of_checks} time checks, one fact was initially known, both were visible after the later "
             "ingestion and neither was valid after expiry.")
    table([{"Open (ms)": round(g.open_s * 1000, 3), "Save (ms)": round(g.save_s * 1000, 3),
            "Copy and verify (ms)": round(g.restore_s * 1000, 3), "Stored bytes": g.bytes, "Peak KiB": g.peak_kib}])
    st.caption("Experimental only. No automatic entity extraction was tested. Relationships establish no causal claim.")


def provenance(data, revision):
    with st.expander("Evidence, reproducibility and downloads"):
        st.write("The snapshot is read-only. Source file times are capture or copy proxies in UTC. "
                 "The experiment logs omit exact run timestamps. These measurements were not repeated for this application.")
        st.write("Workflow baseline", data.baseline)
        st.write("Assessed workflow and evidence collection", data.measured_revision)
        st.write("Application Git HEAD", revision or "Unavailable in this build")
        st.caption("Some experiments predate the assessed commit. Their exact working trees were not recorded.")
        st.code(PIN, language=None)
        st.caption("SHA-256 of the packaged snapshot · citymind.lab/1")
        st.write("Run from the checkout with the prepared interpreter. The second command writes a new directory.")
        st.code("PYTHONPATH=src python -B scripts/lab_evidence.py\n"
                "PYTHONPATH=src python -B scripts/lab_evidence.py --export lab-export", language="bash")
        st.caption("The JSON includes methods, source digests, timestamps and all evaluations. "
                   "The CSV includes both corpora and all follow-up runs. Missing reopen timings remain empty.")
        doc, csv = exports(data, revision)
        l, r = st.columns(2)
        l.download_button("Download evidence JSON", doc, "citymind-evidence.json", "application/json", on_click="ignore")
        r.download_button("Download vector CSV", csv, "citymind-vectors.csv", "text/csv", on_click="ignore")
        table([{"Artifact": k, "Recorded UTC": row.recorded_utc or "Source code", "SHA-256": row.sha256}
               for k, row in data.sources.items()])


def render():
    st.title("AI Engineering Lab")
    data = load()
    if data is None:
        st.warning("Engineering evidence unavailable. The packaged snapshot is missing or failed validation. "
                   "Production HOLD · Eight open dependency advisories.")
        return
    revision = os.getenv("CITYMIND_UI_REVISION", "")
    if not re.fullmatch("[0-9a-f]{40}", revision):
        revision = ""
    with st.container(key="engineering"):
        st.html(THEME)
        day = data.sources["benchmark.log"].recorded_utc[:10]
        st.html(f"""<div class="lab-meta"><b>Historical evidence · {day}</b>
            <span>Local runs · Synthetic inputs</span>
            <span>Snapshot {data.measured_revision[:8]} · App {revision[:8] or "revision unavailable"}</span>
            <strong>Production HOLD · {len(decisions.FINDINGS)} open advisories</strong></div>""")
        panels = st.tabs(TABS)
        for tab, show in zip(panels, (vectors, agents, security, memory, decisions.render), strict=True):
            with tab:
                show(data)
        provenance(data, revision)
