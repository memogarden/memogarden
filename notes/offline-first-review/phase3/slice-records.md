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
