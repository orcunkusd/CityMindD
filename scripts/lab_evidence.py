"""Reproduce the reviewed public subset without importing any experiment code."""
import argparse
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import statistics

from citymind.dashboard.lab import evidence as lab

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path(__file__).with_name("lab_sources.json")


def require(ok):
    if not ok:
        raise ValueError("Inconsistent historical input")


def literals(name, field):
    for node in ast.parse((ROOT / "scripts" / name).read_text()).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == field:
            return ast.literal_eval(node.value)
    raise ValueError("Missing fixture declaration")


def vector(build, restart=None, restore=None):
    p50, p95, p99 = build["latency_ms"]
    require(build["phase"] == "build")
    key = "chroma" if build["engine"] == "chroma256" else build["engine"]
    return dict(engine=key, n=build["n"], p50_ms=p50, p95_ms=p95, p99_ms=p99,
                restart_ms=restart, restore_ms=restore, disk_bytes=build["disk"],
                **{k: build[k] for k in ("open_ms", "build_ms", "peak_kib", "recall", "precision",
                                         "mrr", "ndcg", "exact_overlap")})


def policy(row):
    counts = {k.lower(): row["counts"].get(k, 0) for k in ("TP", "TN", "FP", "FN")}
    if "cases" in row:
        samples = row["cases"]
        calls = sum(s["engine"] == "nemo" for s in samples)
        require(calls == row["external_checks"])
        times = [s["ms"] for s in samples]
        require(max(times) == row["max_ms"] and statistics.median(times) == row["median_ms"])
        peak = row["peak_kib"]
    else:
        samples = row["results"]
        calls = 0
        times = [s["microseconds"] / 1000 for s in samples]
        actual = Counter(("t" if s["expected"] == s["blocked"] else "f") +
                         ("p" if s["blocked"] else "n") for s in samples)
        require(actual == Counter(counts))
        peak = row["max_rss_kib"]
    require(sum(counts.values()) == len(samples))
    return dict(**counts, median_ms=statistics.median(times), max_ms=max(times),
                nemo_checks=calls, peak_kib=peak)


def build(folder):
    sources = json.loads(MANIFEST.read_bytes())
    files = {}
    for key, stamp in sources.items():
        path = (ROOT if key.startswith("scripts/") else folder) / key
        require(not path.is_symlink() and path.is_file())
        with path.open("rb") as stream:
            require(hashlib.file_digest(stream, "sha256").hexdigest() == stamp["sha256"])
        files[key] = path

    def read(key):
        return json.loads(files[key].read_bytes())

    def lines(key, skip=0):
        return [json.loads(line) for line in files[key].read_text().splitlines()[skip:]]

    require(read("verified/private.json")["revision"] == lab.MEASURED)
    installed = dict(s.split("==") for s in files["runtime-freeze"].read_text().splitlines() if "==" in s)
    versions = {k: installed[k] for k in ("langgraph", "mcp", "onnxruntime", "nemoguardrails",
                                          "chromadb", "orjson", "numpy")}
    for file, packages in (("local.json", ("qdrant-client", "faiss-cpu", "lancedb", "psycopg", "numpy")),
                           ("isolated.json", ("pyrit",)), ("relate.json", ("graphiti-core", "relate-db"))):
        rows = {r[0]: r[1] for r in read(file)}
        versions.update({p: rows[p] for p in packages})
    versions["pgvector"] = files["pgpkg"].read_text().split("Version: ")[1].split("-")[0]
    versions["PostgreSQL"] = read("artifacts.json")["ubuntu/postgresql-16.deb"][0].split("_")[-2].split("-")[0]

    def backend(name, package, licence, mode, role="Experiment"):
        return dict(name=name, version=versions[package], license=licence, mode=mode, role=role)

    engines = dict(
        chroma=backend("ChromaDB", "chromadb", "Apache-2.0", "Embedded HNSW · cosine", "Active"),
        qdrant=backend("Qdrant", "qdrant-client", "Apache-2.0", "Local client · cosine scan"),
        faiss=backend("FAISS", "faiss-cpu", "MIT", "CPU · flat inner product"),
        lance=backend("LanceDB", "lancedb", "Apache-2.0", "Embedded · cosine scan"),
        pgvector=backend("pgvector", "pgvector", "PostgreSQL", "PostgreSQL " + versions["PostgreSQL"] + " · exact SQL"),
        exact=backend("NumPy", "numpy", "BSD-3-Clause", "Exact dot product", "Reference"),
    )
    model, *rows = lines("benchmark.log", 1)  # discard temporary directory
    trials = {(r["engine"], r["n"], r["phase"]): r for r in rows}
    require(len(trials) == len(rows) == 36)
    vectors = [vector(trials[e, n, "build"], trials[e, n, "restart"]["open_ms"],
                      trials[e, n, "restore"]["open_ms"]) for n in lab.SIZES for e in lab.ENGINES]
    repeats = {"default": [], "ef_search_256": []}
    for r in lines("replicates"):
        repeats[{"chroma": "default", "chroma256": "ef_search_256"}[r["engine"]]].append(vector(r))
    model_id, suffix = model.pop("model").split("@")
    revision, filename, _, _ = suffix.split(":")
    embedding = dict(**model, model=model_id, revision=revision, dimensions=384,
                     model_bytes=files["e5/" + filename].stat().st_size,
                     tokenizer_bytes=files["e5/tokenizer.json"].stat().st_size,
                     query=literals("vector_benchmark.py", "QUESTIONS")[2])
    kinds = literals("graph_memory_lab.py", "TYPES")
    edges = literals("graph_memory_lab.py", "LINKS")
    graph = dict(**read("relate-run"), links=[(kinds[a], verb, kinds[b], state) for a, b, verb, state in edges])
    before, after = read("before.json"), read("pyrit.latest")
    require([v["case"] for v in before["results"]] == [v["case"] for v in after["results"]])
    require(before["generator"] == after["generator"] == "PyRIT " + versions["pyrit"])
    checks = read("final-rails.json")
    security = dict(original=policy(read("native.json")), native=policy(checks["native"]),
                    combined=policy(checks["combined"]), before=policy(before), after=policy(after))
    workflows = dict(baseline=lines("base-final.jsonl"), assessed=lines("agent-final.jsonl"))
    conditions = dict(
        scope="Historical local CPU experiments on CPython 3.12.3, Linux x86-64. Synthetic fixtures and curated documents only.",
        time="UTC source file modification times recorded at intake. Proxies for capture or copy, not exact run start times.",
        attribution="Workflow replays use baseline and measured_revision. Other artifacts belong to that evidence collection. Pre-commit experiments have no exact Git attestation.",
        vector="384-dimensional unit E5 vectors. Six curated texts and synthetic fixtures. Eight queries with one target each, top three, ten timing passes. Shared identifiers.",
        timings="Milliseconds include client validation. Restart and restore measure reopen only. Peak RSS in KiB excludes the PostgreSQL server. Disk is logical bytes.",
        embedding="CPU ONNX, quantized AVX512 VNNI. Unit norm, finite output, repeated query and distinct query: and passage: checks in vector_benchmark.py.",
        workflow="Local stdio MCP. Advisory outcome, human review requirement and absence of external action asserted before emission.",
        guardrails="Local deterministic checks. PyRIT transformations evaluated at the native text boundary. No live model or external judge.",
        graph="Synthetic Graphiti and Relate with explicit typed facts, duplicate saves and restore. No LLM extraction.",
    )
    return lab.Evidence(schema_version="citymind.lab/1", baseline=lab.BASE, measured_revision=lab.MEASURED,
                        sources=sources, versions=versions, engines=engines, vectors=vectors, replicates=repeats,
                        workflows=workflows, security=security, embedding=embedding, graph=graph,
                        conflict=read("conflicts.json"), conditions=conditions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-sources", type=Path, help="Rebuild from the original private directory and compare")
    parser.add_argument("--export", type=Path, help="Create a new directory with portable JSON and vector CSV")
    args = parser.parse_args()
    evidence = lab.load()
    if evidence is None:
        raise SystemExit("Reviewed snapshot unavailable")
    if args.verify_sources:
        require(lab.canonical(build(args.verify_sources)) == lab.RESOURCE.read_bytes())
    if args.export:
        from workspace import source_revision
        doc, csv = lab.exports(evidence, source_revision())
        args.export.mkdir(mode=0o700)
        for name, blob in (("evidence.json", doc), ("vectors.csv", csv)):
            with (args.export / name).open("xb") as stream:
                stream.write(blob)
    print("Validated", evidence.schema_version, lab.PIN)


if __name__ == "__main__":
    main()
