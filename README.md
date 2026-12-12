# CityMind · private successor to v1.0.0-rc.1

Private environmental investigations for İzmir with isolated multi-city simulation. The candidate runs in the prepared GitHub Codespace. Production qualification, independent security review and Owner acceptance remain open.

This branch adds expiring viewer sessions, shared filters, a bounded opt-in OpenAQ worker, pinned city archives, advisory checks and trace drill-through. Default launchers remain offline with respect to providers. **Production remains on hold.** No confirmed RC backup on GitHub.

- [Engineering ledger and dashboard rubric](docs/SUCCESSOR.md)
- [AI Engineering Lab · experiments, evidence and exports](docs/AI_ENGINEERING_LAB.md)
- [Owner acceptance matrix and troubleshooting](docs/SUCCESSOR_UAT.md)
- [AI security and evaluation](docs/AI_SECURITY.md)
- [Dependency findings, deployment and incident response](docs/PRODUCTION_SUCCESSOR.md)

## Private local AI

See [local AI startup, recovery and replay](docs/PRIVATE_LOCAL_AI.md) for the opt-in E5, NeMo and MCP profile. PyRIT is confined to a separate evaluation environment. Operational data requires independent source approval.

## Start the private application

Use a trusted checkout and approved local data only. The launcher needs Python 3.12 and the existing shared virtual environment. No downloads or provider tokens are required. On an empty checkout start with the following commands.

```bash
cd /home/codespace/citymind-p04-successor
P=/workspaces/CityMind/.venv-multiprovider/bin/python
"$P" -B scripts/workspace.py start
```

This starts the API on loopback port 8000 and the dashboard on 8501. On first use it generates three private credentials under ~/.citymind-local. Existing files are reused. It refuses to overwrite a partial setup. In Codespaces Ports forward **8501 privately**, open its HTTPS link and enter the contents of CITYMIND_WORKSPACE_PASSWORD from that directory using a private editor. Never expose the keys in chat, logs or shell arguments. Leave 8000 unforwarded. Stop with Ctrl+C in the launcher terminal.

The operational workspace starts empty without a permitted local archive. Air Quality can import an approved OpenAQ cache with explicit operator confirmation. In AI Investigations select a reading, choose offline or local mcp, enter the separate CITYMIND_API_OPERATOR_KEY in the password field and confirm. Inspect history and references before marking an advisory reviewed, then acknowledged. No action is sent. Groq and live polling remain disabled.

See [controlled provider sessions](docs/LIVE_ACTIVATION.md) for the separately authorized İzmir worker, Groq verification and one-shot advisory. Account checks and rights remain outstanding.

## Explore populated data

Run this in a separate terminal. Forward only port **8503 privately** for this process. No password is required for synthetic mode.

```bash
cd /home/codespace/citymind-p04-successor
/workspaces/CityMind/.venv-multiprovider/bin/python -B scripts/workspace.py demo
```

Select a city, compare pollutants and open a flagged reading. The scenario and activation exercise are independent. Stop with Ctrl+C. No synthetic import into the operational store is supported.

## Verify and operate

For a fresh local engineering verification use `bash scripts/private_check.sh` from a clean commit. It restores source and requires isolated loopback. A failure to create those namespaces blocks the check. It never qualifies Docker images.

- [Operator guide, import and recovery](docs/local-product.md)
- [API, configuration and troubleshooting](docs/PRIVATE_API.md)
- [Architecture and decisions](docs/architecture.md)
- [Data provenance and limits](docs/data_sources.md)
- [Agent governance and evaluation](docs/INVESTIGATION_GOVERNANCE.md)
- [Threat model](docs/LOCAL_RELEASE.md) and [production blockers](docs/PRIVATE_ENGINEERING.md)
- [Licenses and dependencies](docs/DEPENDENCIES.md) and [release notes](CHANGELOG.md)
