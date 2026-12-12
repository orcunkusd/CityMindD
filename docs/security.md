# CITYMIND Security Architecture

For the current private candidate, read the [eight open findings and release gates](PRIVATE_ENGINEERING.md), [trust boundary](LOCAL_RELEASE.md) and [operator authority](INVESTIGATION_GOVERNANCE.md). The dated ChromaDB decision below is historical.

## ChromaDB Security Decision

Decision date: 2026-12-03

CITYMIND retains ChromaDB as its embedded vector
storage engine for incident memory, semantic memory
and retrieval-augmented generation (RAG).

ChromaDB is accessed through PersistentClient.
A standalone ChromaDB HTTP server is not permitted
in the approved demo architecture.

## Dependency Vulnerability Status

Audited version: ChromaDB 1.5.9

The dependency audit reported five findings
representing four unique vulnerabilities:

- PYSEC-2026-311
- PYSEC-2026-3814
- PYSEC-2026-3815
- PYSEC-2026-3813

No fixed version was reported by the audit.

Status: OPEN - NOT REMEDIATED

## Compensating Security Controls

- Embedded PersistentClient architecture.
- No standalone ChromaDB HTTP service.
- No published ChromaDB port.
- Explicit application-managed embeddings.
- Semantic embedding compatibility validation.
- Separate incident and semantic collections.
- Private FastAPI backend.
- API authentication and role-based access control.
- Request rate limiting.
- Non-root container execution.
- Read-only container root filesystem.
- Linux capabilities dropped.
- No-new-privileges enforcement.
- Internal Docker network configuration.
- Persistent vector storage under /app/data/chroma.

## Runtime Verification

Verification date: 2026-12-03

- FastAPI container health: PASS.
- Streamlit container health: PASS.
- Dashboard HTTP health endpoint: PASS.
- Internal backend network configuration: PASS.
- Backend network membership: internal only.
- Dashboard network membership: frontend and internal.
- Dashboard to backend connectivity: PASS.
- Non-root execution: UID 10001.
- Persistent ChromaDB directory access: PASS.
- Embedded incident vector write: PASS.
- Embedded incident vector retrieval: PASS.

Vector operations used temporary synthetic data.
Existing memory records were not modified.

## Dual Network Architecture

The backend is connected exclusively to
citymind_internal, configured with internal: true.

The dashboard connects to both citymind_frontend
and citymind_internal.

Dashboard access is published only on
127.0.0.1:8502 in the local Docker configuration.

The frontend network permits external connectivity.
The backend retains its internal network boundary.

These checks do not establish vulnerability
remediation or production readiness.

Semantic memory runtime verification and
cross-restart persistence verification remain pending.

## Residual Risk

Compensating controls reduce the attack surface
but do not patch the underlying vulnerabilities.

Vulnerability-specific exploitability has not
been conclusively established for CITYMIND.

Embedded execution shares the backend process
security boundary.

Formal VEX status: UNDER INVESTIGATION.

## Deployment Policy

- Local development: permitted.
- Local isolated demo: permitted.
- Private cloud demo: conditional on security review.
- Public production: not approved.
- Multi-tenant production: not approved.

Investigation execution remains disabled in the
current Docker demo configuration.

Backend external network access is restricted in this
configuration. Future live integrations require
controlled outbound connectivity.

## Vulnerability Management

Dependency security scanning must remain enabled.

Known vulnerabilities must not be silently ignored
or represented as remediated.

Review upstream security advisories and fixed
versions before deployment and release.

## Risk Acceptance

ChromaDB retention is a project architecture
decision.

Production risk acceptance has not been granted.

Production release approval: FALSE
