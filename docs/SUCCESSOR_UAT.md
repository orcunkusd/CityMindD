# Owner review · successor

Use the [private start commands](../README.md) in separate terminals. Keep 8000 local and forward 8501 and 8503 privately. Never place operator keys or passwords in URLs, screenshots or shell history. Sessions use shared credentials. Close with Ctrl+C and confirm shutdown.

## Functional matrix

Each row has private Streamlit AppTest coverage for Demo and the empty and fixture-populated API. Tests create disposable homes, SQLite files and local MCP children. They do not operate on a real archive. All rows still require browser review and Owner acceptance. An absence of data is never evidence of safe air.

| Page | Demo exercise | Operational exercise |
|---|---|---|
| Overview | Choose Barcelona and a station. Compare peak and latest, open readings | Check readiness, archive identity, sample age and empty-state guidance |
| Air Quality | Change pollutant, window and date. Inspect chart table and synthetic export | Verify UTC, source, limitations and quality. Only after rights and backup, confirm an operator import twice and check replay adds zero |
| Anomalies | Apply severity, open a matching incident or investigation | Inspect the primary PM2.5 station and prototype flags. Verify no published alert |
| Incidents | Search the ID and inspect related evidence | Inspect an existing incident. Require separate confirmation for each approved review stage |
| Investigations | Check simulated evidence gaps | Select an approved reading. Confirm local MCP. Inspect elapsed time, model status, references and timeline. Verify review precedes acknowledgment. Reload after restart |
| Observability | Check simulated telemetry label | Compare process timings and filtered trace IDs, inspect AI Security and Evaluation. Separate historical test audit from live process |
| Multi-City | Compare two cities, filter stations by bounds, change period and run activation exercise | Inspect missing sources. Only with a reviewed pin compare matching hourly series. Treat coordinates as station points, no external map tiles |
| AI Engineering Lab | Switch corpora and metrics, inspect all five tabs, verify historical labeling and both downloads | Compare the same snapshot with Demo, inspect decision records and the production hold, verify no operator prompt |

Do not create records for screenshots. Use disposable isolated test storage for fixture workflows. Real operator mutations require Owner-authorized records and actions. Local MCP server execution was tested. The Lab contains historical local ONNX, NeMo and PyRIT results. Groq and verified field data remain unavailable. Production and personal attribution are outside this review.

## Verification

```bash
cd /home/codespace/citymind-p04-successor
P=/workspaces/CityMind/.venv-multiprovider/bin/python
bash scripts/check_successor.sh
bash scripts/private_check.sh
PYTHONPATH=src "$P" -B -m citymind.evaluation.policy_cases
```

Both wrappers require bubblewrap and isolated loopback. Preserve failed attempts. Do not retry without isolation. The synthetic policy benchmark runs independently of the 46 original cases. See [guardrail methodology](AI_SECURITY.md).

Use a distinct approved Chromium and Playwright environment with loopback-only networking, working browser sandbox, Python application dependencies and no real credentials. Run python -B scripts/browser_acceptance.py in that environment. It uses disposable workspaces and fresh contexts at device scale one. Verify each screenshot and measurements.json manually. Include the five Lab panels, both export formats and the graph alternative.

For **each** mode at 1366×768, 1440×900, 1920×1080, 768×1024 and 390×844, reset zoom to 100%, open all eight destinations by keyboard, exercise sidebar collapse, and inspect focus, title and KPI visibility, horizontal overflow, clipped labels, table scrolling, chart alternatives and contrast. Record pass or failure per item against [the 90-point target](SUCCESSOR.md). CSS palette tests cover selected static pairs only. Owner visual acceptance is pending. Previous screenshots and Demo approval belong to the RC.

## Troubleshooting

- If the login screen returns, check session age, listener address and configured separation of credentials. Never paste secrets into diagnostic output.
- If readiness fails, check the supervisor, directory permissions and database integrity on a copy. Do not reinitialize a partial credential directory.
- Missing samples or a rejected snapshot require approval, provider identity, date range, coverage, license and conflict checks. Keep the prior archive intact.
- A disabled profile, unavailable guardrail or missing citation must stop advisory use. Check the workflow outcome and operator permissions before retrying.
- An empty timeline after restart is expected. Use saved receipts and independently retained audit records. Never infer a successful run from absence of errors.
