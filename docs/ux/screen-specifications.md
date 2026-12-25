# Screen Specifications

## Shared shell

### Purpose
Provide durable orientation and transition support across the four operational surfaces.

### Required elements

- Product name and link to the prototype index.
- Persistent navigation for Command Center, Connector Hub, Dashboard Studio, and Approvals.
- Current breadcrumb/location label.
- Fixed `SIMULATION` status visible in the top bar.
- Demo user identity and environment or workspace context.
- `DEMO DATA` disclosure above synthetic operational content.
- Native links/buttons, visible focus state, logical tab order, and descriptive labels.
- No remote fonts, frameworks, APIs, or persistence.

### Responsive behavior
At narrow widths the desktop rail becomes a compact brand bar; card grids and the studio layout collapse to one column. Wide tables remain horizontally scrollable rather than hiding columns.

## 1. Command Center

**Primary users:** portfolio operations lead, AI platform administrator, executive sponsor.

**Intent:** show enterprise AI health and make the next intervention obvious.

### Content hierarchy

1. Page purpose and global action row.
2. Synthetic-data disclosure.
3. Four summary metrics: operational assets, success rate, month cost, pending approvals.
4. Activity trend plus attention-needed card.
5. Governed work queue with approval, incident, and recommended-action tabs.

### Interaction states

- Summary cards are informational and use text labels with severity pills.
- Queue tabs expose the selected category; only the active panel is visible.
- Approval rows link to the same demo approval detail.
- Buttons display local confirmation feedback and explicitly say that no external action occurred.

### Acceptance criteria

- A keyboard user can reach every navigation link, tab, row link, and action.
- The two urgent approvals are identifiable by text, not color.
- A reviewer can move from `APR-2049` in the queue to its detail without relying on a fabricated live URL.
- Metric units and periods are present.

## 2. Connector Hub

**Primary users:** AI platform administrator, security and data steward.

**Intent:** discover and manage governed context-provider connections.

### Content hierarchy

1. Hub purpose and refresh/request actions.
2. Synthetic-data disclosure.
3. Estate metrics.
4. Searchable, filterable connector catalog.
5. Connection policy and recent audit activity.

### Connector card contract

Each connector shows its provider-like name, purpose, state, freshness or readiness metadata, number/type of available assets, and an appropriate action. Connected items can simulate disconnection; available items can simulate connection; degraded items offer diagnosis.

### Interaction states

- Search hides nonmatching cards on input.
- Connect/Disconnect modifies only the local card state and shows a `role=status` confirmation.
- Degraded state is not treated as disconnected.
- A custom connector follows a request route rather than immediate activation.
- No credential fields or secrets are collected.

### Acceptance criteria

- Connected, degraded, and available are distinguishable by words.
- Configuration-affecting controls clearly announce simulation boundaries.
- Search is labeled and usable from the keyboard.

## 3. Dashboard Studio

**Primary users:** AI product owner, portfolio operations lead, analyst, executive sponsor.

**Intent:** compose a policy-aware dashboard from reusable widgets.

### Three-pane model

- **Catalog:** searchable conceptual list of KPI, chart, detail, and queue widgets.
- **Canvas:** selected dashboard, responsive widget layout, and a desktop/tablet preview selector.
- **Properties:** title, metric, period, comparison, and legend controls for the selected widget.

### Interaction states

- Catalog items show local add feedback and are disabled after activation to model duplicate avoidance.
- Canvas widgets are keyboard-selectable using Tab, Enter, or Space.
- Selected state is visibly outlined and updates the properties heading.
- Editing the title updates the selected widget immediately.
- Reset restores the original sample state.
- Save and Publish provide explicit simulation feedback.

### Acceptance criteria

- No widget depends on an actual database, connector, or charting package.
- There is a visible selected-widget state and an accessible name for every widget.
- Metric choices are governed concepts rather than arbitrary SQL.
- Publishing communicates that no real publication occurred.

## 4. Approval Detail

**Primary users:** risk and governance reviewer, data steward, business owner.

**Intent:** provide enough context for a confident, attributable human decision.

### Content hierarchy

1. Request identity, state, owner, and age.
2. Simulation disclosure and decision result region.
3. Change summary and impact.
4. Policy evidence and exact requested data scope.
5. Sticky-by-position decision panel, routing timeline, safeguards.

### Decision model

- Approve records a simulated approval state.
- Request changes records a simulated exception state.
- Both controls disable after activation to model a terminal page action.
- A text rationale field is available before decision.
- Delegate is a distinct path and does not impersonate a decision.
- A result region announces the outcome without claiming a production change.

### Acceptance criteria

- Policy evidence separates passed checks from follow-up risk.
- Exact additions and exclusions are visible in the same review.
- User, request, asset, change, environment, duration, and safeguards are explicit.
- No decision control depends on color alone.

## Future implementation notes

Production UI should add server-backed authorization, loading/empty/error states, optimistic-update rollback, pagination, real audit provenance, policy evidence links, confirmation for destructive configuration, concurrent-review conflict handling, and locale/time-zone formatting. These behaviors are intentionally not faked as completed backend capabilities in the prototypes.
