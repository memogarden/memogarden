# Recon: Terrarium current shipped state (read-only)

**Date:** 2026-12-26 · **Repo:** `/home/kureshii/memogarden/memogarden-sessions` · **HEAD:** `90a62bc` (main, == origin/main, 0/0 divergence)
**Mission:** establish current state before planning "terrarium v2: feature parity with chrome" so nothing existing gets re-planned.

## 1. Repo confirmation + shape

Terrarium lives in `memogarden-sessions` — confirmed. **Architecture correction to the
brief:** Terrarium is NOT a Chromium extension + native host. It is an **Electron session
shell** (one Electron process per session, own profile/userData) + a python **bridge
daemon** (arbiter, unix socket) + two CLIs:

- **Shell** — `shell/src/main.cjs` (entry, `shell/package.json` main), WebContentsView per
  tab (`shell/src/tabs.cjs`, 79k), chrome UI (`shell/src/chrome/{index.html,renderer.js}`),
  custody (`custody.cjs` — will-download → `downloads/`), extension hosting
  (`extensions.cjs` — `loadExtension` loop + `electron-chrome-extensions@4.10.0`),
  seam discipline (`src/adapter/surface.cjs` is the only electron-importing module).
- **Daemon + agent client** — `memogarden_sessions/bridge_daemon.py` (asyncio unix-socket
  arbiter, generic verb forwarder with `VERB_TIMEOUTS` + `DISPATCH_VERBS` tables),
  `bridge_agent.py` (python agent CLI), `bin/terrarium.js` (operator JS CLI:
  create/open/close/begin/rename/cull/label/scope/use/release/items/sessions).
- **MemoGarden integration** — session `events.jsonl` + custody streams
  (`downloads/`, `screenshots/`) drained by the ROOT-repo `providers/sessions-importer`
  (trigger.py probe-drains; drain = fact + Session entity upsert, SG-7 scope stamps).
- **"extension 0.1.0-35" decoding:** `0.1.0-35` is the AUR **package pkgrel**
  (`~/sysinfo/aur/terrarium-sessions/PKGBUILD`: pkgver=0.1.0, pkgrel=35) — not a browser
  extension version. The repo's only Chrome extension is the LEGACY spike
  `mg-control-tabs` 0.1.0 (`memogarden_sessions/extension/manifest.json`, daemon-v0 era).

**HEAD + post-2026-12-17 activity:** last commits are BOTH dated 2026-12-17 —
`dc70412` (save-page merge) and `90a62bc` (bubble_records — structured per-row pane
capture for the whatsapp importer robustness slice, read-only `query`/`content`
addition, `memogarden_sessions/bubble_records.py`). Nothing after 12-17. One stale
local worktree (`wt/memogarden/sessions-spike` on `feat/ctrl-n-new-session` @ 16b9f16,
Nov-era). Remote: `github.com/memogarden/memogarden-sessions`.

**Verb surface of record** (`shell/src/bridge.cjs` route cases): `tabs, new_tab,
close_tab, snapshot, content, query, wait_for, screenshot, fill, click, scroll,
navigate, press_key, set_files, control(use/release), note, annotate_next_download,
save_page, emit-fact`. No move/PWA/reader verbs.

## 2. Feature presence checks

### PWA install/uninstall — NO CODE
Grepped `pwa|install|management|developerPrivate|externally_manageable|webapp|
beforeinstallprompt|setLaunchHandler` across `shell/src`, `shell/bin`, docs: only
preload-install/package-install noise. **Zero PWA code.** The only `chrome.management`
existence is passive: Electron 45's native extension-binding subset lists `management`
among its 14 natively-exposed APIs (`docs/extension-browser-namespace.md` §2) — no shell
code calls it; functionality unverified. Extension surface = load-unpacked-from-dir
(`~/.local/share/memogarden/extensions`, re-loaded every boot, best-effort) + toolbar
popup overlay; no uninstall/disable UI (app menu is Show/Quit/Commands only,
`main.cjs:461-463,772`).

### Move tab to session — NO CODE
No `moveTo/move_tab/assign/session-transfer` operation in shell or daemon. The only
"move" hit is `moveToGroup` in the **legacy spike extension**
(`memogarden_sessions/extension/background.js` — chrome.tabGroups grouping, daemon-v0
era; `tabGroups` is not even in the shell-era supported namespace list). Sessions are
separate OS processes; tabs exist only inside their own session's process.

### Reader mode / reader view — NO CODE
`grep reader|readability` → only unix-socket reader-variable noise (`bridge_daemon.py`,
`daemon.py`). No readability library anywhere in the repo (or workspace: docling =
PDF-only, artifact-handler = markdown span-chunking).

### Save-page — LANDED 2026-12-17 (the known landing, verified in situ)
≡ menu → save modal → 3-mode capture (`MHTML | HTMLOnly | HTMLComplete`, one
`webContents.savePage` each) → `download_captured` events with `capture:'save_page'`+
`mode` metadata → `save_page` agent verb (daemon 60s budget + CLI) → importer drains
main+resources with `contained_by` edges. Files: `shell/src/{keymap,main,tabs,bridge,
save-planner,savemodal}.cjs` + `shell/src/chrome/{index.html,renderer.js,save-modal.html,
savemodal-preload.cjs}` + `memogarden_sessions/{bridge_daemon.py,bridge_agent.py}`;
importer half in ROOT repo (`e387326` subdir sweep + resource facts + contained_by,
`0297105` schema R9; tests `providers/sessions-importer/tests/test_save_page.py`).
Ctrl+S retargeted; spec of record `notes/terrarium-save-page-spec.md` (root).
js 290 / py 78 / importer 59 tests at merge.

### Android / native viewer — NO CODE
`memogarden-android` = provider-node + trellis Kotlin app (phone-content ingest,
Notification shelf watch, IdP device flow). Zero terrarium coupling, zero session-item
rendering; its only MG-app navigation is `open_path` deep-links to platform webapps.

## 3. Architecture feasibility notes (code evidence)

- **PWA install cannot ride chrome APIs here.** Electron has no installable-PWA
  mechanism (no beforeinstallprompt UI, no webstore). Plausible shell-native shape:
  fetch the page's web manifest, mint a dedicated session whose boot URL = start_url
  (the `default`-session link-handoff lane + `navigationHistory` restore already exist),
  and register a `.desktop` entry (`shell/packaging/terrarium.desktop` is the pattern,
  incl. the reserved-name contract). No new permission needed — this is shell + CLI
  code, not an extension API. The `chrome.management` binding exists natively in
  Electron 45's 14-API subset but is uncalled/unverified (living inventory =
  `memogarden-sessions` GitHub issue #32).
- **PWA/extension uninstall is registry work, not API work.** Memogarden-side "apps"
  would be manifest/config entries (precedents: `scopes.json`, `keymap.json` XDG config
  modules) + session cull (`terrarium cull` guards already exist); real Chrome
  extensions load from an unpacked dir — removal = dir cull + boot re-load loop, no
  chrome.management dependency required.
- **Tab move between sessions must be a handoff, not a transfer.** Sessions are separate
  processes with separate partitions — a WebContentsView cannot cross. Feasible shape =
  serialize URL(s) (culled-session flat tab list and the `navigationHistory` save shape
  in `tabs.cjs` are the existing serialization idioms) → open in target session via the
  existing second-instance forward path (`extractForwardedUrl` / `terrarium open
  default <url>`) or a new bridge verb. Drag-and-drop is an operator-UI gesture on top —
  no DnD surface exists (pages are native layers above the chrome DOM).
- **Reader view builds on the save-page custody pipeline.** `savePage` HTMLComplete
  already captures full DOM + resources into `downloads/` with `contained_by` edges and
  is reachable as an agent verb — a reader conversion is a post-capture derivation
  (extract main content → markdown/Document). Missing piece: a readability extraction
  stage (none exists; docling=PDF, artifact-handler=markdown chunking are adjacent, not
  overlapping). Partially-included feed articles could invoke `save_page` per article.
- **New verbs follow a settled pattern.** Daemon = generic forwarder: add a `bridge.cjs`
  route case + `VERB_TIMEOUT_MS` entry, a daemon `VERB_TIMEOUTS`/`DISPATCH_VERBS` row
  (dispatch-gated only if input-class), `bridge_agent.py` + CLI rows, SKILL.md row.
  `bubble_records` (HEAD) is the freshest example of this extension idiom.

## 4. Verdict table

| Roadmap bullet | Verdict | Evidence |
|---|---|---|
| PWA install (memogarden + non-mg) | **NOT STARTED** | zero code; only native-but-unused `chrome.management` listing in docs |
| PWA uninstall | **NOT STARTED** | no management UI, no registry, extension dir has no removal path |
| Move tab to session | **NOT STARTED** | no verb/gesture; only legacy-spike `moveToGroup` (dead era, wrong API surface) |
| Native viewer on Android | **NOT STARTED** | memogarden-android has no session-item/terrarium code |
| Reader view (readly v2 bullet) | **NOT STARTED** | no reader/readability code anywhere |
| Save-page custody capture (context baseline) | **LANDED** (0.1.0-35, 2026-12-17, both halves pushed) | `dc70412` + root `e387326`/`0297105`; verified in code + tests |

## 5. Open questions

1. Is Electron 45.5's native `chrome.management` binding functional for anything useful
   (getSelf, uninstall self)? Unverified — issue #32 (living API inventory) is the
   reference; not fetched during this recon.
2. HANDOVER's save-page section still says "merge + pkgrel + live E2E are the P5 gates,
   pending" — the merge and pkgrel 35 have since landed, but operator live-verification
   of save-page on the installed build is not recorded anywhere I found. Worth an
   operator confirmation before v2 planning treats save-page as fully closed.
3. For "feature parity with chrome," the roadmap bullets imply a fourth gap not yet
   listed: bookmarks/downloads/history surfaces are explicitly NOT wired
   (`shell/README.md` keymap section) — candidate additions for the same parity pass.
