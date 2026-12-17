# Terrarium save-page — P3 phase report (of record)

Executed 2026-12-17. Root worktree branch `feat/save-page`, commit **e387326**
(pushed). Implementation via fresh-context subagent; parent review + suite + commit.

## Gate
- Importer pytest: 47 → **59 passed** (12 new in tests/test_save_page.py).

## Delivered
- `_staged_items`: bundle dirs swept one level down (nested walk for FILES,
  sorted, never new stream dims) — HTMLComplete resources now drain instead of
  lingering to cull.
- Resource facts mint like downloads (sha → probe → AttachmentStore → `_fact`);
  R4 `capture`/`mode`/`path` in the forward list; `resource: true` NOT forwarded
  (R4's list omits it; resource-ness derives from `path`).
- `contained_by` edges (row 3, item→item, no new kind/schema): intents collected
  during the walk BEFORE the dedupe probe; inserted in the POST-LOOP lane via
  `_backfill_containment` (NOT-EXISTS probe; self-containment guard; unresolved
  endpoint → warn-and-skip, retried next run); `_file_uuid` (session, sha256)
  probe shared with refactored `_already_drained` so deduped resources/mains
  edge to/from EXISTING facts.
- **Pinned join key**: resource matched by downloads-relative `path` (gated
  capture='save_page' + mode='html+assets', path[0] = `<picked-stem>_files`);
  main = path-less gated event whose filename stem == that stem; page-url
  fallback. Fact-provenance match: path first, basename fallback.
- `_discard` prune extended single-level → CASCADE (functional gap found vs the
  spec's "verify and test": the pre-existing prune would have left both
  `<stem>_files/` and `downloads/` husks after a bundle drain). Stops at the
  first non-empty dir; session.json guards over-prune. Tested: full bundle drain
  leaves no main, no resources dir, no downloads/ at all.
- Regression pin: edge lane stays post-loop (database-is-locked class).

## Anchor drift
All spec anchors verified exact on the base. The `_discard` single-level finding
is the one functional gap (fixed, above).
