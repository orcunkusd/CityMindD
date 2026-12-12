# Investigation architecture and governance

## Authority and state

Operators submit one timezone-aware PM2.5 concentration. The API validates the JSON body, role, rate and single execution slot. The workspace compares timestamp and value with the bounded local archive before running an advisory. A match means agreement with a local record only. Operator input never becomes a station reading. A conflict fails before any provider call. An input outside this snapshot is operator supplied.

LangGraph carries typed CityMindState. Default runtime limits are 10 agent steps, 15 tool calls, five model calls, 16,000 tokens, two retries, three consecutive failures, ten seconds per tool and 60 seconds per workflow. Trusted deployment settings may tighten limits. Budget checks are cooperative. A blocked native call requires process supervision. A client timeout is ambiguous. Check history and trace IDs before resubmitting.

- Offline processing handles freshness, deterministic anomaly assessment, evidence collection and stopping. A modeled weather observation cannot independently confirm a pollution source. Inspect attempted sources, evidence identifiers and gaps in Investigations. Inconclusive cases enter investigation history. Completed incident analysis uses SQLite and derived Chroma numeric features.
- The MCP profile starts a local stdio client, requests a quality assessment, validates its time against the input and uses deterministic anomaly logic. The graph action node constructs a report only. Unavailable quality yields insufficient evidence. No arbitrary command, URL or model-selected executable is accepted.
- The Groq branch requires both explicit server permission and enabled LLM configuration. It uses the pinned local ONNX adapter, semantic Chroma search and guarded LangGraph replanning. The RAG builder verifies knowledge integrity or incident identity against SQLite, deduplicates results and limits context to five documents. Documents and generated text are untrusted. Keep tool access off absent a separate review. Tools remain subject to registry, argument, budget and execution checks. The provider cannot dispatch an action. External use is outside this private release.

## Evidence and operator decision

The API records a typed, append-only advisory summary with a unique workflow ID and HTTP request ID. Numeric neighbors provide at most three candidate incident IDs. Require matching SQLite value, decision, severity and freshness. Ignore vector documents. Distances reflect numerical similarity, never cause. A stale input supports historical review only. For a fresh high or review reading request human review. Otherwise continue monitoring. Missing corroboration or incomplete model output cannot yield a model-based finding. Model prose never enters the summary. Semantic references show retrieval, not proof of attribution.

The operator examines the sample, trace and references, checks for conflicts and records reviewed then acknowledged. The two events use separate request IDs and a content fingerprint under an advisory-specific namespace. Neither event changes the measurement or dispatches an alert. The shared operator role supplies no individual identity or four-eyes assurance. Escalate discrepancies outside the system under approved procedures. A failed advisory write yields an error. Inspect HTTP and graph traces before deciding whether to repeat a command. No exactly-once guarantee spans SQLite, the vector index and remote inference.

## Evaluation and threats

Test actual local HTTP, MCP and temporary vector storage against controlled samples. Verify denied roles, disabled providers, exhaustion, distinct review domains and persisted history after restart. Exercise duplicates, contradictory values, forged neighbors, damaged trace IDs, missing citations, untrusted instructions, quota and expiry on fixtures. Compare benchmark bytes and identities with the pinned private inventory. Evaluate provider doubles separately from any future authorized live run. Synthetic scores are reproducibility checks, never field accuracy.

The trusted boundary is a single private Codespace account. Another process with account access could read keys, replace stores or alter receipts. Use only a trusted checkout, package environment and private storage. Reject unsafe embedded configurations and rebuild a suspect vector directory from reviewed SQLite evidence into a fresh path. Keep historical material offline. No network, license, time semantics or production assurance follows from fixture success.
