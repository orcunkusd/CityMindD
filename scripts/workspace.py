"""Private Codespaces launcher and offline operator client."""
import argparse
import os
import re
from pathlib import Path
import secrets
import sys
import signal
import socket
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def source_revision():
    """Only propagate a Git object ID. A disposable browser copy carries its source ID."""
    try:
        if (ROOT / ".git").exists():
            result = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", "HEAD"],
                                    env={"PATH": "/usr/bin:/bin"}, capture_output=True, timeout=3, check=True)
            value = result.stdout.decode("ascii").strip()
        else:
            with (ROOT / "REVISION").open("r", encoding="ascii") as stream:
                value = stream.read(42).strip()
        return value if re.fullmatch("[0-9a-f]{40}", value) else ""
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return ""


def private_environment():
    return dict(PATH="/usr/bin:/bin", HOME=str(Path.home()), LC_ALL="C.UTF-8",
                PYTHON_DOTENV_DISABLED="1", PYTHONDONTWRITEBYTECODE="1",
                HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", ANONYMIZED_TELEMETRY="False",
                ORT_DISABLE_TELEMETRY="1",
                OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", STREAMLIT_BROWSER_GATHER_USAGE_STATS="false")


def start(folder, local_ai=None, groq_once=False):
    """Supervise local children. Only an explicit one-shot launch may pass Groq to the API."""
    import httpx

    children = []
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    cmd = [sys.executable, "-B", str(ROOT / "scripts/workspace.py")]
    env = private_environment()
    if groq_once and (not local_ai or not os.getenv("GROQ_API_KEY")
                      or os.getenv("CITYMIND_GROQ_ONCE") != "approved-free-snapshot-once"):
        raise SystemExit("Missing one-shot authorization, credential or local AI profile")
    for port in (8000, 8501):
        with socket.socket() as check:
            check.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            check.bind(("127.0.0.1", port))
    if not folder.exists() and not folder.is_symlink():
        subprocess.run(cmd + ["init"], env=env, check=True, timeout=10)
    try:
        with httpx.Client(trust_env=False, timeout=1) as client:
            for name, port, path in (("api", 8000, "/ready"), ("dashboard", 8501, "/_stcore/health")):
                child_env = dict(env)
                if name == "api":
                    child_env["CITYMIND_API_ADVISORY_PROFILE"] = "mcp"
                    if model_db := os.getenv("CITYMIND_MODELED_DB_PATH"):
                        child_env["CITYMIND_MODELED_DB_PATH"] = model_db
                    if local_ai:
                        assets = local_ai.resolve(strict=True)
                        if assets.stat().st_uid != os.getuid() or assets.stat().st_mode & 0o077:
                            raise SystemExit("Local AI directory must be private")
                        child_env.update(CITYMIND_E5_DIR=str(assets / "e5"),
                                         CITYMIND_LOCAL_OTEL="1",
                                         CITYMIND_CURATED_INDEX=str(assets / "curated"),
                                         CITYMIND_TEXT_RAIL="nemo", DO_NOT_TRACK="1",
                                         CITYMIND_PYRIT_RECEIPT=str(assets / "pyrit.json"),
                                         NEMO_GUARDRAILS_NO_USAGE_STATS="1")
                        if groq_once:
                            child_env.update(GROQ_API_KEY=os.environ["GROQ_API_KEY"],
                                             CITYMIND_GROQ_ONCE="approved-free-snapshot-once",
                                             LLM_ENABLED="true", LLM_PROVIDER="groq",
                                             LLM_MODEL="openai/gpt-oss-120b", LLM_MAX_OUTPUT_TOKENS="256",
                                             LLM_TIMEOUT_SECONDS="15", CITYMIND_MAX_LLM_CALLS="1")
                    pin = "CITYMIND_APPROVED_CITY_ARCHIVE_SHA256"
                    if os.environ.get(pin):
                        child_env[pin] = os.environ[pin]
                children.append(subprocess.Popen(cmd + [name], env=child_env, start_new_session=True))
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    if stopping:
                        return
                    if any(proc.poll() is not None for proc in children):
                        raise SystemExit("Service exited during startup")
                    try:
                        if client.get(f"http://127.0.0.1:{port}{path}").status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(.15)
                else:
                    raise SystemExit("Local readiness timeout")
        print("Private dashboard ready on 8501. Keep ports private. Ctrl+C to stop.", flush=True)
        while not stopping:
            if any(proc.poll() is not None for proc in children):
                raise SystemExit("Local service exited unexpectedly")
            time.sleep(.25)
    finally:
        for proc in reversed(children):
            if proc.poll() is None:
                proc.terminate()
        for proc in reversed(children):
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                print("Forced stop required. Check database integrity.", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["start", "init", "api", "dashboard", "demo", "investigate", "ingest", "doctor"])
    parser.add_argument("--local-ai", type=Path, help="Private directory containing e5 and curated")
    parser.add_argument("--groq-once", action="store_true", help="Require a verified smoke and separate consent")
    parser.add_argument("--value", type=float)
    parser.add_argument("--measured-at")
    parser.add_argument("--cycles", type=int, choices=range(1, 25), default=1)
    parser.add_argument("--profile", choices=["offline", "mcp", "groq"], default="offline")
    args = parser.parse_args()
    if args.groq_once and args.command != "start":
        parser.error("--groq-once is for supervised startup only")
    os.umask(0o077)
    os.chdir(ROOT)
    if args.command == "demo":
        clean = private_environment()
        os.environ.clear()
        os.environ.update(clean)
    os.environ.update(PYTHONPATH=str(ROOT / "src"), PYTHON_DOTENV_DISABLED="1", ORT_DISABLE_TELEMETRY="1",
                      STREAMLIT_BROWSER_GATHER_USAGE_STATS="false", PYTHONDONTWRITEBYTECODE="1")
    folder = Path.home() / ".citymind-local"
    keys = ("CITYMIND_API_VIEWER_KEY", "CITYMIND_API_OPERATOR_KEY", "CITYMIND_WORKSPACE_PASSWORD")
    if args.command == "start":
        return start(folder, args.local_ai, args.groq_once)
    if args.command == "doctor":
        import shutil
        from importlib.util import find_spec
        for module in ("fastapi", "uvicorn", "streamlit", "chromadb", "langgraph", "onnxruntime"):
            print(module, "present" if find_spec(module) else "missing")
        free = shutil.disk_usage("/var/lib/docker").free
        print("Docker backing bytes", free, "start deficit", max(0, 8 * 1024**3 - free))
        return
    if args.command == "init":
        folder.mkdir(mode=0o700)
        for key in keys:
            with (folder / key).open("x") as f:
                os.fchmod(f.fileno(), 0o600)
                f.write(secrets.token_hex(32))
        print("Private credentials created in", folder)
        return
    for key in keys:
        os.environ.pop(key, None)
    if args.command == "demo":
        import shutil
        from tempfile import mkdtemp
        # Streamlit resolves its own credentials, theme and project files relative to HOME and cwd.
        sandbox = Path(mkdtemp(prefix="citymind-synthetic-"))
        (sandbox / ".streamlit").mkdir(mode=0o700)
        shutil.copyfile(ROOT / ".streamlit/config.toml", sandbox / ".streamlit/config.toml")
        os.chdir(sandbox)
        os.environ["HOME"] = str(sandbox)
        os.environ.update(CITYMIND_OFFLINE_DEMO="1", CITYMIND_DASHBOARD_AUTH_MODE="local")
    else:
        if folder.is_symlink() or folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077:
            parser.error("Expected private credential directory")
        required = {"api": keys[:2], "dashboard": keys[::2], "investigate": keys[1:2], "ingest": keys[1:2]}
        for key in required[args.command]:
            path = folder / key
            if (path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077
                    or path.stat().st_nlink != 1 or path.stat().st_uid != os.getuid()):
                parser.error("Unsafe credential file")
            os.environ[key] = path.read_text().strip()
    if args.command == "ingest":
        import httpx
        with httpx.Client(trust_env=False, timeout=40) as client:
            for index in range(args.cycles):
                if index:
                    time.sleep(3600)
                response = client.post("http://127.0.0.1:8000/api/v1/workspace/refresh",
                                       headers={"X-API-Key": os.environ[keys[1]]})
                response.raise_for_status()
                print(response.json(), flush=True)
        return
    if args.command == "investigate":
        import httpx
        if args.value is None or not args.measured_at:
            parser.error("Provide --value and --measured-at with timezone")
        with httpx.Client(trust_env=False, timeout=40) as client:
            route = "investigations" if args.profile == "offline" else "workspace/advisory/" + args.profile
            response = client.post("http://127.0.0.1:8000/api/v1/" + route,
                                   headers={"X-API-Key": os.environ[keys[1]]},
                                   json={"value": args.value, "measured_at": args.measured_at})
            response.raise_for_status()
            result = response.json()
            if args.profile != "offline":
                print(result)
                return
            print(result["execution_mode"], result["result"].get("decision"), result.get("history_status"))
        return
    if args.command == "api":
        os.environ["CITYMIND_API_INVESTIGATIONS_ENABLED"] = "true"
        os.environ.pop("CITYMIND_LOCAL_AI_PROBED", None)
        if os.getenv("CITYMIND_E5_DIR"):
            sys.path.insert(0, str(ROOT / "src"))
            from citymind.agents.assessment import knowledge, embedding_provider
            from citymind.knowledge.indexer import index_knowledge_base
            from citymind.agents import rails
            rails.enforce("input", "Measurement review")
            index = Path(os.environ["CITYMIND_CURATED_INDEX"])
            if not index.exists():
                index_knowledge_base(embedding_provider(os.environ["CITYMIND_E5_DIR"]), index)
            knowledge("stale")
            os.environ["CITYMIND_LOCAL_AI_PROBED"] = "1"
            if os.getenv("CITYMIND_GROQ_ONCE"):
                from citymind.agents.grounded import available
                if not available():
                    raise SystemExit("No usable Groq smoke receipt or authorization")
            print("Local E5, curated retrieval and guardrail startup probe passed", flush=True)
        Path("data").mkdir(exist_ok=True)
        cmd = ["uvicorn", "citymind.main:app", "--host", "127.0.0.1", "--port", "8000"]
    else:
        demo = args.command == "demo"
        os.environ["CITYMIND_UI_REVISION"] = source_revision()
        os.environ.update(CITYMIND_DASHBOARD_AUTH_MODE="local", CITYMIND_DASHBOARD_API_URL="http://127.0.0.1:8000")
        cmd = ["streamlit", "run", str(ROOT / "src/citymind/dashboard" / ("demo_app.py" if demo else "app.py")),
               "--server.address=127.0.0.1", "--server.port=" + ("8503" if demo else "8501")]
    os.execv(sys.executable, [sys.executable, "-B", "-m", *cmd])


if __name__ == "__main__":
    main()
