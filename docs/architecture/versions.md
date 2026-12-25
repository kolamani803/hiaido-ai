# Version and compatibility baseline

| Item | M1 baseline | Status |
|---|---|---|
| Product specification | Enterprise AI OS Master Build Specification v1.5 | Controlling input |
| Architecture/design pack | v1.0 | Controlling input |
| Phase 0 package | 0.1.0 (documentation proposal) | This repository |
| API | `/api/v1` target | Planned, not frozen |
| Backend language | Python 3.12 | Selected working baseline |
| Backend framework | FastAPI; exact major TBD | Working target; exact version after install/verification |
| Frontend runtime | Node 22 active LTS | Selected working baseline |
| Frontend language | TypeScript in `strict` mode | Selected working baseline |
| Frontend framework | Next.js; exact major TBD | Working target; exact version after install/verification |
| JavaScript package manager | pnpm 10 | Selected working baseline |
| Python package/project manager | uv 0.13.x | Selected working baseline; exact patch pending lock |
| Database | PostgreSQL 16 | Selected working baseline; exact managed version/image pending |
| MCP protocol/spec | Exact revision TBD | Pin only after revision/package compatibility verification |
| A2A protocol/spec | Exact revision TBD | Pin only after revision/package compatibility verification |
| Container base | TBD hardened vendor-supported image | Selection deferred to implementation |
| OpenTelemetry semantic conventions | Exact revision TBD | Planned; pin at instrumentation implementation |
| Terraform/provider versions | N/A | Hosting deferred |
| Supported browser/client | N/A for M1 | API-first; client tooling TBD |

## Version policy

- Pin exact runtime, package, database, and container digests in release manifests.
- Security updates may advance patch versions without API change; record deviations.
- Reproducible release evidence must identify source commit, dependency lock hashes,
  build image digest, test report, SBOM, and configuration checksum.
- No third-party model version is implied by this document. Approved model versions
  are tenant/policy configuration and must be captured in invocation evidence.

## ## Verification boundary

The selected values are Phase 0 working baselines, not claims that a toolchain is
installed, tested, current, supported by a hosting platform, or vulnerability-free.
In particular, the exact FastAPI and Next.js majors and the MCP/A2A revisions are
intentionally not called “current” or “stable” until dependency metadata and official
protocol revisions are verified and recorded with a source date. The lockfiles and
install-time resolution will become the authoritative exact versions.

The API prefix, schema migration tool, worker/queue implementation, observability
backend, container image, browser matrix, hosting runtime, and cloud provider remain
unresolved. Replace TBD values with reviewed exact versions before the architecture
and build-readiness gates; retain verified source/lock checksums in release evidence.
