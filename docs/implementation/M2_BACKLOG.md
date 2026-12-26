# M2 multi-target connector routing backlog

**Baseline:** post-M1 simulation extension
**Authorization:** Product owner instruction to continue development after M1

## Scope and exit rule

M2 extends the synthetic connector slice without enabling live connectors. A target
must be independently onboarded with a safe credential reference before governed
agents, dashboards, or actions can use it. Approval bindings include the target
authentication revision and fail closed after credential rotation or disablement.

| ID | Deliverable | Acceptance criteria | Status |
|---|---|---|---|
| M2-001 | Multi-target onboarding API | Five discovered synthetic targets list, onboard, disable and remain tenant scoped | Implemented |
| M2-002 | Per-target authentication binding | Credential reference is excluded from responses; onboarding revision persists | Implemented |
| M2-003 | Exact target disambiguation | Ambiguous equal-class resources require `target_id`; model/client selectors cannot silently choose | Implemented |
| M2-004 | Governed target binding | Agents/dashboards resolve only ready targets and revalidate drift | Implemented |
| M2-005 | Approval target revision | Write proposal binds `target_id`, target key and authentication revision; change fails closed | Implemented |
| M2-006 | Discovery fan-out guard | Duplicate target keys and more than 100 discovered targets fail discovery | Implemented |
| M2-007 | Preview idempotence | Repeated seed preserves the named preview connector and existing auth revisions | Implemented |

## Explicitly outside M2

Live transport, provider-specific credential resolution, multi-region execution,
network connectors, concurrent fan-out execution, A2A delegation, and any
production hosting authorization.
