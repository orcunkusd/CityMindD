# CityMind private workspace

## Release notes

The successor adds a shared eight-page interface, a deterministic city scenario, archive imports, review receipts, operator submissions, optional advisory profiles, and separate API and development metrics. This is a local engineering build. Keep all ports private. Existing locked builds, manifests and qualification rules remain in force.

## Start and stop

Prefer the supervised start in [README](../README.md). It starts an offline API with local MCP enabled, waits for readiness, starts Streamlit and monitors both child processes. If either exits the launcher stops the other. Stop with Ctrl+C and confirm shutdown before backup. The following split commands are for diagnosis in a clean environment. Use the repository root and existing interpreter in each terminal.

```bash
cd /home/codespace/citymind-p04-successor
P=/workspaces/CityMind/.venv-multiprovider/bin/python
test -x "$P"
```

The existing credentials in the owner's private ~/.citymind-local directory are reused. Only in a fresh home without that directory, initialize once with `"$P" -B scripts/workspace.py init`. Never replace or share those files. In terminal one start the API with local MCP enabled for authenticated operator requests.

```bash
CITYMIND_API_ADVISORY_PROFILE=mcp "$P" -B scripts/workspace.py api
```

In terminal two start the private dashboard.

```bash
"$P" -B scripts/workspace.py dashboard
```

Open private forwarded port 8501. Use the existing workspace password for viewer access. An operator must provide the separate operator key and confirm each command in its form. The API binds to 127.0.0.1 port 8000. Protect both forwarded ports. Never expose the dashboard to anonymous users.

For the populated demonstration run the following command separately. Port 8503 requires no API or login. Keep it private. Select the scenario city in the sidebar. Quota simulations under Multi-City are temporary and separate from the historical scenario.

```bash
"$P" -B scripts/workspace.py demo
```

Use Ctrl+C in each foreground terminal, first any scheduled importer, then the dashboards and finally the API. Wait for shutdown before copying stores. No daemon is installed.

## Authorized local import and investigation

Use only approved, authentic historical OpenAQ files with local storage rights. Authorization and provenance review must precede placement in data/raw. The read path includes raw files even before persistence. The operator import takes no URL, path, arbitrary file or provider credentials. It runs once by default. The optional second command runs up to 24 hourly local scans. Choose one.

```bash
"$P" -B scripts/workspace.py ingest
"$P" -B scripts/workspace.py ingest --cycles 24
```

Only files named openaq_pm25_*.json are candidates. The legacy envelope declares source OpenAQ, station_id 2946, sensor_id 2078778, pollutant pm25 and unit µg/m³. Each data.results entry contains a finite nonnegative value and period.datetimeTo.utc with offset. Optional parameter metadata must agree. The newest 30 lexical names are scanned, up to 2 MiB per file, 100 rows per file and 5,000 directory entries. Air Quality shows diagnostics. Invalid samples are excluded. Conflicting valid values at one instant abort the import. Replays are idempotent. Local metadata cannot authenticate a provider. No live fetch is authorized by these commands.

To submit the latest actual local reading through the viewer-protected API and operator client, run the following block after import. It stops before submission if no reading exists. Use PROFILE=mcp instead of offline for a separately enabled local MCP advisory.

```bash
PROFILE=offline
"$P" -B - "$PROFILE" <<'PY'
from pathlib import Path
import httpx, subprocess, sys
key = (Path.home()/".citymind-local/CITYMIND_API_VIEWER_KEY").read_text().strip()
with httpx.Client(trust_env=False, timeout=15) as client:
    r = client.get("http://127.0.0.1:8000/api/v1/measurements?limit=1", headers={"X-API-Key": key})
    r.raise_for_status()
    rows = r.json()["measurements"]
if not rows:
    raise SystemExit("No approved local reading available")
subprocess.run([sys.executable, "-B", "scripts/workspace.py", "investigate", "--profile", sys.argv[1],
                "--value", str(rows[0]["value"]), "--measured-at", rows[0]["measured_at"]], check=True)
PY
```

The submitted reading is treated as user input. An insufficient-evidence stop with saved history is a valid result. Inspect the Evidence Explorer for independent measurement gaps. Check history after a timeout before resubmitting. Acknowledging an incident never authorizes an alert. The separate trusted human console remains available for existing proposals through `PYTHONPATH=src "$P" -B -m citymind.actions.cli show "$PROPOSAL_ID"`. No external action is enabled here.

## Data and method

The legacy operational feed covers one PM2.5 station. Freshness uses the past 24 hours. Future observations are stale. Review above 15 and high above 35 µg/m³ are prototype flags only. The 24-hour, 7-day and 30-day windows end at the selected UTC date or the latest sample. The demo has two synthetic stations per city and 720 hourly slots per pollutant, ending at 2026-01-31 00:00 UTC. Its 24-hour means require exactly one reading per hourly slot. No approved regulatory AQI breakpoint table or compatible averaging metadata is present. No AQI is issued. CSV export is synthetic only.

İzmir municipal data supports PM10 and SO2 with daily date semantics. Vienna and Barcelona have offline parsers and unresolved temporal or licensing checks. The provider catalog describes parsing capabilities. It confers no rights to poll, store, activate, compare regulatory risk or redistribute. Do not copy demonstration fixtures to the operational directory. Real station coordinates are absent from the legacy contract.

## Architecture and decisions

1. FastAPI owns authentication, admission limits and command execution. Streamlit reuses one viewer connection per render. Loopback-only commands use a separate short-lived client. The synthetic entry point supplies an in-memory implementation of the same view methods.
2. SQLite stores remain separate to preserve existing schemas and paired idempotency rules. The additive workspace.db contains UTC observations for the fixed sensor and ordered review events bound to an incident fingerprint. A writer obtains an immediate transaction. Review events contain request IDs, not personal identities. This shared-key build has no individual attribution or tamper-proof ledger.
3. The existing offline investigation endpoint owns bounded LangGraph and safe-stop history. The advisory endpoint shares the single execution slot. MCP uses local stdio. Groq requires server profile selection, live advisory authorization, enabled LLM configuration, credentials, verified ONNX files, approved egress and appropriate data rights. Optional tools require separate permission. Model output has no action authority. Retrieval receipts project only identifiers, references, distance and source type from admitted context. Advisory summaries and their separate review receipts persist in workspace.db. Raw model prose is excluded. Reload to see the next stage. Audit and safe-stop history have different retention.
4. SQLite remains authoritative. Numeric and semantic Chroma collections are derived separately. Rebuild into a fresh path to isolate interrupted work. No automatic migration or cutover.
5. The last 512 HTTP events are process-local. Historical audit and evaluation summaries can contain tests. The audit timeline shows up to 512 allowlisted events. Event timestamps and correlation IDs support investigation without exposing raw prompts.

## Threat model and deployment checks

Protect credentials, historical data, prompts, evidence, approvals and audit files. Keep the checkout, home, forwarded ports, local files and operators trusted. Prevent untrusted writers from accessing the cache or SQLite directories. Authentication, path restrictions, strict payload sizes, rate limits, output filtering, bounded execution, semantic integrity checks and disabled actions reduce exposure. Viewer credentials cannot authorize commands. Untrusted model advice, shared credentials, filesystem races, poisoned local metadata, stale data and sensitive operational telemetry remain risks. The API role alone cannot establish source authenticity. Guard private forwarding and use a single API process for process-local limits.

Before any deployment require current source and artifact verification, reviewed configuration, data permissions, backup restoration, fresh dependency and image scans, locked regression, qualification, hosted evidence, independent review and owner acceptance. No deployment command is authorized. Run `bash scripts/private_check.sh` for offline host verification with existing bubblewrap permissions. This does not qualify an image.

## Backup, restore and rollback

Stop writers and verify paths first. For default databases only, copy to a new private location, then restore to a separate fresh directory. The script checks source integrity, copy integrity and foreign keys. Keep the paired stores together. The example uses temporary storage for a rehearsal. It is not durable disaster recovery.

```bash
umask 077
D=$(mktemp -d /tmp/citymind-recovery.XXXXXXXX)
"$P" -B scripts/sqlite_copy.py data "$D/backup"
"$P" -B scripts/sqlite_copy.py "$D/backup" "$D/restored"
PYTHONPATH=src "$P" -B scripts/rebuild_memory.py "$D/restored/citymind_incidents.db" "$D/index"
```

Skip the index step if no incident database exists. Use a fresh target and add --semantic only when approved local model files are available. Never reuse a partially built directory. Compare counts and representative records before any separate cutover. Retain the original directories for rollback. Revert configuration to the original paths with writers stopped if validation fails. Custom database locations, raw data, audit logs, model assets and credentials need separate protected retention. The database script does not copy them. No automatic replacement is performed.

## Successor sessions and recovery

Press Enter to sign in. The shared local Viewer session expires after fifteen minutes without a full interaction or one hour overall. Sign out before leaving the workspace. The operator key remains separate and single-command. A review records an action under a shared role. It does not establish a personal identity. Under a trusted identity proxy sign out at that provider. See [the successor UAT](SUCCESSOR_UAT.md) for dashboard checks and [incident recovery](PRODUCTION_SUCCESSOR.md) for snapshot tables, credential containment and rollback. Existing default launchers do not poll a provider or enable Groq.
