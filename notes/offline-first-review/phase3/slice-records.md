# Phase 3 slice records (satellite client lib)

Per-slice authoring + review records. Impl spec:
`phase3-client-lib-impl-spec.md` (this directory, `eee603a`).

## Slice A — protocol core + §12 vectors (LANDED, reviewed 2026-12-31)

- Author: fresh-context subagent; worktree `~/.wt/satellite-client`
  (branch `feat/satellite-client-phase3`), 3 commits
  `c5e8aa4` (scaffold) → `966d5ee` (protocol core) → `c8caa7b` (tests
  + provenance). Reviewed + suite re-run by parent: 77/77 vitest,
  tsc clean, tree clean.
- §12 vector cross-check: **BYTE-EQUAL** vs
  `memogarden-api/tests/test_satellite_vectors.py:54-169` (43
  constants); positive signatures REGENERATED from the published
  seeds reproduce the §12 signature values byte-for-byte (provenance
  doc: `test/VECTOR_PROVENANCE.md`).
- Review rulings (ratify-by-diff):
  - Relay-port step-4 mapping: `proof.port` ≠ dialled port →
    `'not-a-satellite'` (absent, no alarm); step-4 instance_id
    mismatch → `'wrong-instance'`; step 3/5 signature failures →
    `'bad-signature'` (ALARM). Documented in `verify.ts` docstring.
  - Malformed CALLER context (bad pin/nonce/port args) throws
    TypeError — a caller bug, never a taxonomy outcome.
  - Node quirk: raw private Ed25519 import unsupported in Node
    WebCrypto; test-side signing wraps seeds in the fixed RFC 8410
    PKCS8 prefix (verify path unaffected).
  - Subagent generation-integrity events: 2 corrupted constants +
    1 corrupted test body in its first vectors.ts write — all caught
    by the mechanical byte-cross-check + suite and fixed before
    landing. Mechanical verification is the load-bearing guard
    (fresh subagent context corrupted too — corroborates the
    2026-11-30 pattern).
- Impl-spec anchor fix owed: §1.1 cites spec:495–531 for the identity
  doc; the actual shape block is spec:573–588 (wire rules vs response
  document). Fix rides the §5/D-spec authoring commit.

## Slice B — discovery + handshake + taxonomy (LANDED, reviewed 2026-12-31)

- Author: fresh-context subagent; same worktree `~/.wt/satellite-client`
  (branch `feat/satellite-client-phase3`), 2 commits `d3c7f7c`
  (source) → `9a5999d` (tests). Parent re-ran the suite: **144/144**
  (A's 77 + B's 67), tsc clean, tree clean, src/index.ts edit verified
  additive-only by diff.
- RATIFIED (parent, ratify-by-diff): **stop-on-any-response scan
  rule** — fall through to the next candidate ONLY on pre-response
  failure (unreachable); any HTTP response ends the scan with that
  verdict. Rationale: §6's fall-through sentence reads on the
  UNREACHABLE framing; a responding source is information-bearing
  (taxonomy), and scanning past a responding non-satellite is the
  port-fingerprinting behavior the design avoids. Documented in
  `discovery.ts`.
- Ratified edges (documented in `handshake.ts` docstring): 200 with
  non-JSON content-type → not-a-satellite (spec:528-530 "MAY enforce"
  — enforced); 200 JSON that fails parse → not-a-satellite; body-read
  failure after headers → unreachable, scan continues (no complete
  response arrived). `generateNonce()` lives in `handshake.ts` (A's
  pinned surface untouched). Upfront TypeError on bad port/key_id
  args (URL-injection guard), consistent with A's throw-don't-verdict
  convention.
- Test rig note: `test/client/mock.ts` = seed-signed fake satellite
  whose proof binds the LIVE nonce + dialled port (§12 fixtures power
  the attestation byte-for-byte) — this mock is the base for Slice
  D's standalone mock-satellite server.


## Slice C — storage + capability + outbox + LNA (LANDED, reviewed 2026-12-31)

- Author: fresh-context subagent; worktree `~/.wt/satellite-client-c`
  (branch `feat/satellite-client-phase3-storage` from A's `c8caa7b`),
  6 commits `134734d` (fake-indexeddb devDep) → `3761fb1` (storage) →
  `a2bbf21` (capability) → `5eca394` (outbox + drain-state) →
  `4cb06fa` (LNA) → `1e3c739` (facade). **The agent died on the
  5-hour usage limit ([1308]) right after its final verification —
  no report**; parent reconstructed this record from worktree
  inspection + own re-verification (usage-limit-death recipe).
- Parent verification: 170/170 in the C tree (A's 77 + C's 93), tsc
  clean; localStorage ban enforced by a dedicated guard test in the
  suite (src/ clean). Merged into the lane branch `37b8f4d` (expected
  src/index.ts conflict only, resolved additively); **combined suite
  237/237** (13 files), tsc clean. Worktree removed + branch deleted
  (fully merged).
- Landed semantics (spot-checked vs §1.3 pins): db
  `memogarden-satellite` v1 with pins/capabilities/outbox; mint =
  POST body {} + `credentials: "include"` + `X-MG-CSRF`, light §5
  validation, pin lifecycle + `{rotated: true}` core-side rotation
  surfacing, 403 codes as typed errors; outbox persist-before-send
  with inflight→pending restore on failure, batch flush (default
  100) until empty, 202 removes accepted (`{accepted: n,
  remaining: m}` — partial-accept tail restored to pending), typed
  error union incl. 413 split-hint; drain-state proto-validated; LNA
  granular→legacy try/catch fallback + background-drain gate;
  facade `createSatelliteClient(opts)` composes A+C with injectable
  discovery fn (B merges in; store-backed pin/last-seen plumbing +
  changed-key store update).

## Slice D — readly integration + desktop E2E (LANDED, GATE PASS 2026-12-31)

- Author: fresh-context subagent; readly worktree
  `~/.wt/readly-satellite` (branch `feat/satellite-integration` from
  readly main `18511a0`), 3 commits `14d22e5` (vendor @ lib `9ea1f00`
  + composition + panel) → `0d7f132` (rig) → `07ec543` (gate fixes).
  Parent verified: readly web suite **152/152** at final HEAD
  (`07ec543`, re-run in parent invocation), typecheck green,
  App.tsx wiring verified additive-only by diff (+import, +panel
  beside SyncStatus). Lib lane branch untouched (frozen `9ea1f00`,
  237/237 re-verified).
- Ratified (parent, ratify-by-diff — all four documented in module
  docstrings with `provisional(2026-12-31):`):
  1. Changed-key NOTICE arming: composition writes the seen app
     key_id into `lastSeenKeyIdsByPort` on EVERY recognition —
     without the first-contact baseline the NOTICE can never fire;
     store persistence stays composition-owned (seam layering kept).
  2. ALARM dedup is per-PORT (not per (port, key_id)): a
     bad-signature verdict carries no parsed key_id (using the
     document's decorative field would trust unverified data and let
     a hostile listener dedup-split its alarms). Port-keying is the
     conservative reading; spec-letter deviation noted for Phase 5.
  3. Persisted-port derivation: the single `lastSeenKeyIdsByPort`
     key (exactly-one case) doubles as the remembered port — §1.3's
     pin-row schema has no port field; Phase 5 should add an
     explicit one (§7 persists (port, app_pubkey, key_id, expiry)).
  4. Fresh-origin order: "Recognize now" honestly errors until a
     first mint (the pin comes ONLY from the verified core lane) —
     README instructs Mint first.
- Desktop E2E GATE — **PASS 4/4** (parent-run, twice-independent of
  the author's own smoke): `scripts/satellite-e2e/drive.mjs` —
  system Chrome (`channel: 'chrome'`), fresh context +
  `ignoreHTTPSErrors`, best-effort LNA grants, against the fixed rig
  (mock §7/§2c satellite on 127.0.0.1:7401 with §12 vector keys +
  core-lane stubs). Steps: mint (pin `7be65783475b3819` = the §12
  vector instance; capability participant `readly`, 7 d expiry) →
  recognize (RECOGNIZED on port 7401) → enqueue (outbox 1, queued
  locally) → drain-state (pending count surfaced). Screenshots:
  `~/ngjunsiang/satellite-phase3-e2e-20261231/{1..4}-*.png`.
- Gate-run findings (fixed by the D author, `07ec543`, all
  rig-level; the lib behaved normatively throughout):
  1. Stale-cookie wedge: persistent Playwright profiles keep cookies
     across sessions; `csrfCookieHeaders()` now resets on VALUE
     mismatch (a real-platform cookie can no longer wedge mints).
  2. No priming path: fresh pages had no first request to land the
     CSRF cookie — the page/document response now primes it (README
     documents the SW-cached-navigation re-prime case).
  3. MCP-managed browsers cannot ignore certificate errors —
     recognize died with `ERR_CERT_AUTHORITY_INVALID` and the
     taxonomy folded it to "satellite absent" exactly per §6/§7
     (the request was wire-perfect: fresh lowercase nonce + pinned
     instance key_id). The gate runs a launched browser with
     `ignoreHTTPSErrors` (drive.mjs).
- Outbox flush note: the panel's four actions stop at enqueue (local
  queue); flush is a lib verb — `accepted:1` appears satellite-side
  when flush is driven (drive.mjs asserts the queued state; the
  satellite-side accept is covered by the lib's own suite + the
  phone pass).

## Phone pass — part 1: desktop probes + deploy (DONE 2026-12-31, op out)

- Screen-off raised 15000 → 1800000 per op instruction (restore when
  the pass completes; prior value matches the smoke's operator
  default). adb forward tcp:7401 active.
- Runbook probe battery — **ALL PASS** (live satellite, Realme
  RMX3780): OPTIONS platform origin `https://mg.ngjunsiang.me` →
  **204 + normative CORS** (ACAO echo, Vary, ACAM incl. POST,
  ACAH incl. Authorization) — the allowlist accepts the platform
  origin, the E2E-critical fact; OPTIONS foreign → 404; GET identity
  (correct key_id `0155282d105cf53d`, fresh 48-hex nonce) → 200 +
  document; wrong key_id → 404; uppercase nonce + wrong key_id →
  404 (O8 gate order); uppercase nonce + correct key_id → 400.
  One observation: the FIRST request after idle stalled (>60 s,
  curl 000) then everything answered instantly — doze-wake shape,
  matches §11's frozen/hang territory; the 5 s client timeout is
  the right guard (phone may have been napping; subsequent
  requests all fast).
- Offline recognition: the pulled live document
  (`probe-identity.json` in the evidence dir) verified by the
  library itself (`verifyIdentityDocument`, pin = the Phase-2
  smoke-recorded instance pubkey — out-of-band anchor):
  **recognized: true, degraded: false, port 7401**.
- **Deploy executed** (op lookover given: "readly looks fine"):
  package-app.mjs build → backup of the previous deploy to
  `~/ngjunsiang/satellite-phase3-e2e-20261231/readly-prev-deploy/` →
  rsync into `~/.local/share/memogarden/apps/readly/` → live check:
  prod serves `index-BXkczm4U.js` and the bundle carries the
  satellite surface. No service restart (static serving).
- Evidence: `~/ngjunsiang/satellite-phase3-e2e-20261231/` (probes +
  screenshots + previous-deploy backup).

## Phone pass — part 2: recognition investigation (state of record 2026-12-31 09:45)

Op-attended window results: mint lane PROVEN live (two 200 mints in
the api access log, 09:30:31 + 09:33:24, phone Chrome on
/apps/readly/ — BFF session + CSRF + Referer binding all work).
Recognition stayed "satellite absent". Op left; phone unplugged.
State data + diagnosis:

- **LNA was the first blocker**: window-1 logcat (09:29–09:31, pre-grant
  attempts) has ZERO satellite inbound lines — fetches were blocked
  before any connection. The op saw the LNA bubble (Chrome-Android:
  "wants to access other apps and services on this device") + a
  ColorOS overlay-conflict popup ("This site can't ask for your
  permission — close bubbles/overlays").
- **After Allow (~09:36): connections DO reach the satellite** —
  window 2 logs exactly two `W/Satellite: connection failed:
  SocketTimeoutException` lines (09:37:21, 09:37:44). These are the
  INBOUND listener's per-connection catch (SatelliteServer.kt:251 —
  initially misattributed to the drain client; corrected). Chrome
  connects TCP but never sends a request within the server's read
  window = the cert-distrust abort signature.
- **Prod CA was installed ~09:36–37** (pushed to Download, op
  installed via Settings) + Chrome restarted 09:39 — the 09:40
  Recognize still says absent AND produces no new inbound line
  (fetch fails pre-connect): either the LNA grant did not actually
  persist (bubble Allow on an expired/overlaid bubble), or the CA
  still is not trusted in Chrome (post-restart cert cache would be
  fresh, so distrust would again abort post-connect → but then we'd
  expect another inbound timeout line — its absence points at the
  LNA/permission state). Ambiguous; the return checklist resolves it
  in one minute.
- **VOID artifacts**: two "Secure Connection Failed" pages are
  FIREFOX (default-browser VIEW intents grabbed my direct-nav; the
  tab counter 78 + Firefox error UI give it away) — Firefox ignores
  user CAs by standing gotcha; they say nothing about Chrome.
- **Separate thread — drain**: `connection failed` misattribution
  RESOLVED means the drain-timeout reading is retired; but the api
  access log still shows NO phone-origin /mg/drain arrival ever, and
  ColorOS Hans logged interference with the satellite pkg
  (`uid=10548 … cannot transition … importance=fg-service`). Drain
  connect failure = battery-optimization block suspect #1 (ColorOS
  exemption for net.memogarden.satellite), core-URL-config suspect #2
  (persisted per-device `core_base_url`, value unreadable without
  root).
- Screen-off still at 1800000 (restore to 15000 owed when the phone
  reconnects).

### Return checklist (one minute, in Chrome)

1. Chrome site info (tune icon) → Permissions → **Local network
   access → Allow** (explicitly; settles the bubble ambiguity).
2. In CHROME's address bar (not via app intents — those land in
   Firefox), navigate to `https://127.0.0.1:7401/mg-satellite/identity`:
   cert-error page = CA not trusted (check Settings → Encryption &
   credentials → User credentials; reinstall if missing; restart
   Chrome); ANY non-cert response (404/blank) = TLS fine.
3. Panel → Recognize now → expect RECOGNIZED port 7401 → then Mint
   (fresh), Enqueue test record, Refresh drain-state.
4. Drain thread: ColorOS battery exemption for the satellite app,
   then Refresh drain-state (pending → 0 needs a successful drain).

### Lane follow-ups filed by this pass

- Panel should surface the LNA permission state (the lib already
  exposes `queryLnaPermission`) — this diagnosis was invisible to
  the user otherwise.
- SatelliteServer should log TLS-handshake failures distinctly from
  read-timeouts (one line conflates client-abort with hang).

## Phone pass — COMPLETE 12-31 16:39 (Phase-3 Done-means MET on-device)

Resolution of part 2's ambiguity: the op's checklist DID land — the
prod-CA install + the (differently-phrased) site permission fixed
recognition. Op flagged the Chrome-settings phrasings differ from
this runbook's labels (LNA appears under different wording in
site settings; exact label to be captured at Phase 5). After the
op unlocked the phone, the parent drove the final steps via adb
(screen kept awake via `svc power stayon true`, restored after):

1. **RECOGNIZED — 127.0.0.1:7401** (panel; screenshot
   `phone-recognize-final.png`) — full §7 handshake, real CA leaf,
   real satellite, phone Chrome, platform origin.
2. **Capability** — minted earlier via the real BFF lane (200s in
   the api access log; participant `readly`, 7 d expiry).
3. **Outbox enqueue** — outbox 1 (local IDB queue; flush = lib verb,
   panel actions stop at enqueue by design).
4. **Drain-state read** — live capability-gated read from the
   satellite: `pending 0, last drain never` (the satellite's outbox
   is empty pre-flush — honest state, matches the rig semantics).

Handshake left NO failure lines in logcat (clean). Phone restored:
screen_off_timeout 15000 (operator default), stayon off.

**Phase-3 exit state**: lib landed + desktop gate 4/4 + deployed +
phone Done-means complete. Remaining for Phase 4/5: the full
flush → satellite-accept → drain-to-core leg (battery exemption for
net.memogarden.satellite = prerequisite — ColorOS Hans interference
logged; drain-state "last drain never" persists until then), panel
LNA-state display, server TLS-failure log distinctness, spec
ratification fold.

## Phase-4 drain-leg enabler — Flush-now LANDED + DEPLOYED 2027-01-01 (handoff point)

- Op enabled background data + background battery use for the satellite
  app (ColorOS), unblocking the drain leg. `low_power` = 0 (no
  power-saving mode active at the time).
- **Flush-now action** added (fifth panel action): readly `0cc1393`
  — `flushNow()` composition (facade `flush`, port = this session's
  recognized port or the persisted port, honest typed errors when no
  origin/capability), button `satellite-flush`, panel test; suite
  **153/153**, typecheck green. Authored by the Slice-D subagent,
  which died on the 5-hour usage limit with the work UNCOMMITTED and
  mid-way through a rig-side probe; the parent reviewed the diff,
  re-ran the suite, committed (usage-limit-death recipe, second
  occurrence this lane).
- **Deployed**: prod serves `index-CYStTEqw.js` (flush build). Readly
  branch pushed (`07ec543..0cc1393`).
- **STATE AT HANDOFF (2027-01-01)**: phone reconnected, USB
  debugging authorized, forward re-armed — but the **satellite
  process is DEAD** (`pidof` empty, no ServiceRecord; identity probe
  `000`). Killed while unplugged — the listener does not survive on
  this device (Phase-2 F6 lifecycle residue). FIRST STEP next
  session: op (or adb) opens the satellite app → Start listener →
  LISTENING, then re-run the probe battery.
- api access log: still no phone-origin `/mg/drain` ever (drain leg
  unproven). Drain-state on the phone last read `pending 0, last
  drain never`; the PWA's local outbox holds 1 test record awaiting
  flush (plus whatever the op enqueued since).

## 2027-01-01 — phone-E2E tooling LANDED + a blocking Phase-2 defect FOUND

**Tooling** (op-requested token-efficiency review): skill
`android-e2e` + helper `mg-phone-e2e` (`~/sysinfo/bin/mg-phone-e2e/`,
sysinfo `5e64923`; symlink in `~/.local/bin`). Chrome DevTools
Protocol over adb works on stock Chrome 159 with no flags/root:
panel DOM as text (~80 tokens vs ~2k per screenshot), trusted clicks,
and Chrome's own `Network.loadingFailed` names the error. Proven on
the dead satellite in one call: `net::ERR_CONNECTION_REFUSED` + the
exact wire-perfect request URL. uiautomator sees Chrome's TOOLBAR
only — web content is one opaque node (native apps: fine).

**DEFECT (blocks the Phase-4 drain leg) — satellite "Start
listener" is a silent no-op after the process was killed while
unplugged:**
- State: process alive (pid), UI shows "Listening on 127.0.0.1:7401",
  but `dumpsys activity services` has NO ServiceRecord and FGS=0;
  port 7401 refuses; identity probe `000`.
- Start tap (verified landing inside the clickable container) →
  ZERO app log lines, no `SatelliteService` start. Drain-now →
  Stop → Start (the F6 self-heal) does NOT recover it.
- Ruled out: POST_NOTIFICATIONS granted=true; appops
  RUN_IN_BACKGROUND/RUN_ANY_IN_BACKGROUND allow; low_power 0;
  `adb am startservice` = "not exported" (UI is the only start path).
- Suspects (for the Phase-2 owner): the persisted lifecycle says
  LISTENING while no service exists — `SatelliteMachine.startListener()`
  may be short-circuiting on the stale state (the F6 drift class,
  now with a hard repro), OR `startForegroundService` is throwing
  `ForegroundServiceStartNotAllowedException` silently (no try/catch
  on the `ListenerGate.start()` path). First fix candidate:
  reconcile listener state with the live service at machine init
  (the F6 follow-up already on file) + a typed catch on the start
  path that surfaces the error in the UI.
- Op remedy that likely works now: **force-stop the satellite app,
  relaunch, Start** (resets the in-memory machine; fresh process
  ran fine at the 12-30 smoke and at 12-31's recognition).

## Phase 4 — DRAIN LEG PROVEN 2027-01-01 00:43 (on-device, full chain)

Op force-stopped + relaunched the satellite app and tapped Start →
`preflight` GREEN (pid + FGS + identity 200). The Start no-op was
**stale in-memory machine state, not a start-path failure** — a fresh
process starts cleanly (Phase-2 fix = reconcile at init, F6 follow-up).

Driven entirely with the `mg-phone-e2e` helper (CDP over adb):

1. `step recognize` → **RECOGNIZED — 127.0.0.1:7401**
2. `step flush` → **accepted: 1, remaining: 0** — the PWA's local
   outbox record crossed the loopback; the satellite verified the
   capability OFFLINE (anchor + signature + `outbox` scope) and
   stamped participant `readly`. **First live capability-gated
   outbox accept.**
3. `step drain` → **pending 1, last drain never** (satellite-side
   queue now holds the record).
4. Satellite **Drain-now** (text-tap via clickable-ancestor) →
   api access log: **`POST /mg/drain` from `okhttp/4.12.0` → 200**
   ×3 (00:43:16/:32/:34) — **the satellite reached core with its own
   API key and core accepted the batch (api#115 satellite-class
   drain gate LIVE).** Satellite UI: `Last drain: 2026-12-31T16:43:35Z`,
   `Pending: 1`, `Last drain error: 1 rejected`.
5. **Per-record REJECTED — and that is the CORRECT verdict**: the
   panel's test record is `{type:'Entry', op:'amend', payload:{uuid:
   <random>}}` — an amend of a uuid that does not exist in core. The
   gate passed; core's semantics correctly refused. The record shape
   was always a placeholder; the access-gate + drain path is what
   Phase 4 exercises. (Follow-up: the test record could use a real
   Entry uuid read from the readly replica so a `read:true` amend
   succeeds end-to-end.)

**Phase-4 result: every hop proven on the real device** — PWA outbox
→ capability-gated satellite accept → satellite drain → core verdict.
**A note on pending_count**: the satellite keeps the rejected record
pending (retries each tick) — core rejected it, the satellite cannot
drop it. That is the DEGRADED-STALE design surfacing exactly as
spec'd (visible, not silent). For real records a `rejected` verdict
should quarantine (impl §4.4 / tada#7 quarantine pattern) —
Phase-2 follow-up, not a Phase-3/4 gap.

### Lessons folded into the tool (sysinfo `01224dd`)

- **A backgrounded Chrome throttles the page**: loopback fetches never
  complete, promise-evals HANG the CDP call, and the lib's 5 s
  timeout honestly reports "absent". The first two "absent" results
  this session were Chrome-behind-the-satellite-app, not a satellite
  fault. `_tab()` now enforces foreground (launch intent if Chrome
  isn't focused + `Page.bringToFront` + `visibilityState` check).
- **Settings custody must restore to the OP DEFAULT, not to whatever
  was on the device**: `--save` recorded 1800000 — my own earlier
  un-restored raise — and `restore` faithfully put it back. The save
  now snaps to the op default (15000) when it finds a non-default
  value and says so.
- Phone restored: screen_off 15000, stayon off, forwards dropped.

## HANDOFF BRIEF — updated 2027-01-01 (supersedes the 01-01 "drain leg next" handoff)

**Lane state: Phases 3 + 4 COMPLETE and proven on-device.** Nothing
in the client lib or readly is pending. What remains is design-level
ratification (Phase 5) and three Phase-2 app follow-ups.

**State of record (all pushed):**
- Lib `memogarden/memogarden-satellite-client` (PRIVATE)
  `feat/satellite-client-phase3` @ `9ea1f00`, 237/237 — worktree
  `~/.wt/satellite-client` (awt-registered). NOT merged to main.
- Readly `feat/satellite-integration` @ `0cc1393`, 153/153 — worktree
  `~/.wt/readly-satellite` (awt-registered). NOT merged to main;
  DEPLOYED to prod from the branch (`index-CYStTEqw.js`; previous
  deploy backed up at `~/ngjunsiang/satellite-phase3-e2e-20261231/
  readly-prev-deploy/`). Both worktrees can be deregistered/removed
  once the op rules on merging (UI change → lookover gate: op
  already said "readly looks fine").
- Docs `feat/satellite-phase2-docs` @ `4bb42ce` — impl spec, slice
  records (this file), phone-E2E runbook. Worktree
  `~/.wt/satellite-phase2-docs`.
- Phone-E2E tooling: skill `android-e2e` + `mg-phone-e2e`
  (`~/sysinfo/bin/mg-phone-e2e/`, sysinfo `01224dd`).

**Phase 5 (ratification fold) — the open design items, each with a
recommended default:**
1. ALARM dedup is per-PORT in readly's composition; §7's letter is
   per-(port, key_id). Recommendation: keep per-port — a bad-signature
   document's key_id is unverified data; dedup-splitting on it lets a
   hostile listener multiply alarms. Amend the spec text to match.
2. Pin row has no explicit port field (the single `lastSeenKeyIdsByPort`
   key doubles as the remembered port). Recommendation: add one at the
   next lib schema bump (v2 store), not now — current derivation is
   correct for the one-satellite-per-device invariant.
3. Readly panel should surface the LNA permission state (the lib
   already exposes `queryLnaPermission`). Small additive slice.
4. SatelliteServer should log TLS-handshake failures distinctly from
   read-timeouts (one line conflates client-abort with hang).
5. Capture Chrome-Android's actual LNA settings label (op saw
   different phrasing than the runbook's).
6. Spec v0.3 → ratified: fold the amendment + the four Phase-0
   PASSes (the spec's own §13 gate) now that Phase 4 passed live.

**Phase-2 app follow-ups (memogarden-android, `feat/satellite-app`):**
7. Start-listener no-op with stale LISTENING state (process killed
   while unplugged → UI says Listening, FGS=0, Start silent) — fix =
   reconcile listener state with the live service at machine init
   (the F6 follow-up, now with a hard repro) + a typed catch on
   `ListenerGate.start()`.
8. A core-`rejected` record stays pending forever (satellite retries
   each tick; DEGRADED-STALE shows, which is correct visibility, but a
   permanent rejection should quarantine — tada#7 pattern).
9. Panel test record = `Entry/amend` of a random uuid → always
   rejected. Use a real Entry uuid from the readly replica for a
   green end-to-end (readly-side, small).

**Operating notes for the next session:**
- Phone pass recipe: `mg-phone-e2e preflight --save` → `step
  <verb>` ×N → `restore`. Read the skill first. Chrome MUST be the
  foreground app or every step reads "absent" (the helper enforces
  it; raw CDP must do it by hand).
- The satellite process does not survive the phone being unplugged
  on this ColorOS device; `preflight` names it. Op remedy: force-stop
  + relaunch + Start.
- Phone is restored (screen_off 15000, stayon off, forwards dropped).
- Evidence: `~/ngjunsiang/satellite-phase3-e2e-20261231/`.
