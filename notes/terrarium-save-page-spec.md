# Terrarium "Save page" — implementation spec (modal custody capture)

Authored 2026-12-17 from the operator's design discussion of 2026-12-16/17.
Status **RATIFIED** — the Rulings below are decisions of record; the
executor implements them, never re-litigates them. Executor: a FRESH
implementation session (this spec + the committed artifacts it cites are
sufficient to execute). Where a micro-choice is genuinely open it is
marked `provisional(2026-12-17):` and must be recorded as a
decision-of-record in the executor's report.

Line-verified 2026-12-17 on memogarden-sessions `main` `1b32c9d` and the
memogarden root `127e0ce`; re-verify at P0 (verify-then-write). Repos
touched: **memogarden-sessions** (Electron shell + bridge daemon/CLI +
tests + HANDOVER) and the **memogarden root** (`providers/sessions-importer/`,
`schemas/`).

One sentence of shape: the shell's instant Ctrl+S HTMLComplete save becomes
a modal-driven custody capture — a ≡ toolbar menu opens an in-window save
modal (editable name; MHTML / HTML / HTML+assets), all three outcomes are
single `webContents.savePage` calls landing in the session `downloads/`
staging dir as `download_captured` events, drain as File facts with
resource assets `contained_by` the page File, and the same capture is
reachable as an agent verb through the bridge.

---

## Rulings (decisions of record)

**R1 — Surface.** NEW toolbar button **≡** (U+2261, plain text glyph — the
operator explicitly chose ≡ over ⋮), rendered as a text-glyph button
matching the toolbar's existing idiom `← → ⟳ ⤓`; include a rendering
sanity check in the implementation lookover. Positioned far right, AFTER
the session pill. ≡ opens a NATIVE menu (the `Menu.popup()` pattern —
extend the shell's existing hidden application Menu machinery) containing
**"Save page…"**, which opens the save modal. **Ctrl+S** (existing keymap
entry `save_page`) is retargeted to open the modal; the current
instant-save path is REMOVED. The menu label's ellipsis signals modal.

**R2 — Modal.** An in-window **WebContentsView overlay** (the
downloads-pane / extension-popup-overlay family — NOT a native file
dialog, NOT a detached window; Wayland forbids detached positioning,
proven live 2026-12-08). A chrome-DOM modal inside `index.html` is
INSUFFICIENT: tab page-views are native layers stacked ABOVE the chrome
webContents, so no DOM element can paint over the page area (the find bar
only works because it swaps into the chrome bar region). Close contract =
the ext-popup-overlay one: Esc / blur / window-resize close. Contents:
title **"Save page"**; an **editable name field** pre-filled from the
existing sanitize logic in tabs.cjs savePage (title-or-host + timestamp,
sanitized, 60-char cap); radio **"Bundle into single HTML"** — DEFAULT
SELECTED → Electron `savePage(path, 'MHTML')`; radio **"Save HTML"**
(this exact copy was explicitly accepted — do NOT write "HTML only") with
sub-checkbox **"include page assets"** — default UNCHECKED, enabled only
while "Save HTML" is selected → `'HTMLOnly'` unchecked / `'HTMLComplete'`
checked; Save / Cancel buttons.

**R3 — Capture mapping.** All three outcomes are single Electron
`savePage` calls; all land in the session `downloads/` staging dir:

- MHTML → one `download_captured`, mode `mhtml`, mime `multipart/related`
- HTMLOnly → one `download_captured`, mode `html`, mime `text/html`
- HTMLComplete → main `download_captured`, mode `html+assets`, PLUS
  per-resource `download_captured` events after enumerating the resources
  dir (glob `<basename>_files` AFTER the savePage promise resolves; never
  assume a fixed path)

Target name is picked via the existing custody unique-target logic BEFORE
calling savePage; events carry sha256/size like existing
`download_captured`. Known limits (operator-accepted as Chrome parity —
Chrome has the same behavior): live-DOM serialization (post-JS state);
lazy-load content below the scroll line may be missing; blob:-built pages
save the shell document, not the generated artifact (the DBS client-side
PDF case); Chromium's `(1)` suffixing is neutralized by the pre-picked
unique target + glob.

**R4 — Provenance metadata (PROVISIONAL default, vetoable at review).**
Keep `stream: 'downloads'`; ADD `capture: 'save_page'` and
`mode: 'mhtml'|'html'|'html+assets'` (replaces today's
`note: 'save_page'`). Resource events carry the page URL + the resource's
relative path (no per-resource URL — Chromium relocates resources inside
the bundle). Actor: the operator path stamps `actor: 'operator'`; the
agent path resolves actor from tab control state EXACTLY like downloads
do (the #31 lesson — never hardcode).

**R5 — Agent verb.** Bridge daemon passthrough + agent CLI verb
`save_page <session> <tab> [--mode mhtml|html|html+assets] [--name N]
[--annotation JSON]`. Annotations ride the verb arg directly —
`annotate_next_download`'s slot is consumed on `will-download`, which
`savePage` never fires, so saves take annotations as a verb arg instead.

**R6 — Importer side.** The drain sweep learns ONE-level subdirectory
traversal (the resources dir): today `staged.is_file()` skips it, so
HTMLComplete resources are never drained, never acked, and linger until
cull. Resource File facts mint like downloads (sha256 idempotency,
AttachmentStore). NEW `contained_by` edges: resource File `contained_by`
main HTML File — relations registry row 3 AS-IS (NO new relation kind, NO
schema change; item→item fits, and inheritance means reclassifying the
page moves its assets). Edges are written in the post-loop backfill lane
(the b99de98 deadlock lesson: relation backfills must never run inside
the yield loop). Ack-delete covers the whole bundle; emptied-dir removal
already exists (`_discard` prunes the parent) — verify and test it.
Dedupe interplay: byte-identical resources across saves dedupe to the
EXISTING fact — the contained_by edge must still be written from that
existing fact to the new main; a fully static re-save (all shas already
drained) is a no-op fact-wise, with Download-pane dup-notice parity.

**R7 — Scope.** SG-7 session stamps apply unchanged; scoped sessions
never hit Triage. Queue grouping/presentation of asset Files is PARKED
(explicitly out of this slice).

**R8 — Tier.** File-tier landing is v1-FINAL; Artifact derivation is
DEFERRED (a docling-style drain could derive readable artifacts later;
out of scope).

**R9 — Docs.** `schemas/types/facts/file.schema.json` provenanceProfile
gains the save_page writer variant; `schemas/sessions.yaml` documents the
new metadata fields; `memogarden-sessions/HANDOVER.md` gains a feature
section; keymap label copy updated. Relations registry untouched.

---

## Current-state ground truth

Every anchor read on the verification base above. Line numbers are exact
as of writing; re-verify before editing.

### Shell (memogarden-sessions/shell/src/)

- **tabs.cjs:1283-1309 — today's `savePage()`** (the thing this feature
  replaces). Instant `HTMLComplete` save of the ACTIVE tab: builds a
  timestamped name inline (`(t.title || hostish)` sanitized to
  `[^A-Za-z0-9._ -]`, trimmed, 60-char cap + `-<stamp>` + `.html`,
  :1291-1294), joins it straight onto `this.downloadsDir` (:1295 — NOT
  run through custody's `uniqueTarget`), `webContents.savePage(target,
  'HTMLComplete')` (:1296), then emits one `download_captured` with
  HARDCODED `actor: 'operator'` and `note: 'save_page'` (:1299-1304),
  `this.push()` (:1305). The `<name>_files` resources dir Chromium writes
  is never enumerated and never captured. Failure → `load_failed` event
  (:1306-1308). Two gaps this feature closes, visible right here: no
  unique-target pre-pick, no pane-tracker feed.
- **tabs.cjs:1351-1363 — `pageBoundsFor`/`layout()`.** Page views cover
  the whole window content area below the 76px chrome strip
  (`HEADER_H`); `layout()` re-fires `this.onLayout(pageBounds)` for
  overlays (:1362 — main.cjs:333 wires it to `pane.syncBounds()`). This
  is WHY a chrome-DOM modal cannot cover the page (R2): the page view is
  a native layer occupying that rect; chrome HTML owns only the top 76px
  (pane.cjs:2-5 states the same). The find bar works only because it
  inserts into the toolbar row (renderer.js:308-312).
- **tabs.cjs:69-75 — resize hook.** Closes the extension popup overlay
  (`ext.closePopupOverlay()`, :73) then `layout()`. This is the
  window-resize half of the overlay close contract.
- **tabs.cjs:452-459 — `controlOf(id)` / `controlMeta(id)`.** The tab
  control-state readers the actor resolution uses.
- **keymap.cjs:41 — `save_page: ['CmdOrCtrl+S']`** (DEFAULT_KEYMAP);
  **keymap.cjs:114 — label `'Save page to custody'`** (LABELS — becomes
  "Save page…" per R9); keymap.cjs:56 places `save_page` in the
  print/fullscreen menu section; `buildMenuSpec` (:133-144) generates the
  hidden application menu from this table. Ellipsis precedent:
  `'Find in page…'` (:117).
- **main.cjs:615-656 — `RUNNERS`.** `save_page: () => tabs.savePage()` at
  **:655** — the Ctrl+S retarget point. The hidden menu is built from
  keymap + extension commands in `rebuildCommandMenu` (:664-682) and set
  via `surface.menu.set(...)` (:679).
- **main.cjs:516-541 — the native `Menu.popup()` precedent**
  (`chrome:invoke 'open_session_menu'`): template descriptors + click
  handlers → `surface.menu.popup(surface.menu.build(template), win,
  args)` (:539) — `args` carries the anchor rect from the renderer. The
  ≡ menu follows this pattern.
- **main.cjs:271-321 — `custody.attach(...)` wiring**, including the
  **actor resolver** (:281-292): scans `tabs.views` for the downloading
  webContents → `actor: controlOf(tab) === 'agent' ? 'agent' :
  'operator'` (:288). This resolver exists because the old map silently
  degraded every download to operator (issue #31, found live 2026-12-02)
  — the save path MUST resolve actor through this same seam (R4).
  Broadcast mirror :293-294; pane hooks :297-305.
- **main.cjs:327-341 — tracker + pane wiring.** `createTracker` (:327-331,
  `onChanged` → `pushDownloads`), `new DownloadPane` (:332),
  `tabs.onLayout = () => pane.syncBounds()` (:333), `pushDownloads()`
  (:335-341 — coalesced ~5 Hz; sends `chrome:downloads` badge IPC +
  `pane.push(snapshot)`). **main.cjs:343-350** — `TERRARIUM_PANE_DEBUG=1`
  writes pane-debug PNGs to the session dir for headless E2E inspection.
- **pane.cjs (1-172) — the overlay template for the save modal.**
  In-window WebContentsView overlay: view created via
  `surface.view.createPane(preload)` (:104) loading
  `chrome/downloads-pane.html` (:33-34); re-added after the active page
  view so it paints ABOVE the page (:107-112); `visible` flips BEFORE
  `syncBounds` (the dead-⤓ lesson :113-117); bounds math with
  HEADER_H=76 (:149-162); diagnostic events `pane_toggled`/`pane_error`
  (:16-17, :38, :90, :131, :142 — "UI failures are facts too, never
  silent"); renderer console-message capture (:124-130); `hits(x,y)`
  (:165-169).
- **extensions.cjs:297-368 — the popup-overlay close contract** (what R2
  adopts): Esc via `before-input-event` (:318-323), blur (:325), tab
  switch (:57), window-resize via `closePopupOverlay()` from the tabs
  resize hook (tabs.cjs:73; public wrapper :364-368), idempotent teardown
  (:354-362). Wayland rationale recorded at :286-296: the library's
  detached popup window can never be positioned here (client moves
  forbidden — probe 2026-12-08).
- **custody.cjs** — the custody machinery the save path reuses:
  `uniqueTarget(dir, name)` (:98-110 — ` (1)` suffixing; a name whose
  `.part` exists counts as occupied), `sha256File` (:53-61),
  `guessMime` (:29-51), the annotation slot `setPendingAnnotation` /
  `consumePendingAnnotation` (:75-96 — one slot per tab, consumed by the
  next `will-download`, TTL 90s), and the `download_captured` emission
  shape (:225-244: actor, filename, url, size, content_type, mime,
  sha256, captured_at, session, machine + forwarded provenance) with the
  daemon broadcast (:245-247).
- **downloads.cjs:31-142 — the pane tracker.** `createTracker`:
  `begin/progress/done/failed` rows; `done()` (:84-98) marks `dup` via
  `capturedShas`; **hydration** reads the last 512KB of the session's
  `events.jsonl` for `download_captured` shas (:42-50) so re-download
  detection survives restarts. Rows themselves are LIVE-ONLY (no row
  hydration). A save-page capture feeds `tracker.done(...)` for row
  parity (P1); its sha lands in dup detection automatically once the
  event is emitted.
- **events.cjs:18-37 — `EventLog`.** `log.emit(event, fields)` appends
  `{ts, seq, event, actor, ...fields}` to `<sessionDir>/events.jsonl`;
  seq continues across restarts; the drain dedups on (session, seq, ts).
  This is the emission channel for every `download_captured`.

### Bridge — NOTE: the python package, NOT shell/src/
(memogarden-sessions/memogarden_sessions/)

- **bridge_daemon.py:90-91 — `DISPATCH_VERBS`** = fill, click, scroll,
  navigate, press_key, set_files, annotate_next_download. The dispatch
  gate (:500-506): OPERATOR-held tab → `dispatch_refused` fact +
  RuntimeError; otherwise PASSTHROUGH via
  `self.bridge_for(session).request(verb, params)` (:506). `canDispatch`
  shell-side parity: open and agent-held tabs both accept dispatch
  (control.cjs:131, bridge.cjs `gate()` :321-328) — defense in depth.
- **bridge_daemon.py:290-301 — `VERB_TIMEOUTS`** (per-verb; save_page
  needs an entry — page serialization is slow; navigate's 30s is the
  nearest precedent).
- **bridge_daemon.py:303-312 — `_handle_event('download_captured')`**:
  the custody broadcast triggers the near-instant drain
  (`_schedule_drain_trigger`, delay `DRAIN_TRIGGER_DELAY_DOWNLOAD = 5.0`
  at :45). Save-page events ride the SAME broadcast (custody.cjs:245-247
  shape) and need no new daemon event handling.
- **bridge.cjs (shell/src/) — the shell-side verb router.**
  `route()` :128-258; dispatch verbs call `this.gate(params.tab)` then
  dispatch (fill at :180-183 is the shape); `annotate_next_download`
  (:237-250) is the annotation precedent; refused dispatches emit the
  `dispatch_refused` fact (:117-123). A `save_page` case lands here.
- **bridge_agent.py — the agent CLI.** Method surface
  (`annotate_next_download` :241-249 is the model), usage text
  (:319-320), CLI dispatch (:442-450), flag scanning via `_scan_flags`
  (:267+ — `--mode/--name/--annotation` ride it).

### Importer (memogarden root, providers/sessions-importer/)

- **importer.py:125-186 — `sync()`.** Per session: capture events read
  once (:129), then per stream dir `for staged in sorted(
  sdir_path.iterdir())` (:131) with **`if not staged.is_file(): continue`
  (:132-133)** — the one-level-subdir skip that leaks HTMLComplete
  resources today (they are never drained, never acked). Partial-suffix
  skip :134-135; sha256 :136; dedup probe `_already_drained` (:137-139;
  impl :620-632 — `(session, sha256)` over File items) → discard;
  otherwise AttachmentStore write (:141), `_fact(...)` yield (:146),
  **pending-ack** (:150-152 — the PREVIOUS staged file is discarded only
  after the next yield resumes, i.e. the previous fact was committed;
  final ack :183-186). Session entity upsert :161-165; **backfill lane
  :170-182** — relations backfills run AFTER the last fact yield because
  a backfill INSERT upgrades the deferred transaction to the write lock
  across later yields → `database is locked` deadlock (found live
  2026-12-02; the b99de98 lesson R6 cites). NEW contained_by edges MUST
  ride this post-loop lane.
- **importer.py:484-559 — `_backfill_relations`.** Existing kind split
  (ruling 2026-12-10, registry row 11): Files with
  `metadata.stream='downloads'` → `originated_from` the Session ENTITY;
  everything else → `contained_by`. UNIQUE(kind, source, target) +
  NOT-EXIST probe make reruns no-ops (:497-500, :522-532). Resource→page
  edges are ITEM→ITEM (a different shape) but reuse the same lane
  discipline and no-op idempotency approach; registry row 3 covers the
  kind (schemas/relations.md:68: `contained_by` | passive-by | none |
  inherits | item → item — AS-IS, no new kind, R6).
- **importer.py:600-618 — `_capture_events`.** filename → LATEST
  `download_captured` event from events.jsonl. Save-page resource events
  must therefore carry the staged basename in `filename` to be found.
- **importer.py:634-689 — `_fact`.** Metadata base (:643-663: provider,
  source, `stream` :646, session, machine, account, url, downloaded_by
  with actor fallback, captured_at, storage_root, drained_at) + the
  forward list (:672-676: url_chain, mime, etag, initiator_origin,
  page_url, page_title, tab, annotations — forwarded when present).
  R4's `capture`/`mode` (+ resource `page_url`/relative path) join this
  forward list. Scoping via `_scoped_metadata` (:688 — SG-7 stamps, R7).
- **importer.py:61-62 — `EVENTS_SKIP = ("download_captured",)`** — the
  event is folded into File metadata, never a SessionEvent fact.
- **importer.py:691-702 — `_discard`.** Unlinks the staged file and
  **prunes the parent dir when empty (:698-699)** — the emptied-dir
  removal R6 says to verify and test (it makes bundle ack-delete leave
  no resources-dir husk).

### Schemas (memogarden root)

- **schemas/relations.md:68 — row 3 `contained_by`** (item is contained
  by container; passive-by; transitivity none; inheritance inherits;
  item → item). Principles (:39-43): containment is the strongest tie and
  the same blob may be `contained_by` different facts — exactly the
  dedupe-interplay shape of R6.
- **schemas/types/facts/file.schema.json — `provenanceProfile`**
  (documentation string, metadata is NOT validated): the
  memogarden-sessions writer variant enumerates the metadata key set
  (provider/source/stream/session/machine/account/url/downloaded_by/
  captured_at/storage_root/drained_at + the forwarded-from-
  download_captured parity keys). R9 adds the save_page fields here.
- **schemas/sessions.yaml:148-156** — the `download_captured` lifecycle
  fact doc; **:164-236** — the DRAIN block (presence-as-queue,
  ack-after-commit, (session, sha256) dedup, fact shape + forwarded
  metadata, scoping, trigger, session-entity relations incl. the
  2026-12-10 originated_from amendment). R9 documents the new fields in
  this block.

---

## WORK

Five phases. Each phase ends with: commits per repo (worktree protocol —
register with awt before writing code), suites green, and a report
fragment. Do not start a later phase before the earlier one's gate
closes. P5 is gates, not steps — it runs at the end.

### P0 — Shell surface (≡ menu + save modal + planner + Ctrl+S retarget)

Goal: the operator can open the modal; nothing captures yet (P1 wires
custody).

Files: `shell/src/chrome/index.html`, `shell/src/chrome/renderer.js`, new
`shell/src/chrome/save-modal.html` + `shell/src/chrome/savemodal-preload.cjs`
+ `shell/src/savemodal.cjs` (module), new `shell/src/save-planner.cjs`
(pure), `shell/src/main.cjs`, `shell/src/keymap.cjs`, `shell/src/tabs.cjs`
(instant-path removal), `shell/test/`.

Semantics:

1. **≡ button**: static `<button id="page-menu" title="Page menu">≡</button>`
   in `#toolbar` AFTER `#session-pill` (index.html:254-263 — the pill is
   today's last element). Same text-glyph button styling as `← → ⟳ ⤓`
   (:101-105). Renderer click → `chrome:invoke 'open_page_menu'` with the
   button rect (pill onclick precedent renderer.js:400-402). Rendering
   sanity check for U+2261 goes on the implementation-lookover checklist
   (glyph fallback / clipping at small widths).
2. **≡ native menu**: `chrome:invoke 'open_page_menu'` handler in
   main.cjs builds a template (descriptor list, session-pill-menu shape)
   with one item, **label "Save page…"** (label copy carries the ellipsis;
   append the effective `save_page` accelerator from the loaded keymap the
   way menu items show shortcuts), click → open the modal. Popup via
   `surface.menu.popup(surface.menu.build(template), win, args)`
   (main.cjs:539 precedent). The menu structure admits future items; this
   slice ships exactly one.
3. **Save-modal view** (`savemodal.cjs`): follow pane.cjs as the template —
   lazy-created WebContentsView (`surface.view.createPane`-family seam),
   re-added above the active page view on show, `visible` flips before
   bounds sync, `syncBounds()` centered dialog box (clamp to content
   bounds; rides `tabs.onLayout` for window moves like pane.cjs:149-162),
   renderer console-message capture, diagnostic events
   **`save_modal_opened` / `save_modal_closed` / `save_modal_error`**
   (pane_toggled/pane_error precedent — UI failures are facts).
   Close contract = ext-popup-overlay (R2): Esc (`before-input-event`),
   blur, tab switch, window-resize (hook the tabs.cjs:69-75 resize path
   the way `ext.closePopupOverlay()` does). Modal HTML per R2 exactly:
   title "Save page", editable name field, radio "Bundle into single
   HTML" (default selected), radio "Save HTML" + sub-checkbox "include
   page assets" (default unchecked, enabled only while Save HTML is
   selected), Save / Cancel. The modal receives the pre-filled name from
   the planner (below) at open time and returns `{name, mode}` on Save.
4. **Pure save-planner** (`save-planner.cjs`): no electron import,
   node:test-able like downloads.cjs. Functions: `planName(title, url,
   mode)` — the tabs.cjs:1291-1294 sanitize (title-or-host, `[^A-Za-z0-9._ -]`
   strip, trim, 60-char cap, hostish/'page' fallbacks) + mode extension
   (`.mhtml` / `.html`); `MODES` map — `mhtml → {savePageMode: 'MHTML',
   mime: 'multipart/related', ext: '.mhtml'}`, `html → {'HTMLOnly',
   'text/html', '.html'}`, `html+assets → {'HTMLComplete', 'text/html',
   '.html', resources: true}`; `planTarget(downloadsDir, name)` — pre-pick
   via custody `uniqueTarget` (custody.cjs:98-110) BEFORE savePage, and
   derive the resources-dir glob stem (`<basename>_files`) from the PICKED
   target (R3: never assume a fixed path — enumerate only after the
   savePage promise resolves).
5. **Ctrl+S retarget**: `RUNNERS.save_page` (main.cjs:655) opens the
   modal for the active tab instead of instant save; remove the instant
   path (tabs.cjs savePage becomes the P1 orchestration entry — no
   caller may reach an instant HTMLComplete save anymore). Keymap label
   → `'Save page…'` (keymap.cjs:114). The keymap ACTION id stays
   `save_page` (no rebinding churn for existing user keymap.json files).

Tests (shell/test/, node:test per repo conventions — `cd shell && npm
test`): planner pure pins (sanitize caps/fallbacks, mode map, extension
per mode, resources-stem derivation, unique-target pre-pick against a
temp dir incl. occupied-`.part` behavior); keymap label/menu-spec pins;
savemodal state machine pins (show/hide/close-contract decisions, no
electron). 

### P1 — Custody capture (three-mode orchestration + pane parity)

Goal: Save in the modal captures; all three modes land in `downloads/`
as `download_captured` events.

Files: `shell/src/tabs.cjs`, `shell/src/save-planner.cjs` (if the
orchestration pushes pure helpers down), `shell/src/main.cjs` (tracker
feed wiring), `shell/test/`.

Semantics:

1. `tabs.savePage({tab?, name, mode, annotations?})` — the single
   orchestration entry (operator modal passes the active tab + modal
   fields; no annotations on the operator path — R2 has no annotation
   UI). Plan target via the planner; `webContents.savePage(target,
   savePageMode)`; on promise resolution: stat + sha256 the main file,
   emit `download_captured` with `{actor, filename, url, size,
   content_type, mime, sha256, capture: 'save_page', mode,
   annotations?, captured_at, session, machine}` — the custody.cjs:225-244
   shape plus R4 fields, MINUS `note` (R4 retires it). Actor: operator
   modal path stamps `'operator'`; the shared entry still resolves
   through the control-state seam when invoked for a tab (P2) — one
   resolver, no hardcoded second path (R4, #31 lesson).
2. **HTMLComplete resources**: after the promise resolves, enumerate the
   resources dir (glob `<picked-basename>_files`; recursive walk —
   Chromium nests subdirs for some sites) and emit one
   `download_captured` per resource file: `filename` = the staged
   basename (importer matches events by filename — importer.py:614-615),
   `capture: 'save_page'`, `mode: 'html+assets'`, an is-resource marker,
   page `url` + the resource's path relative to `downloads/` (R4 — no
   per-resource URL), size + sha256 per file; exact event key names
   follow house style — the SEMANTICS (identifiable-as-resource + page
   url + bundle-relative path) are what is pinned here. Emissions happen
   AFTER the main event (order matters for drain matching).
3. **Pane row parity**: feed the tracker — `tracker.done({id, filename,
   size, sha256, actor})` per emitted capture (main.cjs wiring; the save
   path has no begin/progress — instant). Rows then behave like download
   rows: badge count, dup marking via the sha set (downloads.cjs:84-98),
   pane push through `pushDownloads`. provisional(2026-12-17): saves do
   NOT auto-open the pane (pane.cjs auto-open stays will-download-only;
   the modal itself is the operator's feedback surface) — record in the
   report. Daemon broadcast: emit the `download_captured` mirror frame
   per event (custody.cjs:245-247 shape) so the near-instant drain
   trigger fires for saves too (bridge_daemon.py:303-312 handles it
   unchanged).
4. Failure path: savePage rejection or enumeration error →
   `save_modal_error` (operator path; the modal shows the error state)
   or the verb's error return (P2) + a `load_failed`-grade event for the
   log (tabs.cjs:1306-1308 precedent, retagged for the new path). A
   failed save leaves NO partial event: pick a fresh target on retry
   (the pre-picked name is only claimed once the file exists — if
   savePage created it, clean up or re-unique before retry; pin the
   chosen behavior in a test).

Tests: orchestration pins against a temp session dir with a stubbed
webContents (all three modes; resource enumeration incl. nested dirs;
event field contract incl. capture/mode/annotations; failure path emits
no capture); tracker parity (rows + dup marking from save shas); event
ORDER (main before resources).

### P2 — Agent verb (daemon + CLI)

Goal: `terrarium-agent` (bridge_agent.py) can save a held tab.

Files: `memogarden_sessions/bridge_daemon.py`,
`memogarden_sessions/bridge_agent.py`, `shell/src/bridge.cjs`,
`tests/test_bridge_daemon.py` / `tests/test_bridge_agent_cli.py`.

Semantics:

1. Daemon: add `"save_page"` to `DISPATCH_VERBS` (bridge_daemon.py:90-91)
   — dispatch gate applies as-is (refused on operator-held tabs with the
   `dispatch_refused` fact, :500-506; open and agent-held tabs proceed).
   Passthrough needs no new daemon logic. `VERB_TIMEOUTS` entry —
   generous (page serialization + resource enumeration; use navigate's
   30s class or more).
2. Shell router: `case 'save_page'` in bridge.cjs `route()` —
   `this.gate(params.tab)` (parity with the daemon gate), then
   `tabs.savePage({tab: params.tab, name: params.name, mode:
   params.mode || 'mhtml', annotations: params.annotation})`. Mode
   validation: one of the three, else error. The result returns the
   captured filenames (+ mode) so the agent can correlate.
3. Actor: resolved at capture time from tab control state by the shared
   seam (P1) — an agent-held tab stamps `actor: 'agent'`; an open tab
   stamps `'operator'` (exactly the download resolver's semantics,
   main.cjs:288). NEVER trust a verb param for actor (R4).
4. CLI: `BridgeAgent.save_page(session, tab, *, mode='mhtml', name=None,
   annotation=None)` (method, :241-249 model); usage line after
   `annotate_next_download` (:319-320); CLI dispatch with `_scan_flags`
   for `--mode/--name/--annotation` (:442-450 model; annotation is JSON,
   parse-error → usage).

Tests: daemon gate (operator-held refusal + fact; open/agent-held
passthrough), CLI arg parsing (flags, JSON annotation, defaults), shell
router case (gate + delegation + mode validation) per the existing
test_bridge_daemon/test_bridge_agent_cli patterns.

### P3 — Importer (subdir sweep + resource facts + contained_by)

Goal: saved pages drain completely — main + resources as File facts,
resources `contained_by` the page, bundle fully acked.

Files: `providers/sessions-importer/sessions_importer/importer.py`,
`providers/sessions-importer/tests/` (the repo's pytest layout —
follow its own test dir conventions).

Semantics:

1. **One-level subdir traversal** in the sweep (importer.py:131-133):
   when a staged entry is a directory, iterate its files as staged items
   of the SAME stream (the resources dir lives inside `downloads/`). One
   level only — a directory inside the resources dir is walked for FILES
   but never recursed as a new nesting level of streams (Chromium's
   `<name>_files/` may itself contain subdirectories; treat any regular
   file under the entry as drainable). Sorted deterministically; mains
   before their resources is NOT required for correctness (dedup +
   edges handle any order) but keep name-sorted iteration.
2. **Resource facts**: mint exactly like downloads — sha256 →
   `_already_drained` probe → AttachmentStore write → `_fact(...)` yield
   with the event matched by basename (resource events carry `filename`
   = staged basename, P1). R4 fields (`capture`, `mode`, page url,
   relative path) join the `_fact` forward list (:672-676) so they land
   in File metadata. Stream stays `downloads` (R4) — NOTE: this means
   resource Files get `originated_from` → Session entity from the
   existing backfill split (:484-559) like any download; that is
   CORRECT and unchanged (origin relation to the session, containment
   to the page — two different questions, registry rows 11 and 3).
3. **contained_by edges**: resource File `contained_by` main HTML File
   (item → item). Match resources to their main via the event fields
   (mode `html+assets` + the relative path / page url correlation — pin
   the exact join key in the implementation; the main event's filename
   and the resource's relative path derive the same bundle). Written in
   the POST-LOOP backfill lane (:170-182): collect (resource_uuid,
   main_uuid) pairs during the walk, emit them as a backfill pass next
   to `_backfill_relations` — NEVER inside the yield loop (deadlock
   lesson). Idempotent the same way: probe UNIQUE(kind, source, target)
   before insert. Dedupe interplay (R6): a byte-identical resource
   dedupes to the EXISTING fact (`_already_drained` → no new fact) but
   the edge from that existing fact to the NEW main must still be
   written (collect the existing uuid for the edge lane); a fully
   static re-save is a no-op fact-wise with only edge no-ops remaining.
4. **Ack + cleanup**: the pending-ack pattern (:146-152, :183-186)
   extends naturally — resource files are pending-acked like mains
   (discard previous on next yield; ack the last at completion).
   `_discard` (:691-702) then unlinks each file and prunes the
   resources dir when it empties (:698-699) — VERIFY this cascades for
   the bundle (main last, or any order — the parent prune only fires on
   truly empty dirs) and TEST it: after a full drain of an
   html+assets bundle, `downloads/` holds neither the main, the
   resources dir, nor any husk.

Tests (pytest, the sessions-importer suite): subdir sweep (resources
drain; nested dirs; partial-suffix inside resources never drains);
resource fact shape (R4 metadata via the forward list); contained_by
edges (fresh + deduped-resource + static-resave no-op); ack-delete of
the whole bundle + empty-parent removal; edge lane stays post-loop
(regression: no yield between backfill inserts).

### P4 — Docs + schemas

Files: `schemas/types/facts/file.schema.json`,
`schemas/sessions.yaml`, `memogarden-sessions/HANDOVER.md`,
`shell/src/keymap.cjs` (label — if not already landed in P0).

Semantics:

1. file.schema.json provenanceProfile: extend the memogarden-sessions
   writer variant with the save_page additions — `capture:'save_page'`,
   `mode` (mhtml|html|html+assets), and the resource provenance (page
   url + relative path; no per-resource URL — Chromium relocates
   resources), replacing the retired `note:'save_page'`.
2. sessions.yaml: the `download_captured` block (:148-156) and the DRAIN
   block (:164-236) gain the new fields + one line on the save-page
   writer and the bundle drain (resources `contained_by` the page File,
   registry row 3; ack-delete covers the bundle).
3. HANDOVER.md: a feature section per the file's heading convention
   (date + branch + files; design rulings R1–R9 compressed; the
   provisional markers resolved).
4. Keymap label `'Save page…'` (R9; MENU_SECTIONS placement unchanged).

### P5 — Verification gates (gates, not steps — all must pass before
merge/packaging closes)

1. **Shell unit suite**: `cd memogarden-sessions/shell && npm test`
   (node --test, repo convention) — green, counts recorded before/after.
2. **Importer suite**: the sessions-importer pytest — green, counts
   recorded.
3. **Scratch-session live E2E**: a FRESH `terrarium begin` scratch
   session ONLY — never an operator session. Cover: all three modes from
   the modal (file lands in the session `downloads/`, event fields
   correct incl. capture/mode/actor); Ctrl+S opens the modal (no instant
   save); ≡ menu → modal; Esc/blur/resize close contract; agent verb on
   a held tab (`actor: 'agent'` + annotation riding the event); drain
   (run the importer against the scratch session): File facts for main +
   resources, contained_by edges resource→page, bundle ack-deleted with
   no dir husk; SG-7 scope stamps on a scoped scratch session (never
   Triage, R7); Download-pane rows + dup-notice parity
   (`TERRARIUM_PANE_DEBUG=1` headless inspection, main.cjs:343-350).
4. **Merge + packaging gates**: suites green on the merged heads;
   sysadmin PKGBUILD bump + sudo-gate install + installed-build verify
   (the repo's standing release path — record shas). Commit + push per
   the working agreements (on agent judgment; never push a concurrent
   session's commits).

---

## Known limits (R3 — operator-accepted as Chrome parity)

- Live-DOM serialization: the saved page reflects post-JS state at save
  time, not the wire HTML.
- Lazy-load: content below the scroll line may be missing from the
  capture.
- blob:-built pages save the shell document, not the generated artifact
  (the DBS client-side-PDF case).
- `(1)` suffixing: Chromium's own collision suffix is neutralized by the
  pre-picked unique target + the post-resolution glob (custody.cjs:98-110).

## Parked (explicitly out of this slice)

- **Queue grouping/presentation of asset Files** (R7): how resource
  Files present in queues — the console member-collapse precedent is the
  future shape; a later slice.
- **Artifact derivation** (R8): File-tier landing is v1-FINAL; a
  docling-style drain deriving readable artifacts from saved pages is a
  future possibility, not scope.
- **Anchor discrepancies corrected by this spec** (recorded, no action):
  the bridge daemon/CLI live in `memogarden-sessions/memogarden_sessions/`
  (`bridge_daemon.py`, `bridge_agent.py`), NOT `shell/src/` as the
  discussion's anchor list assumed; all pinned line numbers otherwise
  verified exact (tabs.cjs:1283, keymap.cjs:41/:114, main.cjs:655,
  importer.py:131/:146-152/:698, relations.md row 3 at :68). Two
  current-state facts the discussion implied but the code did not yet
  have: today's savePage does not run its name through
  `uniqueTarget` (timestamped name only) and does not feed the pane
  tracker — both are introduced by this feature, not regressions.

---

*Spec ends. Executor: start at P0 in a registered worktree; the Rulings
outrank this spec's mechanical details; report deviations (and resolve
every `provisional(2026-12-17)` marker) instead of silently adopting
them.*
