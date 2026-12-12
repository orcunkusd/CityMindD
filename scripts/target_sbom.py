"""Deterministic CycloneDX component inventory of declared targets, never installed evidence."""
import json
from pathlib import Path
import re
from urllib.parse import quote

try:
    from scripts.license_inventory import inventory
except ModuleNotFoundError:
    from license_inventory import inventory

ROOT = Path(__file__).resolve().parents[1]
LOCKS = ROOT / "requirements/locks"


def generate():
    expected = inventory()
    declarations = {}
    for line in (ROOT / "docs/DEPENDENCIES.md").read_text().splitlines()[6:]:
        name, version, _, license_name = line.strip("|").strip().split(" | ", 3)
        declarations[name, version] = license_name
    components = []

    def add(name, version, digest, kind, **labels):
        if not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError("Invalid artifact hash")
        components.append(dict(type=kind, name=name, version=version,
                               hashes=[dict(alg="SHA-256", content=digest)],
                               properties=[dict(name="citymind:" + key, value=value)
                                           for key, value in labels.items()]))

    wheels = {}
    for path in sorted((LOCKS / "linux-amd64-cp312").glob("*.wheels.json")):
        for name, row in json.loads(path.read_bytes())["packages"].items():
            key = name, row["version"]
            if wheels.setdefault(key, row) != row:
                raise ValueError("Divergent target wheel")
    if wheels.keys() != expected.keys() or declarations.keys() != expected.keys():
        raise ValueError("Incomplete license or lock coverage")
    for key, row in sorted(wheels.items()):
        add(*key, row["sha256"], "library", profiles=",".join(expected[key]),
            file=row["filename"], license_lead=declarations[key])
        components[-1]["purl"] = "pkg:pypi/" + key[0] + "@" + quote(key[1], safe="")
    os_root = LOCKS / "bookworm-runtime-amd64"
    targets = {line.split()[0]: line.split()[2] for line in (os_root / "fixed-targets.tsv").read_text().splitlines()}
    if len(targets) != 16:
        raise ValueError("Incomplete OS targets")
    for line in (os_root / "deb-closure.sha256").read_text().splitlines():
        digest, filename = line.split()
        name, _, _ = filename.split("_")
        add(name, targets.pop(name), digest, "library", profiles="bookworm-runtime-amd64", file=filename)
    if targets:
        raise ValueError("Missing Debian archive digest")
    return dict(bomFormat="CycloneDX", specVersion="1.5", version=1, components=components,
                metadata={"properties": [{"name": "citymind:scope", "value": "declared-wheels-and-os-updates"}]})


if __name__ == "__main__":
    print(json.dumps(generate(), sort_keys=True, indent=2))
