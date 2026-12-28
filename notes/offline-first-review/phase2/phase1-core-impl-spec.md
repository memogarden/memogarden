# Phase 1 (Core side) — implementation spec

**Status:** pinned spec for the satellite-handshake Phase-1 build (api repo
code + plan-doc amendments). Written 2026-12-28 from recon verified
against `main` (api `562bc6c`) and the design branch `agent/offline-first-phase2/design-threads`
(`3412c41`). Every semantic point traces to a committed artifact listed
in §0; code anchors are recon claims the implementer must re-verify
before editing (file:line given).
**Worktrees:** api code → `~/.wt/api-satellite-core` (branch
`feat/satellite-core`, REGISTERED — do not deregister); plan docs →
`~/.wt/offline-first-phase2` (branch `agent/offline-first-phase2/design-threads`,
REGISTERED). The parent reviews and pushes; implementers commit locally
but DO NOT push.

## 0. Committed artifacts of record (the semantic source of truth)

1. `plan/satellite_handshake_specification_v0_3.md` @ `3412c41` — WIRE
   TRUTH. §3 (encodings, canonical strings, ext policy), §4 (mint lane,
   CA policy), §5 (capability), §12 (LOCKED test vectors — canonical
   strings, signatures, seeds, negative vectors). Implementers MUST
   reproduce §12's canonical strings byte-for-byte.
2. `plan/server_identity_handshake_specification_v0_1.md` — §3 (instance
   identity keypair: Ed25519, minted at install, custody
   `~/.config/memogarden/identity/` dir 0700 keys 0600, key_id = first
   16 hex of sha256(raw pubkey), HACM-deviation file custody applies);
   §4 (`/-/identity` document: unauthenticated reserved path,
   `Cache-Control: no-store`, proof = Ed25519 sig over the exact ASCII
   string `"<nonce-hex>:<instance_id>"`).
3. `plan/rfc_018_app_enrollment_v1.md` — §6 flow, R3 (line 103), §18
   OQ#1; existing amendment convention: top blockquotes
   `> **Amendment (date, source).**` (a 2026-12-28 Thread-A block
   already exists).
4. `plan/rfc_004_package_deployment_v2.md` §12.2 (registration schema,
   lines ~866–876 — no `type` field today; amendment convention: top
   blockquote + Revision History row).
5. `plan/rfc_001_security_operations_v5.md` line 248 (30-day
   auto-rotation default — NOT applied to satellite keys).
6. Host CA facts: `~/sysinfo/SECURITY-INVENTORY.md` line 471 + incident
   `2026-12-26-offline-first-phase1-cutover.md` — internal CA at
   `~/.config/memogarden/tls/` (ECDSA P-256, 3650 d, name-constrained
   incl. `IP:127.0.0.0/255.0.0.0`; openssl dotted-netmask syntax;
   `ca.key`/`ca.crt` 0600; leaf precedent 1825 d). The satellite's
   loopback leaves chain to THIS CA.

## 1. Deliverables (api repo — Subagent C)

All in `~/.wt/api-satellite-core`. NO system-repo changes. NO deletions
of existing files/lines beyond what an edit strictly requires.

### D1 — instance identity keypair (new module `api/instance_identity.py`)

- Ed25519 keypair minted lazily at first use (startup call in
  `create_app` is acceptable), persisted PEM 0600 under
  `settings.identity_dir` (new config; default
  `~/.config/memogarden/identity/`, dir created 0700). File-name
  convention of your choice, documented in the module docstring.
- Test convention: when `settings.database_path == ":memory:"` (the
  conftest default, `tests/conftest.py:31-52`), keep the key IN-MEMORY
  (per-process ephemeral, no disk write) — mirrors `get_instance_id()`
  (`api/middleware/platform.py:407`).
- Accessor returns the `cryptography` key object + `pubkey_b64`
  (44-char padded standard base64 of raw 32 bytes) + `key_id` (first 16
  hex of sha256(raw pubkey)). Validate the minted pubkey with the
  small-order/canonical check (D2) as hygiene.
- Module also owns the canonical-string builders (mint v2, attestation
  v2, proof v2, capability v1 — EXACT forms per satellite spec §3),
  the strict `YYYY-MM-DDTHH:MM:SSZ` UTC formatter (truncate, never
  offset), and `ext_hash` = lowercase hex sha256 of the ext STRING
  value bytes.

### D2 — mint-side pubkey hygiene (same module)

- `validate_ed25519_pubkey(raw32)`: canonical encoding + NOT
  small-order. Small-order test = real group arithmetic: decode the
  point, compute `[8]P`, reject if identity. Pure-python RFC 8032
  reference arithmetic (~60 lines, standard public-domain
  implementation) in a helper module — `cryptography` 51.0.1 exposes no
  point ops and leniently ACCEPTS small-order keys (satellite spec §7
  O13 note; §12 vector `neg/mint-small-order` pins the identity
  encoding `01` followed by 31 zero bytes as MUST-REJECT).
- Apply at: satellite registration intake (app_pubkey), and as hygiene
  on the minted instance key.

### D3 — provider manifest `type` field

- `api/schemas/provider.py` `RegisterProviderRequest` (recon :13): add
  `type: Literal["server","satellite","app"] = "server"` (default
  server = backward compat). Echo `type` in `_row_to_manifest`
  (`api/provider_registry.py`, recon :244).
- Enrollment-side: the satellite declares `type` inside its enrollment
  manifest (`api/schemas/enrollment.py` — follow the `target_class`
  Literal precedent, recon :63). `type: satellite` REQUIRES
  `target_class == "provider_node"` (a satellite is a push-transport
  provider node); mismatch → intake rejection.
- Provider-row storage of `type` + attestation metadata: follow the
  repo's existing convention (verify the `providers` DDL + whether a
  `type` column or the config-JSON lane fits; attestation_id is a
  reference — `config` JSON is acceptable per RFC-004 §12.2
  references-not-secrets). Record `attestation_id` on the row (audit =
  the provider row, satellite spec §4 A7).

### D4 — satellite registration payload verification (intake)

In `api/enrollments.py` `create_enrollment` (recon :272): when
manifest type is `satellite`, the request payload additionally carries
`app_pubkey`, `mint_sig`, `ext` (string), `tls_spki_hash`, `csr_pem`.
Verify BEFORE storing anything as mintable (fail closed → system
`ValidationError` → 400):

1. Grammar gates first (satellite spec §3 wire rules): strict base64
   (decode → re-encode → compare) on pubkey/sig; 44/88-char forms;
   `tls_spki_hash` lowercase hex sha256; `ext` parses as a JSON object
   string, ext verifier policy per §3 (unknown non-critical keys
   ignored; any critical-listed key → reject — a v1 verifier
   understands no ext keys).
2. Small-order/canonical check on `app_pubkey` (D2).
3. Mint self-sig: strict Ed25519 verify of `mint_sig` over the REBUILT
   mint-string v2
   `mg-satellite-mint-v2:<instance_id>:<app_pubkey_b64>:<tls_spki_hash>:<ext_hash>`
   with `instance_id` = this instance's id (the anti-replay binding,
   §4) — verify under `app_pubkey` (§12 `neg/mint-wrong-key` = a third
   key's self-sig must fail closed).
4. CSR: parse PEM PKCS#10 via `cryptography.x509`; verify the CSR
   self-signature (signature over `tbs_certrequest_bytes` under the
   CSR's own public key); compute sha256 of the CSR SPKI DER and
   require equality with the mint string's `tls_spki_hash` (§12
   `neg/csr-wrong-key`, `neg/csr-badsig`). Subject and requested
   extensions are IGNORED, never honored (core sets everything itself,
   §4) — do not reject on their content.
5. Store the validated material with the enrollment row (the repo's
   JSON-payload column convention) so approval can mint without
   re-verification.

Non-satellite enrollments are UNCHANGED (default path).

### D5 — approval mint (attestation + TLS leaf)

In `approve_enrollment` → `_mint_approval` (recon :607), when the
enrollment is `type: satellite`:

- **Attestation**: canonical string v2
  `mg-satellite-attestation-v2:<instance_id>:satellite:<app_pubkey_b64>:<issued_at>:<expires_at>:<ext_hash>`,
  Ed25519-signed by the INSTANCE key (D1); timestamps strict-form;
  `ext = "{}"`; validity = `settings.attestation_validity_days`
  (default 90 — `provisional(2026-12-28)` per §4). `attestation_id` =
  first 16 hex of sha256(attestation canonical string); record it on
  the provider row (D3). Persist the attestation document (fields per
  §7 response doc's attestation object) with the enrollment row so the
  claim response can serve it.
- **TLS leaf**: sign the CSR's public key with the internal CA — load
  `ca.key`/`ca.crt` from `settings.tls_dir` (new config; default
  `~/.config/memogarden/tls/`) via `cryptography`. Leaf properties
  (§4 + host leaf precedent): subject NON-IDENTIFYING (`CN=MemoGarden
  Satellite`, no org/device name), opaque serial
  (`x509.random_serial_number()`), validity
  `settings.satellite_leaf_validity_days` (default 1825),
  basicConstraints CA:false critical, keyUsage digitalSignature
  critical, extendedKeyUsage serverAuth, SAN = `IP:127.0.0.1` ONLY —
  hard-coded; the minting helper takes NO SAN parameter at all
  (structural issuance-side refusal: loopback leaves cannot be minted
  outside the satellite approval path, and CSR-requested SANs are
  ignored, never honored — §4 CA policy as amended by Phase-0 P-nc).
  SKI from the CSR pubkey, AKI from the CA cert. Persist the leaf PEM
  alongside the attestation for the claim response.
- **API key NO-EXPIRY**: already the standing behavior (recon:
  `expires_at = NULL` literal, `api/enrollments.py:783`) — do NOT
  change the mint; the amendment text (Subagent D) codifies it for the
  satellite class.
- CA key material absent → approval of a satellite enrollment fails
  with a typed error (fail closed); non-satellite approvals never
  touch the CA.

### D6 — capability mint verb

- New route `POST /mg/satellite-capability`, modeled on the drain
  handler's dual-lane pattern (`api/handlers/drain.py`; session lane
  `_authorize_session` recon :906-960). v1 lane: BFF session ONLY —
  bind the participant slug from the host-checked Referer
  `/apps/<slug>/` path (copy the `_bind_session_creator` pattern,
  `api/notification_lanes.py:83-120`, incl. the same-origin Referer
  host check); fail closed (`ValidationError`/`PermissionDenied`) when
  no allowlisted-origin session + slug binding. JWT/app-key lanes are
  OUT of scope v1 (§5: the mint rides pin acquisition through the
  verified core lane).
- Mint: canonical string v1
  `mg-satellite-capability-v1:<instance_id>:<participant>:<scopes>:<issued_at>:<expires_at>:<ext_hash>`
  signed by the instance key; `scopes = "read,outbox"` (v1 fixed
  vocabulary, §5); validity `settings.capability_validity_days`
  (default 7 — `provisional(2026-12-28)`); `ext = "{}"`.
- Response: the capability DOCUMENT per §5's shape (`proto`
  `mg-satellite-capability-1`, instance_id, participant, scopes,
  issued_at, expires_at, ext, instance_pubkey, sig) + `Cache-Control:
  no-store`. Re-minted fresh on every call (no server-side cache).

### D7 — `/-/identity` endpoint (parent spec §4)

- `GET /-/identity` (same listener family as `/-/health` — see
  `instance_health` recon :658-712 for conventions), unauthenticated,
  `Cache-Control: no-store`.
- Document: `instance_id` (existing `get_instance_id()`), `pubkey`,
  `key_id` (D1), `tls_ca_fingerprint` + `tls_leaf_fingerprint`
  (lowercase hex sha256 of the DER certs from `settings.tls_dir` when
  present; else `null` — deviation to note in the module docstring),
  `api_version` (reuse whatever `/-/health` serves), `identity_mode`
  (existing setting), and — when `?nonce=<hex>` is present and
  grammar-valid (32–128 lowercase hex, uppercase rejected without
  normalization, §3 nonce rule) — a `proof` object
  `{nonce, sig}` with the Ed25519 signature over the exact ASCII
  `"<nonce-hex>:<instance_id>"`. Malformed nonce → 400; absent nonce →
  document without proof (the parent spec's discovery shape).

### D8 — §12 vector tests (port to `tests/test_satellite_vectors.py`)

- Regenerate EVERYTHING from the published seeds (§12: instance/app/
  impostor/rogue/tls seeds + nonces) with `cryptography` 51.0.1 —
  deterministic Ed25519 + the documented P-256 scalar reduction
  (`int(sha256(tls_seed_hex), 'big') mod n`) — then assert
  BYTE-EXACT match against §12's locked canonical strings AND
  signatures (mint_sig, attestation_sig, proof_sig, capability_sig,
  key_ids, spki hash, ext_hash, attestation_hash). This is the
  generation side; the verification side asserts the sigs VERIFY.
- Port the machine-checked flows at their expected steps (positives:
  mint-selfsig, csr-selfsig+SPKI binding, attestation, proof,
  capability, degraded/lapsed-accepted, ext-noncritical,
  mint-key-hygiene; negatives: rogue-anchor (rejected at step 2 —
  naive self-anchored acceptance demonstrated then rejected),
  wrong-instance-id (step 4), wrong proto/role, malformed
  timestamp/port, ext-critical, wrong-nonce, tampered-field,
  tampered-sig, wrong-key, missing-proof, lenient-base64, relay-port,
  mint-wrong-key, csr-wrong-key, csr-badsig, mint-small-order,
  capability-wrong-scope, capability-wrong-key).
- Endpoint-level tests: registration intake rejections (grammar,
  small-order, mint-wrong-key, CSR negatives), approval mint happy
  path (in-test throwaway CA + instance key via the test identity
  lane), claim response carries attestation + leaf, capability mint
  session lane (Referer binding; fail-closed without it),
  /-/identity (nonce proof verifies; malformed nonce 400; no-store).

### D9 — dependency + config

- `memogarden-api/pyproject.toml`: declare `cryptography` directly
  (env already resolves 51.0.1 transitively via pyjwt[crypto]) —
  `poetry lock` in the worktree after the edit.
- `api/config.py` `APISettings`: `identity_dir`, `tls_dir`,
  `attestation_validity_days` (90), `capability_validity_days` (7),
  `satellite_leaf_validity_days` (1825) — follow the existing
  env-over-TOML plain-class pattern (recon :216-226).

## 2. Deliverables (plan docs — Subagent D, design worktree)

Amendment texts land in `~/.wt/offline-first-phase2` on the design
branch. Follow each doc's EXISTING amendment convention (top
blockquote `> **Amendment (date, source).**`):

1. **RFC-004** (`plan/rfc_004_package_deployment_v2.md`): amendment
   (2026-12-28, satellite handshake spec v0.3) — §12.2 manifest gains
   `type: server | satellite | app` (default `server`; a
   `type: satellite` registration gates attestation + TLS-leaf
   minting per satellite spec §4). Revision History row.
2. **RFC-018** (`plan/rfc_018_app_enrollment_v1.md`): amendment block
   alongside the Thread-A block — satellite registration profile:
   (a) §6 step-1 payload for `type: satellite` = manifest + app_pubkey
   + mint-v2 Ed25519 self-sig + P-256 CSR; verify-before-sign (mint
   self-sig + CSR self-sig + SPKI binding) fails closed; small-order/
   non-canonical pubkey rejection at mint; (b) approval mints the
   attestation (instance-key-signed, `mg-satellite-attestation-v2`,
   90 d provisional) + TLS leaf (internal CA, IP SAN 127.0.0.1 only,
   CSR-requested SANs ignored, non-identifying subject, 1825 d leaf
   precedent; ISSUANCE-SIDE refusal is the CA's real boundary — Chrome
   does not enforce nameConstraints, Phase-0 P-nc resolved negative);
   (c) the satellite API key carries NO EXPIRY (resolves §18 OQ#1 for
   the satellite class; R3 permits carrying none; RFC-001's 30-day
   default NOT applied; revocation remains the compromise story);
   (d) re-attestation rides the provider-update path (same pubkey,
   fresh self-sig); rotation = new registration (§18's one-tap-replace
   applies); (e) protocol spec of record =
   `plan/satellite_handshake_specification_v0_3.md`. Mark the block
   **flagged for operator lookover** (the no-expiry profile is §14.10's
   operator-approval detail; the capability §5 already carries the
   lookover flag in the spec).
3. **RFC-001** (`plan/rfc_001_security_operations_v5.md`): one-paragraph
   note amendment — satellite-class enrolled keys are minted with no
   expiry (satellite spec §4 / RFC-018 amendment); the
   default-for-all-keys question stays RFC-001's, unchanged.

## 3. Constraints (bind BOTH subagents)

- **NO DELETIONS**: do not delete files, directories, test functions,
  or blocks of existing code. Edits are additive or surgical
  replacements. If something looks dead, leave it and note it in the
  report.
- **Shell discipline** (no hooks cover subagent Bash): kill/pkill run
  ALONE in their own invocation, by explicit pid; recursive deletes use
  ABSOLUTE literal paths — but per the deletion ban above, do not
  delete anything. Do not run git push. Do not touch repos outside your
  assigned worktree. Do not run `git worktree remove`, `rm -rf`, or any
  cleanup of paths.
- **Repo boundaries**: Subagent C commits ONLY in
  `~/.wt/api-satellite-core` (branch `feat/satellite-core`);
  Subagent D commits ONLY in `~/.wt/offline-first-phase2` (design
  branch). Commit message style: the repo's conventional style (see
  recent `git log` in each repo).
- **Style**: match surrounding code (comment density, naming,
  raw-SQL-only db access, typed exceptions from `system.exceptions`).
  Tests follow the interface-testing conventions of
  `tests/test_enrollment_flow.py`.
- **Verification gate** (Subagent C): `./run_tests.sh` green from the
  worktree (it wires the primary venv + PYTHONPATH itself). Report the
  summary tail. Do not weaken or skip existing tests; if an existing
  test conflicts with this spec, STOP and report the conflict instead
  of changing it.

## 4. Out of scope (later phases — do NOT build)

Satellite app (Phase 2), PWA client lib + CSP/CORS client amendments
(Phase 3), on-phone E2E (Phase 4), ratification (Phase 5); handshake
endpoint serving on the satellite; drain-state endpoint; Origin
allowlist serving config; RFC-021 minting.
