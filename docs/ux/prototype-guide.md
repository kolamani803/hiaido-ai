# Clickable Prototype Guide

## Scope

The suite in `../../prototypes/` provides clickable, dependency-free HTML/CSS/JS experiences for the UI surfaces required by Enterprise AI OS Master Build Spec v1.5 section 28 and the Architecture Pack:

- Command Center
- Connector Hub
- Dashboard Studio
- Approval Detail

The repository did not contain source copies of those specifications at implementation time, so the screens model the requested surface names and the governance/control-plane patterns described by this prototype brief. The Architecture Pack constraints represented here are visible domain boundaries, stable object identities, governed data semantics, an explicit human decision boundary, audit-oriented context, and no assumption that the UI itself executes an external action.

## Open the suite

From the repository root:

```sh
python3 -m http.server 8000
```

Open `http://localhost:8000/prototypes/index.html`. No dependency installation is required. Opening `prototypes/index.html` directly in a browser also works; relative links and local scripts are used throughout.

## Prototype contract

Every page:

- visibly labels `SIMULATION`;
- identifies displayed records as synthetic/demo data;
- uses semantic HTML links, buttons, inputs, and tables;
- supports native keyboard focus and visible `:focus-visible`;
- makes informational color states readable as text;
- avoids external fonts, packages, network calls, tracking, authentication, or persistence;
- links through the central suite index.

JavaScript only manages local UI feedback: search, tabs, connector state, widget selection/title editing, and simulated decisions. It never claims a real connection, save, publication, or approval.

## Useful review flows

1. **Index → Command Center → Approval Detail → Command Center**
   - Trace an aged request from portfolio signal into evidence and back to the queue.
2. **Index → Connector Hub**
   - Search cards, connect/disconnect an available demo connector, or diagnose a degraded one.
3. **Index → Dashboard Studio**
   - Focus a canvas widget, edit its title, change properties, save/publish locally, and reset.
4. **Approval Detail**
   - Add rationale and simulate either an approval or a request for changes.

## Keyboard checks

- Use `Tab` / `Shift+Tab` to move through controls.
- Confirm a clear focus outline on links, buttons, search, selects, checkboxes, and canvas widgets.
- Use `Enter` on links/buttons and `Enter` or `Space` on dashboard widgets.
- Use the queue tab buttons, then verify the corresponding panel appears.
- Responsive order remains logical because the DOM follows visual reading order.

## Local validation

No install or build is required. A lightweight standard-library check can inspect HTML files, same-file label requirements, and relative links:

```sh
python3 - <<'PY'
from html.parser import HTMLParser
from pathlib import Path

root = Path("prototypes")
files = sorted(root.glob("*.html"))
assert len(files) == 5, f"expected 5 pages, found {len(files)}"
errors = []

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        for key in ("href", "src"):
            if key in values:
                self.refs.append(values[key])

for page in files:
    text = page.read_text()
    if "SIMULATION" not in text:
        errors.append(f"{page}: missing SIMULATION label")
    if page.name != "index.html" and "DEMO DATA" not in text:
        errors.append(f"{page}: missing DEMO DATA label")
    parser = Links()
    parser.feed(text)
    for ref in parser.refs:
        if ref.startswith(("http:", "https:", "mailto:", "#")):
            continue
        target = (page.parent / ref).resolve()
        if not target.exists():
            errors.append(f"{page}: missing {ref}")

assert not errors, "\\n".join(errors)
print(f"Validated {len(files)} HTML pages and all local links.")
PY
```

## Known prototype limitations

- There is no backend, identity provider, authorization, persistence, analytics service, model service, or connector SDK.
- Search is client-side and filters cards by their visible text; selectors are illustrative rather than complete functional filtering.
- Dashboard catalog additions display confirmation but do not create a new canvas node.
- Charts, cost forecasts, connector health, people, evidence checks, and audit events are frozen fixtures.
- Browser refresh resets local state. There is no multi-user or concurrent-edit simulation.
- A screen reader and browser QA pass remains necessary before production use; CSS and semantic markup are strong foundations, but are not a certification.
