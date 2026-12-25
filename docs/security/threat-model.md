# Phase 0 threat model

Status: preliminary target-state analysis; no implementation or penetration test exists.

## Assets and security objectives

| Asset | Objective |
|---|---|
| Tenant data and prompts | Confidentiality, isolation, bounded retention |
| Workflow definitions and policy | Integrity, provenance, non-bypassability |
| Credentials and provider secrets | Confidentiality; no log or payload exposure |
| Audit and evaluation evidence | Integrity, completeness, traceability |
| Provider/model budget | Authorized, rate-limited use |
| Simulation output | Clear non-production provenance; no external side effects |

## Entry points and trust boundaries

Internet/client → API; API → policy/database; API/worker → model/connector; identity
provider → token validation; operator → deployment/configuration; database owner →
migration/maintenance. Cross-tenant and provider boundaries are treated as hostile.

## Threat register

| ID | Threat/abuse | Controls in target design | Residual risk / acceptance |
|---|---|---|---|
| TH-01 | Token forged/expired/membership spoofed | Issuer/audience/signature/expiry validation; tenant membership lookup; short-lived tokens | Token/JWKS failure tests |
| TH-02 | Cross-tenant query or IDOR | Trusted tenant context, RLS on all tenant tables, 404 hiding, composite FKs | AT-SEC-01 and adversarial DB/API tests |
| TH-03 | Client injects arbitrary provider/model/URL | Server-owned target selector; schema rejection; allow-list and network egress | AT-SEC-04 |
| TH-04 | Prompt/config injection redirects workflow behavior | Typed steps, immutable definitions, policy re-check, provider-specific escaping | Content-filter and adversarial tests TBD |
| TH-05 | Simulation causes real side effect | Separate mode, side-effect-free adapters, target capability check, no live credentials | AT-SEC-05; failure-closed required |
| TH-06 | Replay or duplicate mutation | Idempotency keys, transactional outbox, stable operation identity | Concurrency/restart tests |
| TH-07 | Secret leakage | Secret manager, redaction, strict log schemas, trace sampling review | Secret-scan and log tests |
| TH-08 | Audit tampering/incomplete events | Append-only path, privileged separation, immutable correlation fields, retention | Integrity monitoring tests |
| TH-09 | Provider or connector compromise | Timeouts, quotas, least privilege, egress allow-list, response normalization | Provider outage and malformed response tests |
| TH-10 | Excessive spend/DoS | Per-tenant/actor/provider limits, queues, circuit breakers, budget policy | Capacity and abuse baselines TBD |
| TH-11 | Supply-chain compromise | Locked dependencies, signed/provenance builds, SBOM and scanning gate | CI controls unimplemented |
| TH-12 | Privileged misuse or recovery bypass | RBAC, MFA/short-lived operator access, break-glass logging, dual control for exports | Operating control pending |
| TH-13 | Sensitive persistence beyond policy | Data classification, retention jobs, encryption, tenant/config checks | Exact retention matrix TBD |

## Launch-blocking conditions

No live M1 launch if: any RLS bypass is reachable from request/worker roles; target
selection can be controlled by arbitrary client input; a simulation can access a live
side-effecting credential; high/critical dependency findings lack disposition; audit
events can be modified through normal roles; or tenant deletion/export behavior is
undefined. Risk acceptance requires a named owner, expiry, and compensating control.

## Required later security work

Design review and code review; SAST, dependency, secret, image, and IaC scanning;
tenant-isolation adversarial tests; authentication and authorization abuse cases;
simulation capability verification; penetration test; privacy/retention review; and
incident response exercise.
[`SECURITY_TEST_RESULTS.md`](SECURITY_TEST_RESULTS.md) is the evidence index, not
evidence.
