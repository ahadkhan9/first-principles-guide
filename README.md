# First-Principles Guide Skill

A zero-dependency agent skill and Markdown-to-HTML compiler for producing crisp, standalone single-file technical guides in the **Dan Abramov** (*overreacted.io*) prose voice with **Julia Evans**–style static SVG diagrams.

Instead of burning LLM tokens regenerating 60% repeated CSS, dark-mode variables, sticky TOCs, clipboard JS, and raw SVG coordinates on every guide, you author a compact `~12–20 KB` Markdown file and compile a portable `~65–75 KB` standalone `.html` file in one command — **~72% fewer authored tokens**, consistent mobile/desktop aesthetics, and deterministic verification.

---

## What Is Included

```text
first-principles-guide/
├── SKILL.md                        # Operating instructions for AI agents
├── assets/
│   ├── editorial.css               # Warm-ivory + dark-mode tokens, mobile & print styles
│   ├── editorial.js                # Progress bar, TOC spy, theme toggle, clipboard copy
│   └── shell.html                  # Standalone single-file HTML wrapper
├── references/
│   ├── style-charter.md            # 4-beat narrative arc, voice, and depth calibration
│   └── diagram-spec.md             # Schemas for all 5 SVG primitives & editorial blocks
├── scripts/
│   ├── diagrams.py                 # Pure-Python static SVG generator (5 primitives)
│   ├── build_html.py               # Zero-dep Markdown / fragment -> HTML compiler
│   ├── audit_html.py               # Zero-token mechanical QA & editorial gate
│   ├── devtools_check.js           # Optional Chrome DevTools DOM/SVG bounding-box check
│   └── install_global.sh           # Symlink installer for local coding agents
└── examples/
    ├── database-indexing-first-principles.md
    ├── database-indexing-first-principles.html
    ├── gcp-cloud-run-first-principles.md
    └── gcp-cloud-run-first-principles.html
```

---

## Install

### Option A: `skills` CLI
```bash
npx skills add ahadkhan9/first-principles-guide
```

### Option B: Clone & Link Globally
```bash
git clone https://github.com/ahadkhan9/first-principles-guide.git
cd first-principles-guide
./scripts/install_global.sh
```

Zero `pip` or `npm` packages are required — `scripts/build_html.py`, `scripts/diagrams.py`, and `scripts/audit_html.py` run on pure **Python 3 stdlib** (`node` is used optionally by `audit_html.py` to syntax-check inline `<script>` blocks).

---

## Quick Start

Compile and mechanically audit any guide in one command:

```bash
python3 scripts/build_html.py examples/database-indexing-first-principles.md \
  --out /tmp/database-indexing.html \
  --editorial --no-emulators
```

Run the auditor standalone on any `.html` file:

```bash
python3 scripts/audit_html.py examples/gcp-cloud-run-first-principles.html \
  --editorial --no-emulators
```

---

## Authoring Primitives

### 5 Static SVG Diagrams (` ```diagram `)
All diagrams render to dark-mode-safe, accessible inline `<svg>` figures with automatic text wrapping and `>= 6px` horizontal padding inside boxes:
1. **`sequence`** — multi-lane interactions, background highlight `bands`, dropped-packet `×` markers, and lifeline-masked labels.
2. **`pipeline`** — 1- or 2-row serpentine architecture chains with nested groups and stacked right-hand branches.
3. **`lanes`** — horizontal concurrency/timeline comparisons (e.g. HTTP/1.1 vs HTTP/2 vs HTTP/3, or request-only vs always-allocated CPU).
4. **`concept-map`** — 2–3 connected conceptual cards with inner code/text pills.
5. **`stack`** — 1- or 2-column layered comparisons with right-aligned status badges.

### Editorial Blocks
- **` ```wire Title `** — Two-column annotated raw HTTP, SQL `EXPLAIN`, or wire dumps (`# comment` splits explanation into the right rail while keeping `Copy` pure; wraps cleanly on mobile and desktop).
- **`:::tldr` / `:::note`** — Summary strip and `warn`/`tip` callouts.
- **`:::cards` / `:::pairs` / `:::compare`** — 2-column responsive grids for constraints, concept pairs, and tinted Before/After comparisons.
- **`:::traces` / `:::steps` / `:::layers`** — Stacked trace cards (input + badge + note), numbered walkthrough steps, and layer breakdowns.
- **Tables with `[yes:...]`, `[no:...]`, `[mid:...]`, `[neu:...]`** — Semantic pill badges inside mobile-scrollable wrappers.

---

## Examples Included

| Example Guide | Source | Compiled Output | Token/Boilerplate Reduction |
| :--- | :--- | :--- | :--- |
| **Database Indexing & B-Trees** | [`.md`](examples/database-indexing-first-principles.md) | [`.html`](examples/database-indexing-first-principles.html) | `18.7 KB` → `70.4 KB` (**73.4%** eliminated) |
| **Google Cloud Run** | [`.md`](examples/gcp-cloud-run-first-principles.md) | [`.html`](examples/gcp-cloud-run-first-principles.html) | `20.4 KB` → `73.1 KB` (**72.1%** eliminated) |

---

## License

MIT — see [LICENSE](LICENSE).
