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
