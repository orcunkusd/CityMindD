"""Read-only local triage. No content, credentials, exception text or path values from blobs."""
import ast
import json
import re
import subprocess

PATTERNS = {
    "private key": rb"-----BEGIN (?:OPENSSH |RSA |EC |DSA |ENCRYPTED )?PRIVATE KEY-----",
    "provider credential": rb"(?<![A-Za-z0-9_])(?:gsk_[A-Za-z0-9]{40,}|gh[pousr]_[A-Za-z0-9]{32,}|github_pat_[A-Za-z0-9_]{65,}|AKIA[A-Z0-9]{16})(?![A-Za-z0-9_])",
    "credential URL": rb"https?://[^\s/@:]{2,64}:[^/\s@]{6,128}@",
    "long assignment": rb"""(?im)^\s*[A-Z_]*(?:API_KEY|PASSWORD|SECRET|ACCESS_TOKEN)\s*=\s*['"]?[a-zA-Z0-9+/_-]{32,}['"]?\s*$""",
}


def inspect_blob(raw):
    return [label for label, pattern in PATTERNS.items() if re.search(pattern, raw)]


def inspect_source(raw):
    for node in ast.walk(ast.parse(raw)):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
            yield node.lineno, "dynamic execution"
        if isinstance(node.func, ast.Attribute) and node.func.attr in {"system", "popen"}:
            yield node.lineno, "shell review"
        for arg in node.keywords:
            if isinstance(arg.value, ast.Constant) and (
                    (arg.arg == "shell" and arg.value.value is True)
                    or (arg.arg == "verify" and arg.value.value is False)):
                yield node.lineno, "unsafe flag"


def history():
    objects = subprocess.check_output(["git", "rev-list", "--objects", "HEAD", "--no-object-names"]).splitlines()
    results = []
    count = 0
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as git:
        for oid in objects:
            git.stdin.write(oid + b"\n")
            git.stdin.flush()
            received, kind, size = git.stdout.readline().split()
            if received != oid or int(size) > 16 * 1024**2:
                raise ValueError("Object outside review bounds")
            raw = git.stdout.read(int(size))
            if len(raw) != int(size) or git.stdout.read(1) != b"\n":
                raise ValueError("Truncated Git object")
            if kind in (b"blob", b"commit"):
                count += 1
                for rule in inspect_blob(raw):
                    results.append((oid.decode(), rule))
        git.stdin.close()
        if git.wait():
            raise ValueError("Incomplete Git scan")
    return count, results


def main():
    count, results = history()
    static = []
    files = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", "-z", "HEAD",
                                     "src", "scripts"]).split(b"\0")
    sources = [name.decode() for name in files if name.endswith(b".py")]
    for path in sources:
        raw = subprocess.check_output(["git", "show", "HEAD:" + path])
        static.extend((path, line, check) for line, check in inspect_source(raw))
    print(json.dumps(dict(commits_and_blobs=count, credential_candidates=results,
                          python_sources=len(sources), static_candidates=static), indent=2))
    return int(bool(results or static))


if __name__ == "__main__":
    raise SystemExit(main())
