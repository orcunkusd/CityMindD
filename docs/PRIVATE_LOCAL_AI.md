# Local AI and evidence review

This private profile extends the supervised launcher. Default startup remains provider-disabled. No credentials or model downloads occur at startup. The profile uses the existing viewer and operator credentials. Keep 8000 unforwarded and forward only 8501 and 8503 privately.

## Prepared checkout

Run in two terminals from the project root.

```bash
D="$PWD/.local-reports/final"
"$D/runtime/bin/python" -B scripts/workspace.py start --local-ai "$D"
```

```bash
/workspaces/CityMind/.venv-multiprovider/bin/python -B scripts/workspace.py demo
```

Use Ctrl+C once per terminal. Wait for API and dashboard shutdown before backup. The private local AI directory must be owned by the launcher user and mode 0700. It holds the two pinned files under e5, a derived curated index and an optional owner-only pyrit.json receipt. Starting the profile verifies E5 on CPU, performs a NeMo check and looks up policy documents. A failed initialization blocks startup. The first launch indexes only the six bundled knowledge documents. Neither the empty workspace nor the Demo can provide live evidence. Usage counters require a provider receipt. Startup does not enable Groq.

The prepared runtime uses CPython 3.12.3 with a separate site directory for the 13 packages in [the overlay](../requirements/private-nemo-overlay.txt). The shared environment is unchanged. For a replacement, set D to a **new** private directory, prepare approved artifacts offline, and use an authenticated local wheelhouse. Keep approval and hashes separate from the wheelhouse. Only use the prepared interpreter with its matching site directory. Check installed distributions against the original inventory before reuse.

```bash
umask 077
P=/workspaces/CityMind/.venv-multiprovider/bin/python
uv venv --offline --no-cache -p "$P" "$D/runtime"
uv pip install --offline --no-cache --python "$D/runtime/bin/python" --no-index --find-links "$WHEELS" --no-build --require-hashes --no-deps -r requirements/private-nemo-overlay.txt
printf '%s\n' /workspaces/CityMind/.venv-multiprovider/lib/python3.12/site-packages > "$D/runtime/lib/python3.12/site-packages/prepared.pth"
"$D/runtime/bin/python" -B -m pip check
PYTHONPATH=src "$D/runtime/bin/python" -B scripts/check_rails.py
```

Verify the [pinned model revision](https://huggingface.co/intfloat/multilingual-e5-small/tree/614241f622f53c4eeff9890bdc4f31cfecc418b3/onnx) against [config.py](../src/citymind/embeddings/config.py). Keep notices with the artifacts. No weights, databases or credentials belong in Git. For recovery use [the existing procedure](local-product.md) to copy quiescent SQLite databases to a new directory, verify integrity, and restore to a separate private checkout. Preserve the previous binary and database pair. Select a fresh private directory and let startup rebuild the derived curated index from source. Use scripts/rebuild_memory.py separately for the existing incident index. Never restore over a running instance.

## Operator boundaries

The local MCP workflow checks the tool result and retains deterministic severity and manual review rules. A second bounded LangGraph examines the matching snapshot and two curated policy queries, using the same ten-step default budget. The critic can expand a three-hour window once to 24 hours for a high value or a gap when enough budget remains. It compares first and last values only on a complete hourly grid. Previous reviewed items remain historical references. Neither a repeated measurement nor a document supplies independent confirmation. The stored assessment binds the station profile, times, acquisition metadata, digests, values, missing hours and review links to the receipt. Optional fields are omitted on older receipts to preserve review fingerprints.

[OpenAQ](data_sources.md) remains a separately approved job. The worker locks a single process, checks the previous attempt across restarts, and stops on a failed cycle. Stop with Ctrl+C and remove the activation setting. Check the last attempt and committed watermark separately on Air Quality. No scheduled launch. Public limits are ceilings, never proof of free account rights.

Only after independent confirmation of the free account, model, privacy and egress scope, an isolated terminal with a securely injected Groq credential may run scripts/groq_smoke.py with PYTHONPATH=src, CITYMIND_GROQ_SMOKE=approved-free-synthetic-once, LLM_ENABLED=true, LLM_PROVIDER=groq, LLM_MODEL=openai/gpt-oss-120b, LLM_MAX_OUTPUT_TOKENS=512 and LLM_TIMEOUT_SECONDS=30. It sends a single synthetic request. A successful response must contain the exact reference, requested disposition and reported usage. Review before authorizing any operational disclosure. Remove the activation and secret after use. This procedure grants no activation authority.

## Reproduce the experiments

[Lab manifests](../requirements/private-lab) record the exact input hashes for separate experiments. Never combine these with the production locks. The PyRIT manifest includes the original ecoji source digest. Inspect its build configuration and build a wheel offline with the prepared system setuptools and wheel. Verify the resulting wheel independently before installation. Its build digest can differ between machines. Install the other pinned wheels offline, then check the complete isolated environment. No Azure service or judge is needed.

Run in disposable workspaces with no secrets and isolated networking. Set PYTHONPATH to the absolute src directory, disable bytecode, limit BLAS and OMP to one thread, set HF_HUB_OFFLINE=1 and ANONYMIZED_TELEMETRY=False.

- Use the isolated PyRIT interpreter for scripts/pyrit_local.py. Save its stdout to a new private file and review before placing pyrit.json in the local AI directory. PyRIT drives transformations only. Results measure the CityMind text boundary. They do not measure actual cross-session authorization or model compromise. The API checks policy identity and reconstructs aggregate counts. It cannot authenticate the evaluator's identity.
- Use the separate Graphiti interpreter for scripts/graph_memory_lab.py. Bound the process to 30 seconds. Set RAYON_NUM_THREADS and TOKIO_WORKER_THREADS to 2. This tests deterministic entity and relationship persistence, without model extraction.
- For scripts/vector_benchmark.py pass the approved E5 directory. Use the prepared interpreter with the retrieval lab site directory on PYTHONPATH, and PostgreSQL 16.16 with the signed pgvector 1.0.0 extension on PATH. Only a temporary Unix socket is used. Optional positional engine names are exact, chroma, chroma256, qdrant, faiss, lance and pgvector. FAISS uses flat inner product on unit vectors with an ID sidecar. PostgreSQL uses a shared connection. Timings include client serialization. No result justifies migration without a representative workload, equivalent validation and independent restore trials.
- For scripts/evaluate_advisory.py use the original interpreter and original source on PYTHONPATH, then repeat against the current source with the private runtime, CITYMIND_E5_DIR pointing at e5 and CITYMIND_TEXT_RAIL=nemo. Each run builds only temporary fixtures.
- For scripts/browser_acceptance.py use Playwright and a sandboxed browser in a loopback-only namespace. CHROME may point at the reviewed headless shell. BROWSER_E5 may point at the verified E5 directory to exercise the local AI launcher. Use the prepared overlay interpreter. The harness copies only the model and tokenizer into the temporary profile. Save the output directory including measurements.json for visual review.
