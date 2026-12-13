# Private live activation

The ordinary launchers perform no provider calls. Backend readiness checks the local application. Viewer access permits reads. Startup can verify local retrieval and NeMo without an environmental sample or a hosted model. A successful import establishes a past acquisition only. Check the last hour ending, last worker attempt, freshness and missing hours separately.

## Before live use

Require explicit Owner consent for each selected scope, including the account, source rights, permitted network destination and data disclosure. Check billing and remaining quota in the provider account immediately before use. Stop if eligibility is uncertain. No paid plan, plan changes, Gemini, external evaluation, external telemetry or automatic scheduling. Public documentation cannot verify an individual subscription.

Use the trusted checkout and a private terminal without recording, tracing or shared access. Keep keys out of messages, command arguments, configuration files and logs. Retrieve the credential directly from the authorized account or its secret manager. The helper uses a hidden terminal read, refuses redirected stdin, and passes only the selected provider credential into a clean child environment. The flag records a local decision to proceed. It cannot verify billing. Anyone with access to the same operating system account can potentially inspect this process. Do not share that account.

Stop writers first. If data contains databases, back up the quiescent set with `scripts/sqlite_copy.py data NEW_PRIVATE_DIRECTORY` and check a separate restore. With no databases, record the empty baseline. Protect authorized raw archives separately. Keep the existing audit and recovery evidence. Use the private runtime from the project root.

```bash
cd /home/codespace/citymind-p04-successor
P="$PWD/.local-reports/final/runtime/bin/python"
umask 077
```

## Initial İzmir snapshot

Use the [OpenAQ account](https://explore.openaq.org/) and approved station records. Verify station 2946, its exact WGS84 coordinates, the actual instrument and provider, sensor 2078778, hourly PM2.5 in µg/m³, applicable license ID and validity, retention, private display and attribution rights. Stop if the approved license needs additional notices or restrictions that the application cannot satisfy. Honor the [terms](https://docs.openaq.org/about/terms) and [key limits](https://docs.openaq.org/using-the-api/rate-limits). The registered user controls the key. Do not scrape station pages or transfer credentials.

Only after approval run this once. Supply the verified provider ID, license ID, latitude and longitude as numbers. Enter OPENAQ_API_KEY only at the hidden terminal read.

```bash
"$P" -B scripts/provider_session.py initial --owner-approved-free
```

One foreground acquisition ends at the last full UTC hour. It allows one location GET and up to four pages of [original measurements](https://docs.openaq.org/resources/measurements), 50 per page. Each request has a 12-second deadline including at most two eligible retries. The local process caps attempts at ten per minute. A 429 stops the cycle. Unsupported coverage, flags, membership, conflicting values, pagination or license details stop admission. Never infer complete coverage from an empty field. Treat missing hours as gaps.

Reload Air Quality. Reconcile validated and inserted counts, watermark, provider, license and timestamps against the approved response. Reopen after restart. An eligible overlap must retain the original value and provenance. If a cycle fails, reconcile its attempt and any committed state before separately authorizing recovery. Never erase attempt records to retry. Local cache import is a different command. It never authenticates the source.

## Time-limited refresh

Only after acceptance of the initial snapshot and a separate quota decision, run one foreground worker with the same pins. Wait at least one hour after the last attempt. The example authorizes up to four cycles. Use a smaller approved count when applicable. Each cycle repeats the same ceilings, with a two-hour overlap inside the 24-hour bound. Ctrl+C stops future cycles. Reconcile an interrupted cycle. No cron or automatic restart.

```bash
"$P" -B scripts/provider_session.py refresh --cycles 4 --owner-approved-free
```

## City comparison

Use only the [separate pinned archive contract](data_sources.md#p09-comparison-contract). No municipal polling is enabled. Verify the approved digest independently. For a reviewed archive set CITYMIND_APPROVED_CITY_ARCHIVE_SHA256 to the approved hexadecimal SHA-256 digest in T3 before the ordinary supervised startup. Unset the pin and restart to disable. Never promote Demo files. Check each station's location, source, permission, coverage and shared UTC hours. Zero overlap prevents comparison.

## Groq

Review [model rights](https://console.groq.com/docs/model/openai/gpt-oss-120b), [organization limits](https://console.groq.com/docs/rate-limits), [billing](https://console.groq.com/docs/billing-faqs) and [data controls](https://console.groq.com/docs/your-data). Require the approved free organization, model access and no paid fallback. The hidden terminal prompt is for GROQ_API_KEY. Each scope allows one request to the chat completions endpoint, 256 output tokens, 15 seconds and zero retries. The conservative reservation includes UTF-8 prompt bytes, 128 framing units and output, capped at 6,000. No tool request or model selection.

After smoke authorization run the following command once. The request uses only a synthetic question, a synthetic reference and fixed instructions. Check the returned model, synthetic marker and positive token count. A missing or malformed response, wrong disposition or unsupported citation fails verification.

```bash
"$P" -B scripts/provider_session.py smoke --owner-approved-free
```

For separate approved disclosure only, stop the ordinary T3 launcher and wait at least 61 seconds after smoke. Within one hour start this temporary replacement in T3 with the same credential. The authenticated operator must still select an eligible snapshot and confirm the Groq investigation.

```bash
"$P" -B scripts/provider_session.py advisory --owner-approved-free
```

The service checks the local smoke receipt, MCP quality, source provenance and complete fresh window before sending one reading, its time, fixed station and sensor IDs, window length, trend, severity, freshness, lack of independent confirmation and one curated policy with references. It withholds previous receipts, local audit, operator data and raw archives. Check the two citations, model disposition, separate deterministic decision, counters and human review. Review precedes acknowledgment. No alert or publication is authorized. On any failure reconcile history and provider usage. Never resubmit automatically.

The one-hour credential-bound receipt and single-use marker live in ~/.citymind-local as groq-smoke-v1 and groq-advisory-v1. Keep them private and intact even on timeout. A failure can consume the allowance. Stop the temporary launcher and restart with the ordinary T3 command. Revoke compromised credentials at the provider. Local rollback cannot undo a transmission or charge. Restore databases into a new private checkout and reconcile newer records before any cutover.

## İzmir retrospective category selection

**Blocked while `APPROVAL_SHA256` is unset.** This separate CLI uses Groq-assisted category selection. Local code renders the scientific text, figures, references and limitations. LangGraph runs only in the offline mock. The dashboard cannot initiate this request.

### Before reserving an attempt

1. Use a clean, trusted, independently reviewed revision. Confirm that applicable source licensing, provider terms and recipient processing rules permit this exact disclosure and local retention. Owner decisions cannot expand those rights. Stop on uncertainty. The existing private terms record alone is insufficient.
2. Require a separate, current Owner decision covering transmission, recipient processing and inference for the named free Groq organization and pinned model, the stale CAMS retrospective exception, and local category and metadata retention. Review the exact instruction and evidence fields against the code. Require a private regular file at `~/.citymind-local/groq-retrospective-approval.md` owned by the operator, mode 0600, one link, 1–16,384 bytes. Pin its SHA-256 only in a separately reviewed revision. Check the decision window manually. The digest check verifies bytes only.
3. Check account, quota, retention, data controls and no paid fallback on the day of use. Verify the private runtime and the baseline at `~/.citymind-local/reports/p12-4/izmir_analysis.json` against `BASELINE_SHA256`. The CLI revalidates the original archive, manifest and SQLite snapshot and compares the recomputed analysis before reservation. Only the fixed instruction and bounded summary are model inputs. The citation rail checks a local reference. The provider cannot supply citations.
4. Check the private root for existing markers and reports before planning a new sequence. Stop and reconcile any previous attempt. Agree on ordering first. An existing `groq-advisory-v1` blocks retrospective verification. The retrospective leaves the smoke receipt available within its validity window. It grants no permission for another scope. Never run these workflows concurrently.

### Separately authorized sequence

Use the project root, private runtime and umask above. Only after separate authorization for each step, run the synthetic smoke command above once. Check its result. Wait at least 61 seconds and complete retrospective verification before one hour elapses from smoke. Use the same key at the hidden prompt. Do not start the advisory launcher for this task.

```bash
"$P" -B scripts/provider_session.py retrospective --owner-approved-free
```

One retrospective request is allowed with zero retries, a 15-second provider timeout, 30-second workflow budget, 6,000 total tokens and 256 completion tokens. Hidden reasoning may exhaust the completion allowance despite the short category response. A successful smoke cannot guarantee completion.

### Reconciliation and private handling

The CLI exclusively creates `~/.citymind-local/groq-retrospective-v1` (0600) and syncs the file and directory before provider access. Its model, request preparation UTC time and prompt SHA-256 identify the attempt. The marker alone cannot prove dispatch, billing or completion. Even an empty or incomplete marker requires reconciliation.

On failure stop. Preserve the marker, any staging remnants and receipts privately. Never delete or reset a marker to retry. Check provider usage for the organization, model and time window even if local validation or PDF publication failed. Resolve discrepancies with the Owner. A new attempt requires a new decision and reviewed authorization procedure. Do not infer success from a missing report or zero local usage.

On success check `calls=1 retries=0` and positive tokens. Verify `~/.citymind-local/groq-retrospective-report-v1/` is 0700 and `receipt.json` and `izmir_groq.pdf` are 0600. Compare the receipt mode, model, UTC time and prompt digest with the run and marker. Check the response digest format and reconcile token usage with the console. Parse the PDF strictly offline, verify live Groq and human-review labels on every page, absence of mock or simulated labels, attribution, rights notice and deterministic statistics. Keep all records private and outside Git. No publication, redistribution, upload or operational use.
