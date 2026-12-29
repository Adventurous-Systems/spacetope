# Dataset row schema

One JSON object per line, written by `spacetope/learn/dataset.py`. This file is the only place row fields are
defined. A milestone that adds a field edits this file first, then the code (`docs/INTEGRATED_PLAN_M30-M38.md` §3, line 9).

## Rules

1. Every field added after version 0 is optional for a reader. No field is renamed, removed or given a new meaning.
2. `read_rows` loads a file of any version. A row without `row_schema` is version 0.
3. `row_schema` goes up by one when a milestone adds fields, not once per field.
4. A stored `row_id` is never recomputed. A row that has none gets one on reading.

## Version 1 (2026-12-29)

| Field | Since | Meaning |
|---|---|---|
| `row_schema` | 1 | version of this document the row was written against |
| `row_id` | 1 | first 16 hex characters of sha1 over the canonical JSON (sorted keys, no spaces, ASCII) of `{"brief", "signature"}` |
| `brief` | 0 | the expanded brief, `Brief.to_dict()` |
| `brief_graph` | 0 | `nodes` (name, program, nominal w, l, h) and `required` contacts |
| `programme` | 0 | the programme the brief was drawn from; only in rows made without the kernel |
| `generator`, `seed` | 0 | what produced the placement |
| `signature` | 0 | sorted contacts, `[a, side_a, b, side_b]` |
| `placement` | 0 | integer-millimetre box per space |
| `scores` | 0 | metrics of the option, or `cheap_scores` for rows made without the kernel |
| `preverified` | 0 | true when only the kernel-free checks were run; absent when the kernel verified the option |

**What `row_id` identifies.** The same brief with the same contacts. Two placements that differ only in sizes or
positions share an id, and so do the same assembly found by two generators. Use it to join files and to keep an
assembly on one side of a split, not as a unique key for a line.

## Reserved for later milestones

Names agreed in the plan, so that no two milestones pick different ones. None is written yet.

| Field | Milestone |
|---|---|
| `access`, `grow`, `order`, `unit`, copy operations | M30 A–C |
| `pairs_version`, `contacts_area`, `doors` | M32 |
| link kinds, door positions and swings, windows, network measures, `recipe`, `passable`, `circulation_share` | M31 |
| `orders` | M36 |
