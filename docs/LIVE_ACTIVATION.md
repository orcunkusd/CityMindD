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

For the original operational advisory scope only, run the following command once after smoke authorization. Never rerun it for the spent İzmir smoke. The request uses only a synthetic question, a synthetic reference and fixed instructions. Check the returned model, synthetic marker and positive token count. A missing or malformed response, wrong disposition or unsupported citation fails verification.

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

Use this separate CLI from a clean, reviewed `successor/p07-p11` checkout descended from `c3f64b27e2d56587a1f198834fd49fea7566cadf`. Use the private runtime and terminal above, outside Demo. The dashboard remains offline for this workflow. Groq selects two categories for human review. CITYMIND renders the report locally.

Check licensing, recipient processing rights, applicable terms, single free developer organization, Global ZDR, model access, quota and no paid fallback on the day of use. Stop on uncertainty. Owner consent cannot extend source rights. Inspect private markers first. A prior `groq-advisory-v1` blocks verification. Never run scopes concurrently or reuse a receipt for another purpose.

### 1. Confirm scope locally

Preserve the spent empty `groq-smoke-v1` and the original `groq-retrospective-authorization-v1.json` in place. Reconcile the original incident with the Owner and provider usage before proceeding. After the recovery implementation is reviewed and committed, obtain fresh scope consent for that clean revision. Enter the same key at all three hidden prompts. This first command validates local evidence and asks you to type the displayed revision-specific confirmation. It makes no provider request.

```bash
"$P" -B scripts/provider_session.py authorize-retrospective --owner-approved-free
```

Confirm only the reviewed 710-byte projection and 391-byte instruction for one stale modeled retrospective. Use is limited to private, non-commercial research and education. No sharing, publication, upload, portfolio or job use. The private 0600 record `~/.citymind-local/groq-retrospective-authorization-v2.json` expires after two hours or at UTC midnight, whichever comes first. It cannot be overwritten. Stop for review on any existing v2 record or revision mismatch. No v1 authorization is accepted. Never move or remove an attempt marker.

HMAC-SHA-256 binds exact record bytes to the key, evidence, messages and implementation. Anyone controlling the account and key can reproduce it. This local control cannot prove identity, independent approval, account settings or code review. No signed document or per-decision commit is required.

### 2. Obtain explicit Owner permission for one synthetic recovery

Never infer permission from the first attempt or the retrospective scope record. Only after separate authorization, confirm the displayed revision, the reconciled v1 attempt and the free account controls. Type `RECOVER V2 ONCE` when prompted by this command.

```bash
"$P" -B scripts/provider_session.py smoke-recovery --owner-approved-free
```

This one synthetic request uses fixed low reasoning effort. Its exclusive marker `groq-smoke-recovery-v2` under `~/.citymind-local` is permanent. A successful `.receipt` binds v2, model, effort, key, revision, marker identity and timestamp. Only this receipt is eligible for the retrospective. No fallback to v1.

On any failure stop and reconcile with the Owner. Preserve the marker, any `.receipt.pending`, sanitized `.failure.json` and terminal code. Neither a diagnostic nor an HTTP 200 proves success. Check model, positive token usage and the console before considering the next step. Do not retry, reset or promote a pending receipt.

### 3. Obtain separate retrospective authorization

Only with explicit execution permission, a valid local record and the same key, wait at least 61 seconds after smoke and complete verification before one hour elapses. Run once.

```bash
"$P" -B scripts/provider_session.py retrospective --owner-approved-free
```

Each operation allows one call, zero retries, 256 completion tokens and a 15-second provider timeout. The retrospective has a 30-second workflow and 6,000-token budget. Hidden reasoning can exhaust the cap. The citation rail checks a local reference.

### Reconciliation and retention

Reservation spends the attempt. The durable 0600 `~/.citymind-local/groq-retrospective-v1` records model, UTC preparation time and prompt digest. Even a partial marker requires reconciliation. On failure stop, preserve markers, receipts and staging remnants privately and compare organization, time, model and usage with the console. Never reset or retry. A new attempt requires a new decision and reviewed procedure.

On success check one call, zero retries and positive tokens against console usage. Verify private `~/.citymind-local/groq-retrospective-report-v1/` (0700), `receipt.json` and `izmir_groq.pdf` (0600). Match mode, model, time and prompt digest to the run and marker. Check response digest format, parse the PDF strictly offline and verify live and human-review labels, attribution, rights notice and deterministic statistics. Remove the PDF, receipt and any report copies after 90 days from creation. The custodian manages deletion. Preserve replay markers beyond this period.
