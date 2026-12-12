# AI Engineering Lab

Open the eighth destination in either [private dashboard](PRIVATE_LOCAL_AI.md). The same reviewed historical dataset is available without a provider account, network access, experimental database server, development evaluator or model download. Operational still uses its authenticated local workspace and local API health checks. The Lab renderer accepts no client, measurements or operator fields. It has no execution or import controls.

For an interview, begin with the 128-vector ChromaDB result and its repeats. Inspect the missing-observations replay, compare the two PyRIT rows, follow the evidence links in the synthetic graph, then open a decision record. The release remains on hold. The article [Production controls](PRODUCTION_SUCCESSOR.md) lists the eight unresolved findings.

## Evidence contract

- `src/citymind/dashboard/lab/evidence.v1.json` is the canonical snapshot. The application restricts it to the reviewed SHA-256 pin, a 64 KiB maximum and the strict `citymind.lab/1` schema. Invalid, missing, oversized or altered files disable charts and downloads. The Docker context permits this single JSON file. The snapshot contains aggregate results, public technology identities and synthetic fixture metadata. Source names are relative identifiers. No source logs, attack text, model binaries, account identifiers or operational rows travel with it.
- `scripts/lab_sources.json` fixes the original input hashes and capture-time file timestamps. The logs did not contain exact experiment timestamps. UTC modification times may reflect copies. The generator always uses the recorded stamps, even if a copy acquires a different modification time. Code provenance is recorded by digest. The baseline and assessed replays correspond to `006022c7` and `78c2880e`. Earlier experiment artifacts belong to the latter collection but lack exact per-run Git attestations. The pre-repair PyRIT run is a development checkpoint.
- The supported launcher records the checkout HEAD separately at startup. The browser harness copies that ID with the disposable source. Other archive builds show an unavailable application revision unless a build supplies a hexadecimal Git ID. A Git ID alone cannot attest an uncommitted working tree. All evidence is always labeled historical.
- JSON includes the current launcher revision, snapshot hash, ordered metrics with units, inputs and all aggregate sections. The CSV contains the twelve primary vector measurements and all six repeat builds. Repeats have no timed recovery measurements. Their empty fields carry no numeric meaning. Both downloads use the same validated snapshot irrespective of the selected tab or filter. They are deterministic for the same application revision and snapshot.
- The snapshot uses typed records, calibrated units and lists of known fields. The importer hashes every source before reading it, uses literal fixture declarations without importing lab packages, reconciles denominators and case identities and checks all three phases of each build. Distribution licences in the UI refer to the tested components. The snapshot includes no redistributed engine, model or third-party document text. Normal disclosure and licence review still applies before sharing externally.

## Validate and export

Use a fresh output directory. Commands run from the project root without external access.

```bash
P=/workspaces/CityMind/.venv-multiprovider/bin/python
PYTHONPATH=src "$P" -B scripts/lab_evidence.py
PYTHONPATH=src "$P" -B scripts/lab_evidence.py --export lab-export
```

With the original private directory available, rebuild the projected dataset in memory and require byte equality. This reads the archived inputs and model digests without inference, benchmark execution or writes to the archive.

```bash
PYTHONPATH=src "$P" -B scripts/lab_evidence.py --verify-sources .local-reports/final
```

To review a future measurement set, preserve the existing record and separately review the input inventory, projection, schema, licence and privacy boundaries, and snapshot digest before updating the source pin. Never regenerate results during startup. The current record cannot be refreshed from an arbitrary file or URL.

## How to interpret the experiments

1. **Vector search.** The same 384-dimensional E5 vectors, eight labels and top three are reused at 32 and 128 documents. One target per query bounds precision at one third. MRR and binary nDCG use ranks through three. Exact overlap is the fraction of top-three identifiers shared with NumPy. Times in milliseconds include client validation. The 80 samples per build are ten passes over eight queries. Open and build are separate. Restore open excludes copy time. Memory is process high-water RSS in KiB. It excludes PostgreSQL server processes. Disk is logical bytes including sidecars or the disposable database cluster. The tests cover filtering, update, deletion, four-thread read consistency, malformed input, restart and cold copy. The corpus is too small to rank production backends or assess hybrid search.
2. **Agentic evaluation.** A paired four-case replay checked a real local MCP tool, advisory consistency, human review and no external action. A missing baseline field means unrecorded. The gap case should withhold a direction even when review remains necessary. One duration per case does not establish a latency distribution. There was no Groq inference.
3. **Security.** The original 16 native checks, extended paired 25-case checks and 36 PyRIT-generated variants have separate denominators. Attack success rate is FN divided by TP plus FN. Median and maximum latency are measured per local check. The NeMo maximum includes first initialization. PyRIT was used only for development transformations. No live model or unrestricted target was exercised.
4. **Memory.** Throughput is total embeddings divided by embedding time, excluding startup. The repeatability probe repeated one query. Graphiti and Relate stored typed facts and restored duplicate edges. A supplemental local test retained distinct conflicting reports with time predicates applied after retrieval. It did not use automatic extraction. The evidence-derived graph shows relationships without inferring cause.
5. **Architecture.** Decisions retain SQLite, derived ChromaDB, typed LangGraph limits, native authorization, optional private NeMo and operator review. Every record gives a trade-off and a review condition. No migration or external service is enabled here.

See [private experiments](PRIVATE_LOCAL_AI.md) for controlled experimental replay instructions. Use [the acceptance matrix](SUCCESSOR_UAT.md) to review both modes and all five Lab tabs. Browser acceptance runs against disposable homes only.
