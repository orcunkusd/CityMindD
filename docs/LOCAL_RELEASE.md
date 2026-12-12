# CityMind v1.0.0 candidate engineering notes

See the [current operating instructions](local-product.md) for archive, demo and advisory commands.

## Runtime boundaries

The private launcher runs a modular Python application in two processes. Streamlit uses allowlisted FastAPI endpoints. Operators can submit a separate key in a confirmed local form. The API checks separate viewer and operator credentials. The dashboard receives only the viewer key and its own workspace password from the launcher. Keep the environment free of unrelated secrets. Local users with access to the process account are trusted. A password in a Streamlit widget travels over the session connection. Use only a private authenticated Codespaces tunnel or loopback. Do not expose the port publicly. Sign out by clearing the password and closing the session. Rotate all three credentials by retiring the private directory securely while stopped and initializing a new one.

Neither Host headers nor a local API URL authenticate a browser. The local login requires a random password and an allowed bind. Container mode also requires explicit opt-in, the internal API service URL and a loopback host port. Compose operators must supply a separate random alphanumeric CITYMIND_WORKSPACE_PASSWORD of 32 to 128 characters. Never reuse either API key. Proxy header mode assumes a trusted identity proxy that strips incoming identity headers and blocks direct access. Do not enable it in Codespaces. API rate limiting is process-local. A private tunnel and high-entropy credentials are essential. Health and readiness are separate from protected data access. Readiness covers the incident store, not every optional provider.

The local HTTP investigation route passes operator-supplied PM2.5 through monitoring, coordinator, bounded evidence collection and replanning. The dashboard shows saved investigation history, attempted sources, evidence and gaps. An outcome without sufficient independent evidence stays insufficient. Only eligible outcomes have history records. The dashboard is not an actuator. Consequential actions stay disabled. Multi-city shows catalog capabilities. Manual activation and quota simulation belong only to the isolated demo. No live city polling is authorized.

## Decisions and threat model

* Retain separate SQLite incident, investigation and workspace stores. The existing pairing and idempotency protocol has crash tests. Consolidation would require a compatibility migration, exact recovery of existing receipts, interruption tests and verified rollback. There is no measured benefit sufficient to justify that risk here.
* SQLite remains authoritative. Local Chroma uses the embedded client and explicit embedding configuration. Never load arbitrary remote models or trust an imported vector directory. Rebuild derived indexes only from reviewed data with the pinned provider. No automatic migration or reset.
* Keep the viewer client scoped to the session. No shared response cache or process-global credentials. No additional observability infrastructure. Treat provider output as untrusted and expose only constrained outcome fields on the CLI.
* Credentials, tools, bad timestamps, stale readings, malformed records, database corruption, provider outages and limited disk can change the outcome. Fail closed on authentication and readiness. Treat data absence as unknown. Do not treat cached pollution readings as current alerts.
* No formal gate changes. On Codespaces the prospective lower-peak build design uses sequential API and dashboard jobs, read-only verified depot mounts, independent image receipts and measured peak bytes on the actual backing store. This still requires the 8 GiB start gate, 3 GiB continuous reserve and 8 GiB staging limit. Any alternative threshold requires separate Owner approval and evidence of equivalent safety. No pruning or daemon relocation.

## Recovery

Stop all writers first. For default local paths, run the following in a private directory context from the repository. Use new destinations with sufficient space. Custom database paths require a separate inventory. Check the printed filenames against all expected stores and preserve hashes independently.

    python scripts/sqlite_copy.py data "$HOME/citymind-backup-01"
    python scripts/sqlite_copy.py "$HOME/citymind-backup-01" "$HOME/citymind-recovered-01"

This copies top-level .db files only. It checks SQLite integrity and foreign keys. A partial failure invalidates the entire destination. Do not use partial sets. Protect raw data, audit logs, credentials and vector indexes separately. Never replace originals. Verify counts, identities, pair receipts and application reads against the recovered set in isolation before switching both database paths together. Roll back by stopping writers and restoring the original path configuration. The automated test covers small quiescent databases only.

## Candidate changes and limitations

Local launcher, independent dashboard login, backend readiness, offline operator path, optional advisory CLI, SQLite copy utility and structural inventory. No release tag or production approval. The optional CLI uses PYTHONPATH=src and requires the same Python environment as the API.

    PYTHONPATH=src python scripts/agent_run.py mcp --value 95 --measured-at 2026-01-01T12:00:00Z

The example is a historical synthetic input for a disposable test checkout. MCP runs a local stdio quality tool. The separate groq profile requires explicit Owner permission to send approved data, CITYMIND_ALLOW_LIVE_ADVISORY=true, LLM_ENABLED=true, LLM_MODEL, GROQ_API_KEY and locally verified ONNX files. Never pass secrets as CLI arguments. Advisory tool selection requires the additional CITYMIND_ALLOW_ADVISORY_TOOLS=true flag and separate permission for any network activity. Run with tools disabled unless authorized. The optional graph can persist local memory. Its results are separate from HTTP investigation history. No live calls, model acquisition or billing are part of startup.
