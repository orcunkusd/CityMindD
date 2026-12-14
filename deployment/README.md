# Public portfolio deployment (Streamlit Community Cloud)

Two thin entrypoints reuse the existing dashboards. They don't change them. Both apps run on synthetic data only, with no backend, credentials, providers or owner data.

| App | Main file path | Renders |
|---|---|---|
| Demo | `deployment/demo/app.py` | The existing demo (`ui.apply_theme`, `ui.brand`, `workspace.render()`) with the built-in `Scenario` |
| Operational preview | `deployment/operational/app.py` | The existing operational workspace (`workspace.render(client)`) with the read-only `PreviewClient` |

`public_runtime.py` contains the shared parts:

- **Fail-closed gate.** The app refuses to start if any Streamlit secret or any known credential or private setting is present, such as viewer, operator or workspace keys, `GROQ_API_KEY`, `OPENAQ_API_KEY`, Langfuse keys or `CITYMIND_DASHBOARD_API_URL`.
- **One-time process setup.** Dotenv, LLM, tracing and telemetry are disabled. `HOME` points to an empty `0700` sandbox, so `~/.citymind-local` is unreachable. Audit output goes to the sandbox (rotating, 5 MiB), and the sandbox is removed on exit.
- **`PreviewClient`.** This is a subclass of the existing `CityMindAPIClient` and never opens an HTTP session. Its API URL is not loopback, so the existing UI hides every operator form and shows its own "Viewer only" states. `command()` and `_get()` always raise.

The private launcher (`scripts/workspace.py`), `app.py`, `demo_app.py` and the authentication code are unchanged.

## Community Cloud settings

- Repository: `orcunkusd/CityMindD` (private). The Streamlit GitHub app needs read access.
- Branch: use a dedicated release branch, for example `portfolio/streamlit-cloud`. Community Cloud redeploys on every push to that branch.
- Main file path: see the table above.
- Advanced settings → Python version: **3.14** (validated locally). The manifests also resolve as binary wheels for 3.13 and 3.12.
- Secrets: **leave empty.** Any secret makes the app refuse to start.
- Dependencies: Community Cloud reads `deployment/<app>/requirements.txt` first, before the repository root. That root file would install Groq, ChromaDB, ONNX and other packages.
- Config: the repository's `.streamlit/config.toml` (theme) merges with `deployment/<app>/.streamlit/config.toml`, which only resets `server.address` to Streamlit's default for hosting.
- Custom subdomains: `citymind-demo` and `citymind-operational`, if available.
- Visibility: an app deployed from a private repository is private by default, and only one private app is allowed at a time. Make each app public after you review it.

## Local preview

Pass a loopback address, because the per-app config binds all interfaces for hosting:

```bash
env -i PATH=/usr/bin:/bin HOME=$(mktemp -d) .venv/bin/python -B -m streamlit run deployment/demo/app.py --server.address=127.0.0.1 --server.port=8511
env -i PATH=/usr/bin:/bin HOME=$(mktemp -d) .venv/bin/python -B -m streamlit run deployment/operational/app.py --server.address=127.0.0.1 --server.port=8513
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/deployment
```
