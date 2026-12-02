---
title: Database Indexing & B-Trees, *from Disk Up*
eyebrow: First-Principles Guide · Storage & Databases
lede: Your WHERE clause feels like a hash lookup at 10,000 rows and stalls the whole database at 10 million because disks don't read rows—they read 8 KB pages.
date: 2026-12-02
kind: guide
themes: [databases, storage, backend]
cheat_sheet:
  - "# Database Indexing & B-Trees — Mental Model"
  - "- Databases read and write 8 KB pages, not individual rows."
  - "- A 500-way B+Tree holds 125M keys in 3 page hops; top levels stay pinned in RAM."
  - "- B+Trees link leaf pages horizontally for range scans and store TID pointers (or rows in clustered tables)."
  - "- Secondary indexes trigger random heap I/O unless covered by INCLUDE columns (Index-Only Scan)."
  - "- Composite index rule: equality predicates first, single range predicate last, leftmost prefix mandatory."
  - "- Every extra index multiplies write amplification (extra tree updates + WAL bytes + page splits)."
---

## The Illusion | Your Query Reads Pages, Not Rows {#pages-and-heaps}

You run `SELECT id, plan FROM users WHERE email = 'ada@acme.io'` in staging and Postgres replies in 1.4 milliseconds. It feels like looking up a key in an in-memory Python `dict`.

Six months later, that table hits 15 million rows. Someone ships an admin filter on `WHERE signup_source = 'referral'`, and one query stalls four API workers for six seconds while disk read IOPS pin at 100%.

What changed isn't your SQL—it's the physical layout of the table. Relational engines like Postgres and InnoDB don't store rows in an indexed array; they append rows into an unsorted **heap file** sliced into fixed **8 KB pages** (16 KB in InnoDB).

Even when your query wants one 80-byte user row, the storage engine cannot fetch 80 bytes from an SSD. It asks the OS for the whole 8 KB page, loads it into an in-memory **buffer pool**, and scans the page's slot array in RAM. Without an index, finding one matching row means loading every page in the heap file from first to last.

```wire Postgres EXPLAIN (ANALYZE, BUFFERS) — Unindexed Heap Scan
EXPLAIN (ANALYZE, BUFFERS) SELECT id, plan FROM users WHERE signup_source = 'referral'; # 15M-row table, no index
Seq Scan on users  (cost=0.00..312450.00 rows=412 width=24) # Scans every heap page sequentially
  Filter: (signup_source = 'referral') # Evaluates predicate in CPU per tuple
  Rows Removed by Filter: 14999588 # 99.997% of inspected rows thrown away
  Buffers: shared hit=1240 read=161210 # 162,450 x 8 KB pages touched (~1.27 GB)
Execution Time: 5842.19 ms # Bound by storage throughput, not CPU
```

Look at that `Buffers` line. Postgres touched `162,450` pages—more than 1.27 GB of data—only to return 412 rows. Most of those bytes were cold on disk (`read=161210`), evicting hot working pages out of the buffer pool for every other query on the box.

```diagram
{
  "type": "stack",
  "label": "Diagram 1",
  "title": "Heap Table Scan vs. B+Tree Index Lookup",
  "caption": "An index replaces an O(N) scan of gigabytes with three 8 KB page reads.",
  "columns": [
    {
      "heading": "Heap Table (No Index)",
      "tone": "rust",
      "layers": [
        {"name": "Page 0", "detail": "Load 8 KB page, check 90 tuples", "badge": "read"},
        {"name": "Page 1..162,448", "detail": "Stream 1.27 GB off SSD", "badge": "O(N)"},
        {"name": "Page 162,449", "detail": "Evicts hot buffer pool pages", "badge": "5.8 s"}
      ]
    },
    {
      "heading": "B+Tree Index",
      "tone": "olive",
      "layers": [
        {"name": "Root Page", "detail": "Binary search 500 keys", "badge": "in RAM"},
        {"name": "Internal Page", "detail": "Pick one child page ID", "badge": "in RAM"},
        {"name": "Leaf + Heap", "detail": "Follow TID to 1 heap page", "badge": "O(log N)"}
      ]
    }
  ]
}
```

## Why B+Trees | Why Databases Don't Use Binary Trees on Disk {#why-b-trees}

If scanning is slow, why not keep the heap file sorted by `email` and run binary search? Because a sorted array breaks on writes: inserting `'alan@acme.io'` into the middle of a 10 GB file forces you to rewrite half the file to make room.

Then why not use an in-memory classic like a Red-Black binary search tree? Each node holds one key and two child pointers, so writes update a few pointers instead of shifting gigabytes.

On disk, a binary tree collapses under pointer-chasing latency. A balanced binary tree with 15 million keys is 24 levels deep (`log2(15,000,000) ≈ 24`). Reading one key requires 24 separate node lookups, and because each node sits in a different 8 KB page, you pay up to 24 random disk reads for a single user.

Databases fix this by matching the tree node to the **hardware page size**. Instead of packing 1 key and 2 children into a node, a **B+Tree** packs ~500 sorted keys and 501 child page pointers into one 8 KB page.

```diagram
{
  "type": "concept-map",
  "label": "Diagram 2",
  "title": "A 3-Level B+Tree Compresses 125 Million Keys Into 3 Hops",
  "arrows": "bidirectional",
  "footer_note": "Fanout ~500 means Level 1 + Level 2 (~4 MB total) stay pinned in the buffer pool.",
  "cards": [
    {
      "kicker": "LEVEL 1 · ROOT PAGE",
      "title": "1 Page (8 KB)",
      "tone": "clay",
      "items": [
        "~500 separator keys",
        "Pinned hot in RAM pool",
        {"code": ["[< 'g' | < 'n' | >= 'n']"]}
      ]
    },
    {
      "kicker": "LEVEL 2 · INTERNAL",
      "title": "~500 Pages (~4 MB)",
      "tone": "oat",
      "items": [
        "Points to ~500 leaf pages",
        "Binary search in CPU",
        "Usually warm in RAM"
      ]
    },
    {
      "kicker": "LEVEL 3 · LEAF PAGES",
      "title": "~250,000 Pages (~2 GB)",
      "tone": "olive",
      "items": [
        "Sorted keys + TIDs",
        "Next/prev leaf links",
        "At most 1 cold page read"
      ]
    }
  ]
}
```

With a fanout of 500, three levels address `500 × 500 × 500 = 125,000,000` keys. Four levels address 62.5 billion. Because the root and internal levels total only a few megabytes, the buffer pool keeps them pinned in RAM—dropping your disk read count per lookup from 24 to **one** leaf page plus the target heap page.

:::note[tip] Why CPU Cache Loves Sorted Pages Too
Binary searching 500 keys inside one 8 KB page touches contiguous L1/L2 CPU cache lines rather than chasing scattered pointers across RAM. One page layout solves both the SSD bottleneck and the CPU cache bottleneck together.
:::

## Inside the Tree | B-Tree vs. B+Tree and Page Splits {#btree-internals}

Engineers say "B-Tree" in conversation, yet Postgres, MySQL InnoDB, SQLite, and SQL Server all run a **B+Tree**. The `+` changes two structural rules that govern range queries and writes.

In a textbook B-Tree, internal nodes store row values alongside keys. That shrinks how many keys fit on a page, increases tree height, and forces range queries (`BETWEEN '2026-01-01' AND '2026-02-01'`) to bounce up and down parent pointers.

In a B+Tree, internal nodes hold **only routing keys and child page IDs**. Every payload—either a heap pointer (`TID`) or the full row—lives in the leaf layer, and every leaf page carries `prev_page` and `next_page` pointers. A range scan descends once and walks sideways across linked leaf pages without climbing back up.

Writes pay the tax for keeping those leaves sorted. When an `INSERT` hits a full 8 KB leaf page, the engine triggers a **page split**.

```diagram
{
  "type": "sequence",
  "label": "Diagram 3",
  "title": "What Happens on INSERT When a Leaf Page Overflows",
  "caption": "Page splits double WAL traffic and leave half-empty pages behind.",
  "lanes": [
    {"name": "Writer TX", "tone": "oat"},
    {"name": "Buffer Pool", "tone": "sky"},
    {"name": "Leaf Page 42", "tone": "clay"},
    {"name": "Parent Page 7", "tone": "olive"}
  ],
  "steps": [
    {"from": 0, "to": 1, "text": "INSERT k_481 -> Leaf 42", "tone": "clay"},
    {"from": 1, "to": 2, "text": "Check free bytes", "tone": "sky"},
    {"from": 2, "to": 2, "pill": "0 bytes free -> SPLIT", "pill_tone": "rust"},
    {"from": 2, "to": 1, "text": "Alloc Leaf 99, split 50%", "tone": "rust", "badge": "2 dirty pages"},
    {"from": 1, "to": 3, "text": "Insert separator key -> Leaf 99", "tone": "olive"},
    {"from": 3, "to": 0, "text": "Write full-page WAL images + commit", "tone": "olive", "badge": "Synced"}
  ]
}
```

That split behavior explains why primary key order makes or breaks write throughput at scale:

:::pairs
### **Random UUIDv4** vs **Monotonic UUIDv7 / BIGSERIAL**

Random 128-bit keys scatter every `INSERT` across all 250,000 leaf pages. Pages get evicted before filling, turning sustained writes into random SSD reads plus constant mid-page splits that leave pages ~50–65% full.

Time-ordered keys (`UUIDv7` puts a millisecond timestamp in the top 48 bits; `BIGSERIAL` increments sequentially) append to the **rightmost leaf page**. That single page stays hot in RAM and fills cleanly to ~90% before splitting.

### **Textbook B-Tree** vs **Database B+Tree**

Internal nodes store values alongside keys, shrinking fanout per 8 KB page and forcing range scans to traverse up and down parent links.

Internal nodes store only routing keys. Leaves hold all payloads and form a doubly-linked list, maximizing fanout and making range scans sequential across leaves.
:::

## The Second Hop | Heap Fetches, Covering Indexes, and Clustered Tables {#covering-indexes}

You add `CREATE INDEX idx_orders_status ON orders (status)` and run a query returning 80,000 `'pending'` orders. You check `EXPLAIN`—and the planner ignores your index and runs a `Seq Scan` anyway.

The planner isn't broken; it is doing I/O math. In a **non-clustered index** (Postgres's default), the B+Tree leaf stores `(status, TID)` where `TID` is a 6-byte `(page_number, item_offset)` tuple pointer into the heap file.

Finding `'pending'` in the leaf layer is fast because identical keys sit side-by-side. Following 80,000 `TID` pointers back to scattered heap pages means jumping randomly across the whole table—often reading more pages than one sequential pass.

```diagram
{
  "type": "pipeline",
  "label": "Diagram 4",
  "title": "How the Query Planner Chooses Between Index Scan and Heap Fetch",
  "caption": "Covering indexes + clean Visibility Map bits eliminate the expensive heap hop.",
  "rows": [
    {
      "heading": "PLAN & TREE DESCENT",
      "nodes": [
        {"title": "SQL Query", "sub": "WHERE status = 'pending'", "meta": "selectivity est."},
        {"title": "Planner", "sub": "pg_statistic histograms", "meta": "< 5% rows -> Index", "tone": "clay"},
        {"title": "B+Tree Descent", "sub": "Root -> Internal -> Leaf", "meta": "sorted key slice", "tone": "oat"}
      ]
    },
    {
      "group": {
        "heading": "LEAF PAGE RESOLUTION",
        "nodes": [
          {"title": "Read Leaf Tuples", "sub": "(key, TID) or INCLUDE cols", "tone": "olive"},
          {"title": "Visibility Map", "sub": "All rows visible to TX?", "meta": "1 bit per heap page"}
        ]
      },
      "branches_heading": "TWO EXECUTION PATHS",
      "branches": [
        {"title": "Index-Only Scan", "sub": "Leaf + VM=1 -> 0 heap I/O", "tone": "olive"},
        {"title": "Index + Heap Fetch", "sub": "Follow TID to heap page", "tone": "rust"}
      ]
    }
  ]
}
```

You can eliminate that second hop in two ways depending on your database engine:

:::layers
- **Covering Indexes (INCLUDE):** `CREATE INDEX idx_orders_cover ON orders (tenant_id, status) INCLUDE (total_cents)` stores `total_cents` in the leaf payload without putting it in the sort key. Queries selecting only those columns run as an **Index-Only Scan** whenever `VACUUM` has marked the pages all-visible in the **Visibility Map**.
- **Clustered Indexes (InnoDB):** InnoDB has no separate heap file for the primary key. The primary key B+Tree leaf *is* the row itself, physically sorted by primary key; secondary indexes store `(secondary_key, primary_key)` instead of a `TID`.
:::

```wire Postgres EXPLAIN (ANALYZE, BUFFERS) — Covering Index-Only Scan
EXPLAIN (ANALYZE, BUFFERS) SELECT status, total_cents FROM orders WHERE tenant_id = 42 AND status = 'paid'; # Covered query
Index Only Scan using idx_orders_cover on orders  (cost=0.43..14.80 rows=310 width=12) # Satisfied from leaf pages
  Index Cond: ((tenant_id = 42) AND (status = 'paid')) # Contiguous slice inside leaf layer
  Heap Fetches: 0 # Visibility Map confirmed all tuples visible; zero heap I/O
  Buffers: shared hit=5 # 5 pages in RAM (~40 KB) instead of 162,450 pages
Execution Time: 0.18 ms # 32,000x faster than the unindexed scan
```

## Column Order | Composite Indexes and the Leftmost Prefix {#composite-indexes}

An index on `(tenant_id, created_at)` feels like two indexes glued together. Then a coworker runs `SELECT * FROM events WHERE created_at > now() - interval '1 hour'` and gets a sequential scan.

Remember how keys sit inside a leaf page: **lexicographically sorted**. The tree sorts every entry first by `tenant_id`, and *only within identical `tenant_id` values* by `created_at`.

If you filter on `created_at` without constraining `tenant_id`, recent timestamps sit scattered inside thousands of different tenant buckets across the leaf layer. The engine cannot narrow to one contiguous slice, so it skips the index.

Even when you filter both columns, a range operator (`>`, `<`, `BETWEEN`) stops narrowing for any column *after* it. Putting `(created_at, tenant_id)` backwards lets Postgres jump to the time window, then forces it to scan every tenant inside that window.

:::cards
### Rule 1 | Equality First, Range Last
Put `=` and `IN` columns on the left (`tenant_id, status`) and range predicates (`created_at > ...`) on the right. Equality locks a prefix so the range stays contiguous.

### Rule 2 | Leading Wildcards Break Order
`WHERE email LIKE 'ada%'` uses the index because `'ada'` bounds the prefix. `WHERE email LIKE '%@acme.io'` cannot use a B+Tree because keys sort from character zero; use trigram `GIN` instead.

### Rule 3 | Don't Wrap Indexed Columns
`WHERE lower(email) = 'ada@acme.io'` disables a raw `(email)` index because the tree stores raw bytes. Build an expression index on `(lower(email))` to match the query AST.

### Rule 4 | Free Pre-Sorted ORDER BY
An index on `(tenant_id, created_at DESC)` serves the newest 20 events without an in-memory `Sort` node. The leaf layer already stores them in `LIMIT 20` order.
:::

```sql Creating Safe Production Indexes (Postgres)
-- Good: equality column first, range/sort column second, covering payload in leaf
CREATE INDEX CONCURRENTLY idx_events_tenant_time
  ON events (tenant_id, created_at DESC)
  INCLUDE (event_type);

-- Expression index when queries normalize casing
CREATE INDEX CONCURRENTLY idx_users_email_lower
  ON users (lower(email));
```

:::note[warn] Never Run Plain CREATE INDEX on a Live Write Table
A bare `CREATE INDEX` acquires a `SHARE` lock in Postgres, blocking every `INSERT`, `UPDATE`, and `DELETE` until the table finishes sorting. Always pass `CONCURRENTLY` in migrations so Postgres builds the tree in two non-blocking passes.
:::

## When Indexes Hurt | Write Amplification, Bloat, and Other Trees {#tradeoffs}

If indexes make reads 30,000x faster, why not index every column? Because every index turns one logical row write into N+1 physical tree mutations.

Adding six indexes to `orders` means one `INSERT` mutates the heap page plus six B+Trees, dirties up to seven pages, and logs seven modifications to the Write-Ahead Log (WAL). Updating an indexed column breaks Postgres's Heap-Only Tuple (`HOT`) optimization—forcing new entries into every index on the table and leaving dead tuples for `VACUUM`.

```diagram
{
  "type": "lanes",
  "label": "Diagram 5",
  "title": "Read I/O vs. Write Amplification Across Storage Paths",
  "caption": "Every extra B+Tree speeds up one read shape while multiplying work on every INSERT and UPDATE.",
  "rows": [
    {
      "name": "Seq Scan",
      "sub": "0 indexes",
      "tone": "rust",
      "blocks": [
        {"text": "Heap P0", "tone": "rust"},
        {"text": "Heap P1", "tone": "rust"},
        {"text": "Heap P2..162K", "tone": "rust"},
        {"text": "1x write cost", "tone": "olive", "dashed": true}
      ]
    },
    {
      "name": "Index Scan",
      "sub": "1 secondary B+Tree",
      "tone": "clay",
      "tracks": [
        {
          "label": "Read",
          "blocks": [
            {"text": "Root", "tone": "oat"},
            {"text": "Leaf", "tone": "clay"},
            {"text": "Random Heap P841", "tone": "rust", "bold": true}
          ]
        },
        {
          "label": "Write",
          "blocks": [
            {"text": "Heap + WAL", "tone": "oat"},
            {"text": "Tree + WAL", "tone": "clay"}
          ],
          "note": "2x page writes"
        }
      ]
    },
    {
      "name": "Covering + Write",
      "sub": "6 B+Trees on table",
      "tone": "olive",
      "tracks": [
        {
          "label": "Read",
          "blocks": [
            {"text": "Root", "tone": "oat"},
            {"text": "Leaf (INCLUDE)", "tone": "olive", "bold": true}
          ],
          "note": "0 heap reads"
        },
        {
          "label": "Write",
          "blocks": [
            {"text": "Heap", "tone": "oat"},
            {"text": "Idx 1..6 + 6x WAL + Splits", "tone": "rust", "bold": true}
          ],
          "note": "7x write amplification"
        }
      ]
    }
  ]
}
```

A B+Tree is the default workhorse, not the only index in the shed. When your workload breaks B+Tree assumptions, specialized structures beat it by orders of magnitude:

| Index Type | On-Disk Structure | Range Queries | Memory / Disk Size | When B+Tree Is the Wrong Tool |
| :--- | :--- | :--- | :--- | :--- |
| **B+Tree** | Balanced ~500-way sorted pages | [yes:Yes] | [mid:Medium] | Default for `=`, `<`, `>`, `BETWEEN`, `ORDER BY` |
| **Hash** | Bucketed hash slots | [no:No] | [mid:Medium] | Exact `=` on very long strings (URLs, tokens) |
| **GIN** | Inverted token posting lists | [no:No] | [no:Large + slow writes] | `JSONB` containment, `TEXT[]` arrays, full-text search |
| **GiST** | Lossy bounding-box tree | [yes:Overlap] | [mid:Medium] | PostGIS coordinates, IP ranges, interval overlaps |
| **BRIN** | Min/max per 128-page range | [yes:Block scan] | [yes:Tiny (KB vs GB)] | Append-only time-series correlated with disk order |

Look at **BRIN** (Block Range Index) in that bottom row. On a 500 GB append-only `logs` table where `created_at` rises with physical disk order, a B+Tree eats ~15 GB and splits pages on every batch insert. A BRIN index stores only min/max timestamps per 128 contiguous heap pages—shrinking 15 GB down to **400 KB** while skipping 99% of disk blocks.

Before adding your next index, check `pg_stat_user_indexes` in Postgres for `idx_scan` and index size. Drop indexes with `idx_scan = 0`, fold redundant prefixes like `(tenant_id)` into `(tenant_id, created_at)`, and keep your B+Tree footprint small enough for hot levels to stay in RAM.
