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
