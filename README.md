# CityMind

Run the private operational workspace from the successor repository. Use the existing Codespaces Python environment. No downloads or provider credentials are needed for offline use.

## First launch

In terminal one, run the following. Run init only once. It refuses to overwrite an existing credential directory.

    cd /home/codespace/citymind-p04-successor
    P=/workspaces/CityMind/.venv-multiprovider/bin/python
    "$P" -B scripts/workspace.py doctor
    "$P" -B scripts/workspace.py init
    "$P" -B scripts/workspace.py api

In terminal two, start the read-only dashboard.

    cd /home/codespace/citymind-p04-successor
    /workspaces/CityMind/.venv-multiprovider/bin/python -B scripts/workspace.py dashboard

In Codespaces Ports, forward **8501** privately and open its HTTPS link. Keep 8000 local. Enter the workspace password stored in ~/.citymind-local/CITYMIND_WORKSPACE_PASSWORD using a private editor. Never paste credentials into chat or logs. Leave the API and dashboard terminals running. Stop each with Ctrl+C.

Check the backend locally with curl --fail http://127.0.0.1:8000/ready. A ready empty store is expected on first use. Air Quality reads local OpenAQ records under data/raw matching the configured İzmir station and sensor. It never fetches live data on page load.

## Investigate a real measurement

From the same directory in another terminal, set PM25 and MEASURED_AT to an actual observation in µg/m³ and its ISO 8601 timestamp with timezone. This operator command writes local state.

    /workspaces/CityMind/.venv-multiprovider/bin/python -B scripts/workspace.py investigate --value "$PM25" --measured-at "$MEASURED_AT"

Refresh AI Investigations to inspect saved results. An insufficient evidence outcome means independent support was missing. A record is not saved for every decision.

## Isolated demonstration

    /workspaces/CityMind/.venv-multiprovider/bin/python -B scripts/workspace.py demo

Forward **8503** privately for the synthetic multi-city demo. It has no operational access. To test all operational pages with temporary data, stop the API first and run the following from the repository root.

    PYTHONPATH=src /workspaces/CityMind/.venv-multiprovider/bin/python -B scripts/check_workspace.py

Read the [local release notes, threat model and recovery procedure](docs/LOCAL_RELEASE.md) before enabling optional functionality. Formal acceptance is pending.
