# OF-01 decision doc — authoring spec (pinned, v2 UI pattern)

**Mission:** write `notes/offline-first-review/of01-bind-decision.html` — a
single self-contained HTML decision doc for the ONE open ruling (OF-01 bind
mechanism), built on the **corrected review-UI pattern** (operator feedback
12-25: options as radio buttons / capturable state; no bare Accept pair;
comments = additional notes only).

**Read fully, in order:**

1. `notes/offline-first-review/of01-bind-mechanisms-brief.md` — THE content
   source of truth (the five options, their drop/return/tradeoffs/verdict,
   the implications table, the recommendation).
2. `notes/offline-first-review/rulings-review.html` (v1) — reuse its design
   language, CSS tokens, IndexedDB machinery (db `mg-offline-first-review`,
   store `rulings` keyPath `id`), toolbar (progress/export/import/reset),
   print block, IDB-failure warning path, and the `fmt()` backtick-code
   renderer. Do not regress any of its verified behavior.
3. `notes/offline-first-review/rulings-of-record.md` — context: the other 9
   rulings are ALREADY recorded; this doc must say so (§0, one line) and
   must NOT re-present them.

## Document structure

- **Header**: "OF-01 — Bind mechanism decision"; subtitle (generated
  2026-12-25; brief `69cf1b8`; rulings of record `6c9f158`); `.statusbar`:
  "ONE open ruling — pick the mechanism; the other nine rulings are already
  recorded (rulings-of-record.md)".
- **§0 Context** (short): the crash-loop problem (brief §0), the reframed
  goal per the operator's OF-02 ruling (brief §1), and the UI note: "each
  option below is a selectable choice — your selection is what the export
  records; the comment box is for additional notes only."
- **§1 The five options as radio cards.** One card per brief §5 option
  (1–5, recommendation FIRST = card order as in the brief). Each card:
  radio input + option title (option 1 chipped "(Recommended)") + the
  card's content = option paragraph from the brief §5 + condensed
  mechanism summary (2–4 lines: how it works / on connection loss / on
  return — distilled from brief §2; keep it readable on mobile) +
  collapsed-by-default `<details>` with the full §2 tradeoffs for that
  mechanism. Selecting a radio highlights the card. A SMALL "clear
  selection" link per card (radios can't unselect).
- **§2 Implications table** (read-only, brief §4 verbatim).
- **§3 Open questions** (brief §6) — read-only list; answers go in the
  comment box.
- **§4 Decision + comment**: the comment textarea (label: "Additional
  notes — open-question answers, caveats, conditions"); a status chip
  reflecting selection state ("Undecided" / "Option N selected <time>").
- **Closing**: "Export annotations and hand the JSON back — it records
  your selected option (not an accept/reject flag)."

## Data + export

- `OPTIONS` array at the top of the script: 5 entries {title, recommended,
  summary, details} — content distilled verbatim-faithful from the brief.
- Export shape v2:
  ```json
  {"doc":"of01-bind-mechanism-decision","version":2,"generatedAt":"…",
   "items":[{"id":"OF-01","selectedOption":0,"optionTitle":"…",
             "comment":"…","decidedAt":"…"}],
   "docComment":""}
  ```
  `selectedOption` = 0-based index into OPTIONS, or null. Filename
  `of01-decision-annotations-YYYY-MM-DD.json`.
- Import: accept v2 of THIS doc (validate `doc` id; tolerate missing
  fields); ALSO accept v1 `offline-first-rulings-review` exports — if
  present, extract the OF-01 item and prefill its comment (never set a
  selection from a v1 `decision` flag; show status "v1 comment imported —
  pick an option"). Wrong-doc files refused with inline status.
- IndexedDB: same db/store; record `{id:"OF-01", selectedOption, comment,
  decidedAt}`; debounced autosave + "saved ✓" indicator + IDB-failure
  warning exactly as v1.
- Reset: confirm-guarded, resets selection + comment.

## Technical constraints

Identical to v1 (single file, zero external assets, no fetch, vanilla JS,
44px targets, viewport meta, print block hides toolbar and expands
textareas, no `alert()`; comments are values, never innerHTML).

## Verification (do all, report results)

1. Extract `<script>` → `node --check` passes.
2. Exactly 5 radio cards; option 1 carries "(Recommended)"; radios share
   one group (selecting one deselects others).
3. Export emits the pinned v2 shape; import handles v2-of-doc + v1-extract
   + wrong-doc refusal paths (code trace).
4. Self-review: clear-selection works, chip updates, autosave fires on
   selection AND comment, print block intact.

**Constraints:** read-only except that ONE file. No commits (parent
commits). Shell discipline: no kill/pkill chains, no recursive deletes.
