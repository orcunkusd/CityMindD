"""Architecture records in the interview view. Quantities come from the snapshot."""
import streamlit as st

from .visuals import cards, steps


def records(data):
    rows = {r.engine: r for r in data.corpus(128)}
    nemo = data.security["combined"]
    before, after = data.security["before"], data.security["after"]
    graph = data.graph
    return {
        "SQLite · Authoritative records": (
            "Keep evidence, acquisition metadata and human review in one transactional store.",
            "The isolated recovery drill restored an advisory, review and its hourly series. SQLite keeps their identities together.",
            "A single writer limits concurrent ingestion. The vector timing trial did not measure SQL transaction throughput.",
            "Revisit if measured contention or multi-host writes justify a migration with equivalent audit, backup and rollback."),
        "ChromaDB · Derived retrieval": (
            "Rebuild semantic context from controlled sources. Keep ChromaDB as the current derived index.",
            f"The original 128-vector run reached {rows['chroma'].recall:.3f} recall. Repeat builds varied from the original.",
            "Approximate search can vary. Four unresolved ChromaDB advisories remain. A retrieved document cannot authorize action.",
            "Require stable recall on approved data, metadata isolation, provenance parity, fresh scans and a tested reversal before replacement."),
        "Qdrant · Migration candidate": (
            "Consider Qdrant if filtering or dense and sparse fusion becomes a measured need.",
            f"Local client mode reached {rows['qdrant'].recall:.3f} recall at 128 vectors. Metadata filtering and restore passed.",
            "Only local dense reads were timed. A server adds operational cost and new access boundaries.",
            "Compare labeled hybrid queries and protected tenant filters at representative concurrency before a parallel rebuild."),
        "FAISS · Exact comparator": (
            "Use IndexFlatIP on normalized CPU vectors to check ranking.",
            f"Overlap with NumPy was {rows['faiss'].exact_overlap:.3f} at 128 vectors. An ID sidecar supplied metadata.",
            "Filtering, update consistency and recovery of the sidecar remain application responsibilities.",
            "Adopt only if measured scale gains justify atomic sidecar and index updates with proven recovery."),
        "LanceDB · Embedded candidate": (
            "Defer a second embedded table format.",
            f"The 128-vector embedded scan used {rows['lance'].peak_kib:,} KiB peak RSS. The closed copy reopened successfully.",
            "Arrow and table version management add dependencies. The small test provides no evidence of improved hybrid retrieval.",
            "Revisit with representative analytical scans, deletion retention and concurrent writer recovery tests."),
        "pgvector · Relational consolidation": (
            "Defer the PostgreSQL service while SQLite meets the local workload.",
            f"The 128-vector test used {rows['pgvector'].disk_bytes:,} bytes including a disposable cluster.",
            "An exact SQL scan over a shared connection excludes server memory from client RSS. Database operations would change.",
            "Require demonstrated relational scaling needs, role isolation, full process accounting and a reversible database migration."),
        "Graphiti · Temporal experiment": (
            "Keep typed time windows and review links in the application.",
            f"Relate restored {graph.edges} typed links and retained conflicting reports in a separate test.",
            "No automatic extraction or entity matching was measured. A second store could create conflicting authority.",
            "Require incremental value over SQLite history, bounded model costs, deletion consistency and source-level controls."),
        "NeMo · Runtime text checks": (
            "Layer deterministic NeMo actions after mandatory native checks in the private AI profile.",
            f"On paired probes, misses went from {data.security['native'].fn} to {nemo.fn}. Maximum duration was {nemo.max_ms:,.1f} ms.",
            "The maximum includes initialization. Rules cannot establish factual accuracy or cover unseen attacks.",
            "Maintain fail-closed behavior and evaluate new rules against held-out benign and unsafe inputs before promotion."),
        "PyRIT · Development evaluation": (
            "Generate bounded, synthetic transformations in an isolated development environment.",
            f"The same {before.cases} transformed inputs exposed {before.fn} misses before repair and {after.fn} after.",
            "Converter dependencies compete with runtime MCP. This test exercises text and citation checks only.",
            "Keep the tool out of runtime. Review new cases and lock compatible development dependencies for each rerun."),
        "LangGraph · Bounded planning": (
            "Use typed state and a deterministic critic to widen the evidence window once when warranted.",
            f"The gap replay detected {data.workflows['assessed'][2].missing} missing hours and withheld the trend.",
            "The additional steps use time and memory. Four scenarios cannot establish general model quality.",
            "Expand only with paired evaluation, an explicit stopping rule and enforceable tool, time and token limits."),
        "Human review · Mandatory": (
            "Operator approval remains mandatory. The workflow never publishes an alert.",
            "All paired replays required review. The isolated API drill rejected viewer writes and premature acknowledgement.",
            "Review introduces delay. A trend or a policy reference does not establish cause or independent confirmation.",
            "Preserve explicit authorization, ordered transitions and audit evidence through every change."),
    }


FINDINGS = [
    ("ChromaDB", "311", "Collection creation"), ("ChromaDB", "3813", "Tenant separation"),
    ("ChromaDB", "3814", "Collection modification"), ("ChromaDB", "3815", "Resource permissions"),
    ("orjson", "4403", "Key collisions"), ("orjson", "4404", "Compact writer"),
    ("orjson", "4405", "Released buffers"), ("orjson", "4406", "Nested arrays"),
]


def render(data):
    options = records(data)
    cards(("Decision records", len(options)), ("Open advisories", len(FINDINGS)),
          ("Production gates", "16 open"), ("Release", "HOLD"))
    steps([("Workspace", "Separate demo and authenticated operational views"),
           ("FastAPI", "Roles, validation and registered MCP tools"),
           ("Evidence", "SQLite facts and derived E5 retrieval"),
           ("Decision", "Bounded graph, guardrails and human review")])
    selected = st.selectbox("Architecture decision record", list(options), key="lab_adr")
    summary, evidence, cost, revisit = options[selected]
    with st.container(border=True):
        st.subheader(summary, anchor=False)
        for label, note in (("Evidence", evidence), ("Trade-off", cost), ("Review condition", revisit)):
            st.markdown(f"**{label}**  \n{note}")
    st.subheader("Unresolved dependency advisories", anchor=False)
    st.caption("Production HOLD · Replacing a vector store alone cannot clear the dependency graph.")
    st.dataframe([{"Dependency": f"{pkg} {data.versions[pkg.lower()]}", "Advisory": f"PYSEC-2026-{code}",
                   "Scope": scope, "Status": "Open"} for pkg, code, scope in FINDINGS],
                 hide_index=True, width="stretch", height="content")
