# UX Personas

All names, organizations, systems, and scenarios below are fictional and represent product-design research fixtures, not actual users.

## Portfolio Operations Lead

**Primary job:** keep the enterprise AI portfolio safe, valuable, and within operating limits.

- **Goals:** detect drift and incidents early, triage by business impact, understand budget and SLO health, and move work into the correct owner queue.
- **Needs:** portfolio-level signals with evidence links; clear severity and ownership; recent trend rather than raw-event volume; one path from signal to intervention.
- **Constraints:** limited time, fragmented systems, and competing executive, risk, and delivery priorities.
- **Primary surfaces:** Command Center, Approval Detail.
- **Success signal:** an issue is diagnosed, routed, and acknowledged without reconstructing context from multiple tools.
- **Accessibility consideration:** status cannot rely on color alone; every severity signal has text and a symbol/pattern.

## AI Platform Administrator

**Primary job:** operate governed model, connector, and policy infrastructure.

- **Goals:** add approved integrations, inspect sync health, rotate credentials, enforce tenant boundaries, and resolve configuration drift.
- **Needs:** connection state, data freshness, exposed datasets, identity type, policy coverage, and audit history in the same workflow.
- **Constraints:** credentials and providers are sensitive; some fixes require vendor or data-owner coordination.
- **Primary surfaces:** Connector Hub, Command Center.
- **Success signal:** an administrator can distinguish provider availability, local policy failure, and data-source freshness before taking action.

## Risk and Governance Reviewer

**Primary job:** make consistent, evidenced decisions about AI changes and exceptions.

- **Goals:** understand requested change, evaluate policy and residual risk, capture rationale, and leave an attributable decision trail.
- **Needs:** concise impact summary; exact scope diff; policy checks with provenance; requester and owner context; reversible, explicit decision controls.
- **Constraints:** high review volume, incomplete business context, and strict separation between recommendation and human authority.
- **Primary surfaces:** Approval Detail, Command Center.
- **Success signal:** a reviewer can approve, request changes, or delegate with a rationale and without leaving the request.

## AI Product Owner

**Primary job:** improve adoption and business outcomes while remaining within cost, data, quality, and policy boundaries.

- **Goals:** inspect product outcomes, compare releases, prepare a change request, and demonstrate value to sponsors.
- **Needs:** outcome-to-run linkage, segment and period controls, estimated impact, and a clear remediation path when policy blocks a release.
- **Constraints:** product metrics may span multiple data systems and semantic definitions must be approved.
- **Primary surfaces:** Dashboard Studio, Command Center.
- **Success signal:** a product owner can compose and share a governed, decision-ready view without exporting sensitive data.

## Executive Sponsor

**Primary job:** decide where to invest, scale, pause, or intervene.

- **Goals:** see value, cost, adoption, risk, and reliability at portfolio level, then understand the evidence behind exceptions.
- **Needs:** low cognitive load, plain-language metrics, trend and target context, and drilled explanations.
- **Constraints:** infrequent use and no interest in technical implementation detail.
- **Primary surfaces:** published dashboards, Command Center.
- **Success signal:** the sponsor identifies the material exception and the accountable owner in under one minute.

## Shared persona requirements

- Persistent, visible simulation or environment status.
- Explicit owner, timestamp, source, and data classification for operational evidence.
- Keyboard-operable controls and visible focus.
- Descriptive status text in addition to color.
- Safe confirmation and audit semantics for consequential actions.
- Filters and controls that preserve context when moving between screens.
