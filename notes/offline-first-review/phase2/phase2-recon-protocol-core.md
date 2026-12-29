# Phase 2 recon anchors — protocol + core as-built (satellite lane)

**Status:** READ-ONLY recon, verified 2026-12-29 against the working trees:
spec `plan/satellite_handshake_specification_v0_3.md` (1394 lines, FINAL
FOR RATIFICATION; Phase-0 executed, §13 gates PASS), api repo `main`
(satellite work landed across `562bc6c..e35a10f`, 5 commits — log below),
plan-doc amendments (RFC-001/004/018), Phase-1 records, direction note.
Anchors are `path:line` into today's files; re-verify before editing.
**Scope:** what the ANDROID satellite (Phase 2) must implement, and every
normative string it must reproduce byte-exactly.

## Bottom line (act on this alone if in a hurry)

1. Registration is the RFC-018 enrollment flow at `POST /auth/enrollments`
   (UNAUTHENTICATED, rate-limited 20/h/IP) with a `type: satellite`
   manifest + 5 extra payload fields; the device polls, the operator
   approves, then `POST /auth/enrollments/<id>/claim` returns the no-expiry
   API key, the attestation document, `tls_leaf_pem` (LEAF ONLY — no CA
   chain), and `attestation_id` (§A).
2. The device learns `instance_id` for the mint string from the
   unauthenticated `GET /-/health` or `GET /-/identity`; the mint string
   v2 is
   `mg-satellite-mint-v2:<instance_id>:<app_pubkey_b64>:<tls_spki_hash_hex>:<ext_hash>`
   self-signed by the app Ed25519 key; core verifies grammar → small-order
   → mint self-sig → CSR self-sig → SPKI binding, in that order (§A2/A3).
3. **BLOCKER:** the re-attestation / leaf-re-issue "provider-update path"
   (spec §4) is NOT BUILT core-side — no code exists (§A6, §H1). First
   re-attest or leaf renewal needs a core delta.
4. The satellite serves `GET /mg-satellite/identity?nonce=<nonce_hex>&key_id=<instance_key_id>`
   on `https://127.0.0.1:7401` with gate order **Host → Origin → key_id →
   nonce** (400 must never precede the key_id 404), `proto: "mg-satellite-3"`,
   `Cache-Control: no-store`, CORS on every response incl. errors, OPTIONS
   preflight with `Authorization` in Allow-Headers (§C).
5. Data API access is gated by `Authorization: MG-Satellite <capability-doc-json>`;
   the satellite verifies OFFLINE (anchor match → rebuild → Ed25519 verify
   → scope → expiry-not-failure) and STAMPS the participant into outbox
   entries; lapsed = DEGRADED, never lockout (§D).
6. Minting the capability: `POST /mg/satellite-capability`, BFF session
   ONLY (`g.auth_method == "web_session"` + platform surface), participant
   bound from the Referer `/apps/<slug>/` path; JWT and API-key callers get
   403 (§D1).
7. Drain path = `POST /mg/drain` with the satellite's own no-expiry API key
   (`X-API-Key`); the drain-state endpoint's path/shape is UNSPECIFIED —
   Phase-2 design pass must define it (§D3, §E).
8. Discovery: no mDNS for the satellite listener; PWAs use the pinned
   candidate order (fragment port → persisted port → 7401). Advertising
   `memogarden.local` is FORBIDDEN (RFC 6762 collision with the box's
   avahi record) (§F).
9. §12's 36 machine-checked vectors (seeds, canonical strings, signatures,
   negatives) are directly usable as Kotlin fixtures; values also live as
   constants in `tests/test_satellite_vectors.py:54-169` (§G).
10. Ed25519 encodings everywhere: pubkeys = raw 32 bytes in standard
    base64 WITH padding (44 chars), sigs = 64 bytes base64 (88 chars),
    `key_id` = first 16 hex of sha256(raw pubkey), timestamps EXACTLY
    `YYYY-MM-DDTHH:MM:SSZ`, nonces 32–128 LOWERCASE hex (uppercase
    rejected), strict base64 = decode → re-encode → compare (§B/§G).
11. Divergences to rule on before the device is designed: re-attestation
    lane missing (H1), `type: app` intake ungated (H4), device-side
    attestation verification at claim unspecified (H8), capability
    participant grammar vs underscore app slugs (H7), leaf-without-chain
    custody (H2) (§H).
12. Provisional v0.3 defaults pending operator reconciliation: port 7401,
    capability 7 d, attestation 90 d + ≤30 d re-attest cadence, 5 s client
    timeout; no-expiry satellite API key awaits operator sign-off (§14.10)
    (§I).
13. Android 15 is the v1 floor: Ed25519 AndroidKeyStore keys are API 35+;
    NEVER StrongBox (Curve25519 prohibited); TLS key = EC P-256 in a
    separate keystore entry; `specialUse` foreground service (`dataSync`
    rejected) (§B1, §I).
14. Phase-0 phone spike EXECUTED 2026-12-28 — all four §13 gate tests PASS
    (Chrome user-CA leaf, KeyStore TLS, SW-after-grant, frozen-vs-killed);
    nameConstraints enforcement RESOLVED NEGATIVE (Chrome ignores user-CA
    name constraints; issuance-side refusal is the real boundary); the
    spike CA private key is committed as lane evidence and must NEVER be
    installed (§I).

---

Sections A–J below. Spec anchors are
`plan/satellite_handshake_specification_v0_3.md:<line>` (abbreviated
`spec:L`); code anchors are `memogarden-api/<file>:<line>`.

## A. Registration as the device performs it

### A1. Exact HTTP sequence

The satellite enrolls through the RFC-018 app-enrollment flow with the
satellite profile (spec §4; RFC-018 amendment item 1 at
`plan/rfc_018_app_enrollment_v1.md:87-99`). Routes exist in TWO byte-identical
blueprints: the platform surface `api/platform_enrollments.py:45-47`
(url_prefix `/auth/enrollments`) and the legacy break-glass
`api/v1/enrollments.py` (`/api/v1/enrollments`, kept byte-identical for
the landed Android provider app's wire compat —
`api/platform_enrollments.py:8-11`). **The Android satellite should use
`/auth/enrollments`** (RFC-019 §11.1 defensively reserves `/api`).

Step 1 — **Intake** `POST /auth/enrollments` — UNAUTHENTICATED ("the
system's one UNAUTHENTicated write surface", `api/schemas/enrollment.py:3`;
route `api/platform_enrollments.py:55-80`):
- Rate limit first: `enforce_rate_limit` — sliding window, per source IP,
  `settings.enrollment_rate_limit_per_hour` (default 20) per hour;
  429 `rate_limited` (`api/enrollments.py:148-172`, errors at :117-126).
  Behind the tada tunnel the peer collapses to localhost, so it is
  effectively a per-instance limit (`api/enrollments.py:150-156`).
- Body grammar — `EnrollRequest`, `extra="forbid"`
  (`api/schemas/enrollment.py:45-80`):
  - `provider_name`: `^[a-z][a-z0-9_-]{0,63}$` (:55)
  - `display_name`: max 120 (:56)
  - `device_fingerprint`: default `""`, max 200 (:57)
  - `wants` (`EnrollWants`, extra="forbid", :16-42): `capabilities`
    (Literal `provider_push|artifact_write|mg_api|sse|app_drain`; the
    provider_node service-layer vocabulary is
    `ENROLLABLE_CAPABILITIES = frozenset({"provider_push", "artifact_write"})`
    at `api/enrollments.py:84`), `provider_capabilities`
    (`upsert_entities|retire_entities`), `scope_grants` (max 10).
    NOTE: an EMPTY capabilities list = an UNRESTRICTED key (legacy
    behavior, `api/schemas/enrollment.py:19-21`) — the operator can
    shrink/override at approval.
  - `target_class`: `client_app|provider_node`, default `provider_node`
    (:63) — satellite REQUIRES `provider_node`.
  - `type`: `server|satellite|app`, default `server` (:69).
  - Satellite payload fields (ONLY on `type: satellite` intakes), bounds
    are "transport hygiene only" (:70-80):
    - `app_pubkey`: str, max 64 — standard base64 WITH padding of the raw
      32-byte Ed25519 app identity public key (exactly 44 chars; strict
      base64 = decode → re-encode → compare, spec:177-204).
    - `mint_sig`: str, max 128 — standard base64 WITH padding of the
      64-byte Ed25519 signature over the mint string v2 (exactly 88 chars).
    - `ext`: str, max 1000 — the ext STRING (`"{}"` in v1; byte-exact JSON
      object serialization, spec:205-241).
    - `tls_spki_hash`: str, max 64 — 64 lowercase hex chars.
    - `csr_pem`: str, max 20000 — PEM PKCS#10 CSR (ASCII; PEM newline
      framing standard — the vector/test generator emits
      `public_bytes(Encoding.PEM)` which is `-----BEGIN CERTIFICATE REQUEST-----`
      framed with trailing newline, `tests/test_satellite_vectors.py:207-219`).
- Device-side prerequisite: the payload is generated BEFORE the call — the
  app identity keypair is generated at the app's first run before
  enrollment completes (spec:153-156), the TLS P-256 key likewise (§3),
  and the CSR is built from the TLS key.
- 201 response: the app-facing manifest plus the claim token IN PLAINTEXT,
  exactly once (`api/enrollments.py:520-523`):
  `{id, status: "pending", provider_name, display_name, created_at, expires_at, claim_token}`
  (`_public_manifest` shape at `api/enrollments.py:205-218`; pending TTL =
  `settings.enrollment_pending_ttl_minutes`, default 60,
  `api/config.py:181-183`).
- Error statuses the core can return on intake:
  - 400 ValidationError: slug/reserved-name (:378-387); unknown
    capabilities (:405-442); satellite gates —
    `satellite_target_class` (type satellite with non-provider_node
    target_class, `api/enrollments.py:451-460`),
    `satellite_payload_missing` + `missing: [...]` (:308-317),
    `satellite_grammar` (strict base64 pubkey, `api/enrollments.py:321-330`),
    `ed25519_mint_reject` (small-order/non-canonical pubkey,
    `api/instance_identity.py:284-304`),
    `mint_grammar` (bad sig/`tls_spki_hash`/ext/UUID forms,
    `api/instance_identity.py:479-505`),
    `mint_signature_invalid` (:509-513),
    `ext_grammar`/`ext_critical` (`api/instance_identity.py:227-252`),
    `csr_grammar` (`api/instance_identity.py:626-639`),
    `csr_signature_invalid` (:642-671),
    `csr_spki_mismatch` (`api/enrollments.py:343-352`).
    (Pydantic 422s convert to 400 — `api/schemas/enrollment.py:8`.)
  - 409 LockConflictError: name already a REGISTERED provider
    (`api/enrollments.py:392-396`).
  - 429: `rate_limited` or `queue_full` (pending depth ≥
    `enrollment_max_pending`, default 10 — `api/config.py:187-189`,
    `api/enrollments.py:464-467`).

Step 2 — **Poll** `GET /auth/enrollments/<enrollment_id>` — public, no
credential (`api/platform_enrollments.py:83-95`): 200
`{id, status, provider_name, display_name, created_at, expires_at, decided_at?}`
(the manifest "never exposes requested/approved detail, token hashes, key
ids, or source forensics", `api/enrollments.py:205-207`); 404 unknown id.
The device polls until `status == "approved"`.

Step 3 — **Operator approves** `POST /auth/enrollments/<id>/approve` —
JWT OR BFF-session cookie + CSRF (`api/platform_enrollments.py:140-170`).
Atomically mints (`api/enrollments.py:838-874`): attestation document
(instance-key-signed, 90 d provisional), TLS leaf (internal CA, IP SAN
`127.0.0.1` ONLY, structural — the minting helper takes NO SAN parameter,
`api/instance_identity.py:706-774`), ApiKey entity + `api_keys` row with
`expires_at = NULL` — enrolled keys are minted no-expiry for EVERY class
(the INSERT literal, `api/enrollments.py:935-957`), and the providers row
(`transport='push'`, `module=''`, `class=''`, `interval=3600`,
config JSON carrying `type: "satellite"` + `attestation_id`,
`api/enrollments.py:959-989`).
- Satellite mint failure rolls the WHOLE txn back and the row STAYS
  PENDING, including CA material absent → typed 400
  `satellite_ca_unavailable`
  ("satellite approval requires the internal CA (ca.key/ca.crt) under
  <tls_dir>", `api/instance_identity.py:685-703`; test
  `tests/test_satellite_vectors.py:1119-1145`).
- Other approval errors: 401 not an operator session; 409 already decided
  or minted name registered; 410 pending expired
  (`api/platform_enrollments.py:154-161`).

Step 4 — **Claim** `POST /auth/enrollments/<id>/claim`, body
`{"claim_token": "<token>"}` (`ClaimRequest`, extra="forbid",
`api/schemas/enrollment.py:108-119`) — public (`api/platform_enrollments.py:98-116`).
Success 200 (exact field names, `api/enrollments.py:1169-1190`):
- `api_key` — the derived plaintext key
  (`{API_KEY_PREFIX}_agent_<key_id-hyphenless>_<hmac-sha256>`,
  `api/enrollments.py:250-266`), shown exactly once; NO expiry.
- `key_id` — the api_keys row id (uuid).
- `provider_name`, `capabilities`, `scope_grants` (resolved scope uuids).
- `attestation` — the document object
  `{instance_pubkey, sig, issued_at, expires_at, ext}`
  (`api/instance_identity.py:544-551`).
- `tls_leaf_pem` — the CA-issued leaf PEM.
- `attestation_id` — first 16 hex of sha256(attestation canonical string)
  (`api/instance_identity.py:553`).
Errors: 403 `invalid_claim_token`; 404 unknown; 409 `already_claimed` /
`rejected` / `not_approved`; 410 `expired` (claim window =
`settings.enrollment_claim_ttl_minutes`, default 60 — `api/config.py:184-186`;
approved-unclaimed expiry ALSO revokes the minted key,
`api/enrollments.py:1194-1210`).

Step 5 — **Persist** (device): `api_key` (+ `key_id`), the attestation
document stored alongside its local store (spec §4 custody, spec:315-319
— "this is also where the instance pubkey comes from for offline
capability verification (§5)"), `attestation_id`, and `tls_leaf_pem`
(swapped into the TLS keystore entry via `KeyStore.setKeyEntry` — §11,
spec:963-968). Discard nothing else; the claim token is dead after claim.

### A2. The canonical mint string

- Byte layout (spec:216-217; builder `api/instance_identity.py:140-151`):

  `mg-satellite-mint-v2:<instance_id>:<app_pubkey_b64>:<tls_spki_hash_hex>:<ext_hash>`

  Exact ASCII, `:` separators. `<app_pubkey_b64>` = the app identity
  Ed25519 public key, standard base64 WITH padding of the raw 32 bytes
  (44 chars). `<ext_hash>` = lowercase hex sha256 of the ext STRING VALUE
  bytes (`"{}"` hashes the 2-byte string `{}` — spec:225-228;
  `api/instance_identity.py:133-137`). `<tls_spki_hash_hex>` per A3.
- Signed by: the app identity key ONLY (self-signature). Locked vector:
  `mint_sig_b64 = CaIieqD3//VbINGrt9OtEMA0aVqZkrrLM7RzxGUsWoewxNODdiI677XzldkQSAVIgxFmmYxLeP9dA3Y+plAiCA==`
  (spec:1068).
- Core verification order (normative; `api/enrollments.py:319-353` +
  `api/instance_identity.py:463-513`): grammar gates FIRST (strict base64
  44/88; `tls_spki_hash` 64 lowercase hex; ext policy; the payload's
  instance_id checked to be THIS instance's canonical UUID —
  `api/instance_identity.py:500-505`), then small-order hygiene
  (`validate_ed25519_pubkey`, `api/enrollments.py:331`), then the mint
  self-signature over the REBUILT mint string with THIS instance's id
  (the anti-replay binding) verified under `app_pubkey`
  (`api/enrollments.py:332-338`), then CSR parse → CSR self-signature →
  SPKI-binding equality (`api/enrollments.py:340-352`).
- Where the device gets `instance_id` first: `GET /-/health` (serves
  `instance_id` unauthenticated, `api/middleware/platform.py:662-714`,
  payload :703-711) or `GET /-/identity` (`instance_id` field,
  `api/middleware/platform.py:759-767`). The id is a uuid4 persisted in a
  marker file sibling to the runtime DB (`get_instance_id`,
  `api/middleware/platform.py:407-443`); stable across restarts since the
  2026-12-29 config-load wiring (`api/instance_identity.py:312-331`).

### A3. The CSR

- Required shape (spec:266-268; vector builder
  `tests/test_satellite_vectors.py:207-219`): PKCS#10, key = the TLS EC
  P-256 AndroidKeyStore key, **EMPTY subject** (`x509.Name([])`),
  **no requested SANs**. Signature algorithm in the vector =
  ECDSA-with-SHA256 (`csr.sign(key, hashes.SHA256())`); the core does NOT
  pin the hash algorithm — it verifies with the CSR's own
  `signature_hash_algorithm` (`api/instance_identity.py:653-666`).
- Requested extensions (subject, SANs, anything) are **IGNORED, never
  honored** — "Subject and requested extensions are IGNORED, never honored
  (the core sets everything itself, spec §4) — this check never reads
  them" (`api/instance_identity.py:647-651`). The leaf's SAN is set by the
  core: IP SAN `127.0.0.1` ONLY, hard-coded (`api/instance_identity.py:100-103`,
  `758-763`).
- `tls_spki_hash` = lowercase hex sha256 of the DER SubjectPublicKeyInfo
  of the P-256 TLS key (spec:186-188; `csr_spki_sha256`,
  `api/instance_identity.py:674-682`).

### A4. The manifest (`type: satellite`)

- RFC-004 §12.2 as amended (top amendment blockquote
  `plan/rfc_004_package_deployment_v2.md:26-33`; revision row :969): the
  registration schema gains `type: server | satellite | app`, optional,
  default `server`; "a `type: satellite` registration gates attestation +
  TLS-leaf minting at approval". The RFC-004 §12.2 schema (:887-899) is
  the DIRECT-registration route (`POST /api/v1/providers`); the SATELLITE
  goes through the ENROLLMENT lane, where the type field rides
  `EnrollRequest.type` (`api/schemas/enrollment.py:69`) and the same
  vocabulary is pinned in `RegisterProviderRequest`
  (`api/schemas/provider.py:27-33`).
- What the core REJECTS for satellite: `target_class != "provider_node"`
  (400 `satellite_target_class`); missing payload fields; any grammar,
  hygiene, signature, or SPKI failure (all 400, §A1).
- What the core IGNORES for satellite: the CSR's subject and requested
  extensions (§A3). What the mint produces regardless of request: provider
  row `module=''`, `class=''`, `transport='push'`, `interval=3600`
  (`api/enrollments.py:976-980`); `type` + `attestation_id` ride the
  config JSON lane — the providers DDL has NO type column
  (`api/enrollments.py:963-975`; registry echo
  `api/provider_registry.py:263-270`).

### A5. Claim/approval response — exact fields, validity, persistence

See A1 step 4 for the exact field list. Additional facts:
- The leaf is returned **ALONE** — no CA chain field exists in the claim
  response (`api/enrollments.py:1189`). CA distribution stays the
  client-platform story (installed user CA; spec:130-133).
- Leaf validity: `settings.satellite_leaf_validity_days` default **1825**
  (`api/config.py:344-346`); **not-before is BACKDATED 1 hour**
  (`not_valid_before(now - timedelta(hours=1))`,
  `api/instance_identity.py:735`) — a ratified-by-diff deviation (§H6).
- Attestation validity: `settings.attestation_validity_days` default **90**
  (`api/config.py:338-340`); `issued_at`/`expires_at` strict
  `YYYY-MM-DDTHH:MM:SSZ` (truncating formatter,
  `api/instance_identity.py:111-119`).
- Device persistence list: api_key, key_id, attestation doc, attestation_id,
  tls_leaf_pem → keystore cert swap; the attestation's `instance_pubkey`
  is the device's offline capability-verification anchor (§5, spec:77-81).

### A6. Re-attestation / renewal

- Spec rule (spec:315-328): "Re-attestation rides the existing
  provider-update path: re-present the SAME pubkey with a fresh
  self-signature over the mint string, receive a fresh attestation."
  Cadence `provisional(2026-12-28):` opportunistic once ≤30 days remain,
  against a 90-day window. Key rotation = NEW key = a NEW satellite
  registration (operator retires the old row). Leaf re-issue rides the
  same lane — "no new key, no re-enrollment" (spec:963-968). NO NEW
  KEYPAIR is involved in re-attestation.
- **AS-BUILT: NOT IMPLEMENTED.** No re-attestation code exists anywhere in
  the api repo (grep for `re-attest|reattest|re-attestation` over
  `memogarden-api/api/` returns nothing, checked 2026-12-29). Phase-1
  scope explicitly excluded it ("Out of scope (later phases — do NOT
  build): … handshake endpoint serving on the satellite; drain-state
  endpoint; Origin allowlist serving config",
  `notes/offline-first-review/phase2/phase1-core-impl-spec.md:313-319`).
  The mint lane verified at intake is intake-only; the provider PATCH
  route (`PATCH /api/v1/providers/{name}`, RFC-004 §12.2 :873) updates
  enabled/config/interval and mints nothing.
- Practical slack: the leaf lives ~5 y and expiry never gates recognition
  (A8), so a device works for years without this lane — but §H1 flags it
  as the first core-side Phase-2 dependency.

## B. Cryptographic material (§3) and the attestation document (§4)

### B1. Keys the satellite HOLDS

1. **App identity keypair** — Ed25519, generated at the app's first run
   BEFORE enrollment completes; private key NON-EXPORTABLE in
   AndroidKeyStore (spec:153-167). Facts of record (spec:156-164,
   verified 2026-12-28,
   `notes/offline-first-review/phase2/platform-facts-android-keystore-2026-12-28.md`):
   framework support API 35+ (Android 15) only; TEE-mandated only on
   KeyMint 2.0+ hardware — software-backed possible on upgraded devices,
   verify per device via key attestation, NEVER assumed; **NEVER
   StrongBox** — KeyMint prohibits Curve25519 in StrongBox (P-256 only).
   Target device Android 15; older = out of scope v1. The app key is
   INDEPENDENT of the RFC-018 API key.
2. **TLS server key** — separate EC P-256 key, NON-EXPORTABLE, its own
   keystore entry ("the identity key never touches TLS, the TLS key never
   signs identity material", spec:168-176). Conscrypt serves TLS via
   `SSLContext ← KeyManagerFactory ← AndroidKeyStore`; the entry's
   certificate is replaceable — swap the auto-generated self-signed
   placeholder for the CA leaf via `KeyStore.setKeyEntry` (spec:171-176,
   §11 cert lifecycle spec:963-968).
3. **API key** — RFC-018 enrolled key, NO expiry (§A); the core-traffic
   credential (drain etc.), travels as `X-API-Key` per RFC-004 §12.2
   (`plan/rfc_004_package_deployment_v2.md:864-866`; Bearer-for-API-keys
   undecided, memogarden-api issue #19).

Keys/documents the satellite VERIFIES:
- The **attestation** at claim time (signed by the core's instance
  identity key; anchor = the instance pubkey learned over the verified
  core lane — see §H8: the spec does not normatively require this, but
  the TOFU rejection implies it).
- The **capability** offline (signed by the instance key; anchor = the
  instance pubkey FROM ITS OWN ATTESTATION — spec:77-81, §5 step 2).
- The core's `/-/identity` nonce proof during pin acquisition (signed by
  the instance key over `"<nonce-hex>:<instance_id>"` —
  `api/instance_identity.py:202-206`), per the parent spec's client role.

### B2. The attestation document

- Structure (exactly what rides the claim response and §7's
  `attestation` object, spec:579-583; builder
  `api/instance_identity.py:521-554`):
  `{instance_pubkey: <44-char b64>, sig: <88-char b64>, issued_at: <strict ts>, expires_at: <strict ts>, ext: "{}"}`
- Canonical string (spec:218-219; builder
  `api/instance_identity.py:154-167`):

  `mg-satellite-attestation-v2:<instance_id>:satellite:<app_pubkey_b64>:<issued_at>:<expires_at>:<ext_hash>`

  Signed by the INSTANCE identity key (Ed25519).
  `attestation_id` = first 16 hex of sha256(canonical string)
  (`api/instance_identity.py:553`).
- What it does NOT assert (spec:345-352): device identity, app-binary
  integrity (AndroidKeyStore key attestation = RECORDED OPTION for
  hardening, works sideloaded, verifies offline against pinned Google
  roots — §14.3), per-app scoping.
- Verification/pinning on the DEVICE: the spec's only device-side
  statement is custody — "The satellite stores the attestation (public
  material) alongside its store — this is also where the instance pubkey
  comes from for offline capability verification (§5)" (spec:315-319).
  The device's non-TOFU anchor is the instance public key acquired via
  `/-/identity` (44-char `pubkey` field + `key_id` = first 16 hex of
  sha256(raw pubkey), lowercase) over the verified core lane (LAN TLS
  with the internal CA or the tunnel's web PKI — spec:121-127). See §H8
  for the ambiguity ruling.
- `key_id` format (both keys): first 16 hex chars of sha256(raw pubkey
  bytes), lowercase (spec:184-185; `api/instance_identity.py:88`,
  `365`).

### B3. `GET /-/identity` (the core's — what the device pins against)

- Route: `api/middleware/platform.py:717-779`. Unauthenticated reserved
  path, `Cache-Control: no-store` (:778).
- Request: optional query `nonce` — 32–128 LOWERCASE hex; uppercase
  rejected WITHOUT normalization → 400 (`validate_nonce`,
  `api/instance_identity.py:255-262`; grammar gate runs BEFORE any
  signature, `api/middleware/platform.py:748-755`). Absent nonce → the
  document WITHOUT proof (discovery shape).
- Response fields (:759-775): `instance_id`, `pubkey` (44-char b64),
  `key_id` (16 hex), `tls_ca_fingerprint`, `tls_leaf_fingerprint`
  (lowercase hex sha256 of DER ca.crt/leaf.crt under `settings.tls_dir`;
  `null` when absent — the documented D7 deviation,
  `api/instance_identity.py:36-40`, `777-801`), `api_version`
  (`"0.11"`), `identity_mode`; plus `proof: {nonce, sig}` when nonce
  present.
- Nonce proof canonical string: EXACT ASCII `"<nonce-hex>:<instance_id>"`
  (`identity_proof_string`, `api/instance_identity.py:202-206`); sig =
  Ed25519 under the instance key, base64 88 chars. This is the PARENT
  spec's proof — NOT the satellite proof-v2 (deliberate divergence,
  spec:829-832).
- NOTE: this core surface carries NO §7 gate order (no Host/Origin/key_id
  gates) — "satellite spec §7's gate order is the satellite's own
  listener, Phase 2 — this surface keeps the platform Host allowlist as
  its outer gate" (`api/middleware/platform.py:748-752`). §H9.

## C. The handshake as the satellite serves it (§7, §8)

### C1. Listener state machine + endpoint

- Transport: HTTPS on `127.0.0.1` ONLY, default port **7401**
  (`provisional(2026-12-28)`; RFC-019 §10.5 accepted 7400–7409 for
  memogarden after an IANA check; :7400 is the core — spec:443-452).
  v1 = ONE satellite per device; dev/prod collide by design — EADDRINUSE
  surfaces in the app UI (spec:449-452, 478-481, §11 :940-943).
- Process: Android foreground service type `specialUse` (`dataSync`
  REJECTED — 6 h/day budget); persistent notification; freezer reality
  recorded (~10 s after CACHED the freezer may stop it → frozen listener
  accepts TCP then hangs the read; the guard is the CLIENT-side normative
  timeout — there is NO satellite-side hang case in the taxonomy)
  (spec §11 :885-897).
- Endpoint served (spec:492-499):

  `GET https://127.0.0.1:<port>/mg-satellite/identity?nonce=<nonce_hex>&key_id=<instance_key_id>`

  "Unauthenticated apart from the gates below" (spec:499).
- **Gate order (normative, review O8 — quote, spec:503):**
  "**Gate order (review O8, normative): Host → Origin → key_id → nonce.**
  Every gate runs server-side in THIS order."
  - **Host gate**: "reject any Host except `127.0.0.1:<port>` (explicit
    DNS-rebinding closure; the endpoint is the IP literal)" (spec:504-506).
    Wrong Host → 404 at the host gate (spec:1114).
  - **Origin gate**: "the request's Origin MUST be allowlisted (the
    instance's app origins — tunnel + LAN names); … a request without an
    allowlisted Origin is rejected server-side" (spec:506-511) → 404 at
    the origin gate (spec:1115). Native/blind callers fail here (§9).
  - **key_id gate**: "missing, malformed, or mismatched → 404" — the 404
    is "indistinguishable from an unknown path on an unknown-but-CA-certified
    server" (claim scoped by O7; TLS completes first and the leaf is
    visible) (spec:512-514, 519-527).
  - **nonce gate**: "missing, malformed, oversized, undersized, or
    UPPERCASE nonce → 400 with no document (uppercase REJECTED, never
    normalized — grammar §3)" (spec:514-517).
  - "**A 400 from nonce validation must NEVER precede the key_id 404** —
    the 400 itself would reveal a satellite lives there; the key_id bar
    comes first" (spec:516-519; vector neg/gate-order, spec:1113).
- Other listener obligations: the proof's `port` is taken from the
  satellite's OWN bound socket, NEVER the Host header (spec:199-201,
  707-715). No nonce-less serving mode — DELETED; "A document without a
  `proof` object is not recognition-grade and fails verification"
  (spec:565-569).

### C2. The response document

- Exact shape (spec:573-588; §12 filled version spec:1163-1176):

  ```json
  {"proto": "mg-satellite-3",
   "instance_id": "<uuid>",
   "role": "satellite",
   "app_pubkey": "<base64 ed25519>",
   "key_id": "<16 hex chars>",
   "attestation": {"instance_pubkey": "<base64 ed25519>",
                   "sig": "<base64 ed25519 signature>",
                   "issued_at": "<YYYY-MM-DDTHH:MM:SSZ>",
                   "expires_at": "<YYYY-MM-DDTHH:MM:SSZ>",
                   "ext": "{}"},
   "proof": {"port": "<decimal port string>",
             "nonce": "<echo>",
             "sig": "<base64 ed25519 signature>",
             "ext": "{}"}}
  ```

- Signatures: `attestation.sig` = the INSTANCE key over the attestation
  canonical string (minted by the core at approval; the satellite stores
  and re-serves it verbatim). `proof.sig` = the satellite APP key over
  the proof canonical string

  `mg-satellite-proof-v2:<nonce_hex>:<instance_id>:<port>:<attestation_hash>:<ext_hash>`

  (spec:220-221; builder `api/instance_identity.py:170-183`) where
  `attestation_hash` = lowercase hex sha256 of the exact attestation
  canonical string (spec:228-229). `key_id` in the document is DECORATIVE
  — "it MUST equal `sha256(app_pubkey)[:16]` if checked) or ignored"
  (spec:616-618).
- Headers/statuses: success = 200 with
  `Content-Type: application/json` (verifiers MAY enforce) and
  `Cache-Control: no-store` on EVERY 200 (spec:528-531). CORS on EVERY
  response — "200, 400, 404, and error responses to ALLOWLISTED origins
  carry the same CORS headers (`Access-Control-Allow-Origin` +
  `Vary: Origin`)" — otherwise every failure collapses into the opaque
  fetch error; non-allowlisted origins get no ACAO (spec:531-537).
  OPTIONS preflight answered with `Access-Control-Allow-Origin`
  (allowlisted echo) + `Access-Control-Allow-Methods` (GET, POST,
  OPTIONS) + `Access-Control-Allow-Headers` (including `Authorization`)
  + `Vary: Origin` (spec:537-543).
- UNREACHABLE: ONE pre-response state — connection refusal, TLS failure,
  missing CORS, LNA denial, hung read all surface as the same opaque
  fetch error; normative client timeout `provisional(2026-12-28):` **5 s**
  folds hangs in; a timed-out fetch = UNREACHABLE, never a verification
  failure, never an alarm (spec:459-471, 550-555). Phase-0 P-d: no hang
  ever observed live, so 5 s stands as a defensive default
  (spec:1387, change log).

### C3. The protocol string + ext policy

- Document `proto` = EXACTLY `mg-satellite-3` (spec:250-253 — "bumped
  from `mg-satellite-2`: the `ext` field's TYPE changed from object to
  string — a wire-format change; stale-proto documents fail the grammar
  gate"). Constant in code: `CAPABILITY_DOCUMENT_PROTO` analogue; proto
  constants at `api/instance_identity.py:77-82`.
- `ext` is an EXACT STRING = byte-exact JSON serialization of an object;
  `{}` in v1 documents; `ext_hash` = sha256 of the string VALUE bytes
  (spec:205-228).
- **Verifier ext policy (normative, review O5 — quote, spec:232-241):**
  "parse the ext string as JSON (failure to parse, or a non-object →
  grammar failure). Unknown keys are IGNORED unless marked critical: if
  the object carries a `"critical"` array of key names and any listed key
  is not understood by the verifier → REJECT. Unknown non-critical keys →
  accept and ignore." A v1 verifier understands no ext keys, so ANY
  critical-listed key rejects (§12 ext vectors spec:1095, 1103, 1136-1137).
- Who enforces: the PWA at §7 step 1 (identity doc's two ext fields); the
  SATELLITE at §5 capability step 1 (capability's ext); the CORE at
  intake on the mint ext (`validate_ext_policy`,
  `api/instance_identity.py:227-252` — reference implementation).

### C4. Freshness/replay on the satellite side

- The nonce is CLIENT entropy: "32–128 lowercase hex chars …, single-use
  client-side; uppercase hex is REJECTED, never normalized" (spec:193-198).
  The satellite generates NO nonce and keeps NO nonce cache — its
  obligations are: enforce the nonce GRAMMAR (400 otherwise, after the
  key_id gate), sign the proof over the CLIENT's nonce exactly once per
  request (the endpoint is a signing oracle for attacker-chosen nonces —
  the grammar caps what it will sign, spec:196-198), and never reuse or
  cache proofs. Replay defense lives PWA-side: a recorded response fails
  the next handshake's fresh nonce because the proof rebuilds with the
  CLIENT's nonce (spec:693-698).
- Timestamps: the satellite serves the stored attestation's `issued_at`/
  `expires_at` verbatim; `issued_at` carries NO not-before semantics in
  v1 (spec:632); expiry is NOT a recognition gate (A8, spec:328-345).
- "Recognition = successful handshake ONLY" obliges the satellite to:
  never gate recognition on expiry/lapse; never serve identity material
  outside a passed gate order; keep the identity endpoint capability-free
  ("the identity endpoint (§7) stays capability-free — recognition only;
  the key_id gate stands", spec:427-428); never treat TLS as identity
  ("TLS binds the CHANNEL; the Ed25519 handshake binds the IDENTITY — a
  random CA-signed listener is not a satellite", spec:699-706).

### C5. Changed-key valid-chain = NOTICE (O12)

- Rule (spec:669): "a previously recognized (port, key_id) now presents a
  DIFFERENT key, and steps 1–5 pass under it (a NEW attested key)" →
  "NOTICE — 'satellite key changed — reinstall or rotation?'; NOT an
  alarm: a valid new key means the core attested it … the PWA updates its
  persisted record".
- SATELLITE-side obligation: NONE — this is entirely a PWA display rule.
  The satellite-side story of a changed key: a reinstall creates a new
  key = a NEW satellite registration; the operator retires the old row
  (spec:322-325; RFC-018 §18's one-tap-replace). ALARM remains only for
  bad signature under the right instance (spec:668, 672-674).

## D. Capability gate (§5) and data path

### D1. Minting: `POST /mg/satellite-capability`

- Route: `api/semantic.py:329-375` on blueprint `semantic_bp`
  (url_prefix `/mg`, `api/semantic.py:97`) → full path
  `POST /mg/satellite-capability`. Caller = the PWA, from the platform
  web origin, riding PIN ACQUISITION through the verified core lane
  (spec:376-381).
- Authentication: BFF session ONLY — `g.auth_method == "web_session"` AND
  `is_platform_request()`; everything else → 403 `satellite_capability_session_only`
  (`api/semantic.py:356-368`; JWT and API-key lanes 403 — tests
  `tests/test_satellite_vectors.py:1271-1285`). The session cookie is
  `mg_app_session` (+ `mg_app_csrf`, `notes/offline-first-review/phase2/phase1-recon-anchors.md:59-61`);
  unsafe methods pass `enforce_session_csrf` first; tests send CSRF as
  header `X-MG-CSRF` (`tests/test_satellite_vectors.py:1203-1209`).
- Participant binding: from the request's Referer `/apps/<slug>/` path —
  "the slug of the app page the request came from IS the participant";
  fail closed on missing Referer, non-`/apps/<slug>/` path, or
  cross-host Referer with 403 `satellite_capability_origin_binding`
  (`api/semantic.py:272-326`; pattern :275). Body: `{}` (empty JSON —
  test :1209).
- Response 200: the capability DOCUMENT (exact field names,
  `api/instance_identity.py:598-608`; spec:394-404):
  `{proto: "mg-satellite-capability-1", instance_id, participant, scopes,
  issued_at, expires_at, ext: "{}", instance_pubkey, sig}` with
  `Cache-Control: no-store` (`api/semantic.py:371-375`). Errors: 403
  only (the two codes above).
- Canonical string (spec:222-223, 367-368; builder
  `api/instance_identity.py:186-199`):

  `mg-satellite-capability-v1:<instance_id>:<participant>:<scopes>:<issued_at>:<expires_at>:<ext_hash>`

  signed by the INSTANCE identity key. `participant` = platform app slug
  (`billy` / `tada` / `readly` / `artilab` / …), grammar
  `^[a-z][a-z0-9-]*$`; `scopes` = comma-separated ordered vocabulary,
  v1 = `read,outbox` (`read` = cached reads; `outbox` = enqueue writes;
  drain-state reads ride `read`), grammar `^[a-z]+(,[a-z]+)*$` (§D).
  Constants: `CAPABILITY_SCOPES_V1 = "read,outbox"`
  (`api/instance_identity.py:82`).
- Validity: `settings.capability_validity_days` default **7**
  (`provisional(2026-12-28)`; `api/config.py:341-343`). Re-minted fresh
  on EVERY call — no server-side cache (`api/semantic.py:336-338`).
  Instance binding: the document carries `instance_id` +
  `instance_pubkey` + `sig` by that key.

### D2. Satellite-side validation of `Authorization: MG-Satellite …`

- Transport (spec:419-427): "every data-API request carries
  `Authorization: MG-Satellite <capability-doc-json>`. Authorization is a
  custom header → ALL writes are non-simple → preflight → the satellite's
  OPTIONS/Origin rules bind". The satellite verifies IN ORDER
  (normative, spec:391-417):
  1. Shape + policy — grammars (participant/scopes/timestamps/ext per
     §3's verifier policy).
  2. **Anchor match** — `instance_pubkey` equals the instance pubkey the
     satellite HOLDS (from its attestation, §4).
  3. **Signature** — strict Ed25519 verify of `sig` over the REBUILT
     capability canonical string, key = the held instance pubkey. "This
     is the satellite's OFFLINE check: no core contact, ever."
  4. **Consistency + scope** — `instance_id` equals the satellite's own
     instance; the route's required scope is in `scopes`.
  5. **Expiry — NOT a failure**: lapsed capability AUTHORIZES with a
     DEGRADED surface (A8 logic).
- A8 behaviour when lapsed (spec:382-390): "`expires_at` is a HYGIENE
  hint — a lapsed capability surfaces DEGRADED, never a lockout: the
  satellite ACCEPTS lapsed-but-valid-signature capabilities … expiry
  bounds little, availability matters". Re-mint on core contact
  refreshes; revocation is bounded by "drain refusal + drain-state
  exposure".
- Revocation ("drain refusal"): real revocation = "the core refusing that
  device's outbox drain (API-key revocation, existing machinery) PLUS the
  drain-state exposure of §5" (spec:340-344). On the satellite this
  surfaces as outbox drain failures against the core → DEGRADED-STALE
  visibility (§E).
- After verification the satellite "STAMPS the participant into outbox
  entries so Core records the TRUE actor at drain — the audit fix that
  motivates this section" (spec:424-427).

### D3. The data path

- What the satellite relays: the data API surface (verbs, staleness,
  route-level authorization) is deliberately OUT of this spec — "this
  spec defines the ACCESS GATE (who may call, how verified), not the API"
  (spec:436-439; §1 non-goals :88-92). The offline-family shape governs:
  "a local store in the offline family's cache + outbox shape (Core stays
  write-truth)" (spec:41-44).
- Credential to core: the satellite's own NO-EXPIRY RFC-018 API key
  (§A5); header `X-API-Key` (RFC-004 §12.2 :864-866). The core's drain
  endpoint is `POST /mg/drain` (`api/semantic.py:234-236`); the app-key
  lane is "X-API-Key with the `app_drain` capability" class
  (`api/semantic.py:241-251`). NOTE the capability vocabulary tension:
  the drain route's app-key lane expects the `app_drain` restricted-key
  class, but `app_drain` is a CLIENT_APP vocabulary item — the
  provider_node satellite's enrollable set is
  `{provider_push, artifact_write}` (`api/enrollments.py:84-90`). The
  satellite should request `provider_push` and drain via the provider
  push lane it owns (this is exactly how the landed Android provider app
  works); if outbox writes must ride `POST /mg/drain`, that is an
  UNRESOLVED core-side wiring question — see §H11.
- Stamping: participant into outbox entries (§D2). Refusals: no/invalid
  capability → reject at the satellite (status code unspecified — design
  pass); unknown scope for a route → reject (§12
  neg/capability-wrong-scope semantics); non-allowlisted Origin →
  server-side reject (gate order).
- Host/origin rewrites: none specified anywhere — the satellite relays
  over its own TLS+API-key lane to core; no rewrite rules exist in spec
  or code.
- Drain path (outbox → core): satellite-side drain mechanics = the
  satellite design pass's remaining scope (spec:980-983). Core-side the
  receiver exists (`POST /mg/drain`, `api/handlers/drain.py`).

## E. Drain-state endpoint + DEGRADED-STALE (O11, §8)

- Spec basis (spec:429-435): "the satellite exposes DRAIN STATE — last
  successful drain, pending count, error state — on a capability-gated
  data-API endpoint (drain-state reads ride the `read` scope). PWAs
  surface a stale/degraded indicator — the **DEGRADED-STALE** status —
  when the satellite has not drained: silent write-divergence into a
  retired satellite's outbox is made VISIBLE".
- Taxonomy row (spec:667): "Degraded-stale | satellite recognized but not
  draining (drain-state endpoint, §5) | RECOGNIZED + DEGRADED-STALE
  indicator; no alarm — but visible".
- Exact path/method/response shape: **UNSPECIFIED.** The endpoint is
  Phase-2 build surface (Phase-1 out-of-scope list names "drain-state
  endpoint" explicitly,
  `notes/offline-first-review/phase2/phase1-core-impl-spec.md:313-319`),
  and §5's boundary note defers the data-API surface to the design pass.
  Inputs per spec: last successful drain (core contact), pending count,
  error state; capability lapsed → DEGRADED on the caller surface;
  attestation lapsed → DEGRADED on the identity surface (A8).
  STALE vs DEGRADED: DEGRADED = lapsed attestation/capability under an
  otherwise-valid chain (spec:666); DEGRADED-STALE = recognized but not
  draining (spec:667). The §14.9 DEGRADED-STALE display threshold is
  provisional tuning (spec:1264-1267).

## F. Discovery (§6) — the Android app's duties

- The satellite listener itself does NO advertisement: it serves HTTPS on
  loopback only and PWAs find it by the PINNED candidate order (spec:453-458):
  "(1) a **fresh fragment port** (app-assisted handoff, this launch);
  (2) its **persisted port** (remembered from the last successful
  handshake, per origin); (3) the **default port 7401** once." Failure at
  one candidate falls through; all failing = absent. "Browsers cannot
  enumerate processes or ports; nothing beyond the pinned candidate order
  is attempted" (spec:485-488).
- App-assisted handoff: "travels in the URL FRAGMENT, never the query"
  — `...#sat-port=7401`; "a fragment reaches no server, no history sync,
  no Referer header. The PWA records the port after a SUCCESSFUL
  handshake only … A failed handshake persists nothing" (spec:472-477).
  So the MG app MAY pass the port once when launching the browser.
- mDNS (direction note,
  `notes/android-satellite-design-direction.md:72-85, 134-140`): the APP
  DISCOVERS the box's existing avahi advertisement (`_memogarden._tcp` +
  the handshake spec's identity TXT) via NsdManager (TXT attributes need
  API 34+; the Android 15 device qualifies). **FORBIDDEN: the phone must
  NOT advertise `memogarden.local` itself — that collides with the box's
  avahi record (RFC 6762 name-conflict resolution would rename one
  side)**. "Advertising the satellite's own service later, under its own
  name, is fine" (:78-80) — optional, undecided.
- EADDRINUSE: "surfaced by the satellite app … when its bind fails, the
  app says so in its UI — it is the only party that can tell a port
  squatter from absence" (spec:478-481).
- Port auto-fallback within 7401–7409: OPEN question (§14.4,
  spec:1245-1249) — v1 pins one port.

## G. Test vectors (§12) usable as Kotlin fixtures

All values are LOCKED (spec:985-991: "implementations must reproduce them
exactly (verification) and can reproduce the signatures from the seeds
(generation)"). Line ranges in the spec + the identical in-repo constants:

| Block | spec lines | in-repo mirror (`tests/test_satellite_vectors.py`) |
|---|---|---|
| Published seeds (instance/app/impostor/rogue/tls + 2 nonces) | 1009–1033 | :54–70 |
| Keys and scalars (instance_id, pubkeys, key_ids, tls_spki_hash, port, timestamps, ext_hash, attestation_hash, participant, scopes) | 1035–1056 | :72–92 |
| Canonical strings (mint/attestation/proof/capability) | 1058–1065 | :94–109 |
| Signatures (4 positive b64 sigs) | 1067–1072 | :111–126 |
| Request URL + `Authorization: MG-Satellite …` header (vector-filled) | 1074–1080 | (composed in tests) |
| Machine verification PASS lines (36 checks) | 1082–1124 | test classes :343–781 |
| Negative vectors table (exact must-REJECT values) | 1126–1155 | :128–169 |
| Filled §7 identity document | 1157–1176 | `_vector_document` :222–260 |
| Filled §5 capability document | 1178–1191 | capability tests :1212–1239 |

Key byte-exact values (copy without re-deriving):
- `instance_id = c80a7982-8a94-479d-ae7f-4d11c188a898` (SYNTHETIC)
- `instance_pubkey_b64 = tURmL1sGbqGQN9LBC9Iq8q45q4lrKTSchSt1AfGrT34=`,
  `instance_key_id = 7be65783475b3819`
- `app_pubkey_b64 = QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAU=`,
  `app_key_id = 001115f622565cc8`
- `tls_spki_hash_hex = 7759729213f4924bfb46a69e414e45633c13ec8a951e6761a6885591d3d1def4`
- `ext_hash = 44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a` (sha256 of `{}`)
- `attestation_hash = e7d19de0723bbcf7e880927bd9f0beae9487a8975d49b75a4e98bd2b0d228efe`
- Canonical strings verbatim at spec:1062-1065; signatures at spec:1068-1071;
  the negative-vector exact values (rogue anchor `mYXcNBZAm+daCAVHyBdi1xOsIly5udePrUygHWsxNm8=`
  + its sig, wrong-nonce proof sig, tampered sig, wrong-key sigs, lenient
  pubkey `QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAV=`, malformed ts
  `2026-12-28 00:00:00Z`, malformed port `07401`, uppercase nonce, wrong
  key_id `001115f622565cc8`, wrong Host `attacker.example:7401`, wrong
  Origin `https://attacker.example`, small-order pubkey
  `0100000000000000000000000000000000000000000000000000000000000000`,
  impostor TLS SPKI `f03ecaca980842e26490fe63e223b58d4df2d56c789d400650c30a168b16f6b7`)
  at spec:1128-1155 and `tests/test_satellite_vectors.py:128-169`.
- Vector-filled request (spec:1078):
  `https://127.0.0.1:7401/mg-satellite/identity?nonce=d782f50dba7795488d1c646bcd906c9016a28b0bd7b2a88d&key_id=7be65783475b3819`
- Vector-filled authorization header (spec:1079): `Authorization: MG-Satellite {"proto":"mg-satellite-capability-1","instance_id":"c80a7982-8a94-479d-ae7f-4d11c188a898","participant":"billy","scopes":"read,outbox","issued_at":"2026-12-28T00:00:00Z","expires_at":"2027-03-28T00:00:00Z","ext":"{}","instance_pubkey":"tURmL1sGbqGQN9LBC9Iq8q45q4lrKTSchSt1AfGrT34=","sig":"eVXFu8Rla/+OFLNUmD3qq7/SHOBmilyVo70cVj1ZOaOopBBhfQ8hqIKupsQT/a4QPcgoz+K9UoAke83XVIQDCQ=="}`

Ed25519 encoding conventions in the vectors: pubkeys/signatures are RAW
32/64-byte values in STANDARD base64 WITH padding (44/88 chars) — not PEM,
not base64url, not hex. Seeds are hex scalars; Ed25519 is deterministic
so `Ed25519PrivateKey.from_private_bytes(bytes.fromhex(seed))` regenerates
(`tests/test_satellite_vectors.py:179-181`); Kotlin equivalent: decode the
32-byte raw pubkey directly (`java.security.Security`/Conscrypt or
BouncyCastle `Ed25519PublicKeyParameters(bytes, 0)`). The P-256 TLS seed
uses the documented rejection-free reduction
`scalar = int(sha256(tls_seed_hex), big-endian) mod n` (spec:1046;
`tests/test_satellite_vectors.py:198-204`). Signature verification rule:
implementations MUST state RFC 8032 strict vs ZIP-215 and MUST reject
non-canonical SIGNATURES; PWA-side strict point validation is
best-effort — the normative small-order closure is CORE-side at mint
(spec:634-651).

## H. Spec ↔ as-built divergences and ambiguities

Phase-1 ratified-by-diff deviations (recorded here as facts; each already
landed and tested — listed so the device author knows the as-built truth):

1. **Re-attestation / leaf-re-issue lane MISSING core-side.** Spec §4
   (spec:315-328) and §11 (spec:963-968) vs. zero code (grep empty,
   2026-12-29) and Phase-1 out-of-scope
   (`notes/offline-first-review/phase2/phase1-core-impl-spec.md:313-319`).
   Two readings: (a) Phase 2 builds the device against a lane that does
   not exist yet (blocks re-attest + leaf renewal tests); (b) the device
   ships without re-attestation, relying on 1825 d leaves + A8. 
   RECOMMENDED: (a) scoped as a small core delta (provider-update
   endpoint re-running `_verify_satellite_payload` + `mint_attestation_document`
   + `mint_satellite_leaf`), designed NOW so the device's renewal client
   has a contract; otherwise (b) with renewal deferred. OPERATOR CALL.
2. **`tls_leaf_pem` rides ALONE — no CA chain.** Claim response serves
   only the leaf (`api/enrollments.py:1189`); the device needs the CA
   cert via the installed-user-CA channel (spec:130-133). Not a
   divergence, an integration fact: do NOT expect a chain field.
3. **Provider-row `type`/`attestation_id` ride the config-JSON lane** (no
   `type` column in the providers DDL; system-repo schema deliberately
   untouched) — `api/enrollments.py:963-975`, echo at
   `api/provider_registry.py:263-270`. Consequence for the device: the
   provider row it may inspect via `GET /api/v1/providers/<name>` shows
   `type` inside `config`.
4. **`type: app` intake is UNGATED.** The Literal admits `app`
   (`api/schemas/enrollment.py:69`), but intake gates only
   `type == "satellite"` (`api/enrollments.py:450-461`) — a `type: app`
   enrollment enrolls like a plain provider_node with no satellite
   material. Consistent with the spec's vocabulary (spec:259-260) but the
   spec never says what `app` does; treat as reserved-for-future.
5. **Claim response keys are ADDITIVE.** The provider_node claim dict
   stays byte-identical to the landed Android provider app's contract;
   satellite keys (`attestation`, `tls_leaf_pem`, `attestation_id`) are
   appended only when `type: satellite`
   (`api/enrollments.py:1176-1190`). Device parsing must tolerate both.
6. **Leaf not-before BACKDATED 1 h** (`api/instance_identity.py:735`) —
   spec silent on backdating; the spec's A8 horizon list only notes leaf
   hard-expiry. Device clock skew at first connect is tolerated ±1 h by
   construction.
7. **Capability `participant` grammar vs repo app slugs.** The mint
   enforces `^[a-z][a-z0-9-]*$` and explicitly notes "this repo's /apps
   slugs may also carry underscores, which the v1 capability vocabulary
   does not admit" (`api/instance_identity.py:572-584`) → an
   `/apps/<slug_with_underscore>/` page gets 400
   `capability_participant_grammar` at mint. Device/PWA implication:
   participant == slug, underscores break minting — the app platform's
   slugs must avoid underscores for satellite-served apps.
8. **Device-side attestation verification at claim is UNSPECIFIED.** Spec
   §4 says only "stores the attestation"; §2's TOFU rejection and §5 step
   2's anchor (instance pubkey "from its attestation") leave two readings:
   (a) store blindly (the lane was pin-grade TLS + API-key authenticated,
   so the core sent it); (b) verify the attestation signature at claim
   against the instance pubkey pinned from `/-/identity` during the
   enrollment session, then store. RECOMMENDED: (b) — it costs one
   signature check, gives the device a verified copy, and makes the §5
   anchor self-consistent (the device then KNOWS its held instance pubkey
   is instance-signed). The `/-/identity` pin: `pubkey` field + nonce
   proof over TLS with CA-chain validation; `key_id` =
   `sha256(raw pubkey)[:16]` (16 lowercase hex).
9. **`/-/identity` carries NO §7 gate order** — by design and recorded in
   code (`api/middleware/platform.py:748-752`): §7's Host → Origin →
   key_id → nonce order is the SATELLITE's listener only; the core keeps
   the platform Host allowlist. Do not port the gate order onto the core
   endpoint in the Android client, and do not expect it there.
10. **No-expiry API key is the standing mint for ALL enrolled keys**
    (`expires_at = NULL` literal for every enrollment mint,
    `api/enrollments.py:935-957`) — the satellite class did not need a
    special case; RFC-001/RFC-018 amendment text scopes the RULE to
    satellites (`plan/rfc_001_security_operations_v5.md:19-27`;
    `plan/rfc_018_app_enrollment_v1.md:112-127`).
11. **Drain-lane capability vocabulary mismatch (potential).** The core
    drain route's app-key lane expects the `app_drain` restricted-key
    class (`api/semantic.py:241-251`), but a satellite (provider_node)
    can only enroll `provider_push|artifact_write`
    (`api/enrollments.py:84`). The landed Android provider app drains via
    its provider-push lane; if the satellite's outbox drain is specified
    to ride `POST /mg/drain`, either the vocabulary or the route gate
    needs a core tweak. UNRESOLVED — the Phase-2 data-API design pass
    must pick the lane and reconcile.
12. **Intake rate limit is per-INSTANCE behind the tunnel** (documented,
    `api/enrollments.py:150-156`) — a device retrying enrollment shares
    the 20/h budget with every other client. Device UX: treat 429
    `rate_limited` as backoff-worthy, not fatal.
13. **Spec-ambiguous: which `wants.capabilities` a satellite requests.**
    Spec never pins it; the vector test uses `["provider_push"]`
    (`tests/test_satellite_vectors.py:807`). RECOMMENDED:
    `provider_push` (the satellite is a push-transport provider node —
    spec:452-456's own words in the `satellite_target_class` error);
    add `artifact_write` only if the satellite writes Artifacts directly.

## I. Platform risks (§13) and open questions (§14) touching the Android app

§13 (non-normative; spec:1193-1220):
- **Android 17 loopback**: "Vivo's developer notes from the beta period
  say both apps must declare `USE_LOOPBACK_INTERFACE`; Google's current
  page blocks only cross-profile traffic — unresolved for targetSdk 37.
  TEST before raising targetSdk" (spec:1198-1201). Status OPEN (Phase-0
  was on Android 15).
- **Android 17 LAN**: "targeting SDK 37 adds a runtime permission for LAN
  drain" (spec:1202-1203). OPEN.
- **Singapore sideload developer verification** (began 2025-09-30;
  hobbyist tier ≈20 devices; ADB installs remain) — watch item for the
  sideload-only platform (spec:1204-1206; RFC-018 §12).
- **Phase-0 phone test**: gate for RATIFICATION — EXECUTED 2026-12-28,
  ALL PASS: (a) Chrome accepts the user-CA leaf on 127.0.0.1, (b)
  KeyStore-backed TLS serving (P-256, `setKeyEntry` cert replacement,
  specialUse FGS listener — "the full §4 mint lane works on-device"),
  (c) SW fetch after a foreground LNA grant, (d) frozen-vs-killed matrix
  (P1–P5 ALL LIVE incl. 5-minute screen-off soak; "the freezer never
  bit"); nameConstraints RESOLVED NEGATIVE (spec:1207-1220, 1381-1388).
  Results: `notes/offline-first-review/phase2/phase0-spike/results.md`.
- **The spike CA is THROWAWAY** — "its private key is committed on this
  branch as lane evidence and must NEVER be installed on any device (with
  Chrome ignoring name constraints, an installed copy could vouch for
  arbitrary hostnames)" (spec:1389-1394). Custody note only; the key is
  lane evidence, not a secret lane to reuse.

§14 items that bind the device (spec:1222-1273):
1. Rotation certificate (old instance key signs new) — OPEN, design-pass
   question; until then a rotated-while-offline satellite is unrecognized
   until BOTH re-pin and re-attest complete (spec:685-691).
2. Per-app attestation scoping — OPEN (v1: role only).
3. Android key attestation as optional registration hardening — OPEN;
   if adopted: gate on `attestationSecurityLevel ∈ {TrustedEnvironment,
   StrongBox}` (StrongBox = P-256 only) + `attestationApplicationId`
   matching (spec:1235-1244). NOT required v1.
4. `provisional(2026-12-28):` default port 7401 + port-persistence rules;
   auto-fallback within 7401–7409 UNDECIDED (spec:1245-1249).
5. Clock-skew policy for the DEGRADED indicator display — OPEN (spec:1250-1252).
6. `provisional(2026-12-28):` attestation 90 d + ≤30 d re-attest cadence;
   client timeout 5 s default (spec:1253-1256).
7. Desktop satellites — future (spec:1257-1259).
8. Native-client profile — v1 EXCLUDES native apps (spec:1260-1263;
   non-goals spec:92-98).
9. `provisional(2026-12-28):` capability 7 d + DEGRADED-STALE display
   threshold (spec:1264-1267).
10. **Operator approval of the no-expiry satellite API-key profile** —
    RFC-018 amendment point requiring operator sign-off (spec:1268-1273;
    `plan/rfc_018_app_enrollment_v1.md:79-86` marks the whole amendment
    block "FLAGGED FOR OPERATOR LOOKOVER").

Provisional markers pending the operator's Sunday reconciliation: port
7401, capability 7 d, attestation 90 d (+ ≤30 d cadence), 5 s client
timeout — all tagged `provisional(2026-12-28)` in spec text (spec:321-323,
387-388, 445-447, 551-553, 1253-1256, 1264-1267).

## J. Phase-2 deliverable list implied by the spec

Phase 2 — the Android satellite app (governing section):
1. Keystore key generation: Ed25519 app identity key (API 35+, never
   StrongBox, non-exportable) + EC P-256 TLS key in a SEPARATE keystore
   entry (§3).
2. CSR builder: P-256, EMPTY subject, no requested SANs (§4).
3. Enrollment client: `POST /auth/enrollments` with `type: satellite` +
   the 5-field payload; poll `GET /auth/enrollments/<id>`; claim
   `POST /auth/enrollments/<id>/claim`; persist api_key/key_id/
   attestation/attestation_id/tls_leaf_pem (§4; RFC-018 §6).
4. Instance-pin acquisition on first core contact: `/-/health` +
   `/-/identity` with nonce proof, verified against the CA-chain TLS lane
   (parent spec §4/§7; §H8 recommended reading).
5. Cert lifecycle: swap the keystore entry's placeholder cert for the CA
   leaf via `KeyStore.setKeyEntry`; TLS 1.2/1.3 only (§11).
6. TLS listener: `127.0.0.1:7401` (provisional), loopback-only bind,
   Conscrypt/JCA serving from the keystore entry (§3/§6/§11).
7. Identity endpoint + wire gates in the normative order Host → Origin →
   key_id → nonce; 404/400 semantics incl. the 400-never-before-404 rule
   (§7).
8. Proof signing: `mg-satellite-proof-v2` over client nonce + own
   instance_id + OWN BOUND SOCKET's port + attestation_hash + ext_hash
   (§3/§7/§8).
9. Response hygiene: `Content-Type: application/json`, `Cache-Control:
   no-store` on every 200, CORS + `Vary: Origin` on 200/400/404,
   OPTIONS preflight with `Authorization` allowed (§7).
10. Capability verification (`Authorization: MG-Satellite …`): the 5
    normative steps, DEGRADED-not-lockout on lapse, participant stamping
    into outbox entries (§5).
11. Data API + cache + outbox + drain to core under the satellite's own
    no-expiry API key (access gate per §5; the API SURFACE itself is the
    design pass's scope — §5 boundary).
12. Drain-state endpoint (capability-gated, `read` scope) + the
    DEGRADED-STALE inputs (§5 O11; path/shape to be defined in the
    Phase-2 spec — §E).
13. Lifecycle: `specialUse` foreground service + persistent notification;
    EADDRINUSE surfaced in UI; one satellite per device (§11/§6).
14. Origin allowlist source for the listener (instance's app origins —
    tunnel + LAN names): config surface to be defined (Phase-1 explicitly
    deferred "Origin allowlist serving config",
    `notes/offline-first-review/phase2/phase1-core-impl-spec.md:313-319`).
15. Re-attestation/leaf-renewal client — BLOCKED on the core-side lane
    (§A6/§H1).
16. App-assisted handoff: pass `#sat-port=<port>` fragment when launching
    a PWA (§6); optional own-name mDNS advertisement (direction note).

Phase 3 — PWA client lib (NOT Phase 2): the §7 verification steps 1–5 +
taxonomy/NOTICE/ALARM display, per-origin IndexedDB pins + capabilities +
outbox (normative IndexedDB, §11), candidate order + fragment handling,
LNA `loopback-network` grant-first pattern, client fetch profile
(`credentials: "omit"`, `redirect: "error"`, `cache: "no-store"`, 5 s
timeout), CSP `connect-src https://127.0.0.1:*` amendment, capability
re-mint on core contact.

Phase 4 — on-phone E2E: real-device flows (registration → listener → PWA
recognition → capability data path → drain → DEGRADED-STALE), against the
Phase-0 spike's proven mechanics.

Phase 5 — ratification (§13 gates PASSED; the spec remains
FINAL-FOR-RATIFICATION pending formal ratification, spec:4-5).

## Facts I could not establish

1. **The live instance's app-origin list** (the Origin allowlist the
   satellite listener must enforce): no serving config exists yet
   (Phase-1 deferred "Origin allowlist serving config"); the platform
   config's `platform_hostnames` (`api/config.py:308`) holds the tunnel
   names, but the authoritative allowlist source for Phase 2 is
   UNDECIDED. Tried: `api/config.py`, spec §7/§11, phase-1 records.
2. **The exact core drain contract for a provider_node satellite**
   (whether `POST /mg/drain` accepts the satellite's provider-scoped key,
   or the satellite must use its provider push lane for outbox
   drain) — §H11. Tried: `api/semantic.py:234-265`, capability
   vocabularies, RFC-018; the landed Android provider app's push lane is
   the precedent but the outbox-drain wiring for the satellite is not
   specified anywhere I could find.
3. **Whether the operator has ratified the no-expiry satellite key
   profile** — the RFC-018 amendment block is marked "FLAGGED FOR
   OPERATOR LOOKOVER" (`plan/rfc_018_app_enrollment_v1.md:79-86`) and
   §14.10 is open. The CODE already mints no-expiry for all enrolled
   keys, so the as-built behavior is settled even if the paper ruling
   is not.
4. **Whether any RFC-018/RFC-004/RFC-001 amendment text landed on
   `main` vs only on the design branch** — I read the working tree at
   `/home/kureshii/memogarden/plan/` (amendments PRESENT in all three
   files, dated 2026-12-28) without checking each repo's branch state;
   treat the plan-tree copies as the working truth.
5. **The Phase-0 spike's live numbers** (latencies, soak details): the
   results file exists
   (`notes/offline-first-review/phase2/phase0-spike/results.md`) but I
   did not read it — its §13-relevant outcomes are already folded into
   the spec change log (spec:1381-1388), which is what I anchored.
