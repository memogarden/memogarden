# Rulings-review HTML — authoring spec (pinned)

**Mission:** write `notes/offline-first-review/rulings-review.html` — a
single self-contained HTML document presenting the offline-first review's
**10 operator rulings** for in-doc annotation. The operator will open it
from `file://`, decide each ruling (Accept / Request-changes), comment,
and **Export** a JSON the follow-up session ingests.

**Read fully before writing:**

1. `notes/offline-first-review/00-synthesis.md` — THE content source of
   truth. §1 (verdict dashboard), §2 (ladder + merge notes), §4 (the 10
   rulings: id, title, options, reviewer recommendation), §5 (quick wins),
   §3 (OF-01 blocker detail — candidate fixes a–d).
2. `~/Desktop/rfc-020-claim-vocabulary-proposals.html` — THE visual
   precedent. Reuse its design language: Georgia serif body on `#fbfaf7`
   paper, `#1e4e79` accent, sans headers, `nav.toc`, dashed `.statusbar`,
   `.defcard` left-border cards, `.gid` chips, table styling, `.endmark`
   footer, max-width 46rem wrap. Copy its `<style>` tokens and adapt — do
   not invent a new look.

## Document structure

- **Header**: title "Offline-First Review — Operator Rulings for
  Annotation"; subtitle (generated 2026-12-24; source `00-synthesis.md`
  `e94ac8f`; stance `ae46d61`); `.statusbar`: "PROPOSAL — nothing has been
  applied; every ruling awaits the operator's decision here".
- **§0 Context** (short): the stance (one paragraph + the 3-point server
  directive), the review (4 reports + synthesis, 40 items), and what this
  doc is: the 10 rulings that gate everything else.
- **§1 Verdict dashboard**: the 10-surface table from synthesis §1,
  read-only.
- **§2 The decision list R1–R10**: one interactive card per ruling,
  RENDERED FROM a `RULINGS` JS array (id, title, priority, context,
  options[], recommendation, sources). Content verbatim-faithful to §4's
  table. R1 (= OF-01) additionally embeds the four candidate mechanisms
  (a)–(d) from §3 as an option sub-list, since it is the load-bearing
  decision. Each card shows: id chip + title + priority chip, context,
  options list, recommendation (highlighted), then the decision row:
  [Accept] [Request changes] buttons + status chip (Undecided / Accepted
  <time> / Changes requested <time>) + comment textarea. Accept means
  accepting the reviewer recommendation (state this on the card).
- **§3 Quick wins** (read-only): the 12 no-ruling items from §5 as a
  compact table; note they proceed without sign-off; objections go in the
  doc-level comment.
- **§4 Ladder shape** (read-only): the P0/P1/P2/P3 count line from §2.
- **Closing — How to annotate**: click through the ten, comment where you
  want changes, then **Export annotations** and hand the JSON back to the
  session. State autosaves to IndexedDB as you go; Export is the durable
  handoff.

## Interactive requirements (the point of this doc)

- Per-card decision state: `null | 'accept' | 'changes'` + comment text +
  `decidedAt` ISO timestamp. Toggling updates the chip; clicking the
  active button again reverts to Undecided.
- Request-changes with an empty comment shows a visible amber hint
  ("describe the change you want — the export carries your comment to the
  follow-up") but still records.
- **Doc-level comment** textarea at the end (general notes / quick-win
  objections).
- **Sticky toolbar** (top, backdrop-blur): progress "n/10 decided",
  **Export annotations** (downloads `offline-first-review-annotations-YYYY-MM-DD.json`),
  **Import annotations** (hidden file input; validate `doc ===
  "offline-first-rulings-review"`; merge items into state + IndexedDB;
  warn on doc mismatch, refuse wrong-doc files), **Reset** (confirm
  dialog naming what is erased), and a saved-indicator ("saved ✓ HH:MM:SS"
  after each write).
- **IndexedDB**: db `mg-offline-first-review` (version 1), stores:
  `rulings` (keyPath `id`) and `meta` (key `doc` → {docComment,
  updatedAt}). Debounced autosave (~300 ms) on every mutation; full load
  on boot before first paint of state. All of it must work on `file://`.
- **Export shape** (machine-readable for the follow-up session):
  ```json
  {"doc":"offline-first-rulings-review","version":1,"generatedAt":"…",
   "items":[{"id":"OF-01","title":"…","decision":"accept|changes|null",
             "comment":"…","decidedAt":"…","recommendationAccepted":"…"}],
   "docComment":"…"}
  ```
  `recommendationAccepted` = the card's recommendation text at export
  time (so the JSON is self-contained). Import accepts this shape and
  tolerates missing fields.

## Technical constraints

- ONE file, zero external assets, no fetch/XHR (must work on `file://`),
  vanilla JS (no modules, no build), `<script>` at end of `<body>`.
- `RULINGS` data array lives at the top of the script, commented, so the
  content is auditable in one place. Render cards via DOM APIs or
  template strings — escape nothing user-authored at build time (content
  is author-controlled); comments are values, never innerHTML.
- Buttons ≥44px touch targets; viewport meta present (operator often on
  mobile); `@media print` block: hide toolbar/buttons, expand textareas
  to content, keep chips so paper shows decisions.
- No `alert()` for state errors — inline status; `confirm()` only for
  Reset.

## Verification (do all, report results)

1. Extract the `<script>` body → `node --check` passes.
2. Exactly 10 `RULINGS` entries, ids matching §4's table rows 1–10
   (OF-01, OF-02, OF-38, OF-20, OF-07, OF-08, OF-14, OF-10, OF-40,
   OF-12), each with ≥2 options and a non-empty recommendation.
3. Dashboard table row count = 10; quick-wins table = 12 rows.
4. Self-review the rendered logic: toggle on/off, import-merge path,
   export shape keys, IndexedDB open failure path (private mode → visible
   warning that autosave is unavailable, Export still works).

**Constraints:** read-only except that ONE file. No commits (parent
commits). No servers, no test suites. Shell discipline: no kill/pkill
chains, no recursive deletes.
