# Terrarium save-page — P0 phase report (of record)

Executed 2026-12-17. Spec: `notes/terrarium-save-page-spec.md` (6f71d38, RATIFIED).
Sessions worktree: `/home/kureshii/.wt/memogarden-sessions/save-page`, branch
`feat/save-page` (base 1b32c9d), commit **e6c15ff** (pushed). Implementation via
fresh-context subagent; parent review + tests + commit.

## Gate
- Baseline 235 tests / 235 pass → final **268 / 268 green** (+33).
- NOTE (pre-existing flake, NOT P0): `test/lifecycle.test.mjs:281` session-name
  collision pin expects `-2` suffix; two `begin`s crossing a second boundary
  don't collide → timing flake. Observed once in parent's first run; 3/3
  subsequent runs green. Out of slice scope — flagged for P5 gate record.

## Delivered
≡ toolbar button (U+2261, after pill) → native anchored page menu (one item
"Save page…", effective keymap accelerator) → in-window save modal
(WebContentsView, pane.cjs family; close contract Esc/blur/tab-switch/resize)
→ pure `save-planner.cjs` (MODES/planName/planTarget/ensureExt, no electron —
custody.cjs is fs/path/crypto-only) → Ctrl+S retargeted to modal, instant-save
gone (scaffold `tabs.savePage({name,mode})` passes name through planTarget
until P1). Label 'Save page…' (R9), action id unchanged.

## Decisions of record (deviations, ratified by parent diff review)
1. P0 scaffold honors a modal-typed name via `planTarget`; mode not yet honored
   (P1 replaces body). `ensureExt` added as 4th planner export (P1/verb reuse).
2. Prefill extension `.mhtml` (default radio's mode) — was `.html` instant-path.
3. Mode decided main-side (`SaveModal.modeFor` from raw radio state) — single
   R2 truth; modal outward contract still `{name, mode}`.
4. Close-contract seams: new optional `tabs.onWindowResize` hook + chain onto
   `tabs.onTabActivated` (find's wiring preserved); no constructor churn.
5. Modal reuses `surface.view.createPane` unchanged; partition `downloads-pane`
   shared with the pane (both sandboxed local-file-only).
6. `shell/README.md` + `shell/docs/keymap.md` label lines updated (carried the
   retired label; outside P0 file list — ratify-by-diff granted).
7. Enter-to-submit rides the HTML form submit (presentation; Esc stays
   before-input-event main-side).

## Lookover carry-forward
- ≡ glyph (U+2261) rendering sanity at small widths — live/windowed check
  (P5 E2E screenshot).
- provisional(2026-12-17) markers: none resolved in P0; R4 (capture/mode fields)
  resolves at P1-P4; pane-auto-open marker resolves at P1.
