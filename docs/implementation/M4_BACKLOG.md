# M4 quality and release-hardening backlog

**Baseline:** post-M3 quality extension
**Authorization:** Product owner instruction to continue development

## Scope and exit rule

M4 makes deterministic quality and release behavior executable without introducing
live models, providers, customer data, or production permissions.

| ID | Deliverable | Acceptance criteria | Status |
|---|---|---|---|
| M4-001 | Deterministic A2A corpus | Versioned synthetic corpus covers exact binding, mismatch, drift, suspension, tenancy and failed evaluation | Implemented |
| M4-002 | Corpus runner | Result binds case count, pass/fail and SHA-256 corpus hash | Implemented |
| M4-003 | UI state model | M1/M2 journey exposes loading, ready, empty, denied and error states with live regions | Implemented |
| M4-004 | Accessibility contract | Page language, titles, landmarks, labels, keyboard focus and reduced motion remain executable checks | Implemented |
| M4-005 | Release evidence generator | SBOM and hash manifest generate deterministically from the locked repository | Implemented |
| M4-006 | Container vulnerability gate | CI scans the built preview image for fixable critical/high vulnerabilities and uploads evidence | Implemented in CI; run pending |
| M4-007 | Browser state evidence | Empty selection and denied approval states verified in a real browser | Implemented |

## Remaining release gates

Named Architecture/Security approval, immutable CI artifact publication, approved
SLOs/performance profile, model quality thresholds, deployment/rollback rehearsal,
and legal/compliance reviews remain outside M4.
