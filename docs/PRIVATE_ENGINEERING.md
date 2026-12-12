# Private engineering decision

The Owner authorized two scopes. A successful local check permits engineering review of trusted, disposable inputs. Final acceptance is reserved to the Owner. It never allows production, remote data, publication, a tag or a live action.

Run `bash scripts/private_check.sh` from a clean local commit in the prepared Codespace. No network packages are installed. The wrapper restores a fresh source bundle, checks Git, compares the full tracked file list by digest and runs only the archive in an isolated user, network, IPC and PID namespace. It mounts the installed interpreter and system files read-only, with separate temporary and result directories. Only loopback is available. The outer timeout is 300 seconds with 5 seconds kill grace. Do not retry unisolated. Inspect the printed directory even on failure. Preserve failed attempts separately.

Private evidence uses scope `citymind.private.engineering/1`, current revision, one fresh challenge per invocation and the current time window. The verifier compares all phases and the exact ordinary inventory, hardening JUnit identities and benchmark digest. The final checksum list covers logs and outputs. A local same-account writer is trusted. This is self-verification, with neither a signed timestamp nor a hostile-host guarantee. The reported child memory is the largest child RSS, not concurrent peak. Never pass private evidence to a deployment command. Historical V1 and detached review-only V2 are unchanged.

The four I4 test deltas retain protected route equality, add invalid-role and proof checks, observe completion records directly without relying on propagation and test logging failure, and exercise the raw configuration accessor before Chroma deserialization. The supplemental inventory includes all 176 original cases. Add new cases explicitly and audit inventory changes in the same commit.

## Blocking production ledger

All entries remain open until separately evidenced and authorized, in this order.

1. Prove 8 GiB Docker backing admission, continuous 3 GiB reserve and durable rollback storage. No cleanup authority.
2. Approve metered intake and authenticate pinned wheel, Debian, OCI, tool and fresh database inputs. Decision C withheld.
3. Verify compiler and base ancestry, signed packages, exact Python ABI, independent rebuilds and restore.
4. Offline locked API and dashboard builds from an independently approved revision.
5. Verify installed Debian inventory and 16 targets. Reconcile all 51 historical rows with current results.
6. Verify installed SBOMs, RECORDs, normalized repeated installs and exported image provenance.
7. Actual joint Docker smoke including startup, isolation, roles, data integrity, resource limits and shutdown.
8. Fresh strict Trivy scans of both authenticated images.
9. Locked Bandit both scopes, Gitleaks and strict dependency audits of all four profiles. No suppression.
10. Locked 5,054 ordinary cases and full applicable supplemental inventory, no skips.
11. Standalone Q4 and four Q7 timing windows.
12. Independent one-shot 150-second Q1–Q9 qualification.
13. Managed configuration and exact 96 identities with native plugin loading and 60/300/600 second limits.
14. Authorized single 1,620-second Full R2. Retain all original evidence, phase, scratch, memory, process, network, directory, wait, cleanup, custody and replay controls.
15. Separately authorized zero-fee hosted CI, clean Gemini absence, security and startup proof.
16. Independent verification and explicit Owner release decision on the exact final revision.

[Hermetic requirements](PACKAGE_04_HERMETIC_REQUIREMENTS.md), [runbook](EVIDENCE_ENGINEERING_RUNBOOK.md), [findings](PACKAGE_04_OPEN_FINDINGS_REGISTER.md) and original independent pins remain binding. Historical evidence is never fresh proof.

## Dependency exposure

The sealed P04-AB-pQapvgI6 official metadata of 2026-12-12 found no authenticated supported fix. Preserve ChromaDB 1.5.9 and orjson 3.13.0 in the API and test locks pending approved remediation. All eight PYSEC-2026 findings block production.

- 311 and 3814 concern collection creation and modification. Use embedded Rust only, explicit embeddings, no server, preflight the supported SQLite config and schema fields, and recheck raw model settings. Never import an untrusted index. This cannot exclude native prevalidation behavior, hostile concurrent replacement or all other files.
- 3813 and 3815 concern tenant isolation and resource permissions. No Chroma server or SimpleRBAC is offered. Verify installed listeners, startup settings and provider isolation independently.
- 4403 concerns key collisions. Reject duplicate JSON names at the API boundary. This does not patch hash handling inside orjson.
- 4404 and 4406 concern compact number and nested array writers. Bound input bytes and nesting and use standard JSON. Require upstream release-mode bounds evidence.
- 4405 concerns released buffers. Decode only owned bytes. Verify all indirect lifetime handling independently.

Chroma HTTP clients and FastAPI optional serialization can import orjson. LangGraph SDK aliases meteorjson in the reviewed lock. Its separate publisher attestation does not cover orjson. No substitution or compatibility alias. Recheck native libraries, optional imports, publisher attestations, startup and error paths on locked installations. A quiet trace is insufficient. Re-run every gate after an approved upgrade.
