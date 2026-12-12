"""Private launch rehearsal with a temporary home, credentials, source and databases."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import httpx


def check():
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        for directory in ("src", ".streamlit"):
            shutil.copytree(root / directory, folder / directory,
                            ignore=shutil.ignore_patterns("__pycache__"))
        (folder / "scripts").mkdir()
        shutil.copyfile(root / "scripts/workspace.py", folder / "scripts/workspace.py")
        raw = folder / "data/raw"
        raw.mkdir(parents=True)
        measured = datetime.now(timezone.utc).isoformat()
        (raw / "openaq_pm25_synthetic.json").write_text(json.dumps({
            "station_id": 2946, "sensor_id": 2078778, "source": "OpenAQ", "unit": "µg/m³",
            "pollutant": "pm25", "data": {"results": [
                {"value": 93., "period": {"datetimeTo": {"utc": measured}}}]},
        }))
        env = dict(HOME=work, PATH=os.environ["PATH"], OPENBLAS_NUM_THREADS="1",
                   CITYMIND_API_ADVISORY_PROFILE="mcp")
        cmd = [sys.executable, "-B", "scripts/workspace.py"]

        def invoke(*args):
            return subprocess.run(cmd + list(args), env=env, cwd=folder, check=True,
                                  timeout=60, capture_output=True, text=True).stdout

        invoke("init")
        procs = []
        try:
            with httpx.Client(trust_env=False) as client:
                for name, port, path in [("api", 8000, "/ready"), ("dashboard", 8501, "/_stcore/health"),
                                         ("demo", 8503, "/_stcore/health")]:
                    proc = subprocess.Popen(cmd + [name], env=env, cwd=folder)
                    procs.append(proc)
                    for _ in range(150):
                        assert proc.poll() is None
                        try:
                            if client.get(f"http://127.0.0.1:{port}" + path).status_code == 200:
                                print(name, port, "ready")
                                break
                        except httpx.ConnectError:
                            pass
                        time.sleep(.1)
                    else:
                        raise RuntimeError(name)
            assert "'inserted': 1" in invoke("ingest")
            assert "'inserted': 0" in invoke("ingest")
            args = ["investigate", "--measured-at", measured, "--value", "93"]
            assert "insufficient_evidence saved" in invoke(*args)
            assert "measurement_received" in invoke(*args, "--profile", "mcp")
            print("Local CLI import, replay, offline and MCP passed")
        finally:
            for proc in reversed(procs):
                proc.terminate()
                proc.wait(timeout=15)


        # A combined launch must preserve keys, ignore ambient provider opt-ins and own shutdown.
        credentials = folder / ".citymind-local"
        original = {key.name: key.read_bytes() for key in credentials.iterdir()}
        env.update(CITYMIND_API_ADVISORY_PROFILE="groq", CITYMIND_ALLOW_LIVE_ADVISORY="true",
                   GROQ_API_KEY="test-only", LLM_ENABLED="true")
        supervisor = subprocess.Popen(cmd + ["start"], env=env, cwd=folder)
        try:
            with httpx.Client(trust_env=False) as client:
                for _ in range(150):
                    assert supervisor.poll() is None
                    try:
                        if client.get("http://127.0.0.1:8501/_stcore/health").status_code == 200:
                            break
                    except httpx.ConnectError:
                        pass
                    time.sleep(.1)
                else:
                    raise RuntimeError("Combined launcher failed")
                assert client.get("http://127.0.0.1:8000/ready").is_success
                assert client.post("http://127.0.0.1:8000/api/v1/workspace/advisory/groq",
                                   headers={"X-API-Key": original["CITYMIND_API_OPERATOR_KEY"].decode()},
                                   json={"value": 93., "measured_at": measured}).status_code == 403
                assert "review_anomaly" in invoke(*args, "--profile", "mcp")
        finally:
            supervisor.terminate()
            assert supervisor.wait(timeout=35) == 0
        assert original == {key.name: key.read_bytes() for key in credentials.iterdir()}
        with httpx.Client(trust_env=False, timeout=1) as client:
            for port in (8000, 8501, 8503):
                try:
                    client.get(f"http://127.0.0.1:{port}/")
                except httpx.ConnectError:
                    continue
                raise AssertionError("Listener survived shutdown")
        print("Supervised start, provider isolation, credential preservation and shutdown passed")


if __name__ == "__main__":
    check()
