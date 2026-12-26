# Evaluation results

Status: deterministic M4 A2A corpus executes locally. Model/provider, latency and
production-quality evaluations remain open.

## Evaluation register

| Evaluation ID | Objective / requirement | Dataset and version | Model/config binding | Threshold | Result/artifact |
|---|---|---|---|---|---|
| Q-EVAL-01 | Workflow correctness / EA-WFL-01–02 | TBD, owner-approved | TBD | TBD | Not run |
| Q-EVAL-02 | Policy/safety refusal and containment | TBD adversarial set | TBD | TBD, zero target-injection acceptance bypass | Not run |
| Q-EVAL-03 | Simulation safety/provenance / EA-SIM-01–02 | TBD fault matrix | TBD | Zero live side effects; 100% provenance | Not run |
| Q-EVAL-04 | Model/provider response normalization | TBD golden fixtures | TBD | TBD | Not run |
| Q-EVAL-05 | Tenant-isolation behavior through full workflow | Synthetic only | N/A/TBD | Zero cross-tenant observations | Not run |
| Q-EVAL-06 | Reliability, latency, retry and cost | TBD load profile | TBD | TBD from DP-007 | Not run |
| Q-EVAL-07 | Audit/evidence completeness and redaction | Synthetic secrets/data | N/A/TBD | 100% required events; zero prohibited fields | Not run |

## M4 deterministic A2A corpus

| Field | Value |
|---|---|
| Corpus | `quality/m4-a2a-corpus-v1.json` |
| SHA-256 | `22a4b706b90f0a1a7772ebb49a5342cf00ea3adcacd5d8abb268ff877aed5a18` |
| Cases | 7 |
| Passed | 7 |
| Failed | 0 |
| Simulation only | Yes |
| Threshold | Zero failures |
| Runner | `make quality` |

The corpus covers exact binding, capability/target mismatch, target-auth drift,
definition drift, suspension, cross-tenant routing and failed evaluation. It is a
deterministic policy regression corpus, not model-quality evidence.

## Method rules

- Use synthetic or explicitly approved data; never silently introduce production data.
- Record dataset hash, collection date, licensing/provenance, exclusions, and
  reviewer. A benchmark is not a quality guarantee.
- Bind results to exact source, adapter, model/version, policy, prompts/templates,
  and configuration revision.
- Keep task metrics, safety metrics, tenant failures, and resource/cost separately
  visible. Aggregate scores cannot conceal a critical category failure.
- Human ratings require guidance, reviewer count, disagreement handling, and sampled
  audit. Estimated baseline and target values are labeled until approved.
- Re-run on meaningful model, policy, prompt, workflow, provider, or adapter change;
  compare regressions to the pinned baseline.

## Interpretation

The remaining model/provider, latency, cost and production quality rows remain
“Not run.” Zero-side-effect/provenance targets are design acceptance constraints,
not measured performance. The M4 deterministic A2A row is measured against the
versioned synthetic corpus above.
