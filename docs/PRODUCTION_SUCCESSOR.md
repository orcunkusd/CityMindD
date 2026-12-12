# Release operations · HOLD

This supplements [the original sixteen requirements](PRIVATE_ENGINEERING.md), [hermetic rules](PACKAGE_04_HERMETIC_REQUIREMENTS.md) and [evidence runbook](EVIDENCE_ENGINEERING_RUNBOOK.md). Private source restoration and tests do not satisfy locked image gates. No metered intake, hosted workflow or deployment has been activated.

## Advisory review on 2026-12-12

Direct HTTPS checks of [ChromaDB](https://pypi.org/pypi/chromadb/json) and [orjson](https://pypi.org/pypi/orjson/json) returned the same current versions as the affected pins. Each listed fixed_in array was empty. Grouped aliases by CVE. Every row remains a production blocker. Existing containment does not remediate them.

| Python advisory | Pin | Alias and finding | Status |
|---|---|---|---|
| PYSEC-2026-311 | chromadb 1.5.9 | [CVE-2026-45829](https://github.com/advisories/GHSA-f4j7-r4q5-qw2c) collection creation | OPEN |
| PYSEC-2026-3813 | chromadb 1.5.9 | [CVE-2026-45830](https://github.com/advisories/GHSA-2wm9-hf6c-p5cr) tenant separation | OPEN |
| PYSEC-2026-3814 | chromadb 1.5.9 | [CVE-2026-45833](https://github.com/advisories/GHSA-36p7-vc44-83pf) collection modification | OPEN |
| PYSEC-2026-3815 | chromadb 1.5.9 | [CVE-2026-45831](https://github.com/advisories/GHSA-xph7-9rjv-w5fr) resource permissions | OPEN |
| PYSEC-2026-4403 | orjson 3.13.0 | [CVE-2026-111182](https://github.com/advisories/GHSA-8w9h-qcf8-jg86) key collisions | OPEN |
| PYSEC-2026-4404 | orjson 3.13.0 | [CVE-2026-111186](https://github.com/advisories/GHSA-gxwc-9pfr-x84p) compact writer | OPEN |
| PYSEC-2026-4405 | orjson 3.13.0 | [CVE-2026-111189](https://github.com/advisories/GHSA-xx49-6mph-j9xm) released buffers | OPEN |
| PYSEC-2026-4406 | orjson 3.13.0 | [CVE-2026-120506](https://github.com/advisories/GHSA-x24x-6cph-g679) nested arrays | OPEN |

Wait for supported fixed releases and authenticate publisher, provenance and wheel hashes. Regenerate all affected locks together in an isolated candidate environment. Verify native and indirect use, cold startup, persistence, crash recovery and error paths. Repeat strict audits and image gates. No exclusions or alternate serializer aliases.

## Rehearsal and rollback

Run these commands from a trusted clean commit. The source review exits nonzero for candidates. Review each without sharing blobs. It checks a short set of credential formats and Python AST patterns. It cannot replace locked Gitleaks or Bandit. Three historical dynamic loads are in scripts/p04_harness/baseline.py, launch_verified.py and runner.py. They require trusted digest custody. Verify pins independently before running that harness.

```bash
P=/workspaces/CityMind/.venv-multiprovider/bin/python
umask 077
out=$(mktemp -d /tmp/citymind-evidence.XXXXXXXX)
"$P" -B scripts/target_sbom.py > "$out/declared.cdx.json"
"$P" -B scripts/license_inventory.py | cmp - docs/DEPENDENCIES.md
"$P" -B scripts/source_review.py
```

The CycloneDX 1.5 inventory lists the declared four-profile wheel union and OS update archives only. [License leads](DEPENDENCIES.md) are unreviewed. Model files are absent and tracked separately in [architecture](architecture.md). Installed image SBOMs and OS reconciliation still require original build gates.

Use supervised shutdown, stop all importers, check no writer remains and follow [local recovery](local-product.md). Create a unique backup directory via scripts/sqlite_copy.py and verify restore to another new directory. Snapshot source and run tables are additive in workspace.db. City archive files are private independent inputs, preserve permission and pin records separately. Rebuild derived Chroma into a new destination. Never test restore over originals. For rollback use a separate checkout of the RC and its verified pre-migration database copies. Reconcile later receipts before reopening. Never rely on two binary versions writing the same SQLite file.

## Containers and cloud design

Keep Docker mandatory. Only promote authenticated, independently approved digest pins after all gates. Compose retains non-root identities, dropped capabilities, no-new-privileges, read-only roots, constrained writable paths, bounded resources, private API and loopback dashboard. Verify frontend outbound isolation at deployment, including metadata denial. An internal API network alone cannot establish that property. Probe /health, /ready and /_stcore/health. Drain requests before terminating and test persistence after restart.

For Azure plan private registry, private ingress behind authenticated identity proxy, managed identity with restricted Key Vault reads and a single writer on an encrypted attached disk. For AWS plan equivalent ECR digest policy, private subnets, authenticated ingress, task or instance role with scoped Secrets Manager reads and a single encrypted EBS writer. Do not mount shared SQLite across replicas. Require explicit provider egress rules, protected backups, tenant-aware authorization, redacted audit retention and budget review. No cloud credentials, provisioning or cost assumptions in this plan.

## Incident response

1. Stop supervised jobs and disallow forwarding. Disable live profiles and exporters. Preserve request IDs, stage outcomes, UTC times, image and source digests privately.
2. Restrict compromised credentials, rotate them through approved secret storage and invalidate sessions. Keep recovery material separate. Do not copy prompts, raw records or secrets into tickets.
3. Quarantine suspect archives and derived indexes. Verify SQLite integrity, receipt continuity and provenance on copies. Identify impacted operator actions and any external disclosures. Escalate to Owner and independent security reviewer.
4. Restore the last trusted source and data pair in isolation, rerun security and functional checks and require formal authorization before resuming.
