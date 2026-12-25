# Navigation Map

## Information architecture

```text
Enterprise AI OS
├── Operate
│   ├── Command Center
│   │   ├── Portfolio overview
│   │   ├── Governed work queue
│   │   ├── Incidents
│   │   └── Recommended actions
│   ├── Connector Hub
│   │   ├── Connector inventory
│   │   ├── Search and filters
│   │   ├── Connection policy
│   │   └── Diagnostic activity
│   └── Approval detail
│       ├── Request summary
│       ├── Impact
│       ├── Policy evidence
│       ├── Data scope
│       └── Decision
└── Analyze
    └── Dashboard Studio
        ├── Widget catalog
        ├── Editing canvas
        ├── Properties
        └── Publish
```

The persistent left rail is the product-navigation layer. The top bar contains location and page-local context, while each page heading contains actions that apply to the current screen. In responsive layouts, the rail collapses to a brand bar and page-to-page links remain reachable through the prototype index.

## Prototype routes

| Entry point | Route | Destination and purpose |
| --- | --- | --- |
| Prototype index | `prototypes/index.html` | Suite entry and simulation briefing |
| Global nav | `prototypes/command-center.html` | Portfolio operational overview |
| Global nav | `prototypes/connector-hub.html` | Enterprise integration management |
| Global nav | `prototypes/dashboard-studio.html` | Governed dashboard composition |
| Global nav | `prototypes/approval-detail.html` | Human review and approval |
| Command Center request row | `command-center.html` → `approval-detail.html` | Continue from queue into evidence review |
| Approval breadcrumb/Back to queue | `approval-detail.html` → `command-center.html` | Return without losing conceptual task flow |
| Any screen suite link | page → `index.html` | Switch prototype scenario |

## Context continuity rules

1. Use named, stable identifiers (`APR-2049`, `INC-0182`, connector names) in transitions and detail breadcrumbs.
2. Preserve business object identity across list, overview, and detail views.
3. Keep “return to queue” visible on an approval detail rather than relying only on browser history.
4. Separate preview or simulated decisions from the product's eventual production actions.
5. Use distinct verbs: **Diagnose** for read-only investigation, **Connect/Disconnect** for configuration, **Save draft** for authoring, and **Approve/Request changes** for governance.

## Architecture boundaries represented

- UI shells consume synthetic read models; no prototype action reaches a backend.
- Connectors, policy, run telemetry, cost, and approvals appear as separate domains, joined by stable identifiers.
- Human governance remains a distinct decision boundary; automation supplies evidence and forecasts but never silently approves.
- Dashboard widgets use governed semantic metrics instead of embedded raw data-source definitions.
- The prototype index is a QA and design-review artifact, not a production route.
