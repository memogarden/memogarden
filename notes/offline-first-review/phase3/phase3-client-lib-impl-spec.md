# Phase 3 (PWA satellite client lib) — implementation specification

The browser-side half of the MG-satellite lane: a zero-runtime-dependency
TypeScript library that discovers/recognizes the on-device satellite,
verifies the §7 handshake, mints capabilities from the core, and drives
the outbox + drain-state surface. Phase 4 (on-phone E2E) exercises it
with the Phase-2 app; Phase 5 ratifies.

Governing spec: `plan/satellite_handshake_specification_v0_3.md` (root
repo, main; cited `spec:`). Phase-2 wire surface: the impl spec
`notes/offline-first-review/phase2/phase2-app-impl-spec.md` (docs
branch; cited `impl:`) and the recon doc
`notes/offline-first-review/phase2/phase2-recon-protocol-core.md`
(docs branch; cited `recon:`). Anchors like `spec:441` are line numbers
in the main-checkout file (verified 2026-12-31).

Repo: `memogarden-satellite-client/` (new sibling repo, empty shell
`11eb491` on `main`); lane branch `feat/satellite-client-phase3` in
worktree `~/.wt/satellite-client`. Records + these specs live on the
docs branch (`feat/satellite-phase2-docs`, worktree
`~/.wt/satellite-phase2-docs`).

## §0 Environment facts (EVERY slice author is given these verbatim)

- Worktree: `/home/kureshii/.wt/satellite-client`, branch
  `feat/satellite-client-phase3`, base commit `11eb491` (empty shell).
- Node `v26.15.1`; `crypto.subtle` Ed25519 importKey/verify CONFIRMED
  working in Node 26 (parent probed 2026-12-31); the same WebCrypto
  path runs in Chrome 137+ (PWA target; platform facts doc
  `notes/offline-first-review/phase2/platform-facts-chrome-lna-webcrypto-2026-12-28.md`).
- Governing docs (read from the files, never from this spec's quotes):
  - `spec:` = `/home/kureshii/memogarden/plan/satellite_handshake_specification_v0_3.md`
  - `impl:` = `/home/kureshii/.wt/satellite-phase2-docs/notes/offline-first-review/phase2/phase2-app-impl-spec.md`
  - `recon:` = `/home/kureshii/.wt/satellite-phase2-docs/notes/offline-first-review/phase2/phase2-recon-protocol-core.md`
- Commands (run from the worktree root):
  `npm install` (worktree-local node_modules), `npx vitest run` for
  tests, `npx tsc --noEmit` for typecheck.
- Commit locally in the worktree with focused messages; **DO NOT
  push** (the parent pushes after review).
- **DELETION BAN**: no `rm -rf`, no `git worktree remove`, no removing
  or rewriting existing files/tests; work is additive (a new file or an
  explicit small edit). No `/tmp` scratch (tmpfs OOM precedent) —
  scratch lives under the worktree. Never install/uninstall anything on
  a device; never touch `memogarden.service`.
- Provisional defaults (port 7401, capability 7 d, attestation 90 d)
  are **normative defaults exposed as named, documented parameters** —
  never buried magic constants.

## §1 Pinned public API seam (normative cross-slice contract)

The slice map is A → {B ∥ C} → D; B and C build on A's exports and are
built in separate worktrees, so this section pins the seam. Pin
SEMANTICS (inputs/outputs/outcome types); internals stay free. If
landed code deviates mechanically from a pinned name, that is a REVIEW
ITEM to resolve before dependent slices start — not a silent rename.

### §1.1 Slice A exports (consumed by B, C, D)

Module layout under `src/protocol/`:

- `types.ts` — document types: `IdentityDocument`,
  `CapabilityDocument`, `DrainStateDocument` (shapes = spec:573–588
  identity doc, spec:394–404 capability doc, impl:666–675 drain-state
  doc; `ext` fields are JSON STRINGS, `{}` in v1); `InstancePin =
  {instanceId: string, instancePubkeyB64: string, instanceKeyId:
  string}` — the PWA-side trust anchor held per origin.
- `grammars.ts` — the §3 wire grammars, each a pure function:
  `isValidNonce(s)` (32–128 lowercase hex), `isValidPortString(s)`
  (decimal 1–65535, no leading zero), `isValidTimestamp(s)` (exact
  `YYYY-MM-DDTHH:MM:SSZ` form; MAY range-check components),
  `isValidUuid(s)` (canonical lowercase 8-4-4-4-12),
  `strictBase64Decode(s): Uint8Array | null` (decode → re-encode →
  compare; null on failure), `extPolicyCheck(extString):
  {ok: true} | {ok: false, reason: string}` (parse as JSON, non-object
  → reject; `critical` array naming any unknown key → reject; unknown
  non-critical keys → accept+ignore).
- `hash.ts` — `sha256Hex(input: Uint8Array | string): Promise<string>`
  (lowercase hex of UTF-8 bytes for string input; ext_hash semantics =
  hash of the ext STRING VALUE bytes, spec:231-234).
- `canonical.ts` — builders returning exact ASCII strings, rebuilt
  from PARSED STRING FIELDS (never split-on-colon — spec:243-248):
  `buildAttestationString({instanceId, appPubkeyB64, issuedAt,
  expiresAt, extHash})` → `mg-satellite-attestation-v2:<instance_id>:satellite:<app_pubkey_b64>:<issued_at>:<expires_at>:<ext_hash>`;
  `buildProofString({nonceHex, instanceId, port, attestationHash,
  extHash})` → `mg-satellite-proof-v2:<nonce_hex>:<instance_id>:<port>:<attestation_hash>:<ext_hash>`;
  `buildCapabilityString({instanceId, participant, scopes, issuedAt,
  expiresAt, extHash})` → `mg-satellite-capability-v1:<instance_id>:<participant>:<scopes>:<issued_at>:<expires_at>:<ext_hash>`.
- `verify.ts` — `verifyIdentityDocument(doc, ctx)` where
  `ctx = {pinnedInstancePubkeyB64, pinnedInstanceId, dialledPort,
  clientNonce}` → `Promise<VerifyOutcome>` =
  `{recognized: true, degraded: boolean, doc}` |
  `{recognized: false, outcome: 'not-a-satellite' | 'wrong-instance' |
  'bad-signature', step, reason}`. Steps in §7's order (1 grammar →
  2 anchor → 3 attestation sig → 4 field sanity (instance_id +
  dialled-port) → 5 live proof); step 6 (expiry) is NOT a failure —
  it sets `degraded: true` (A8). Semantics:
  - step 1 = shape + grammars + ext policy (BOTH ext fields), unknown
    extra fields ignored (spec:543-545 C6), missing `proof` object →
    reject at step 1 (the nonce-less mode is deleted, spec:553-555);
  - step 2 = `attestation.instance_pubkey` strict-decoded equals the
    PINNED key byte-for-byte (never the document's own fields —
    rogue-anchor, spec:547-551);
  - step 3 = Ed25519 verify of `attestation.sig` over the rebuilt
    attestation string under the pinned instance pubkey;
  - step 4 = `instance_id` equals `pinnedInstanceId` AND
    `proof.port` equals `String(dialledPort)` (relay closure);
  - step 5 = Ed25519 verify of `proof.sig` over the rebuilt proof
    string built with the CLIENT's nonce (never `proof.nonce`), key =
    `app_pubkey`; the verifier MAY also check the echo equals the
    nonce (non-load-bearing);
  - verification-rule statement (O13): the lib uses WebCrypto Ed25519
    (RFC 8032, canonical-S enforced per engine); PWA-side strict
    point validation is best-effort — the normative closure is
    core-side mint validation, so the lib MUST document this in the
    verify module docstring.
- `vectors.ts` — §12 locked constants + fixtures, copied VERBATIM from
  spec:1009–1192 (seeds, keys/scalars, canonical strings + sigs,
  request/auth header, negative-vector table values, and the two
  filled documents at spec:1157–1192 as `IDENTITY_DOCUMENT_FIXTURE`
  and `CAPABILITY_DOCUMENT_FIXTURE`); cross-check against the
  in-repo api tests `memogarden-api/tests/test_satellite_vectors.py`
  (the same locked constants; any mismatch = STOP and report).
  Mint/CSR-side vectors (pos/mint-*, neg/mint-*, neg/csr-*) are
  registration-side, NOT PWA scope — excluded, with a comment saying
  why.

### §1.2 Slice B exports (consumed by D)

B exports under `src/client/`:

- `handshake.ts` — `runHandshake(port, ctx)` where
  `ctx = {pinned: InstancePin, lastSeenKeyIdsByPort?: Map<number,
  string>, timeoutMs? = 5000, transport?}` →
  `Promise<HandshakeResult>`. Normative behavior:
  - nonce: fresh per attempt via `generateNonce()` (A), 24 bytes →
    48 lowercase hex (§12's nonce_a shape), single-use;
  - URL: `https://127.0.0.1:<port>/mg-satellite/identity?nonce=<nonce_hex>&key_id=<instance_key_id>`
    (exact param order, matching the §12 vector-filled request,
    spec:1074-1081);
  - fetch profile per review O17 (spec:536-541): `credentials: "omit"`,
    `redirect: "error"`, `cache: "no-store"`; client timeout per O4:
    5000 ms default via AbortController (timed-out fetch = UNREACHABLE,
    never a verification failure);
  - outcome mapping: pre-response failure (fetch throw, TLS failure,
    timeout) → `{present: false, kind: 'unreachable'}`; any HTTP
    response → `{present: true}` and then: 200 + content-type
    application/json → parse JSON and run A's `verifyIdentityDocument`
    (dialledPort = port, clientNonce = THIS attempt's nonce);
    non-200 (404/400/anything) → `{present: true, kind:
    'not-a-satellite'}`. **Scan rule (pinned): fall through to the
    next candidate ONLY on pre-response failure (unreachable); any
    HTTP response ends the scan with that verdict** — a responding
    source is information-bearing (taxonomy), and scanning onward past
    a responding non-satellite is the port-fingerprinting behavior
    the design avoids.
  - `lastSeenKeyIdsByPort` (optional) drives the changed-key
    (valid-chain) NOTICE flag: recognized + this port's stored
    last-seen app `key_id` differs from the doc's `key_id` → result
    carries `changedKeyValidChain: true` (the caller updates the
    stored last-seen afterward — spec:659-662 NOTICE row).
- `discovery.ts` — `discoverSatellite(opts)` where
  `opts = {pinned: InstancePin, fragmentPort?: number | null,
  storedPort?: number | null, lastSeenKeyIdsByPort?, timeoutMs?,
  transport?}` → `Promise<DiscoveryResult>` =
  `{recognized: boolean, port?: number, doc?: IdentityDocument,
  degraded?: boolean, changedKeyValidChain?: boolean,
  perCandidate: Array<{port, source: 'fragment'|'persisted'|'default',
  outcome}>}`. Candidate order (review O18, spec:453-458): (1) fragment
  port, (2) stored port, (3) default 7401 once — de-duplicated,
  non-null entries only, in order; skip entries equal to an earlier
  candidate. All candidates UNREACHABLE/absent → `recognized: false`
  with all-absent outcome (local posture, no alarm — §6). Degraded
  propagates from the handshake's verification.
- `fragment.ts` — `parseSatPortFragment(hash: string):
  number | null` (accepts `#sat-port=7401` exact key; grammar-checked
  port; null otherwise) + `dropSatPortFragment()` (history.replaceState
  dropping ONLY the `sat-port` fragment key, preserving any other
  fragment content — caller invokes after a successful handshake; a
  failed handshake persists nothing, spec:472-477).
- `taxonomy.ts` — the §7 failure taxonomy types +
  `describeOutcome(o)` for surfaces; **ALARM dedup**:
  `markAlarmed(port, keyId)` / `isAlarmed(port, keyId)` — a
  session-scoped set of (port, key_id) pairs; ALARM surfaces once per
  pair per session (spec:663-665: "once per (port, key_id) pair per
  session"); everything else is status.
- `fetchProfile.ts` — exports the normative fetch profile constants
  (omit/error/no-store) and `DEFAULT_TIMEOUT_MS = 5000`.

### §1.3 Slice C exports (consumed by D)

C exports under `src/store/`:

- `storage.ts` — IndexedDB (NORMATIVE per O15, spec:904-908): db
  `memogarden-satellite` v1, stores `pins` (single row keyed 'pin' —
  `InstancePin` + `lastSeenKeyIdsByPort: Record<string, string>`),
  `capabilities` (single row 'capability' = the current
  CapabilityDocument + fetchedAt), `outbox` (keyPath 'id', entries
  `{id, record, createdAt, attempts, state: 'pending'|'inflight'}`).
  All satellite-adjacent client state in IndexedDB; NO localStorage
  anywhere (SW invisibility, spec:904-908). The per-origin partition
  is the browser's (separate origins = separate IDB); document this in
  the module docstring. Also `requestPersistentStorage()` =
  `navigator.storage.persist()` wrapper (spec:909-912).
- `capability.ts` — `mintCapability(opts)` where `opts =
  {mintUrl: string, csrfToken: string, transport?}`: POST mintUrl,
  body `{}`, `credentials: "include"`, header `X-MG-CSRF: <token>`
  (BFF session lane — the OPPOSITE profile from satellite fetches:
  this is the verified core lane, cookies REQUIRED; recon:598-604:
  session cookie `mg_app_session` + `mg_app_csrf` + `X-MG-CSRF`
  header, body `{}`, impl:2c.3 header `Authorization` is the SATELLITE
  lane). Response 200 → CapabilityDocument (validate shape +
  `participant` grammar + scopes vocabulary `read,outbox`, light — the
  satellite re-verifies offline); 403 errors map to typed errors by
  their exact codes `satellite_capability_session_only` and
  `satellite_capability_origin_binding` (recon:598-604). **Pin lifecycle (normative, spec:909-912 + §5):** the
  minted capability doc IS the pin source (delivered over the verified
  core lane): if no stored pin → persist
  `{instanceId: doc.instance_id, instancePubkeyB64: doc.instance_pubkey,
  instanceKeyId: derived}`; if a stored pin EXISTS and the minted doc's
  instance_id/pubkey differ → core-side rotation: update the pin and
  surface `{rotated: true}` in the result (re-pin from core evidence is
  the ONLY re-pin source — spec:645-653 re-pin rule; satellite evidence
  NEVER triggers re-pin).
- `outbox.ts` — `enqueue(records: DrainRecord[]): Promise<EnqueueOutcome>`
  + `flushOutbox(...)`: records are host-built §2a.5 drain records
  (impl:608-628: the lib does NOT build records; pass-through + light
  guard = object with string `internal_uuid`, string `type`, string
  `op`, object `payload`, and `retire` ops carry non-empty payload).
  Persist to the IDB outbox FIRST (durability before delivery), then
  flush pending in batches (default 100/batch, tunable param; the
  satellite caps 1000 records / 1 MiB → 413) to
  `POST /mg-satellite/outbox` with `Authorization: MG-Satellite
  <JSON.stringify(capabilityDoc)>` + the §1.2 fetch profile (cookies
  omitted — loopback lane). Outcome mapping (impl:625-652): 202
  `{accepted: n}` → remove accepted entries; 401
  `capability_missing`/`capability_invalid` → keep entries, typed
  error; 403 `scope_denied` → keep entries, typed error; 413 → keep
  entries, split-hint error; 400 `record_shape` → keep entries, typed
  error; pre-response failure → entries stay pending (offline posture).
  Also `readDrainState(opts)`: `GET /mg-satellite/drain-state` with
  capability header;
  validate `proto === 'mg-satellite-drain-state-1'` + field types
  (impl:655-687); return typed
  `{lastSuccessfulDrainAt: string|null, pendingCount: number,
  errorState: string|null, degradedStale: boolean}`.
- `lna.ts` — the §11 LNA pattern (spec:890-908):
  `queryLnaPermission(): Promise<'granted'|'denied'|'prompt'|
  'unsupported'>` — query granular `loopback-network` FIRST, legacy
  `local-network-access` alias only in try/catch fallback (never query
  the legacy name first; renderer-crash precedent), unsupported when
  both throw. **Grant-first-drain-later (normative, spec:892-900):**
  the foreground handshake itself is the prompt trigger (a real
  loopback fetch); background drains REQUIRE a previously granted
  origin — expose `shouldAttemptBackgroundDrain(permissionState)`
  helper (true only for 'granted'; ungranted → fail fast, queue for
  retry after foreground grant).

**Seam note:** §1.2's handshake carries `lastSeenKeyIdsByPort` as an
optional param; C's pin store persists `lastSeenKeyIdsByPort` and D
composes: on recognition, pass
stored last-seen; on `changedKeyValidChain` → NOTICE surface + update
store. The lib layers stay independent; D composes the NOTICE flow.

## §2 Slice A — repo scaffold + protocol core + §12 vector fixtures

**Author: fresh-context subagent. Worktree: `~/.wt/satellite-client`.**

Scope (impl-spec §J Phase-3 list items it serves): the §7 verification
steps 1–5 + taxonomy SUPPORT, per-origin pins/capabilities/outbox
STORAGE TYPES, candidate order SUPPORT (types), client fetch profile
constants — i.e. the protocol primitives everything else builds on.

Deliverables (all in `~/.wt/satellite-client`, additive):
1. Repo scaffold: `package.json` (name `memogarden-satellite-client`,
   private, `"type": "module"`, engines node >=22, scripts: `test` =
   `vitest run`, `typecheck` = `tsc --noEmit`); `tsconfig.json`
   (strict, ES2022 target, module ESNext, bundler resolution,
   `lib: ["ES2022", "DOM"]` — DOM lib needed for fetch/IDB types);
   `vitest.config.ts` (environment node); `.gitignore`
   (node_modules, dist); `README.md` (what the lib is, governing spec
   pointer, scope, zero runtime deps, normative defaults list, the
   O13 verification-rule statement).
2. `src/protocol/*` per §1.1 (all of it).
3. `test/vectors.ts` + protocol tests: EVERY PWA-relevant §12 vector
   as a named test, ids matching the §12 machine-verification check
   ids (spec:1082-1125): positives `pos/attestation-sig`,
   `pos/proof-sig`, `pos/capability-sig`, `pos/document-end-to-end`,
   `pos/degraded-flow`, `pos/capability-valid`,
   `pos/capability-lapsed`, `pos/ext-noncritical`; negatives
   `neg/rogue-anchor`, `neg/wrong-instance-id`, `neg/wrong-proto`,
   `neg/wrong-role`, `neg/malformed-timestamp`, `neg/malformed-port`,
   `neg/ext-critical`, `neg/wrong-nonce`, `neg/tampered-field`,
   `neg/tampered-sig`, `neg/wrong-key`, `neg/missing-proof`,
   `neg/lenient-base64`, `neg/relay-port`,
   `neg/capability-wrong-scope`, `neg/capability-wrong-key`.
   Wire-gate vectors (uppercase-nonce, wrong-key-id, gate-order,
   wrong-host, wrong-origin) are tested in Slice B (they need a mock
   wire). Mint/CSR-side vectors (pos/mint-*, neg/mint-*, neg/csr-*)
   are registration-side, NOT PWA scope — excluded, with a comment
   saying why.
4. A verification doc `test/VECTOR_PROVENANCE.md` documenting for each
   test: the §12 check id, the source anchor (spec:1009–1192), and the
   cross-check result against
   `memogarden-api/tests/test_satellite_vectors.py`
   (`memogarden-api/tests/test_satellite_vectors.py:54-169` constants
   + negative values at :128-169) — the cross-check = grep the same
   constants in the api test file and confirm byte-equality for:
   seeds, keys, hashes, signatures, and the two document fixtures.

## §3 Slice B — discovery + handshake + taxonomy

**Author: fresh-context subagent. Worktree: `~/.wt/satellite-client`.**

Scope (§J list): the §7 verification steps 1–5 DRIVER, taxonomy/
NOTICE/ALARM display SUPPORT (typed outcomes for surfaces), candidate
order + fragment handling, LNA SUPPORT (types only; C owns the
permissions pattern), client fetch profile.

Deliverables (additive, building on Slice A):
1. `src/client/*` per §1.2: handshake.ts, discovery.ts, fragment.ts, taxonomy.ts, fetchProfile.ts
2. Wire-gate vector tests (the vectors Slice A excluded): with a MOCK
   transport (injectable), drive `runHandshake` against synthetic
   responses emulating the §12 wire-gate outcomes: uppercase-nonce →
   the LIB never sends uppercase (assert the request URL's nonce param
   is lowercase + grammar-valid) AND a 400 response maps to
   not-a-satellite; wrong-key-id → 404 → not-a-satellite; gate-order
   (404 on combined wrong nonce+key_id) → not-a-satellite — the pinned
   mapping: ANY non-200 response maps to not-a-satellite.
   wrong-host/wrong-origin are SERVER-side gates — the LIB's test
   asserts the lib sends a well-formed URL with the pinned
   instance key_id and a fresh lowercase nonce; server gates are
   Phase-2 app behavior.
   degraded-flow (lapsed attestation under valid chain) → recognized
   + degraded flag propagates through discovery; changed-key: doc
   key_id ≠ lastSeenKeyIdsByPort → changedKeyValidChain flag.
   (The §12 document fixtures from A power all of these.)
3. Unit tests: candidate order (fragment → persisted → default 7401 once; dedup; skip-null), fall-through only on
   unreachable, stop-on-response, fragment parse (valid, invalid,
   absent), fragment drop preserves other fragment keys, ALARM dedup
   once-per-(port,key_id)-per-session, timeout → unreachable (mock a
   hanging transport; timeoutMs override for test speed).

## §4 Slice C — storage + capability + outbox + LNA

**Author: fresh-context jsdom-ish subagent. Worktree: `~/.wt/satellite-client-c`.**

Worktree: branch `feat/satellite-client-phase3-storage` from Slice A's
commit; merged into `feat/satellite-client-phase3` by the parent after
review (expected conflicts: src/index.ts only).

Deliverables (additive, building on Slice A):
1. `src/store/*` per §1.3: storage.ts, capability.ts, outbox.ts,
   lna.ts + re-export from src/index.ts (additive to whatever B
   landed; conflicts resolved by parent).
2. devDependency `fake-indexeddb` for the IDB tests.
3. Tests (fake-indexeddb + mock transport):
   - storage: pin/capability/outbox round-trips; no localStorage
     usage anywhere (grep-assert in the test suite or lint rule);
     persistent-storage request wrapper;
   - capability: mint 200 → doc validated + pin persisted on first
     mint; rotation: stored pin ≠ minted doc → pin updated +
     `rotated: true` surfaced; 403 codes → typed errors;
   - outbox: persist-before-send (entries visible in IDB during an
     in-flight flush), 202 removes accepted, error mapping
     (401/403/413/400) keeps entries, pre-response failure keeps
     entries pending; batch cap default 100; drain-state parse +
     proto validation;
   - LNA: granular→legacy fallback (mock
     navigator.permissions.query throwing on `loopback-network`,
     succeeding on the legacy `local-network-access` name) — **exact behavior:
     query granular `loopback-network`; if it throws, query
     `local-network-access`; if both throw → 'unsupported'**;
     shouldAttemptBackgroundDrain true only for granted.
4. A facade `src/facade.ts` — `createSatelliteClient(opts)` composing
   A+B+C into the PWA-facing object: {discover, mint, enqueue,
   flush, drainState, status} — the ONLY module a PWA needs to
   import. (B and C layers stay importable directly; the facade is
   the convenience composition with store-backed pin/lastSeen
   plumbing.)

## §5 Slice D — readly integration + desktop E2E

**Author: fresh-context subagent. Worktrees: readly integration worktree
(parent creates + registers before launch). The lib lane branch is
FROZEN for this slice — `feat/satellite-client-phase3` @ `9ea1f00`
(build script `npm run build` → `dist/` ESM + d.ts, 237/237).**

Goal (the Done-means desktop half): the readly PWA recognizes a
satellite end-to-end in a real desktop browser — recognition,
capability mint, outbox enqueue, drain-state read — against a local
mock rig. The phone pass is PARENT-OWNED (runbook; not this slice).

### §5.a Readly facts (survey 2026-12-31; verify on touch, cite by file)

Repo `~/memogarden/memogarden-readly`, npm workspaces;
`packages/web` = React 19 + Vite + TS, plain CSS custom properties,
no router (App.tsx hand-rolled), TanStack Query. API lane:
`src/lib/api.ts` `raw()` (credentials same-origin, `X-MG-CSRF` from
`src/lib/session.ts` `cachedCsrfToken()`, cookie `mg_app_csrf`, 403
`csrf_failed` → refresh+retry). **No CSP anywhere** (repo-wide grep —
so the spec §11 CSP amendment is MOOT for readly; the lib README
carries the requirement for CSP-bearing PWAs). SW
`packages/web/public/sw.js` returns early for cross-origin URLs
(`sw.js:138`) → loopback fetches pass through unintercepted. No
vendoring precedent (the satellite bundle is the first). Offline
stack (`lib/offline-db.ts`, `lib/offline.ts`) = readly's OWN
server-direct lane — DO NOT rewire it; the satellite surface is
separate and additive (P6: the read side stays deferred). Status UI
slots beside `components/SyncStatus.tsx`.

### §5.b Deliverables (all in the readly worktree, additive)

1. **Vendor the lib**: run `npm run build` in the LIB worktree
   (parent-provided path), copy `dist/**` into
   `packages/web/src/vendor/satellite-client/` + a `PROVENANCE.md`
   (lib branch + HEAD hash + copy command + date). No package.json
   dependency. A guard test asserts the vendor dir + PROVENANCE
   exist and the lib HEAD hash matches the value pinned at
   integration time.
2. **Composition module** `src/lib/satellite.ts`: builds the client
   from the vendored facade (`createSatelliteClient`), wiring
   mintUrl = `/mg/satellite-capability` (same-origin BFF lane) and
   the CSRF token from readly's existing `cachedCsrfToken()`.
3. **Status surface**: a small satellite panel beside SyncStatus —
   recognition status (the taxonomy outcomes + degraded flags),
   drain-state line (pending count, degraded-stale), manual actions:
   "Recognize now", "Mint capability", "Enqueue test record",
   "Refresh drain-state". Readly visual conventions (plain CSS
   custom props, no new deps); visual-interaction handbook rules
   apply (metadata-hideaway, no silent failures, presence without
   focus theft). The test record = one minimal §2a.5-shaped drain
   record (impl:298-452 grammar) — document the chosen shape in the
   module docstring; the satellite is a queue, not a validator of
   record semantics (impl:2c.3).
4. **E2E rig** (scratch or `scripts/`): a node server that serves
   (a) the built readly `dist/`, (b) a MOCK SATELLITE on
   `https://127.0.0.1:<port>` (self-signed cert; Playwright runs
   with ignoreHTTPSErrors) speaking the §7/§2c wire surface with the
   §12 VECTOR keys + documents (reuse the pattern from the lib's
   `test/client/mock.ts` — proof binds the live nonce + dialled
   port), Origin allowlist = the page origin (http://localhost),
   (c) stub routes `POST /mg/satellite-capability` (returns a REAL
   capability doc signed by the vector instance seed via the lib's
   canonical builder + a seed-derived private key — RFC 8410 PKCS8
   wrapper per the lib's own test helpers) and a minimal
   `GET /auth/session` CSRF stub. The rig script + a README
   documenting the exact launch + the four steps' selectors live in
   the worktree.
5. **Component test**: jsdom test for the status panel (mock the
   composition module), following readly's existing vitest +
   testing-library patterns; readly's full suite stays green.

### §5.c Out of scope for the D author

adb/device commands; prod deploys (package-app.mjs/rsync);
memogarden.service; the lib lane branch (frozen); readly's server
package; the phone-E2E runbook (parent-owned). Desktop E2E EXECUTION
is parent-driven (Playwright MCP) — the author delivers the rig +
docs, parent runs it; if the author can also drive a quick local
Playwright run they may, but the parent re-runs it as the gate.

### §5.d Done means (desktop half)

Readly suite green (incl. new guard + component tests); the four
steps proven in a real browser against the rig (parent-verified);
records on the docs branch; commit locally, parent pushes.

## §6 Constraints binding every slice (verbatim-given to each author)

1. Additive only; **DELETION BAN** on files/tests (a deletion is
   always a review item, never silent).
2. No `/tmp` scratch; scratch under the worktree.
3. Never hard-code provisional defaults (port 7401 / 5 s timeout /
   7 d capability): expose as named, documented parameters with the
   spec's provisional markers in comments.
4. Zero runtime dependencies (devDependencies: typescript, vitest,
   fake-indexeddb for C only).
5. Commit locally with focused messages; NEVER push (parent pushes).
6. Report the exact test command + counts in the final report.
7. House TS style: strict, no `any` except narrow (the
   permissions-query name needs one narrow cast — document it).
8. If a governing line in the spec files CONTRADICTS this impl spec,
   the governing spec wins — STOP and report the contradiction
   instead of guessing.
