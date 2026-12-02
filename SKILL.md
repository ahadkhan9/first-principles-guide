---
name: first-principles-guide
description: >-
  Write crisp, single-file HTML technical deep-dives in the Dan Abramov (overreacted.io)
  prose voice with Julia Evans-style static SVG diagrams. Use when creating a
  first-principles backend, CS, networking, cloud, or systems guide in html-docs/
  without burning tokens on CSS/JS boilerplate or heavy interactive emulators.
---

# First-Principles Editorial Guide

Author compact Markdown (~12–19 KB) and compile it into a self-contained, zero-dependency, warm-ivory/dark-mode HTML guide in `html-docs/` (or any output path). You never write CSS variables, sticky TOCs, clipboard JS, or raw SVG coordinates by hand.

> **Single-turn workflow:** Do not spawn multi-agent swarms for a single guide. One focused turn preserves one coherent voice and cuts token cost by ~70%.

---

## Core Workflow

1. **Lock Scope:** Plan **6–7 focused sections** targeting a **1,800–2,200 word** (~10 min) read.
2. **Draft Compact Source:** Create `html-docs-src/YYYY-MM-DD-<slug>.md` (~12–19 KB with 4–5 diagrams) using YAML frontmatter and the structured blocks below.
   - Read [Style Charter](references/style-charter.md) for the exact Dan Abramov prose arc and banned-word rules.
   - Read [Diagram & Block Spec](references/diagram-spec.md) for JSON schemas of all 5 SVG diagram primitives (`sequence`, `pipeline`, `lanes`, `concept-map`, `stack`).
3. **Compile & Audit in One Command:**
   ```bash
   python3 scripts/build_html.py html-docs-src/YYYY-MM-DD-<slug>.md \
     --out html-docs/YYYY-MM-DD-<slug>.html \
     --editorial --no-emulators
   ```
   *(Or run via `uv run --no-project scripts/build_html.py ...`.)*
   This compiles the standalone `.html`, generates the sticky TOC, inlines light/dark CSS + clipboard JS, renders all static SVG diagrams, and runs the zero-token mechanical audit (`scripts/audit_html.py`).
4. **Fix Any Audit Flag & Deliver:** Resolve any reported error (word bounds, banned intensifiers, invalid SVG/JSON, `&amp;` in `<h2>`), re-run `build_html.py`, and optionally run a 1-pass desktop + dark + mobile DOM check via Chrome DevTools using `scripts/devtools_check.js`. Present a clickable `file://` link to the compiled HTML.

---

## Frontmatter Contract

```yaml
---
title: Database Indexing & B-Trees, *from Disk Up*
eyebrow: First-Principles Guide · Storage & Databases
lede: One sentence hooking the reader's existing intuition before peeling it back.
date: 2026-12-02
kind: guide
themes: [databases, storage, backend]
cheat_sheet:
  - "# Topic — Mental Model"
  - "- Key takeaway 1"
---
```

- Wrap any words inside `title` with `*asterisks*` to render them in warm terracotta italic `<em>` inside `<h1>`.
- `cheat_sheet` is optional; when present, it powers the footer **Copy Mental-Model Cheat Sheet** button.

---

## Authoring Blocks Quick Reference

| Syntax | Output Component | Notes |
| :--- | :--- | :--- |
| `## Kicker \| Section Title {#id}` | `<section>` + `.sec-kicker` + `<h2>` + TOC item | Auto-numbered `01`, `02`, …; `{#id}` optional (auto-slugged). |
| ` ```diagram ` | Julia Evans–style static `<svg>` figure | Supports `sequence`, `pipeline`, `lanes`, `concept-map`, `stack`. |
| ` ```wire Title ` | Annotated two-column `.code-card` | Split lines with ` # annotation`; wraps cleanly on mobile/desktop; `Copy` keeps clean raw text. |
| ` ```sql Title ` | Standard `.code-card` with `<pre>` + `Copy` | Works for any language (`python`, `http`, `bash`, `json`, `sql`, `yaml`); keep lines ≤68 chars. |
| `:::note Title` | Callout box (`.note`, `.note.warn`, `.note.tip`) | Use `:::note[warn] Title` or `:::note[tip] Title` for variants. |
| `:::tldr Label` | Warm tinted summary strip (`.tldr`) | High-signal takeaway box; default label `"Key Takeaway"`. |
| `:::cards` | 2-column `.constraints` grid | Each `### Kicker \| Title` + paragraph becomes one `.c-card`. |
| `:::pairs` | 2-column `.pair-grid` | Use an even count of `### **A** vs **B**` pairs so rows stay balanced. |
| `:::compare` | 2-column tinted Before/After cards | `### [rust\|olive\|clay\|sky] Heading` + paragraphs inside `.compare-grid`. |
| `:::traces` | Stacked input + badge trace cards | `- \`input\` \| [yes:Badge] \| explanation` (mobile-safe, replaces cramped 3-col grids). |
| `:::steps` | Numbered walkthrough cards | `### Title` or `- **Title:** body` auto-numbered `01`, `02`, … inside `.step-list`. |
| `:::layers` | Vertical `.layers` breakdown | Each `- **Name:** description` becomes a `.layer` row. |
| `[yes:Yes]`, `[no:No]`, `[mid:Rare]` | Semantic pill `.badge` inside Markdown tables | Also `[neu:Label]`; tables with ≥4 columns auto-scroll cleanly on mobile. |

---

## Non-Negotiables

- **Zero JS emulators, quizzes, or sliders:** Teach with crisp prose, annotated code/wire blocks, and static SVG diagrams.
- **Zero external dependencies:** Never add `<script src>`, `<link href>`, or external fonts.
- **Zero banned filler:** Never write `simply`, `obviously`, `basically`, `just`, `magic`, `seamless`, or textbook throat-clearing in prose.
- **Clean headings & prose:** Write `and` instead of `&` inside `##` headings, and use plain `$` in prose (`$48`, never `\$48`).
