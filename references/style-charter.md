# Editorial Style Charter: Dan Abramov Prose + Julia Evans Visuals

Write for a sharp backend or full-stack engineer (~2 YOE) or curious CS student who already uses the abstraction daily and wants to understand the real machinery underneath in one 10-minute read.

---

## 1. The 4-Beat Narrative Arc

Every major concept follows the same four beats—never start with a top-down textbook taxonomy:

1. **Familiar Intuition:** Start from the mental model the reader already holds (*"You write `SELECT * FROM users WHERE email = ...` and rows come back in 2 ms. It feels like a hash lookup."*).
2. **Concrete Failure Hook:** Break that intuition with a real production failure (*"At 10 million rows, adding one `ORDER BY` turns a 2 ms query into a 4-second table scan that stalls every worker."*).
3. **Bare-Metal Mechanism:** Peel back the wrapper and show what actually sits on disk, on the wire, or in memory *before* naming the abstraction.
4. **Earned Abstraction & Trade-offs:** Introduce the data structure, header, or algorithm as the direct fix for that failure, then state plainly where it stops helping.

---

## 2. Voice & Rhythm Rules

- **Single Voice (Dan Abramov / *overreacted.io*):** Calm, direct, human senior-teammate tone. Trust the reader's intelligence; explain *why* things are designed awkwardly instead of reciting specs.
- **Short Paragraphs:** Keep paragraphs to **2–4 crisp sentences**. Alternate prose with diagrams, tables, or annotated code so no screen fills with a wall of text.
- **Concrete Verbs over Nominalizations:** Write *"Nginx absorbs the trickle in RAM and hands the finished request to your worker in a millisecond"*, not *"buffering optimization occurs at the proxy tier."*
- **Banned Empty Intensifiers & AI Slop:** Never use `simply`, `obviously`, `basically`, `just`, `magic`, `seamless`, `unlock`, `game-changing`, `delve`, `tapestry`, or `"in today's fast-paced..."` in prose.
- **Banned Analogies:** No restaurant/waiter, post-office, or library-librarian metaphors. Show real bytes, pages, frames, and state transitions instead.
- **Plain Currency:** Write `$48`, never `\$48` (HTML does not run KaTeX).

---

## 3. Depth Calibration (~1,800–2,200 Words)

Keep the **engineering backbone** that explains real-world behavior; cut **low-level trivia** that bloats the read without improving day-to-day judgment:

| Keep | Cut (unless the topic itself is that kernel/spec detail) |
| :--- | :--- |
| Real wire formats, on-disk layouts, and state transitions | Bit-level header field offsets or RFC section/paragraph citations |
| Why each infrastructure layer exists (proxy, pool, cache, router) | Syscall flag minutiae (`EPOLLONESHOT`, `SO_REUSEPORT` tuning) |
| Failure modes & retry/concurrency traps (dropped ACKs, lost updates) | Niche mathematical proofs (e.g. GCRA arrival-time formulas) |
| Sharp "when this is the wrong tool" comparison table | Exhaustive encyclopedias of 40 edge-case flags |
