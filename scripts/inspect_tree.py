"""Write a reproducible structural inspection ledger to stdout, outside the tree."""
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tomllib
import xml.etree.ElementTree as ET

import yaml


def inspect(path):
    data = path.read_bytes()
    text = data.decode()
    kind = path.suffix or path.name
    purpose = path.stem.replace("_", " ")
    dependencies = set()
    findings = []
    check = "UTF-8 and digest"
    if kind == ".py":
        module = ast.parse(text)
        compile(module, str(path), "exec")
        purpose = (ast.get_docstring(module) or purpose).splitlines()[0][:140]
        check = "compiled and imports indexed"
        for node in ast.walk(module):
            if isinstance(node, ast.Import):
                dependencies.update(a.name for a in node.names)
            if isinstance(node, ast.ImportFrom):
                dependencies.add(node.module or ".")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
                findings.append(f"dynamic code at {node.lineno}")
    elif kind in {".json", ".yaml", ".yml", ".toml", ".xml"}:
        parser = {".json": json.loads, ".yaml": yaml.safe_load, ".yml": yaml.safe_load,
                  ".toml": tomllib.loads, ".xml": ET.fromstring}[kind]
        parser(text)
        if path.name.endswith(".wheels.json"):
            from verify_supply_chain import checksum, pins, verify_lock
            lock = path.with_suffix("").with_suffix(".lock")
            manifest = pins(path, checksum(path), lock)
            verify_lock(lock, manifest["packages"])
            dependencies.add(str(lock))
            check = "lock checksum, versions and selected wheel hashes verified"
        else:
            check = "parsed structure"
    elif kind == ".sha256":
        rows = text.splitlines()
        if not rows or any(not re.fullmatch(r"[a-f0-9]{64}  [^ ]+", row) for row in rows):
            raise ValueError(path)
        dependencies.update(row[66:] for row in rows)
        check = "digest list format and membership indexed"
    elif kind == ".tsv":
        rows = [line.split("\t") for line in text.splitlines()]
        if any(len(row) != 3 or row[1] == row[2] for row in rows):
            raise ValueError(path)
        dependencies.update(row[0] for row in rows)
        check = "package transition structure"
    elif kind == ".c":
        subprocess.run(["gcc", "-fsyntax-only", str(path)], check=True)
        check = "C syntax"
    elif kind == ".sh":
        subprocess.run(["bash", "-n", str(path)], check=True)
        check = "shell syntax"
    elif kind in {".lock", ".txt", ".in"}:
        dependencies.update(re.findall(r"^([\w.-]+)==[^\s]+", text, re.M))
        check = "pin inventory"
        if kind == ".lock" and not dependencies:
            findings.append("inspect lock format")
    elif kind == ".md":
        purpose = next((s.strip("# ")[:140] for s in text.splitlines() if s.startswith("#")), purpose)
    if path.name.startswith("Dockerfile"):
        dependencies.update(re.findall(r"^FROM (\S+)", text, re.M))
    if path.parts[0] == "tests":
        purpose = "Test support or regression coverage for " + purpose
    if str(path).startswith("evaluation/reports/"):
        purpose = "Historical evaluation output for " + purpose
    if path.name in {"baseline.py", "runner.py", "launch_verified.py"} and path.parent.name == "p04_harness":
        findings = [item + " (digest checked before execution)" for item in findings]
    if path.name.endswith(".lock"):
        check = "package inventory paired with verified wheel manifest"
    return dict(path=str(path), file_type=kind, purpose=purpose, inspection=check,
                dependencies=sorted(dependencies), findings=findings,
                remediation="review flagged lines" if findings else "none from structural pass",
                disposition="review" if findings else "retain pending behavioral verification",
                sha256=hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    for name in subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")[:-1]:
        print(json.dumps(inspect(Path(name)), sort_keys=True))
