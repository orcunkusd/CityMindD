"""Extend the per-path ledger with conservative import closure and duplicate bodies."""
import ast
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import subprocess

from inspect_tree import inspect


def inventory():
    names = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")[:-1]
    modules = {path[4:-3].replace("/", ".").removesuffix(".__init__"): path
               for path in names if path.startswith("src/") and path.endswith(".py")}
    edges = defaultdict(set)
    bodies = defaultdict(list)
    env = defaultdict(set)
    for name in modules.values():
        for node in ast.walk(ast.parse(Path(name).read_text())):
            deps = []
            if isinstance(node, ast.Import):
                deps = [a.name for a in node.names]
            if isinstance(node, ast.ImportFrom) and node.module:
                deps = [node.module] + [node.module + "." + a.name for a in node.names]
            for dep in deps:
                while dep:
                    if dep in modules:
                        edges[name].add(modules[dep])
                    dep = dep.rpartition(".")[0]
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.end_lineno-node.lineno >= 8:
                tree = ast.dump(ast.Module(body=node.body, type_ignores=[]))
                bodies[hashlib.sha256(tree.encode()).hexdigest()].append((name, node.lineno))
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("CITYMIND_"):
                if node.value.isidentifier():
                    env[name].add(node.value)
    roots = defaultdict(list)
    for module in ("citymind.main", "citymind.dashboard.app", "citymind.dashboard.demo_app",
                   "citymind.actions.cli", "citymind.agents.profiles"):
        pending = [modules[module]]
        seen = set()
        while pending:
            path = pending.pop()
            if path not in seen:
                roots[path].append(module)
                seen.add(path)
                pending.extend(edges[path])
    matches = defaultdict(list)
    for sites in bodies.values():
        if len(sites) > 1:
            for path, line in sites:
                matches[path].append(dict(line=line, sites=sites))
    for name in names:
        yield dict(inspect(Path(name)), possible_import_roots=roots[name], local_imports=sorted(edges[name]),
                   identical_bodies=matches[name], configuration_names=sorted(env[name]))


if __name__ == "__main__":
    for item in inventory():
        print(json.dumps(item, sort_keys=True))
