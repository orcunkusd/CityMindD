"""Private, synthetic-only comparison. Never open an operational store or connection."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter as clock

import numpy as np

K = 3
ENGINES = ("exact", "chroma", "qdrant", "faiss", "lance", "pgvector")
QUESTIONS = (
    "What is fine particulate matter PM2.5?",
    "Explain coarse airborne particles PM10.",
    "How does wind influence dispersion?",
    "Can old readings represent current conditions?",
    "Check units and timestamps for data quality",
    "Can retrieved context authorize live alerts?",
    "Investigate the synthetic Izmir smoke incident",
    "Synthetic Vienna hourly ozone measurement",
)


def corpus(folder, model):
    from citymind.embeddings.onnx_provider import ONNXEmbeddingProvider
    from citymind.knowledge.dataset import KNOWLEDGE_DOCUMENTS
    from citymind.knowledge.indexer import index_knowledge_base
    from citymind.rag.retriever import retrieve_rag_context

    docs = [(d.to_text(), d.source_reference) for d in KNOWLEDGE_DOCUMENTS]
    assert len(docs) == 6
    docs += [("Izmir smoke incident under manual investigation", "synthetic:incident:1"),
             ("Vienna hourly ozone measurement 32 µg/m³", "synthetic:sample:1")]
    for i in range(120):
        kind = ("NO2 measurement", "PM10 incident requiring review", "sensor outage")[i % 3]
        docs.append((f"Barcelona station {i} {kind}, hour {i % 24} UTC", f"synthetic:fixture:{i}"))
    start = clock()
    provider = ONNXEmbeddingProvider(model)
    startup = clock() - start
    begin = clock()
    x = np.asarray([provider.embed_document(d) for d, _ in docs], dtype="f")
    q = np.asarray([provider.embed_query(d) for d in QUESTIONS], dtype="f")
    elapsed = clock() - begin
    for vectors in (x, q):
        assert vectors.shape[1] == 384 and np.isfinite(vectors).all()
        assert np.allclose(np.linalg.norm(vectors, axis=1), 1)
    assert np.array_equal(q[0], np.array(provider.embed_query(QUESTIONS[0]), dtype="f"))
    assert not np.array_equal(q[0], np.array(provider.embed_document(QUESTIONS[0]), dtype="f"))
    store = folder / "curated"
    index_knowledge_base(provider, store)
    result = json.loads(retrieve_rag_context(QUESTIONS[2], provider, store))
    assert any(d["document_id"] == "knowledge-weather" for d in result["documents"])
    np.savez(folder / "vectors", x=x, q=q, refs=[r for _, r in docs])
    print(json.dumps(dict(model=provider.model_id, startup_s=startup, embeddings_s=elapsed,
                          vectors=136, peak_kib=rss(), sha256=hashlib.sha256(x.tobytes()+q.tobytes()).hexdigest(),
                          rag=[d["document_id"] for d in result["documents"]])), flush=True)


def rss():
    return int(Path("/proc/self/status").read_text().split("VmHWM:")[1].split()[0])


def size(folder):
    return sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())


@contextmanager
def postgres(path):
    # Fixed local binaries supplied by the isolated benchmark environment.
    cluster = path / "cluster"
    if not cluster.exists():
        subprocess.run(["initdb", "-A", "trust", "--no-locale", "-E", "UTF8", "-D", cluster],
                       check=True, stdout=subprocess.DEVNULL)
    cmd = ["pg_ctl", "-D", cluster, "-w"]
    with tempfile.TemporaryDirectory(prefix="pg-", dir="/tmp") as sock:
        options = f"-h '' -k {sock} -c jit=off -c shared_buffers=16MB"
        subprocess.run([*cmd, "-l", path / "pg.log", "-o", options, "start"],
                       check=True, stdout=subprocess.DEVNULL)
        try:
            yield sock
        finally:
            subprocess.run([*cmd, "stop"], check=True, stdout=subprocess.DEVNULL)


@contextmanager
def backend(name, path, build):
    if name in ("chroma", "chroma256"):
        from citymind.memory.chroma_lifecycle import persistent_client
        with persistent_client(path) as client:
            params = {"space": "cosine"}
            if name == "chroma256":
                params["ef_search"] = 256
            table = client.get_or_create_collection("bench", embedding_function=None,
                                                    configuration={"hnsw": params})
            def write(rows):
                table.upsert(ids=[str(i) for i, _, _ in rows], embeddings=[v.tolist() for _, v, _ in rows],
                             metadatas=[m for _, _, m in rows])

            def search(q, kind):
                result = table.query(query_embeddings=[q.tolist()], n_results=K,
                                     where={"kind": kind} if kind else None, include=["metadatas"])
                return [(int(i), m) for i, m in zip(result["ids"][0], result["metadatas"][0])]
            yield write, search, lambda i: table.delete(ids=[str(i)])
    elif name == "qdrant":
        from qdrant_client import QdrantClient, models
        client = QdrantClient(path=str(path))
        try:
            if build:
                client.create_collection("bench", vectors_config=models.VectorParams(size=384, distance="Cosine"))

            def write(rows):
                client.upsert("bench", [models.PointStruct(id=i, vector=v.tolist(), payload=m) for i, v, m in rows])

            def search(q, kind):
                where = models.Filter(must=[models.FieldCondition(key="kind", match=models.MatchValue(value=kind))]) if kind else None
                hits = client.query_points("bench", query=q.tolist(), query_filter=where if kind else None, limit=K)
                return [(r.id, r.payload) for r in hits.points]
            yield write, search, lambda i: client.delete("bench", [i])
        finally:
            client.close()
    elif name == "lance":
        import lancedb
        import pyarrow as pa
        conn = lancedb.connect(str(path))
        schema = pa.schema([("id", pa.int64()), ("vector", pa.list_(pa.float32(), 384)),
                            ("kind", pa.string()), ("ref", pa.string())])
        table = conn.create_table("bench", schema=schema) if build else conn.open_table("bench")

        def write(rows):
            data = [dict(id=i, vector=v.tolist(), **m) for i, v, m in rows]
            (table.merge_insert("id").when_matched_update_all()
             .when_not_matched_insert_all().execute(data))

        def search(q, kind):
            query = table.search(q).distance_type("cosine")
            if kind:
                assert kind == "curated"
                query = query.where("kind = 'curated'")
            return [(r["id"], dict(kind=r["kind"], ref=r["ref"])) for r in query.limit(K).to_list()]

        yield write, search, lambda i: table.delete(f"id = {int(i)}")
    elif name == "pgvector":
        import psycopg
        with postgres(path) as sock, psycopg.connect(host=sock, dbname="postgres", autocommit=True) as db:
            if build:
                db.execute("CREATE EXTENSION vector")
                db.execute("CREATE TABLE bench(id int primary key, v vector(384), kind text, ref text)")

            def write(rows):
                with db.transaction(), db.cursor() as cur:
                    cur.executemany("INSERT INTO bench VALUES (%s,%s::vector,%s,%s) ON CONFLICT(id) "
                                    "DO UPDATE SET v=excluded.v,ref=excluded.ref,kind=excluded.kind",
                                    [(i, str(v.tolist()), m["kind"], m["ref"]) for i, v, m in rows])

            def search(q, kind):
                sql = "SELECT id,kind,ref FROM bench WHERE (%s::text IS NULL OR kind=%s) ORDER BY v <=> %s::vector LIMIT 3"
                return [(i, dict(kind=k, ref=r)) for i, k, r in db.execute(sql, (kind, kind, str(q.tolist())))]
            yield write, search, lambda i: db.execute("DELETE FROM bench WHERE id=%s", (i,))
    else:
        # FlatIP with an explicit sidecar. Rebuild only on mutation or for filtered subsets.
        if name == "faiss":
            import faiss

        def flat(vectors):
            if name == "faiss":
                obj = faiss.IndexFlatIP(384)
                obj.add(vectors)
                return obj
            return vectors

        def rebuild():
            nonlocal matrix, index
            matrix = np.asarray([v for v, _ in data.values()], dtype="f")
            index = flat(matrix)
            np.save(path / "matrix.npy", matrix)
            (path / "records.json").write_text(json.dumps([(i, m) for i, (_, m) in data.items()]))
            if name == "faiss":
                faiss.write_index(index, str(path / "index"))

        matrix = index = None
        data = {}
        if not build:
            matrix = np.load(path / "matrix.npy", allow_pickle=False)
            meta = json.loads((path / "records.json").read_text())
            data = {i: (v, m) for (i, m), v in zip(meta, matrix, strict=True)}
            index = faiss.read_index(str(path / "index")) if name == "faiss" else matrix

        def write(rows):
            data.update({i: (v, m) for i, v, m in rows})
            rebuild()

        def delete(i):
            del data[i]
            rebuild()

        def search(q, kind):
            keys = [i for i in data if not kind or data[i][1]["kind"] == kind]
            obj = index if not kind else flat(np.asarray([data[i][0] for i in keys]))
            order = (obj.search(q[None, :], K)[1][0] if name == "faiss"
                     else np.argsort(-(obj @ q))[:K])
            return [(keys[j], data[keys[j]][1]) for j in order]
        yield write, search, delete


def trial(root, name, n, phase):
    vectors = np.load(root / "vectors.npz", allow_pickle=False)
    x, queries, refs = vectors["x"][:n], vectors["q"], vectors["refs"]
    path = root / (name + str(n) + ("-copy" if phase == "restore" else ""))
    meta = [dict(kind="curated" if i < 6 else "synthetic", ref=str(refs[i])) for i in range(n)]
    build = phase == "build"
    if build:
        path.mkdir(mode=0o700)
    start = clock()
    with backend(name, path, build) as (write, query, delete):
        opened = clock() - start
        begin = clock()
        if build:
            write([(i, x[i], m) for i, m in enumerate(meta)])
        construction = clock() - begin
        latency = []

        def search(q, kind=None):
            if q.shape != (384,) or not np.isfinite(q).all():
                raise ValueError("Invalid benchmark query")
            hits = query(q, kind)
            assert len(hits) == K and len({i for i, _ in hits}) == K
            assert all(0 <= i < n and meta[i] == m and (not kind or m["kind"] == kind) for i, m in hits)
            return [i for i, _ in hits]

        if build:
            baseline = [search(q) for q in queries]
            for _ in range(10):
                for q, expected in zip(queries, baseline):
                    begin = clock()
                    found = search(q)
                    latency.append(1000 * (clock() - begin))
                    assert found == expected
            for q in queries:
                search(q, "curated")
            with ThreadPoolExecutor(4) as pool:
                assert list(pool.map(search, list(queries)*2)) == baseline*2
            for bad in (queries[0][:-1], np.full(384, np.nan)):
                try:
                    search(bad)
                except ValueError:
                    continue
                raise AssertionError("Invalid input accepted")
            ranks = [hits.index(i)+1 if i in hits else 0 for i, hits in enumerate(baseline)]
            recall = sum(bool(r) for r in ranks)/len(ranks)
            exact = [np.argsort(-(x @ q))[:K] for q in queries]
            metrics = dict(ranks=ranks, recall=recall, precision=recall/K, mrr=np.mean([1/r if r else 0 for r in ranks]),
                           ndcg=np.mean([1/math.log2(1+r) if r else 0 for r in ranks]),
                           exact_overlap=np.mean([len(set(a)&set(b))/K for a,b in zip(baseline,exact)]),
                           build_ms=construction*1000, latency_ms=np.percentile(latency,[50,95,99]).tolist())
            assert search(x[-1])[0] == n-1
            meta[-1] = dict(kind="synthetic", ref="synthetic:updated")
            write([(n-1, queries[0], meta[-1])])
            assert search(queries[0])[0] == n-1
            delete(n-2)
        else:
            meta[-1] = dict(kind="synthetic", ref="synthetic:updated")
            metrics = {}
        assert n-2 not in search(x[-2]) and search(queries[0])[0] == n-1
        check = [search(q) for q in queries]
        receipt = root / f"{name}{n}.json"
        if build:
            receipt.write_text(json.dumps(check))
        else:
            assert check == json.loads(receipt.read_text())
    print(json.dumps(dict(engine=name, n=n, phase=phase, open_ms=opened*1000, peak_kib=rss(),
                          child_peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                          disk=size(path), **metrics)), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:2] == ["--internal-trial"] and len(sys.argv) == 6:
        if sys.argv[3] not in (*ENGINES, "chroma256") or sys.argv[5] not in ("build", "restart", "restore"):
            raise ValueError("Invalid trial")
        trial(Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), sys.argv[5])
    else:
        root = Path(tempfile.mkdtemp(prefix="citymind-vectors-"))
        print(root, flush=True)
        corpus(root, sys.argv[1])
        for engine in sys.argv[2:] or ENGINES:
            assert engine in (*ENGINES, "chroma256")
            for count in (32, 128):
                for phase in ("build", "restart", "restore"):
                    if phase == "restore":
                        shutil.copytree(root / f"{engine}{count}", root / f"{engine}{count}-copy")
                    subprocess.run([sys.executable, "-B", __file__, "--internal-trial", root, engine, str(count), phase],
                                   check=True, timeout=90)
