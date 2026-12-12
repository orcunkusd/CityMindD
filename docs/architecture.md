# CityMind private functional candidate

## Components and trust

Streamlit holds viewer access for a single render. The operator supplies a separate key on submission. The client sends HTTP requests only to allowlisted FastAPI routes. The private start command fixes both listeners to loopback. Keep the entire Codespace, its local users and its forwarding settings trusted. The separate demonstration process has synthetic scenario data, its own working directory and transient audit and quota state. It has no operational API client.

FastAPI validates request size, JSON structure and API permissions. Read services return bounded measurements, incidents, investigations and diagnostic projections. A single operator execution slot serializes workflows. Operator imports use short SQLite transactions. MCP launches a local quality tool. LangGraph coordinates deterministic evidence gathering and optional advisory scoring. The confirmed operator review path ends with a local receipt. No model output controls a deployment, device, alert or credential.

## Decisions

### ADR 01 · Separate engineering and production

The available host can reproduce source and test with isolated loopback. It cannot provide locked image assurance. Adopt the private engineering scope in [the blocking ledger](PRIVATE_ENGINEERING.md). Keep Docker, Compose and all production controls. The private receipt has no release authority. A missing test, failed guard, changed source or isolation failure invalidates that run.

### ADR 02 · Preserve authoritative storage

SQLite owns observations, incidents, investigation outcomes, idempotency and reviews. Keep their existing distinct stores and coordination protocol. On first advisory publication add one advisory table to workspace.db in a transaction. No data rewrite or migration of existing rows. Old versions can ignore the table. Preserve a stopped backup of the entire set before changing versions. Never downgrade a live store.

ChromaDB supplies derived numeric neighbors and semantic retrieval. Validate embedded configuration before access, confirm raw collection policy, use explicit embeddings, reconcile facts with SQLite and validate curated knowledge. Restore into new directories, rebuild and verify before any authorized switch. No reset or automatic cutover.

### ADR 03 · Authority stays outside generated text

Only the server selects a profile. No free-form prompt, endpoint or tool request is accepted from a dashboard visitor. Bind the input, request, graph trace and admitted references to a review record. A recommendation code can accompany validated retrieval. Model prose never enters the operator decision record. See [workflow governance](INVESTIGATION_GOVERNANCE.md).

### ADR 04 · No inference from missing data

Unknown measurements stay empty. Reject conflicting observation values. Keep city diagnostics, simulated quotas and operational records separate. The capability catalog describes parsers. It grants no right to poll, store, activate or redistribute. See [data sources](data_sources.md).

## Verification

Run the private check from the clean commit. The ordinary and supplemental suites check validation, transport, tool scope, workflow limits, memory integrity, recovery and failures. The 46-case synthetic benchmark compares scripted outcomes and safety metrics with pinned bytes and validates the result independently of display. AppTest covers widgets and real loopback requests. Inspect a private browser separately for responsive layout, accessibility, forwarding and visual rendering. No claim of live model quality or field accuracy follows.

## ADR · Private successor

Keep SQLite authoritative and Chroma disposable. Maintain typed LangGraph investigation state, bounded evidence rounds and no external action path. Use the existing Groq adapter with an explicit reviewed LLM_MODEL, SDK retry count zero and shared request and token limits. The [Groq catalog](https://console.groq.com/docs/models) and [limits](https://console.groq.com/docs/rate-limits) list openai/gpt-oss-20b, but [terms](https://groq.com/terms-of-use), model permission, actual entitlement and egress must be reviewed per account. No default, automatic fallback provider or Gemini activation. The [multilingual E5 small](https://huggingface.co/intfloat/multilingual-e5-small) MIT model, revision 614241f622f53c4eeff9890bdc4f31cfecc418b3, uses pinned ONNX and tokenizer hashes in embeddings/config.py, 135429554 bytes combined. Existing validation checks dimensions, finite output and normalization on CPU. No startup download. Check upstream file and training data rights separately before acquiring. See [policy and candidate review](AI_SECURITY.md).
