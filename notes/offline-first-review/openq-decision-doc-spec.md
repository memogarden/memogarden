# Open-questions decision doc — authoring spec (pinned, v2 UI pattern)

**Mission:** write
`notes/offline-first-review/openq-decision.html` — a single self-contained
HTML decision doc for the **five open questions** of the ruled OF-01
(structural split), each question one radio group. Same v2 UI pattern the
operator ratified: selectable options, no accept/reject flags, comments =
additional notes, export carries selections.

**Read fully, in order:**

1. `notes/offline-first-review/of01-followup-study-and-open-questions.md` —
   THE content source of truth. Part 2 has the five questions (Q1–Q5),
   each with recommendation (first), what-it's-really-asking, why it
   matters, and options with trade-offs. Part 1's verdict conditions
   (distinct ports / root-owned firewall rule / OF-22 hostname) are the
   framing context.
2. `notes/offline-first-review/of01-bind-decision.html` — reuse its
   machinery verbatim: CSS tokens, `fmt()` renderer, IndexedDB (db
   `mg-offline-first-review`, store `rulings` keyPath `id`), sticky
   toolbar (progress/export/import/reset), IDB-failure warning, print
   block, clear-selection links, export v2 shape. Do not regress.
3. `notes/offline-first-review/rulings-of-record.md` — context header
   facts (R1 ruled, R2 mode model).

## Document structure

- **Header**: "OF-01 follow-up — the five open questions"; subtitle
  (generated 2026-12-25; study `475468f`; ruling `a4b266b`); `.statusbar`:
  "Five design decisions for the ruled structural split — pick one option
  per question; the study behind each is cited on the card".
- **§0 Context** (short): the ruled split in two lines (loopback core +
  wildcard user proxy + static home-subnet firewall rule); the study's
  verdict (friendly; three conditions); the UI note (radio = the recorded
  decision; comments = additions).
- **§1–§5 — one section per question (Q1–Q5, study order).** Each section:
  heading (question title), the study's what-it's-really-asking +
  why-it-matters (verbatim-faithful, kept short), then **one radio group**
  — one radio row per option (recommendation chipped "(Recommended)",
  never pre-selected) — then a per-question comment textarea (label:
  "Additional notes for Q<n> — e.g. the concrete hostname, subnet, or
  port you want"), status chip per question ("Undecided" / "Option k
  selected <time>"), clear-selection link.
- **§6 Implications recap** (read-only, brief table: question →
  recommendation → what it gates).
- **Closing**: "Export annotations and hand the JSON back — each question's
  selection is recorded separately; skip any question you'd rather leave
  open."

## Data + export

- `QUESTIONS` array: 5 entries {id:"OQ-1".."OQ-5", title, context,
  options:[{title, recommended, detail}]}. Content verbatim-faithful to
  Part 2.
- Export v2: `{"doc":"of01-open-questions-decision","version":2,
  "generatedAt":"…","items":[{id,title,selectedOption,optionTitle,comment,
  decidedAt} ×5],"docComment":""}` — selections independent per question
  (null = left open). Filename `openq-decision-annotations-YYYY-MM-DD.json`.
- Import: v2 of THIS doc only (validate doc id, tolerate missing fields,
  range-check selections, per-question merge). Wrong-doc → inline refusal.
  (No v1 legacy path needed.)
- IndexedDB: same db/store; records keyed `OQ-1`..`OQ-5` with
  {id, selectedOption, comment, decidedAt}; debounced autosave; saved ✓
  indicator; IDB-failure warning path reused.
- Reset: confirm-guarded; clears all five + docComment.

## Technical constraints

Identical to the v2 pattern (single file, zero external assets, no fetch,
vanilla JS, 44px targets, viewport meta, print block — hide toolbar,
expand textareas, open `<details>` — no `alert()`, comments are values
never innerHTML). Radios within a question share group `oq-<n>`;
groups are independent across questions.

## Verification (do all, report results)

1. Extract `<script>` → `node --check` passes.
2. 5 QUESTIONS entries; each renders exactly its study options (Q1: 3,
   Q2: 3, Q3: 3, Q4: 2, Q5: 2 — count from the study; recommended chip on
   the study's recommendation, never pre-selected).
3. Export v2 shape with 5 independent items; import paths by code trace.
4. Self-review: per-question clear-selection, chips, autosave on
   selection+comment, print block, radio-group independence.

**Constraints:** read-only except that ONE file. No commits (parent
commits). **NO deletions of anything.** Shell discipline: no kill/pkill
chains.
