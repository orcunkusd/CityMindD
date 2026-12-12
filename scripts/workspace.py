"""Private Codespaces launcher and offline operator client."""
import argparse
import os
from pathlib import Path
import secrets
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["init", "api", "dashboard", "demo", "investigate", "ingest", "doctor"])
    parser.add_argument("--value", type=float)
    parser.add_argument("--measured-at")
    parser.add_argument("--cycles", type=int, choices=range(1, 25), default=1)
    parser.add_argument("--profile", choices=["offline", "mcp", "groq"], default="offline")
    args = parser.parse_args()
    os.umask(0o077)
    os.chdir(ROOT)
    os.environ.update(PYTHONPATH=str(ROOT / "src"), PYTHON_DOTENV_DISABLED="1",
                      STREAMLIT_BROWSER_GATHER_USAGE_STATS="false", PYTHONDONTWRITEBYTECODE="1")
    folder = Path.home() / ".citymind-local"
    keys = ("CITYMIND_API_VIEWER_KEY", "CITYMIND_API_OPERATOR_KEY", "CITYMIND_WORKSPACE_PASSWORD")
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
        import time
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
        Path("data").mkdir(exist_ok=True)
        cmd = ["uvicorn", "citymind.main:app", "--host", "127.0.0.1", "--port", "8000"]
    else:
        demo = args.command == "demo"
        os.environ.update(CITYMIND_DASHBOARD_AUTH_MODE="local", CITYMIND_DASHBOARD_API_URL="http://127.0.0.1:8000")
        cmd = ["streamlit", "run", "src/citymind/dashboard/" + ("demo_app.py" if demo else "app.py"),
               "--server.address=127.0.0.1", "--server.port=" + ("8503" if demo else "8501")]
    os.execv(sys.executable, [sys.executable, "-B", "-m", *cmd])


if __name__ == "__main__":
    main()
