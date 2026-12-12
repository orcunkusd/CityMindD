"""Cross-check four target manifests and report matching local metadata without imports."""
from importlib.metadata import distributions
from pathlib import Path
import hashlib
import json
import re
import sysconfig


def normalize(name):
    return re.sub("[-_.]+", "-", name.lower())


def inventory():
    packages = {}
    root = Path(__file__).resolve().parents[1] / "requirements/locks/linux-amd64-cp312"
    for manifest in sorted(root.glob("*.wheels.json")):
        lock = manifest.with_name(manifest.name.replace(".wheels.json", ".lock")).read_bytes()
        data = json.loads(manifest.read_bytes())
        requirements = {normalize(row.split("==")[0]): row for row in
                        re.split(r"\n(?=[A-Za-z0-9])", lock.decode().strip()) if "==" in row}
        if (hashlib.sha256(lock).hexdigest() != data["lock_sha256"]
                or set(requirements) != set(data["packages"])):
            raise ValueError("Lock manifest drift")
        for name, item in data["packages"].items():
            text = requirements[name]
            if (text.split("==", 1)[1].split()[0] != item["version"]
                    or "--hash=sha256:" + item["sha256"] not in text):
                raise ValueError("Version or digest drift")
            packages.setdefault((name, item["version"]), []).append(manifest.name.split(".")[0])
    if len(list(root.glob("*.wheels.json"))) != 4:
        raise ValueError("Profile coverage")
    return packages


def main():
    local = {}
    for dist in distributions(path=[sysconfig.get_path("purelib")]):
        meta = dist.metadata
        license_name = meta.get("License-Expression") or ", ".join(
            c.split(" :: ")[-1] for c in meta.get_all("Classifier", [])
            if c.startswith("License :: ") and c.split(" :: ")[-1] != "OSI Approved")
        if not license_name:
            value = meta.get("License", "").strip()
            if len(value) < 80 and "\n" not in value and value != "UNKNOWN":
                license_name = value
        local[normalize(meta["Name"]), dist.version] = license_name or "Unclassified"
    print("""# Private candidate dependency inventory

Generated with the prepared interpreter and scripts/license_inventory.py. Exact local name and version matches only. Classifiers and short declarations are leads for license review. No license approval, artifact authentication or installed image SBOM is implied. Review bundled licenses, notices, missing declarations and distribution obligations before release. See requirements/locks/bookworm-runtime-amd64 for Debian target versions and archive digests. Installed OS packages, compiler, model assets and their rights remain separate production checks.

| Distribution | Pin | Profiles | Local license declaration |
|---|---|---|---|""")
    for (name, version), profiles in sorted(inventory().items()):
        label = local.get((name, version), "No matching installation")
        print("|", name, "|", version, "|", ", ".join(profiles), "|", label.replace("|", "/"), "|")


if __name__ == "__main__":
    main()
