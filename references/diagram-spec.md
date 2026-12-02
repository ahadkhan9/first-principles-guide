# Diagram & Custom Block Specification

All diagrams render to static, dark-mode-safe inline `<svg>` elements (`viewBox="0 0 700 H"`) using the warm-ivory palette.
Valid `tone` values: `neutral` (white/slate ink), `muted`, `oat`, `clay`, `olive`, `rust`, `sky`, `amber`. Sequence arrows also accept `slate` (maps to `neutral` dark ink).

> **Slot Character Budgets (auto-wrapped, but concise reads best):** Keep `pipeline.branches[].sub <= 32` chars, `stack.layers[].detail <= 38` chars, `concept-map.items <= 28` chars, and adjacent `sequence` arrow `text <= 28` chars. Long labels auto-wrap or get pill backdrops, and `audit_html.py` flags any text extending outside `viewBox`.

---

## 1. `sequence` — Multi-Lane Interactions & Races

Use for network handshakes, dropped ACKs, `Idempotency-Key` replays, `ETag` concurrency races, or OAuth flows (2–4 lanes).

````markdown
```diagram
{
  "type": "sequence",
  "label": "Diagram 4",
  "title": "Dropped ACK + Idempotency-Key Replay",
  "caption": "Reusing a key with a mismatched payload returns 422.",
  "lanes": [
    {"name": "Phone Client", "tone": "oat"},
    {"name": "Payments API", "tone": "oat"},
    {"name": "Ledger DB", "tone": "sky"}
  ],
  "steps": [
    {"from": 0, "to": 1, "text": "POST /payments · Key: k_89a", "tone": "clay"},
    {"from": 1, "to": 2, "text": "Charge $48 + save (k_89a -> 201)", "tone": "slate"},
    {"from": 1, "to": 0, "text": "201 Created lost", "tone": "rust", "drop": true, "drop_note": "Timeout in tunnel"},
    {"from": 0, "to": 1, "text": "RETRY · same Key: k_89a", "tone": "clay"},
    {"from": 1, "to": 1, "pill": "Found k_89a -> skip charge", "pill_tone": "olive"},
    {"from": 1, "to": 0, "text": "201 Created (Idempotent-Replayed: true)", "tone": "olive", "badge": "Charged once"}
  ]
}
```
````

- **Self-lane pill:** Set `from == to` (or omit `from`/`to` and set `pill_lane`) to place a pill directly on a lane lifeline.
- **Step pill after arrow:** Set `"pill": "v3 == v3 -> v4"` on a cross-lane step to attach a state badge below the arrow at `pill_lane` (defaults to `to`).
- **Background highlight bands:** Optional `"bands": [{"from_step": 0, "to_step": 2, "label": "PHASE 1", "tone": "clay"}]` renders behind lifelines and arrows automatically.

---

## 2. `pipeline` — End-to-End Architecture Flow

Use for 1-row or 2-row serpentine architecture chains (`nodes` auto-wrap at 5+ items, or pass explicit `rows`). Supports a nested `group` box and stacked right-hand `branches`.

````markdown
```diagram
{
  "type": "pipeline",
  "label": "Diagram 3",
  "title": "Browser to Postgres: One Request End to End",
  "caption": "Everything upstream shields your app workers from slow networks and bursts.",
  "rows": [
    {
      "heading": "EDGE INFRASTRUCTURE",
      "nodes": [
        {"title": "Browser", "sub": "DNS + TCP + TLS", "meta": "encrypted bytes"},
        {"title": "Reverse Proxy", "sub": "Nginx / Envoy", "meta": "slow-client buffer", "tone": "clay"},
        {"title": "Load Balancer", "sub": "ALB / L7", "meta": "health + route"},
        {"title": "API Gateway", "sub": "JWT + Rate Limit", "meta": "blocks 401/429", "tone": "clay"}
      ]
    },
    {
      "group": {
        "heading": "INSIDE YOUR APP SERVER",
        "nodes": [
          {"title": "Router", "sub": "/orders/:id"},
          {"title": "Middleware", "sub": "CORS, trace"},
          {"title": "Validator", "sub": "422 early"},
          {"title": "Handler", "sub": "logic + DTO", "tone": "olive"}
        ]
      },
      "branches_heading": "DATA & CACHE",
      "branches": [
        {"title": "DB Connection Pool", "sub": "warm sockets -> Postgres", "tone": "sky"},
        {"title": "Redis Cache", "sub": "sub-ms hot reads"}
      ]
    }
  ]
}
```
````

---

## 3. `lanes` — Horizontal Timelines & Concurrency

Use for comparing serial vs. multiplexed vs. independent execution (e.g., HTTP/1.1 vs. HTTP/2 vs. HTTP/3, or blocking I/O vs. event loop).

````markdown
```diagram
{
  "type": "lanes",
  "label": "Diagram 2",
  "title": "HTTP/1.1 -> HTTP/2 -> HTTP/3 on the Wire",
  "caption": "HTTP/3 isolates packet loss to the single stream that dropped.",
  "rows": [
    {
      "name": "HTTP/1.1",
      "sub": "1 request at a time",
      "blocks": [
        {"text": "Req A (slow)", "tone": "clay"},
        {"text": "waiting...", "tone": "muted", "dashed": true},
        {"text": "Req B", "tone": "sky"}
      ]
    },
    {
      "name": "HTTP/3",
      "sub": "QUIC over UDP",
      "tone": "olive",
      "tracks": [
        {"label": "Stream A", "blocks": [{"text": "A1", "tone": "clay"}, {"text": "A2 lost", "tone": "rust", "bold": true}, {"text": "retry A2", "tone": "muted", "dashed": true}]},
        {"label": "Stream B", "blocks": [{"text": "B1", "tone": "sky"}, {"text": "B2", "tone": "sky"}], "note": "Finishes without waiting"}
      ]
    }
  ]
}
```
````

---

## 4. `concept-map` — Connected State Panels

Use for 2–3 conceptual domains exchanging data (e.g., Client Application State ↔ Wire Representation ↔ Server Resource State).

````markdown
```diagram
{
  "type": "concept-map",
  "label": "Diagram 1",
  "title": "Resource vs. Representation vs. State",
  "arrows": "bidirectional",
  "footer_note": "A resource (/orders/42) is a conceptual noun, not a database table.",
  "cards": [
    {"kicker": "CLIENT", "title": "Application State", "items": ["Viewing Order #42", "Holds auth token"]},
    {"kicker": "ON THE WIRE", "title": "Representation", "tone": "clay", "dashed": true, "items": [{"code": ["{\"id\": 42,", " \"status\": \"shipped\"}"]}, "ETag: \"v4\""]},
    {"kicker": "SERVER", "title": "Resource State", "items": ["URI: /orders/42", "Postgres + Redis"]}
  ]
}
```
````

---

## 5. `stack` — Vertical Layer & Comparison Stacks

Use for single-column abstraction stacks or 2-column Before/After / Structure comparisons (e.g., Heap Table vs. B-Tree Page Layout).

````markdown
```diagram
{
  "type": "stack",
  "label": "Diagram 5",
  "title": "Heap Scan vs. B-Tree Lookup",
  "columns": [
    {
      "heading": "Heap Table (No Index)",
      "tone": "rust",
      "layers": [
        {"name": "Page 0", "detail": "Check every tuple sequentially", "badge": "O(N)"},
        {"name": "Page 1..K", "detail": "Read gigabytes from disk"}
      ]
    },
    {
      "heading": "B+Tree Index",
      "tone": "olive",
      "layers": [
        {"name": "Root Page", "detail": "Binary search key ranges", "badge": "1 read"},
        {"name": "Leaf Page", "detail": "Follow TID pointer to heap", "badge": "O(log N)"}
      ]
    }
  ]
}
```
````

---

## 6. Wire Blocks, Callouts, Grids & Table Badges

- **Annotated Wire Block (` ```wire Title `):** Put ` # comment` at the end of any line to render a right-hand explanation while keeping the `Copy` button pure. Empty lines inside HTTP wire blocks render `\r\n (blank line)`; empty lines inside non-HTTP blocks (SQL plans, logs) render a subtle visual spacer. Long wire tokens wrap cleanly on desktop and mobile (`white-space: pre-wrap; overflow-wrap: anywhere`).
- **Code Blocks (` ```sql Title `):** Keep lines ≤68 characters so desktop cards never scroll horizontally.
- **Note Callout & TL;DR Strip:** `:::note Title` (`:::note[warn]`, `:::note[tip]`) and `:::tldr Summary Label`, closed by `:::`.
- **2-Col Concept Cards (`:::cards`):** Put `### Kicker | Card Name` + body inside `:::cards` ... `:::`. Use an even count (2, 4, 6) for balanced rows.
- **2-Col Pair Cards (`:::pairs`):** Put `### **401** Unauthorized vs. **403** Forbidden` + paragraphs inside `:::pairs` ... `:::`. Supports inline `` `code` `` in `###` headings; always author an **even number of `###` pairs (2, 4, …)** so the 2-column grid has no orphan half-row.
- **2-Col Tinted Compare (`:::compare`):** Put `### [rust] Before` / `### [olive] After` + paragraphs inside `:::compare` ... `:::` (`rust`, `olive`, `clay`, `sky`).
- **Stacked Trace Cards (`:::traces`):** Put `- \`GET /orders/42\` | [yes:200 OK] | Cache hit at edge` lines inside `:::traces` ... `:::` instead of cramped 3-column trace grids.
- **Numbered Steps (`:::steps`):** Put `### Step Title` + body (or `- **Step Title:** body`) inside `:::steps` ... `:::`.
- **Layer List (`:::layers`):** Put `- **Layer Name:** Description` bullets inside `:::layers` ... `:::`.
- **Table Badges:** Inside Markdown table cells, write `[yes:Yes]`, `[no:No]`, `[mid:Rare]`, or `[neu:Note]`. Tables with ≥4 columns automatically get `class="wide"` (`min-width: 600px`) inside a horizontal scroll wrapper.
