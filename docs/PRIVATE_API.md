# Private API and configuration

Use one worker on 127.0.0.1 port 8000. Health is GET /health. Readiness is GET /ready and includes data-directory access and incident read compatibility. An empty store may be ready. Check each optional service separately. The application version is exposed at GET /. Send a private X-API-Key header for every route below, relative to /api/v1. Never include a key in a URL.

| Method and path | Access and effect |
|---|---|
| GET /measurements, /anomalies | Viewer or operator. Recent validated readings and prototype flags |
| GET /incidents and /incidents/{id} | Viewer or operator. List and incident detail |
| GET /investigations and /investigations/{uuid} | Viewer or operator. Persisted investigation history |
| GET /metrics, /evaluations, /dashboard/summary | Viewer or operator. Development audit and evaluation summaries |
| GET /workspace/history | Viewer or operator. Up to 3,000 merged readings and cache diagnostics. Use ?kind=advisories for 50 recent review records |
| GET /workspace/requests, /workspace/traces | Viewer or operator. Bounded process traffic and projected audit events |
| GET /workspace/reviews/{id} | Viewer or operator. Incident events by default. Use ?subject=advisory for a run |
| POST /anomalies/analyze | Operator. Deterministic assessment |
| POST /investigations | Operator. Enabled offline workflow. Check decision and history_status |
| POST /workspace/advisory/{profile} | Operator. Server-selected mcp or separately authorized groq. Inspect review, correlation_id and retrieved_references |
| POST /workspace/refresh | Operator. Validate and atomically import local cache |
| POST /workspace/reviews/{id}/{stage} | Operator. Use reviewed then acknowledged. Use the same subject query as the read route |

For analysis, investigation and advisory requests send a JSON object containing only value, a finite nonnegative number, and measured_at, an ISO 8601 timestamp with timezone. The input describes PM2.5 in µg/m³. Supply an approved observation only. Human review and refresh require no body. Check the returned HTTP request ID. The 16 KiB body limit applies before validation. Single-process rate windows are 60 seconds with 120 general requests per client, five investigations including advisories, ten other workspace commands and 20 analyses. Denied attempts may count. A single active investigation can also cause 429.

## Local defaults

The start supervisor creates missing private credentials on first use and reuses an existing directory. API children receive CITYMIND_API_VIEWER_KEY and CITYMIND_API_OPERATOR_KEY. Dashboard children receive the viewer key and CITYMIND_WORKSPACE_PASSWORD. The dashboard authenticates in local mode. Launcher children use a restricted environment, disabled dotenv, loopback and no usage reporting. API investigations are enabled and CITYMIND_API_ADVISORY_PROFILE is mcp. The default paths are data/ for SQLite and audit files, data/raw for local input and chroma/ for the derived index. Use default paths for this runbook.

The split launcher can inherit shell settings. Use a clean trusted terminal. Keep LLM_ENABLED, CITYMIND_ALLOW_LIVE_ADVISORY and CITYMIND_ALLOW_ADVISORY_TOOLS unset. Never inject provider tokens into a viewer. The optional Groq adapter additionally needs an authorized profile, model, key, local verified ONNX files, rights and separate egress authorization. The demo receives no API credentials.

## Troubleshooting

- 401 or 403 indicates missing credentials, insufficient authority or an unavailable profile. Check the private key files and selected service. Never print secrets.
- 409 indicates a conflict or out-of-order review. Reload history and reconcile the earlier transaction. 413 or 422 requires corrected input.
- For 429 wait at least the indicated interval and check saved work. For a timeout do not assume failure. Compare workflow and request IDs.
- For 503 check readiness, storage permissions, conflicting rows and index integrity. Stop writers and rehearse recovery on copies. Never repair by deleting the only store.
- For a port conflict stop only a known process you own or retain the existing service. If a viewer loses connectivity, restore the backend then use Retry connection.

## Successor read-only additions

The same authenticated Viewer and Operator boundary applies. GET /api/v1/workspace/history?kind=cities returns reviewed archive stations or an empty list when no pin is configured. The advisories variant includes configured submission profiles and optional saved execution counters. Selection does not authorize submission. GET /api/v1/workspace/requests?detail=advisory reports bounded process stages, rule outcomes, measured memory, on-demand synthetic evaluation and historical snapshot metadata. No extra credential or live mutation route is exposed.
