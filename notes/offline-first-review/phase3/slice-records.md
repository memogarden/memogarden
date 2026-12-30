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
