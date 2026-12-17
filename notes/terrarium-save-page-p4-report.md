# Terrarium save-page — P4 phase report (of record)

Executed 2026-12-17. Root worktree commit **0297105** (schemas), sessions
worktree commit **47f01f4** (HANDOVER); both pushed. Implementation via
fresh-context subagent; parent review + commit.

## Delivered
- `schemas/types/facts/file.schema.json` provenanceProfile: memogarden-sessions
  writer variant extended — `capture` ('save_page' stamp, replaces retired
  `note:'save_page'`), `mode` (mhtml|html|html+assets), `path` (html+assets
  resources: bundle join key; resource-ness derives from it; no per-resource
  URL). Field names verified against landed code (`path` is the real key).
- `schemas/sessions.yaml`: download_captured block gains the save-page writer
  passage; DRAIN forwarded-metadata list gains capture/mode/path; new labeled
  `save-page drain:` entry (one-level sweep, row 3, dedupe edges from EXISTING
  fact, post-loop lane, bundle ack-delete). Comment-only — see caveat.
- `HANDOVER.md` (sessions): full feature section per the file's
  newest-first convention — R1–R9 compressed, landed decisions/deviations from
  the phase reports, test counts (js 235→290, py 71→78, importer 47→59),
  provisional-marker resolutions, lifecycle flake note.
- Keymap label: already landed in P0 — untouched (R9 satisfied).

## Finding of record: sessions.yaml is pseudo-YAML
The yaml-parse gate as imagined is unsatisfiable: `schemas/sessions.yaml` has
NEVER parsed under a standard loader — verified failing identically (first
error :84:60) across the last 6 commits on the unmodified base (parent
re-verified the :84:60 failure on HEAD). Verb-surface tables + several
manifest description strings are structurally invalid YAML. P4's additions
are comment-only (parse-neutral by construction). A parse-valid pass or
retiring the safe_load expectation = separate slice.

## Gates
JSON valid (python3 -m json.tool clean). No test suites gate docs.
Anchor drift: none.
