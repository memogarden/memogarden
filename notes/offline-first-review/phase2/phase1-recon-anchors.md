# Phase 1 recon anchors (verified 2026-12-28, api `562bc6c` / system `d9f3577`)

Claims from recon subagents, re-verify before relying on any single
line. Persisted per the fan-out durability rule so a takeover session
reconstructs without re-running recon.

## Enrollment flow (api repo)

- Platform surface: `api/platform_enrollments.py` — blueprint
  `platform_enrollments_bp` :45-47 (`/auth/enrollments`); enroll :55,
  claim :98, list :125, approve :140, reject :173; review verbs gated
  via `_authenticate_jwt()` (Bearer JWT or BFF cookie + CSRF).
- Legacy break-glass: `api/v1/enrollments.py` — blueprint :36
  (`/api/v1/enrollments`); same verbs; both blueprints registered in
  `api/main.py` `_register_blueprints` :439-441 / :450-452.
- Service: `api/enrollments.py` — `create_enrollment` :272 (enrollment
  id + claim_token via `secret.generate_uuid/generate_token` :361-364;
  TTLs `settings.enrollment_pending_ttl_minutes` :365; INSERT in
  `core.write_txn()` :367-395; `target_class` in `requested` JSON
  :379-388); `approve_enrollment` :460 → `_mint_approval` :607 (inside
  caller's write_txn); class checks :646-690 (`CLIENT_APP_CAPABILITIES`
  :88, `ENROLLABLE_CAPABILITIES` :82); `resolve_scope_ref` :694-706;
  `_resolve_or_mint_app_agent` :569 (client_app Agent mint :588-604);
  KEY MINT :744-800 (`expires_at = NULL` literal in SQL :783 — enrolled
  keys ALREADY no-expiry); provider row mint :805-818
  (`transport='push'`); re-enrollment revokes old keys :721-738;
  `claim_enrollment` :903 (token hash, key shown exactly once, key
  recompute :987); startup sweep `expire_stale_enrollments` :1025
  (wired `main.py` :172).

## Key primitives

- `memogarden-utils/utils/secret.py` — `generate_api_key` :66
  (api#113 embedded-id `mg_sk_agent_<keyid-hex>_<random>`); ONLY module
  importing secrets/uuid.
- `api/middleware/api_keys.py` — `create_api_key` :136 (optional
  `data.expires_at`; schema `api/middleware/schemas/auth.py:172`; ISO
  conversion :186-191); `verify_api_key_and_get_user` :380 (expiry
  check :433-434/:458); `grant_scope_to_key` :922. NO API-key rotation
  cron exists anywhere (30-day default in RFC-001 is JWT/token-side:
  `settings.jwt_expiry_days = 30` at `api/config.py` :213-215).

## Provider manifest

- Schema: `api/schemas/provider.py` — `RegisterProviderRequest` :13
  (name pattern :25; transport discriminator `_transport_shape` :41);
  no `type` field.
- Registry: `api/provider_registry.py` — `register_provider` :277;
  `_row_to_manifest` :244 (echo fields, no `type`);
  `validate_provider_origin` :145-173 (RFC-004 §12.2 origin pin);
  `validate_provider_class` :191.
- Route: `api/v1/providers.py:36-59` (JWT-gated).
- Enrollment manifest schema: `api/schemas/enrollment.py` —
  `target_class` Literal precedent :63.

## BFF session → participant slug

- NO slug in session claims (`api/middleware/web_session.py` —
  `mint_session` :140, `typ="web_session"` seal :164,
  `validate_session` :202, 90 d absolute cap :244; cookies
  `mg_app_session`/`mg_app_csrf` :47-48; `enforce_session_csrf` :367).
- Carrier = host-checked Referer `/apps/<slug>/` path:
  `api/notification_lanes.py` — pattern `_SESSION_LANE_APP_PATTERN`
  :62; `_bind_session_creator()` :83-120 (host check :110-117, fails
  closed `lane_session_origin_binding`); `resolve_creator` :122.
  Parallel: `api/handlers/drain.py` `_authorize_session(app_id)` :906-960
  (inline regex :941, `drain_session_origin_binding`).

## Route/verb patterns

- App factory `api/main.py` `create_app` :128; `_register_blueprints`
  :422-495; error handlers :197 (system exceptions → typed responses).
- v1 nesting `api/v1/__init__.py` :20 (`/api/v1`), registered :48-74.
- `@validate_request` (`api/validation.py:118`, model = first
  non-path param); `_authenticate_jwt()` INSIDE handler body.
- Verb impl-split precedent: `api/v1/notifications.py:125-156`
  (`(body, status)` tuple).
- Restricted-key capability register: `api/middleware/capabilities.py`
  (`KNOWN_CAPABILITIES` :11, `CAPABILITY_ROUTES` :25).

## Instance identity (greenfield)

- `get_instance_id()`: `api/middleware/platform.py:407-443` — uuid4
  persisted in marker file SIBLING to `settings.database_path`;
  process-memoized; `:memory:` (tests) → per-process uuid.
  Advertised on `/-/health` (`instance_health` :658-712, includes
  `identity_mode`).
- NO ed25519 / x509 / identity-key / /-/identity code anywhere in api,
  system, utils, scripts (recon grep). Instance keypair + /-/identity
  = greenfield (parent spec §3/§4 is the contract).

## System repo

- Zero involvement for Phase 1: no provider-manifest code, no crypto
  deps (`system/pyproject.toml` = tomli, python-dateutil, utils path
  dep). Enrollment tables (`enrollments`, `api_keys`, `providers`) are
  api-managed raw SQL deliberately outside entity/delta machinery
  (`api/enrollments.py` module docstring :4).

## Tests

- Bootstrap `tests/conftest.py` :31-52 (env before app import;
  DATABASE_PATH=:memory:, BYPASS_LOCALHOST_CHECK,
  MEMOGARDEN_IDENTITY_MODE=none); `flask_app` :266 (function-scoped,
  :memory: patch); `client` :346; `auth_headers` :542;
  `auth_headers_apikey` :560.
- Relevant test files: test_enrollment_flow.py, test_enroll_app_local.py,
  test_auth.py, test_restricted_keys.py, test_platform_surface.py
  (instance_id stability :101-105), test_apps_hosting.py,
  test_notification_verbs.py (session-lane creator binding).
- Suite: api ≈1547 tests / 85 files; system ≈390 / 31. Runner:
  `run_tests.sh` per repo (primary venv + worktree PYTHONPATH wiring
  built in).

## Config

- `APISettings` (`api/config.py:79`): plain TOML class, NOT
  pydantic-settings; env-over-TOML pattern :216-226 (identity_mode);
  enrollment TTLs :156-169; singleton `settings` :345.
- Base `Settings`: `memogarden-utils/utils/config/base.py:89`.

## Internal CA + custody (host)

- `~/.config/memogarden/tls/`: `ca.cnf`, `ca.crt` (0600), `ca.key`
  (0600), `leaf.cnf`, `leaf.crt`, `leaf.key` (0600) — minted 2026-12-26.
- CA: ECDSA P-256, 3650 d, `CN=MemoGarden Internal CA`, pathlen:0,
  nameConstraints CRITICAL (permitted: DNS memogarden.local/.internal/
  .localhost/localhost; IP 127/8, 10/8, 172.16/12, 192.168/16, ::1 —
  DOTTED-NETMASK syntax; openssl 4.1.1 rejects CIDR form — incident
  `2026-12-26-offline-first-phase1-cutover.md` :89-94).
- Leaf precedent: 1825 d, SAN memogarden.local/.internal/.localhost +
  localhost + 127.0.0.1 + 192.168.1.49 + ::1.
- Custody: 0600 files, HACM-deviation noted (sysinfo SECURITY-INVENTORY
  :471; phase1-close-out deviations #1/#2). Satellite loopback leaves
  chain to THIS CA (IP 127.0.0.1 sits inside the CA's permitted IP
  subtrees).
- Caddy front door: `~/.config/memogarden/proxy/Caddyfile` (tls leaf
  pair → reverse_proxy 127.0.0.1:7400), `memogarden-proxy.service`,
  wildcard :8443, firewalld-gated to 192.168.1.0/24.

## Plan-doc amendment conventions

- RFC-018 (`plan/rfc_018_app_enrollment_v1.md`, 432 lines): top
  blockquote amendments `> **Amendment (date, source).**` — three
  exist: 2026-12-13 RFC-019 (:14), 2026-12-26 offline-first (:30),
  2026-12-28 Thread-A identity pinning (:47, adds `server_identity`
  block to §6 step 5, TOFU rules, §12 HTTP-only stands). R3 verbatim
  :103 (approval implicitly mints key; existing expiry machinery
  applies — enrolled keys may carry none). §13 = IdP relationship
  (:318-331). §18 OQ#1 :399-403 = default expiry for enrolled keys
  (recommendation: no default TTL v1). Revision history :429-432.
- RFC-004 (`plan/rfc_004_package_deployment_v2.md`, 974 lines):
  §12.2 = Provider Registration ~:842-930; schema block ~:866-876
  (name/module/class/interval/enabled/description/config — NO type);
  registry = `providers` table; config references-not-secrets :878-884;
  response 201 echo :922-924. Top amendment block :8-24. Revision
  History :953-959 (latest 2.3, 2026-11-21).
- RFC-001 v5.1: `expires_at: Auto-rotation (30 days default)` :248;
  R3 wording does NOT live in RFC-001 (RFC-018 only); top amendment
  :8; Revision History :818-826.
- Parent spec (`server_identity_handshake_specification_v0_1.md`,
  323 lines): §3 :72-101 (Ed25519, mint at install, custody
  `~/.config/memogarden/identity/` dir 0700 keys 0600, HACM-deviation
  applies; encodings :89-95; TLS facts :97-101); §4 :103-143
  (/-/identity doc sketch :111-118, proof = sig over
  `"<nonce-hex>:<instance_id>"` :120-125, no-store :109, loopback
  profile :132-141); §7 enrollment pinning :207-228; §8 profiles
  :230-257. SPEC-ONLY (§2 :56-70 records: v0 live = TLS CA-chain +
  /-/health instance_id; v1 keypair = none).
- No RFC-021 exists (lane clear; not needed for Phase 1).
