"""Fresh host-only execution. Never accepted by an image or formal release gate."""
import hashlib
import json
from pathlib import Path
import resource
import socket
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

SCOPE = "citymind.private.engineering/1"
BENCH = "ccb04ce6a3eb7f61c38cd66a69c3c0b5bc45837ee0c69ed9e37019f810b17380"
ORDINARY = "e819c3a9df89f407eaedf4a8326152443883d96a274393a6a20a4ed3734b9854"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(out, rev, nonce, start):
    record = json.loads((out / "private.json").read_bytes())
    if (record["scope"], record["revision"], record["nonce"]) != (SCOPE, rev, nonce):
        raise ValueError("Wrong scope or stale run")
    if not start <= record["started"] <= record["finished"] <= time.time():
        raise ValueError("Invalid run interval")
    if list(record["steps"]) != ["ordinary", "hard", "benchmark", "validation", "workspace", "scenario", "launch"]:
        raise ValueError("Incomplete run")
    if any(item["exit"] != 0 for item in record["steps"].values()):
        raise ValueError("Failed step")
    if digest(out / "inventory") != ORDINARY or digest(out / "benchmark.json") != BENCH:
        raise ValueError("Reference drift")
    expected = Path(__file__).with_name("private-hardening.txt").read_text().splitlines()
    for name in ("ordinary", "hard"):
        cases = list(ET.parse(out / (name + ".xml")).iter("testcase"))
        if any(case.find(tag) is not None for case in cases for tag in ("error", "failure", "skipped")):
            raise ValueError("Non-pass outcome")
        if name == "ordinary":
            if len(cases) != 5054:
                raise ValueError("Regression drift")
        else:
            ids = sorted(case.get("classname").replace(".", "/") + ".py::" + case.get("name") for case in cases)
            if ids != expected or len(set(ids)) != len(ids) or len(ids) < 176:
                raise ValueError("Hardening inventory drift")


def execute(rev, nonce):
    out = Path("/results")
    if [name for _, name in socket.if_nameindex()] != ["lo"] or Path("/project/.git").exists():
        raise RuntimeError("Isolation missing")
    record = dict(scope=SCOPE, revision=rev, nonce=nonce, started=time.time(), steps={})

    def run(name, *args, output=None):
        cmd = [sys.executable, "-B", *args]
        start = time.monotonic()
        result = subprocess.run(cmd, stdout=output, check=False)
        record["steps"][name] = dict(argv=cmd, exit=result.returncode, seconds=round(time.monotonic()-start, 3))
        result.check_returncode()

    pytest = ["-m", "pytest", "-p", "no:cacheprovider", "-q", "--tb=short", "-W", "error"]
    run("ordinary", *pytest, "tests", "--rootdir=tests", "--ignore=tests/evidence", "--ignore=tests/hardening",
        "-p", "anyio.pytest_plugin", "-p", "ci_offline_regression", "-o", "junit_family=xunit1",
        "--basetemp=/tmp/release", "--citymind-ci-inventory=/results/inventory", "--junitxml=/results/ordinary.xml")
    run("hard", *pytest, "-p", "private_phases", "tests/hardening", "--junitxml=/results/hard.xml")
    with (out / "benchmark.json").open("xb") as stream:
        run("benchmark", "-m", "citymind.evaluation.package03", output=stream)
    run("validation", "-m", "citymind.evaluation.package03", "--validate-output", "/results/benchmark.json", "--exit-code", "0")
    for step, script in [("workspace", "check_workspace"), ("scenario", "check_scenario"), ("launch", "check_launchers")]:
        run(step, "scripts/" + script + ".py")
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    record.update(finished=time.time(), max_child_kib=usage.ru_maxrss, cpu_seconds=usage.ru_utime+usage.ru_stime)
    with (out / "private.json").open("x") as stream:
        json.dump(record, stream, indent=2)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        execute(*sys.argv[1:])
    else:
        verify(Path(sys.argv[3]), sys.argv[1], sys.argv[2], int(sys.argv[4]))
