# Terrarium save-page — final report of record (P0–P5 COMPLETE)

Executed 2026-12-17, session sess_c75b2645. Spec: `notes/terrarium-save-page-spec.md`
(6f71d38, RATIFIED — R1–R9 decisions of record). Implementation via
fresh-context subagents per phase; parent review/tests/commit/live-E2E.

## Status: LANDED + INSTALLED

- **sessions** main `dc70412` (merge of feat/save-page: e6c15ff P0 · 59e2676 P1 ·
  7d1a23f P2 · 46ab27e P5.3 fixes · 0e3330a smoke) — pushed.
- **root** main `bf5bffa` (merge: e387326 P3 · 0297105 P4 schemas + phase
  reports) — pushed.
- **Packaging**: terrarium-sessions **0.1.0-35** installed via sudo-gate
  (batch `~/sysadmin/bin/terrarium-035-install.sh`, sysadmin `07cff92`).
  Package sha256 `f1989424972944154431da79119068ac62b2d9f8e4f43f138e1c7f6af7ff762d`;
  installed tabs.cjs/save-planner.cjs/main.cjs byte-identical to main.
  Shell JS activates per session at its next natural dehydrate/rehydrate.

## Gates (all green)

- js 291/291 (235 baseline; +33 P0, +21 P1, +1 P2, +1 ensureExt pin; 554-line
  smoke:save-page) · py 78/78 (71 baseline) · importer pytest 59/59 (47
  baseline) · all rerun green on merged heads.
- Live E2E (fresh `terrarium begin` scratch sessions only): ≡ click pops the
  native menu; modal opens/shows R2-exact (visual lookover via app-side
  capturePage: ≡ glyph crisp after the pill, no clipping/fallback); three
  real captures over the REAL confirm IPC; close contract live (Esc via
  CDP-injected keys fires before-input-event; blur via a real focus move —
  `window.blur()` does NOT move webContents focus; resize; tab-switch);
  agent verb on a held tab (`actor:'agent'` via the control-state seam,
  annotations riding the verb, main→resources order, `resource`+`path`
  fields); failure path (`save_page_failed`, zero partial residue, retry
  OK); drain (worktree importer, scratch soil): main + 3 resource File facts
  with full R4 metadata, exactly 3 `contained_by` edges resource→page,
  bundle ack-deleted with NO husk; SG-7 scoped session's four Files born
  INTO the Personal scope uuid, never Triage.
- Ctrl+S itself is NOT live-firable (house-verified: synthetic input cannot
  fire Electron menu accelerators — find-smoke precedent); pinned via the
  application-menu registration + RUNNERS source-scan, per house idiom.

## provisional(2026-12-17) markers — RESOLVED

1. **R4 provenance metadata** (capture:'save_page' + mode, note retired,
   resource path/page-url, actor via ONE control-state resolver): landed
   exactly as ruled across P1/P2/P3, now the documented contract
   (file.schema.json provenanceProfile + sessions.yaml) — veto window closed
   by landing + review.
2. **P1 pane auto-open**: saves do NOT auto-open the downloads pane; the
   modal is the operator's feedback surface (source-scan pinned).

## Deviations of record (all parent-ratified; detail in phase reports)

- P0: planner grew to six pure exports; prefill ext `.mhtml`; mode decided
  main-side (`SaveModal.modeFor`); close-contract seams via new
  `tabs.onWindowResize` + `onTabActivated` chain; two doc label lines
  carried; Enter-to-submit presentation.
- P1: enumeration-before-first-emit (enumeration failure unlinks the written
  main too); failure event named `save_page_failed`; failed captures feed
  the tracker nothing; cleanup never destroys real resource bytes.
- P2: shell-side `VERB_TIMEOUT_MS.save_page=60000`; CLI `_timeout=70` pad;
  mode validation = planner throw surfaced by handleReq.
- P3: `_discard` prune extended single-level → CASCADE (the spec's
  "verify and test" clause flushed out a real gap: the old prune would have
  left `<stem>_files/` + `downloads/` husks); `resource:true` stays
  event-only (not forwarded); unresolved edge endpoints warn-and-skip,
  retried next run.
- P5.3: **ensureExt moved INTO tabs.savePage** — Chromium APPENDS the type
  extension to an extensionless savePage target (verb `--name "Verb
  Bundled"` landed as `Verb Bundled.html`, event filename missed the staged
  basename → event-less drained fact). Fixed at the single seam + pinned.
  Verb callers may still pass a bare stem — the target/event are now always
  mode-correct.
- `__terrariumSaveModal` playwright test hook (house pattern); TDZ placement
  regression caught by the suite gate (cli-close "seq persisted") and fixed.

## Findings of record (out-of-slice, for later slices)

1. **sessions.yaml is documentation-first pseudo-YAML** — never parses under
   a standard loader (fails identically on unmodified base, :84:60); P4
   additions are comment-only. A parse-valid pass or retiring the
   safe_load expectation = separate slice.
2. **Pre-existing lifecycle.test.mjs flake** (`:270-282` same-second
   session-name collision pin): ~1/4→2/9 full runs after the +1 test file
   shifted node --test's parallel schedule; clean tree flakes under CPU
   load too. Hardening (injectable clock / collision retry) = separate slice.
3. **The daemon trigger drain runs the API process's installed
   sessions_importer** — the P3 importer code reaches the near-instant
   trigger only after the next `memogarden.service` restart (develop-install
   path; module cached per process). NOT restarted in this session (operator
   call). Until then, trigger drains handle mains (old-code semantics) and
   leave `<stem>_files/` dirs staged until cull — no data loss, just
   lingering staging + capture/mode-less main metadata on saves made before
   the restart. After the restart, reruns of the edge lane self-heal
   (warn-and-skip retries).
4. **Two residue facts in live soil** from the pre-fix scratch captures
   (`Verb Bundled.html` provenance-less — its event pre-dates the ensureExt
   fix; `Fixed Bundle.html` url/sha present but capture/mode absent — old
   forward list): ordinary unclassified triage noise from MY scratch
   session; no item-level retire verb exists — left for operator triage.
5. Electron-45 facts for future smokes: `Menu.closePopup` is instance-only;
   CDP-injected keys DO fire before-input-event; `window.blur()` in a
   webContents does not move focus.

## Ops notes

- Daemon restarted on the merged primary (pid 935539 at handoff) —
  restart-cheap, no browser handles.
- Both worktrees deregistered + removed; feature branches deleted (fully
  merged).
- Scratch sessions `savepage-e2e` / `savepage-e2e-scoped` dehydrated,
  test staging removed; NOT culled (operator-owned; sweepable later).
