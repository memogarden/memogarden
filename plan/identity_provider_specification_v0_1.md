# MemoGarden Identity Provider Specification

**Version:** 0.1
**Status:** RATIFIED 2026-12-09 — all v1 decisions ruled via operator review rounds; Phase 1 unblocked (v1.1 items retain provisional markers)
**Last Updated:** 2026-12-12
**Classification:** Design-of-record specification (no RFC number consumed -- per 2026-12-08 ruling: "processes ride RFCs as specs; RFC numbers only for genuine designs")
**Related:** RFC-010 (Agent Identity & Attribution), RFC-011 (Scopes, Grants & Access -- explicitly out of IdP v1 token scope), RFC-015 (Operator Console & CLI -- Core password path retires last)
**Implementation Repo:** `memogarden/memogarden-idp` (`~/memogarden/memogarden-idp/`, scaffold on `main`, typecheck green)

---

> **Amendment (2026-12-13, RFC-019).** `provisional(2026-12-13):` Four
> pins and one revision from `plan/rfc_019_authn_authz_v0_1.md`
> (pointers at the pinned sections below):
>
> 1. **§8.3** — the device→Agent binding is THE app-enrollment path in
>    IdP mode (RFC-019 §6): the shared builtin device client runs the
>    flow, the operator's step-up-protected approval at `/link` is the
>    consent gesture, and Core's JWT-gated `enroll-app` atomically mints
>    Agent + capability-scoped key + binding.
> 2. **§9.2** — the cookie `Domain` invariant (RFC-019 §8, **Ruled**)
>    pins here: the `Domain` attribute may reach only up to the user's
>    own registrable domain; **NEVER `Domain=memogarden.net`** (the zone
>    is multi-user); host-only cookies on managed subdomains
>    (`<user>.memogarden.net`) and `*.localhost` / `*.memogarden.localhost`.
> 3. **§9.3** — the reserved-subdomain list gains RFC-019's additions
>    (extended in the list below, attributed to RFC-019).
> 4. **§5.4** — "Core `Agent` and `ApiKey` issuance remain strictly
>    operator-JWT-gated" re-anchors to "operator-role credential, any
>    format, or operator-approved enrollment" per RFC-019 §2/§6 (RFC-010
>    INV-1's purpose — issuance never happens silently — stands).
>
> Also revised: "RFC-015 Core password path retires last" (the Related
> header line above and §1.2 ruling #5) — under RFC-019 the password is
> the DAILY path in localhost mode only; in IdP mode it is the
> offline-pairing + break-glass path only (RFC-019 §14).

> **Amendment (2026-12-26, offline-first stance).** Under the mode
> vocabulary of record (ruling R2: offline default / online enhancement
> / degraded = local server unreachable), this IdP is the
> **online-enhancement plane**: loopback and LAN operation never
> traverse it (Core's local identity lane — offline box-console
> pairing, stored api keys, break-glass recovery — is already the
> design). IdP unreachability does NOT degrade localhost/LAN operation.
> The ruled three-tier naming (thread 3, rulings 2026-12-26) also feeds
> §9.3: the `memogarden.net` internet tier unifies with the
> managed-subdomains/wildcard direction
> (`notes/managed-subdomains-design-direction.md`).

## 1. Goals

This document specifies MemoGarden's self-hosted OpenID Connect (OIDC) identity
provider at `accounts.memogarden.net`. Its purpose is to replace Cloudflare
Access across all five hosted apps and unify human/device credentials under a
single authoritative store, while keeping MemoGarden Core's existing local
agent and provider architecture intact.

### 1.1 Three primitives

1. **Accounts:** username + password + browser sessions; OIDC Authorization
   Code + PKCE (`S256`) provider with cross-app SSO via the IdP session cookie.
2. **Host devices:** RFC 8628 device authorization grant for CLIs and remote
   hosts (`mg auth login` / `curl`) paired with web-based `/link` approval and
   `/devices` management UI.
3. **Domains:** managed subdomains (`<username>.memogarden.net`, default,
   pre-verified by construction) plus opt-in custom domains (DNS TXT ownership
   verification) anchoring OIDC client `redirect_uri` allowlists so users can
   bind their own hosted apps without sharing client trust across accounts
   (§9.3).

### 1.2 Ratified decisions (2026-12-08)

| # | Area | Ratified ruling (2026-12-08) |
|---|---|---|
| 1 | Hosting | Cloudflare Workers + D1, TypeScript, `accounts.memogarden.net`. Workers Paid ($5/mo) required from launch (Free plan's 10 ms CPU cap cannot run password KDFs). |
| 2 | Product model | Own-memogarden identity layer for <=100 friends/family; not cross-user instance access (no sharing model exists). |
| 3 | Client trust | Private clients only in v1: each OIDC client belongs to one account; only its owner may authenticate to it. |
| 4 | CF Access end state | Migrate all 5 apps one at a time, then retire Cloudflare Access entirely. |
| 5 | Credentials | IdP is authoritative (single credential store). Core `users` rows become resource-side records (`sub <-> users.id`). RFC-015 Core password path retires last. *(Revised 2026-12-13 by RFC-019: password = DAILY path in localhost mode only; IdP mode = offline-pairing + break-glass only — see the amendment note at the top of this document; `provisional(2026-12-13):`)* |
| 6 | Registration | Single-use invite codes + break-glass recovery codes. Zero email infrastructure in v1 (CF Email Service deferred). |
| 7 | Lifetimes & step-up | IdP session 30d rolling / 90d absolute; access token 15m; ID token ~5m; rotating refresh tokens with reuse detection (family revocation); device refresh tokens 90d absolute; step-up re-auth on 5 privileged actions. |
| 8 | MFA & abuse control | Optional per-account TOTP at launch + Cloudflare Turnstile on signup/login/invite-redeem; schema passkey-ready, passkeys deferred; recovery codes as break-glass. |
| 9 | Device UI | Same Worker serves `/link` (RFC 8628 approval) and `/devices` (list/revoke) under session-cookie auth. |
| 10 | Email collection (12-08 review round) | Contact email collected at registration, stored unverified; verification/sending deferred (see §13 #9). |
| 11 | Password KDF (2026-12-09) | v1 = native PBKDF2-SHA256 600k; Argon2id deferred to v1.1 via PHC lazy rehash (see §13 #5). |
| 12 | Managed subdomains (2026-12-09) | `<username>.memogarden.net` is the DEFAULT per-user trust anchor — pre-verified by construction, auto-claimed at registration, no TXT / no expiry; custom domains (§9.1 TXT + 90d re-verify) become opt-in. Operator = first user: managed `ngjunsiang.memogarden.net` + custom `ngjunsiang.me`. See §9.3. |
| 13 | KDF amendment (2026-12-12) | Edge runtime caps PBKDF2 at 100k iterations (600k throws — captured verbatim in prod). **Ruling A: PBKDF2-SHA256-100k + SESSION_PEPPER password pepper** (`$pbkdf2-sha256-pep1$` PHC) — the pepper defeats leaked-DB cracking, stronger than bare-600k against the stated threat. Supersedes the 600k part of ruling #11; Argon2id v1.1 path unchanged. See §5.2. |

All v1 decisions were ruled via 2026-12-08/09 operator review rounds; this
document is the design of record. Remaining `provisional(...)` markers denote
**v1.1 future-work acceptance criteria** (not open v1 decisions) per workspace
convention.

## 2. Non-goals

| Non-goal | Why excluded in v1 | Revisit trigger |
|---|---|---|
| Cross-user app / instance access | MemoGarden has no sharing model; every user signs in only to their own instance and apps. | Item or instance sharing design lands. |
| Third-party OAuth consent screens | Follows from private-clients-only trust: the owner authenticates to their own clients. | Cross-user or external-client sharing lands. |
| Email verification / password-reset email | Avoids email deliverability and DNS/sender ops for <=100 invite-only users. | Onboarding outgrows operator invites or CF Email Service is adopted. |
| Passkeys / WebAuthn | Keeps v1 auth surface minimal while preserving a clean table slot for later addition. | Post-launch once TOTP + recovery flows stabilize. |
| RFC-011 Scope/Grant claims in IdP tokens | IdP proves *who* (subject); RFC-011 scopes/grants stay Core-enforced authorization (RFC-011 §3: OAuth scope != MemoGarden Scope). | Federated or delegated cross-instance grants ever appear. |
| Confidential OAuth clients (`client_secret`) | Public clients + mandatory PKCE `S256` cover PWAs/SPAs; CLIs use RFC 8628; eliminates client-secret custody. | A server-to-server grant outside Core `api_keys` is required. |

## 3. Product model

- **Own-memogarden identity layer:** `accounts.memogarden.net` authenticates a
  user to *their own* MemoGarden deployment and companion apps. It never
  brokers access to another user's data or apps.
- **Scale envelope:** <=100 accounts (operator plus friends/family). All storage,
  consistency, and operational choices target this envelope with zero premature
  distributed caching or multi-region complexity.
- **Per-domain = per-owner:** each user's managed subdomain
  (`<username>.memogarden.net`, §9.3) is bound 1:1 to their account, and they
  may additionally link their own registrable domain(s) via DNS TXT
  verification. Client ownership is strictly 1:1 with the registering account.
- **Core separation:** Core (`memogarden-api` + `memogarden-system`) remains
  the resource server. Loopback ingestion providers and local RFC-010/RFC-011
  agents authenticating with `X-API-Key` never touch CF Access or the IdP login
  flow and remain untouched.

## 4. Architecture

### 4.1 Compute, storage, and bindings

- **Single Cloudflare Worker** (`memogarden-idp`, TypeScript) mounted at custom
  domain `accounts.memogarden.net`, serving both OIDC/JSON endpoints and
  server-rendered HTML pages (`/login`, `/register`, `/link`, `/devices`,
  `/domains`, `/settings`).
- **Workers Paid plan ($5/mo) required from launch:** Free plan's 10 ms CPU cap
  cannot execute memory-hard or high-iteration password KDFs. Paid includes
  10M requests/mo, 30M CPU-ms/mo (~6x headroom at <=100 users), zero egress
  fees, and D1 Time Travel (30-day point-in-time recovery).
- **Single D1 database** (`memogarden-idp-db`), created with `--location=apac`
  hint (immutable at creation time, aligned with operator region).
- **No KV in v1:** D1 provides transactional writes and immediate revocation for
  sessions, auth codes, refresh token families, and device codes with zero
  eventual-consistency window. Revisit KV only if read latency or D1 rows-read
  billing ever warrants a cache.

| Binding (`wrangler.jsonc`) | Kind | Value / Purpose |
|---|---|---|
| `DB` | D1 database | `memogarden-idp-db` (`apac` location hint) |
| `ISSUER` | Var | `https://accounts.memogarden.net` |
| `TURNSTILE_SITE_KEY` | Var | Public Turnstile widget key for HTML forms |
| `observability` | Config | `{ "enabled": true }` (structured Workers Logs) |

### 4.2 Secrets inventory

Cloudflare Worker secrets are write-only and capped at 5 KB per value. All
signing keys and peppers stay in Wrangler secrets, never in D1 or git.

| Secret | Format / Size | Purpose |
|---|---|---|
| `JWKS_KEY_CURRENT` | ES256 (P-256) private JWK w/ `kid` (<1 KB) | Active signing key for `id_token` and `access_token`; ES256 chosen for native WebCrypto + Python `cryptography` + Node `jose` parity |
| `JWKS_KEY_PREVIOUS` | ES256 private JWK or empty | Previous key published in `/.well-known/jwks.json` during rotation overlap; never signs new tokens |
| `SESSION_PEPPER` | 32-byte random hex | HMAC-SHA256 pepper for hashing session cookies, refresh tokens, auth codes, invite codes, and recovery codes before D1 storage |
| `TOTP_ENC_KEY` | 32-byte random hex | AES-256-GCM key encrypting per-account TOTP secrets at rest in D1 |
| `TURNSTILE_SECRET_KEY` | Cloudflare secret | Server-side verification against Turnstile `siteverify` |

### 4.3 Verified environment baseline (2026-12-08)

| Surface | Verified state (2026-12-08) |
|---|---|
| Cloudflare account & zones | Single CF account (`ngjunsiang@gmail.com`, `ed4c7c25d4d2...`); both `ngjunsiang.me` and `memogarden.net` are active zones. |
| `memogarden.net` hygiene | Apex serves a parked ad page (must clean up before launch); `schemas.memogarden.net` returns 525 dead origin (must fix or remove). Branding site lives at `memogarden.ngjunsiang.me` (worker `memogarden-site`, `~/memogarden/site/`). |
| Tunnel & hosted apps | `cloudflared` tunnel `ed2e1782` (user unit `cloudflared-tada.service`) serves 5 loopback apps: `tada:7427`, `readly:7428`, `operator:8600`, `artilab:7429`, `billy:7430`. |
| CF Access posture | Team `super-mud-1079`; per-app Allow/Emails policies (168h session); WebAPK-install bypass apps on `/manifest.webmanifest`, `/icons/*`, `/add`. |
| CF credentials on box | Wrangler OAuth deploys Workers/D1/routes and reads zones, NOT DNS records. No CF API token exists (delete-on-sight policy); DNS TXT edits or Access teardown use either dashboard hand-edits or a temporary short-scoped token deleted immediately after. |
| Core build-on surfaces | Core `users` (`id` FK -> `entity(uuid)`, `username UNIQUE`, `password_hash`, `is_admin`), `api_keys` (`grants`, `agent_entity_id`, `capabilities`), operator JWT + `/auth/change-password` (RFC-015). |

## 5. Account model

### 5.1 IdP D1 tables (accounts, invites, recovery)

| Table | Key columns | Notes |
|---|---|---|
| `accounts` | `id` (`acc_<uuidv4>`, immutable OIDC `sub`), `username` (`UNIQUE`, lowercase), `email` (`UNIQUE`, lowercase, nullable), `email_verified_at` (nullable), `password_hash`, `role` (`'operator' \| 'user'`), `totp_secret_enc`, `totp_enabled_at`, `totp_last_step`, `disabled_at`, `created_at`, `updated_at` | Passkey-ready by keeping credentials modular: future `webauthn_credentials` table links via `account_id` without altering `accounts`. Email collected at registration per 12-08 operator amendment; verification slot ready for CF Email Service later. |
| `invites` | `id`, `code_hash` (`UNIQUE`), `created_by`, `note`, `expires_at`, `redeemed_by`, `redeemed_at`, `created_at` | Single-use; operator-only minting (requires step-up). Atomic consume inside D1 transaction/batch at signup. |
| `recovery_codes` | `id`, `account_id`, `code_hash`, `used_at`, `created_at` | Single-use break-glass codes, PEPPER-hashed; regeneration invalidates all prior unused codes. |

### 5.2 Password hashing and policy

- **Default KDF (amended 2026-12-12, ruling A — supersedes the 600k part of
  the 2026-12-09 ruling):** WebCrypto-native **PBKDF2-SHA256, 100,000
  iterations + password PEPPER**. Discovery during the production flip: the
  deployed edge runtime hard-caps PBKDF2 at 100,000 iterations (throws
  `Pbkdf2 failed: iteration counts above 100000 are not supported` above it —
  captured verbatim via `wrangler tail`; local miniflare workerd allows 600k,
  which is why the test suite never caught it). Ruling A: the password is
  first HMAC-SHA256'd with SESSION_PEPPER (a CF secret never stored in D1)
  before hashing — against leaked-DB offline cracking (the threat the bare
  600k posture targeted) the pepper DEFEATS the attack rather than slowing
  it, since the attacker needs the secret too. PHC tag
  `$pbkdf2-sha256-pep1`; the bare `$pbkdf2-sha256` tag remains verify-only
  and upgrades via the lazy-rehash seam. Zero dependencies, no WASM, well
  within Workers Paid CPU. Stored in PHC format (`$pbkdf2$...`).
- **Argon2id upgrade path (v1.1, `provisional(2026-12-09):`):** memory-hard
  KDFs resist GPU/ASIC offline cracking ~1–2 orders of magnitude better than
  PBKDF2; Keycloak 25/26 made Argon2id (7 MB) their non-FIPS default. When
  added, compute in-isolate via a bundled Workers-adapted WASM package
  (`@rabbit-company/argon2id` or `hash-wasm-edge`; plain `hash-wasm`'s
  dynamic WASM instantiation is unreliable in the Workers sandbox), target
  `m=19456 KiB, t=2, p=1` (OWASP baseline; ~19 MiB fits the 128 MB isolate
  comfortably). PHC prefixes are self-describing, so the upgrade is a
  transparent **lazy rehash on next successful login** — no migration, no
  lock-in; the same mechanism later raises PBKDF2 iterations if OWASP
  guidance moves.
- **Security implication accepted (2026-12-09):** the one real PBKDF2 gap is
  GPU offline-cracking throughput against a leaked credential DB; the
  12-char floor, optional TOTP, recovery codes, and login rate-limiting are
  the compensating controls. Schedule v1.1 Argon2id once Phase 1 lands and
  accounts exist.
- **Password policy (ratified 2026-12-09):** minimum 12 characters, maximum
  128 characters, full UTF-8 allowed, no mandatory character-class rules (NIST
  SP 800-63B posture; supersedes Core's legacy 8-char floor in RFC-015 §3.1).

### 5.3 Registration and recovery

- **Invite redemption:** `POST /register` requires a valid Cloudflare Turnstile
  token, an unredeemed non-expired invite code, an available username, a
  compliant password, and a contact email (stored but UNVERIFIED -- see §13
  #9). Redemption creates the `accounts` row, marks the invite
   redeemed, mints recovery codes (shown once), and starts a browser session.
   Registration also auto-claims the account's managed subdomain
   `<username>.memogarden.net` as a pre-verified domain anchor (§9.3).
- **Break-glass recovery:** `POST /recover` requires Turnstile, username, a
  valid unused recovery code, and a new password. Consuming a code marks it
  used, resets the password, clears any lost TOTP enrollment (optional flag),
  and revokes all active browser sessions and refresh-token families.

### 5.4 Core resource-side provisioning (`sub <-> users.id`)

IdP D1 owns credentials; Core SQLite `users` (`schemas/sql/core.sql`) becomes a
resource-side identity projection:

- **Core migration:** add `idp_sub TEXT UNIQUE` to `users` and allow
  `password_hash` to be `NULL` (or sentinel `!idp-managed` during dual-auth
  transition before Core password retirement).
- **Existing operator linkage:** bind the live single-operator `users` row
  (`is_admin=1`) explicitly to the operator's IdP `sub` so existing
  `entity(uuid)` FK, `api_keys.user_id`, `Agent.owner`, and Action audit
  history remain continuous.
- **New user JIT provisioning:** when a newly invited user signs into their own
  MemoGarden instance for the first time via a verified IdP token, Core creates
  the `User` entity + `users` row keyed by `idp_sub` (`password_hash = NULL`).
  This never occurs on `X-API-Key` requests and preserves RFC-010 INV-1
  (Core `Agent` and `ApiKey` issuance remain strictly operator-JWT-gated).

## 6. Sessions & tokens

### 6.1 Lifetimes and storage

| Credential | Lifetime | Transport / Storage | Revocation & rotation |
|---|---|---|---|
| IdP browser session | 30d rolling / 90d absolute | `__Host-mg_session` cookie (`HttpOnly; Secure; SameSite=Lax; Path=/`); opaque 256-bit token, PEPPER-hashed in D1 `sessions` | Immediate D1 delete; supports single-session logout and revoke-all |
| Step-up assurance | Fresh re-auth within 10m (ratified 2026-12-09) | `step_up_at` column on `sessions` row | Re-verified via password or TOTP on sensitive actions |
| Authorization code | 60s, single-use | `auth_codes` in D1 (PEPPER-hashed code, `code_challenge`, `client_id`, `redirect_uri`, `nonce`) | Consumed atomically on first `/token`; replay revokes resulting token family |
| Access token | 15 min | Signed JWT (`ES256`, `typ: at+jwt`) | Stateless verification via JWKS; short TTL bounds exposure |
| ID token | 5 min | Signed JWT (`ES256`) | Authentication proof only; short TTL |
| Browser/app refresh token | 30d rolling / 90d absolute (ratified 2026-12-09; matches IdP session bounds) | Opaque 256-bit token, PEPPER-hashed in D1 `refresh_tokens` with `family_id` | Strict rotation on every use; reuse triggers full family revocation |
| Device refresh token | 90d absolute (non-rolling), revocable | Opaque 256-bit token in `refresh_tokens` bound to `devices.id` | Rotating with reuse detection; revoking device revokes family immediately |

### 6.2 Step-up re-authentication (ratified 2026-12-08)

All five high-privilege operations require a fresh password or TOTP check
(`now - session.step_up_at <= step_up_window`):

1. Approve a host device (`/link` RFC 8628 grant).
2. Link, re-verify, or remove a custom domain.
3. Change password (plus TOTP enrollment/removal or recovery-code regeneration).
4. Mint an invite code.
5. Create, edit, or delete an OIDC client.

### 6.3 Refresh rotation, reuse detection, and SSO

- **Family rotation:** every authorization-code exchange or device approval
  mints a `family_id`. Presenting a valid refresh token issues a successor in
  the same `family_id` and stamps `rotated_at` on the spent token (retained
  until family expiry for detection).
- **Reuse detection:** presenting any refresh token with `rotated_at IS NOT NULL`
  or `revoked_at IS NOT NULL` immediately marks every row in that `family_id`
  revoked (and revokes the bound `devices` row if device-scoped), logs a
  high-severity audit event, and returns `invalid_grant`.
- **Cross-app SSO:** when an app redirects to `/authorize`, a valid
  `__Host-mg_session` cookie (within 30d rolling / 90d absolute) issues an
  authorization code without re-prompting for password or third-party consent
  (because the client is private to the signed-in owner).

## 7. OIDC surface

### 7.1 Protocol endpoints

| Endpoint | Method | Behavior |
|---|---|---|
| `/.well-known/openid-configuration` | `GET` | Standard OIDC discovery doc (`issuer`, endpoints, `S256` PKCE, `ES256`, `token_endpoint_auth_methods_supported: ["none"]`, device grant URI) |
| `/.well-known/jwks.json` | `GET` | Public JWK set (active + previous key during rotation); `Cache-Control: public, max-age=300` |
| `/authorize` | `GET` | Authorization Code + mandatory PKCE (`code_challenge_method=S256`; `plain` rejected). Verifies client exists, `redirect_uri` matches byte-for-byte, domain status is `verified`, and `session.account_id === client.owner_account_id` (mismatch fails closed with `access_denied`). `state` REQUIRED for browser clients (stricter than RFC 6749, per Security BCP); responses carry `iss` (RFC 9207). |
| `/token` | `POST` | Handles `authorization_code` (verifies PKCE `code_verifier` + exact `redirect_uri`), `refresh_token` (rotation + reuse detection), and `urn:ietf:params:oauth:grant-type:device_code` (RFC 8628). |
| `/revoke` | `POST` | RFC 7009 token revocation, two-path contract dispatched on token shape: an undotted token is a refresh token — revokes it and its entire `family_id` (+ bound device); a dotted token is an RFC 9068 access token — signature-verified (ES256/iss/exp), `client_id`-binding-checked (RFC 7009 §2.1), then its `family_id` (or, on device tokens, the bound device + all its families) is revoked. Legacy access tokens minted before the `family_id` claim 200-no-op on the access path (15-min TTL). Unknown/malformed/expired tokens return `200` per RFC 7009 §2.2. Access-token family revocation is a MAY in RFC 7009 §2.1 — the IdP chooses the strict behavior (ratified 2026-12-16). |
| `/device/authorize` | `POST` | RFC 8628 device authorization initiation (§8). |
| `/userinfo` | `GET` | Minimal Bearer-authenticated endpoint returning `{sub, username}`. |

### 7.2 Token claims and client schema

- **Public clients only:** `token_endpoint_auth_method = "none"`, no
  `client_secret`. PKCE `S256` is mandatory on every browser/app login. CLIs
  use RFC 8628 (§8) so no `localhost` redirect exemption is needed.
- **ID token claims (~5m):** `iss` (`https://accounts.memogarden.net`), `sub`
  (`acc_<uuid>`), `username`, `aud` (`<client_id>`), `exp`, `iat`, `nonce`
  (echoed if supplied).
- **Access token claims (15m):** `iss`, `sub`, `username`, `aud`
  (`<client_id>`), `exp`, `iat`, `jti`, `client_id`, `family_id` (maps the
  stateless token to its refresh-token family for `/revoke`), plus optional
  `device_id` on RFC 8628 device tokens. No RFC-011 scope or grant claims
  appear in tokens.
- **D1 `clients` table:** `id` (`cli_<random>`), `owner_account_id` (FK ->
  `accounts.id`), `domain_id` (FK -> `domains.id`), `name`, `redirect_uris`
  (JSON array of exact HTTPS URIs), `created_at`, `updated_at`.

## 8. Devices

### 8.1 RFC 8628 Device Authorization Grant

1. Host/CLI (`mg auth login` or `curl`) calls `POST /device/authorize` with
   `client_id` (builtin/registered CLI device client) and optional
   `device_name` (hostname/label).
2. Worker creates a `device_codes` row and returns `device_code` (opaque
   256-bit, stored PEPPER-hashed), `user_code` (8-char Crockford Base32
   `XXXX-XXXX`, case-insensitive), `verification_uri`
   (`https://accounts.memogarden.net/link`), `verification_uri_complete`,
   `expires_in` (`600`), and `interval` (`5`).
3. CLI polls `POST /token` with
   `grant_type=urn:ietf:params:oauth:grant-type:device_code`. Tight polling
   receives `slow_down`; pending returns `authorization_pending`; rejection
   returns `access_denied`; timeout returns `expired_token`.
4. User opens `accounts.memogarden.net/link` in a browser, signs in if needed,
   completes **step-up re-auth**, verifies the `user_code` and host metadata,
   and clicks **Approve**. Worker mints a `devices` row and a rotating refresh
   token family capped at **90d absolute** (`expires_at`), delivered on the
   CLI's next poll.

### 8.2 D1 tables and management UI

| Table | Key columns |
|---|---|
| `device_codes` | `device_code_hash`, `user_code`, `client_id`, `device_name`, `requested_ip`, `status` (`pending \| approved \| denied \| consumed`), `approved_account_id`, `device_id`, `expires_at`, `last_polled_at`, `created_at` |
| `devices` | `id` (`dev_<uuid>`), `account_id`, `name`, `user_agent`, `created_ip`, `last_seen_at`, `expires_at` (90d absolute), `revoked_at`, `core_agent_id` (nullable, reserved for v1.1) |

- **Web UI (same Worker, `__Host-mg_session` cookie):**
  - `GET/POST /link` -- RFC 8628 `user_code` entry, device metadata review,
    step-up prompt, approve/deny action.
  - `GET /devices` + `POST /devices/<id>/revoke` (+ revoke-all) -- lists active
    and recently revoked devices (name, created date, last seen, 90d expiry)
    with immediate revocation of the device row and its refresh token family.

### 8.3 Core Agent binding (v1.1 option)

- **v1 behavior:** device access tokens authenticate to Core as the human
  operator (`actor_type: "operator"`, `actor: username`), replacing RFC-015's
  `memogarden login` password flow. Automated local agents continue using bound
  `X-API-Key` credentials (`actor_type: "agent"`, `actor: core_<uuid>`).
- **v1.1 option (path ratified 2026-12-09):** approving a device at `/link`
  (or binding via Core operator CLI) may optionally associate `devices.id` with
  a pre-minted Core `Agent` entity (`core_<uuid>`) owned by the same user, so
  device-token requests carry RFC-010 `actor_type: "agent"` attribution. The
  IdP never mints Core entities (preserving RFC-010 INV-1).
- **Enrollment path (RFC-019 §6; `provisional(2026-12-13):`):** in IdP mode
  this device→Agent binding IS the app-enrollment path — the shared builtin
  device client runs the flow, the step-up-protected approval at `/link` is
  the operator's consent gesture, and Core's JWT-gated `enroll-app`
  atomically mints the app's Agent entity + capability-scoped api key +
  binding (RFC-019 §6.1). See the amendment note at the top of this
  document.

## 9. Custom domains & clients

### 9.1 DNS TXT verification and 90-day re-verification

- **Add domain (step-up required):** user submits a registrable domain (e.g.
  `ngjunsiang.me`) at `/domains`. Worker generates `mg-verify=<32-byte-hex>`
  and stores a `domains` row (`id`, `account_id`, `domain`, `challenge_token`,
  `status`: `pending | verified | expired`, `verified_at`, `reverify_due_at`,
  `last_checked_at`).
- **Verify:** user publishes a DNS TXT record at
  `_memogarden-challenge.<domain>` containing `mg-verify=<token>` (dashboard
  hand-edit or temporary short-scoped CF API token; Wrangler OAuth cannot edit
  DNS). Worker queries Cloudflare DNS-over-HTTPS (`1.1.1.1/dns-query`,
  `type=TXT`), marks `status = 'verified'`, and sets `reverify_due_at = +90d`.
- **90-day re-verification (ratified 2026-12-09):** a daily Cron Trigger
  re-checks domains within 14d of `reverify_due_at` and warns in `/domains` if
  the TXT record is missing; past `reverify_due_at`, status flips to `expired`
  and new `/authorize` calls for clients under that domain fail closed until
  re-verified. Existing 15m access tokens age out naturally.

### 9.2 Redirect URI security anchor and private-client trust

- **Verified-domain constraint:** creating or editing an OIDC client (step-up
  required) binds it to one verified `domain_id` owned by the caller. Every
  `redirect_uri` MUST use `https://`, MUST have a host equal to `<domain>` or
  `<sub.><domain>`, MUST contain no wildcards or fragments, and is matched
  byte-for-byte on `/authorize` and `/token`.
- **Private clients only (ratified 2026-12-08):** `/authorize` enforces
  `session.account_id === client.owner_account_id`. No other IdP account can
  obtain a code or token for another user's client. Revisit only when
  MemoGarden introduces cross-user sharing.
- **Cookie `Domain` invariant (RFC-019 §8; Ruled 2026-12-13):** every cookie
  the platform or an app sets keeps the `Domain` attribute within the user's
  OWN registrable domain (custom domains may share one cookie across that
  user's apps); **NEVER `Domain=memogarden.net`** — the zone is multi-user and
  an apex cookie leaks across every user's managed subdomain; host-only
  cookies on managed subdomains (`<user>.memogarden.net`) and on `*.localhost`
  / `*.memogarden.localhost`. See the amendment note at the top of this
  document.

### 9.3 Managed subdomains (default trust anchor, ratified 2026-12-09)

Every account automatically receives `<username>.memogarden.net` as its
default domain anchor at registration — no DNS ceremony, no expiry. Custom
domains (§9.1) remain opt-in for users who own a registrable domain.

| Aspect | Managed (`ngjunsiang.memogarden.net`) | Custom (`ngjunsiang.me`) |
|---|---|---|
| Ownership proof | By construction — the zone is ours; the account binding IS the claim | DNS TXT `_memogarden-challenge.<domain>` (§9.1) |
| Lifecycle | Auto-claimed in the registration transaction (`kind='managed'`, `status='verified'`, `verified_at=now`) | Added at `/domains`, pending → verified, 90d re-verification |
| Expiry | Never (control of our own zone cannot be lost) | `/authorize` fails closed past `reverify_due_at` |
| `challenge_token` | NULL | 32-byte hex token |

**Implementation deltas** (schema enforcement deferred per workspace
convention until the feature slice lands):

- `domains.kind TEXT NOT NULL DEFAULT 'custom' CHECK (kind IN ('managed','custom'))`;
  managed rows carry `challenge_token = NULL` and `reverify_due_at = NULL`;
  the daily Cron re-verify sweep skips `kind='managed'`.
- Auto-claim rides the existing verified-unique partial index
  (`idx_domains_verified_unique`) inside the registration batch — atomic, and
  collision-free by construction (the subdomain is derived from the username,
  which is globally UNIQUE). One account may hold BOTH anchor kinds (managed +
  custom); each OIDC client binds to whichever anchor hosts its redirect URIs.
- **Reserved subdomains** (blocked at registration AND claim): `www`, `root`,
  `admin`, `accounts`, `api`, `mail`, `mx`, `smtp`, `imap`, `pop3`, `ns1`,
  `ns2`, `cdn`, `status`, `blog`, `docs`, `help`, `support`, `app`, `apps`,
  `auth`, `id`, `sso`, `login`, `staging`, `dev`, `vpn`, `git`, `test`,
  `autodiscover`, `autoconfig`, `schemas` — plus the RFC-019 additions
  (`provisional(2026-12-13):`): `wpad`, `webmail`, `ftp`, `sftp`, `ssh`,
  `ntp`, `time`, `oauth`, `oidc`, `token`, `static`, `assets`, `cache`,
  `db`, `sql`, `ci`, `build`, `gw`, `gateway`, `home`, `lan`, `cloud`,
  `remote`, `monitor`, `ns`, `rss`, `feed` — plus any name matching an explicit
  DNS record on the zone (explicit records shadow the wildcard).
- Handle charset = DNS labels (RFC 1035): `[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?`,
  ≤63 chars, no dots.
  `provisional(2026-12-09):` tighten `USERNAME_REGEX` to this charset before
  managed auto-claim ships (all current usernames are label-safe; dots and
  underscores were never used).
- TLS depth: Universal SSL covers exactly ONE label (`*.memogarden.net`);
  `<app>.<username>.memogarden.net` would require Advanced Certificate
  Manager, so per-user app surfaces stay flat (`alice-readly.memogarden.net`)
  or path-routed unless ACM is adopted.

**Traffic layer** (separate slice, after Phase 2 — ~1 session):

- One proxied wildcard DNS record `*.memogarden.net` + one wildcard Worker
  route `*.memogarden.net/*` (most-specific routes win, so the
  `accounts.memogarden.net` IdP route always takes precedence). The wildcard
  serves UNCLAIMED names only — a claim/landing page.
- A user's live instance does not need the wildcard: a managed tunnel CNAME
  `<username>.memogarden.net → <tunnel-id>.cfargotunnel.com` shadows it and
  traffic flows directly to their box. Users never touch Cloudflare: they run
  `cloudflared tunnel run --token` with a token issued from our account;
  tunnel + CNAME creation is scripted via the short-scoped CF API token lane
  (Zone:DNS:Edit).
- First-user mapping (operator, ruled 2026-12-09): account `ngjunsiang` →
  managed anchor `ngjunsiang.memogarden.net` (auto-claimed at §11.1 B4
  bootstrap) + custom anchor `ngjunsiang.me` (§9.1 TXT at B5). The readly
  pilot client binds `https://readly.ngjunsiang.me/auth/callback` to the
  `ngjunsiang.me` custom row; future subdomain-hosted surfaces bind to the
  managed row.

## 10. MFA & abuse controls

- **TOTP (optional at launch):** RFC 6238 (SHA-1, 6 digits, 30s period, +/-1
  step drift), enrolled in `/settings/mfa` via QR `otpauth://` URI and one
  confirmation code. Secret encrypted at rest with `TOTP_ENC_KEY` (AES-256-GCM).
  `totp_last_step` prevents code replay within the same 30s window.
- **Cloudflare Turnstile:** mandatory on `/login`, `/register` (invite redeem),
  and `/recover`, verified server-side against Cloudflare `siteverify` via
  `TURNSTILE_SECRET_KEY`.
- **Recovery codes:** single-use break-glass fallback (§5.3) for lost password
  or lost TOTP device; never shown again after generation.
- **Passkeys:** deferred; schema keeps authentication methods decoupled so
  `webauthn_credentials` drops in cleanly later without migrating `accounts`.

## 11. Migration plan

### 11.1 Pre-launch blockers (must clear before cutover / multi-user)

1. **Zone hygiene (`memogarden.net`):** unpark apex ad page (clean placeholder
   or redirect to `memogarden.ngjunsiang.me`) and fix or remove the dead
   `schemas.memogarden.net` record (525 origin) when activating the zone; when
   the wildcard dispatcher lands (§9.3), create the single proxied
   `*.memogarden.net` wildcard record.
2. **Privacy policy (`site/public/privacy`):** MUST be rewritten before
   inviting any second user (multi-user launch blocker; also covers Gmail
   limited-use policy review).
3. **IdP bootstrap:** create `memogarden-idp-db` (`--location=apac`), load
   secrets, deploy `memogarden-idp` to `accounts.memogarden.net`, create the
   operator account, publish `_memogarden-challenge.ngjunsiang.me` TXT record,
   and link Core's existing operator `users` row (`idp_sub`).

### 11.2 Phased per-app rollout (one app at a time)

| Phase | Target | Why this order & specific prerequisites |
|---|---|---|
| 2a (Pilot) | `readly` (`:7428`, `readly.ngjunsiang.me`) | **Pilot ratified 2026-12-08:** lowest blast radius (read-only against Core via loopback `MEMOGARDEN_API_KEY`; writes only local `state.json` read marks) and zero `memogarden-api` token-bridge dependency. Proves OIDC PKCE, IdP SSO, server session verification, WebAPK public paths, and SW probe rework in isolation. |
| 2b | `artilab` (`:7429`, `artilab.ngjunsiang.me`) | Artilab's server holds zero credentials and proxies browser Bearer tokens straight to `memogarden-api`. Validates Core's new IdP JWKS verifier + `sub <-> users.id` resolution on a real PWA before touching the operator console or `/cmd` surfaces. |
| 2c | `tada` (`:7427`) then `billy` (`:7430`) | **Hard pre-gate blocker:** both apps expose `/cmd` as an **unauthenticated read-write endpoint behind CF Access** today (load-bearing). Gate `/cmd` and all write routes behind IdP session / Bearer JWT verification BEFORE dropping CF Access on either app. |
| 2d | `operator` (`:8600`, console + CLI) | Switch `console_bp` (`/console/*`) to IdP OIDC PKCE and CLI `memogarden login` to RFC 8628. Keep Core `/auth/login` + RFC-015 `POST /auth/change-password` active as break-glass during cutover; **retire RFC-015 Core password path LAST** after live verification. |
| 3 | CF Access teardown | Only after all 5 apps pass live checks behind `accounts.memogarden.net`: delete all per-app Allow/Emails (168h) policies and WebAPK bypass apps in Access team `super-mud-1079`, retiring CF Access entirely. Keep `cloudflared` tunnel `ed2e1782` (`cloudflared-tada.service`) intact; delete any temporary CF API token immediately. |

### 11.3 Per-app cutover checklist

1. Register a private OIDC client on `accounts.memogarden.net` under verified
   `ngjunsiang.me` with exact `https://<app>.ngjunsiang.me/auth/callback`.
2. Wire OIDC PKCE callback + app auth gate (for `tada` and `billy`, verify
   unauthenticated `POST /cmd` returns `401` before touching Access).
3. Keep static WebAPK install paths public (`/manifest.webmanifest`,
   `/icons/*`), replacing the CF Access bypass apps; gate `/add` action endpoints
   behind the app's IdP session so share-target submits authenticate cleanly.
4. Rework each of the 4 PWAs' **3-state CF Access service-worker recovery
   probe** to probe the app's IdP session status endpoint instead of detecting
   CF Access redirects -- preserving offline-first invariants:
   `isLoginPageOrRedirect` guard on cache `put`s + precache, and the
   `// build:` cache-busting stamp.
5. Verify live: cold login, silent SSO hop from an already-migrated app,
   offline reload, expired-session recovery, and unauthenticated API/`/cmd`
   rejection (`401`/`302`, never `200`).
6. Remove only that app's CF Access policy + bypass rules.

### 11.4 Unaffected surfaces

Loopback providers (`gmail`, `mbox`, `tada`, `rss`, `gcal`, `sessions`,
`whatsapp`, `docling-extractor`) and local agents authenticating to
`127.0.0.1:8600` via `X-API-Key` never traverse CF Access or browser login and
require zero migration changes.

## 12. Operations & cost

- **Cost & headroom:** Workers Paid `$5/mo` base (10M req + 30M CPU-ms/mo, D1
  25B rows read / 50M rows written / 5 GB storage, zero egress). At <=100
  users, usage sits well under quota (~6x CPU-ms headroom even with Argon2id
  WASM). Configure a Cloudflare billing alert and spend cap notification at
  launch (ratified 2026-12-09: alert at $7/mo, hard review at $10/mo).
- **Observability:** `observability.enabled = true` in `wrangler.jsonc`. Emit
  structured JSON events for auth success/failure, step-up, refresh reuse
  detection, domain verification, device approval/revocation, and invite
  redemption; never log passwords, raw tokens, secrets, or recovery codes.
- **Deploy lane:** `npm run typecheck` + test suite green in
  `~/memogarden/memogarden-idp/`, apply D1 migrations via
  `npx wrangler d1 migrations apply memogarden-idp-db --remote`, then
  `npx wrangler deploy`.
- **D1 Time Travel (durability & restore):** Workers Paid provides 30-day PITR.
  Restore procedure: (1) find pre-incident bookmark via
  `npx wrangler d1 time-travel info memogarden-idp-db --timestamp <ISO>`,
  (2) restore in-place via
  `npx wrangler d1 time-travel restore memogarden-idp-db --bookmark <id>`
  (creates a rollback bookmark automatically), (3) if restoring after a
  credential incident, rotate `SESSION_PEPPER` and revoke post-incident
  sessions, (4) verify JWKS + test login. Optional supplement:
  ratified 2026-12-09: weekly encrypted `wrangler d1 export --remote`
  alongside the nightly `~/sysinfo` backup lane.
- **JWKS signing key rotation (zero downtime):**
  1. Generate a new ES256 JWK with a fresh `kid` (e.g. `mg-2026-12`).
  2. Write the current key to `JWKS_KEY_PREVIOUS`, then write the new key to
     `JWKS_KEY_CURRENT` (`wrangler secret put`). `/.well-known/jwks.json`
     immediately serves both public keys while new tokens sign with `CURRENT`.
  3. Wait >=45 min (2x 15m access token TTL + 5m JWKS cache TTL + skew).
  4. Clear `JWKS_KEY_PREVIOUS` (on key compromise, clear immediately after step
     2 so old tokens stop validating within the 5m JWKS cache window).
  Cadence: ratified 2026-12-09: annual routine rotation, or immediate on
  suspected exposure.

## 13. Open questions

All open items carry a concrete provisional default so Phase 1 implementation
is not blocked; ratify or amend during operator review.

| # | Question | Provisional default |
|---|---|---|
| 1 | Login lockout / rate-limit thresholds | **RATIFIED 12-09 (AUQ):** per-account + per-IP-prefix progressive delay after 5 failures (30s -> 2m -> 10m -> 30m cap); 15m lockout after 15 failures in 1h (Turnstile gates every attempt). |
| 2 | Recovery-code count & format | **RATIFIED 12-09 (AUQ):** 10 single-use codes, 64-bit entropy each (`XXXX-XXXX-XXXX-XXXX` Crockford Base32). |
| 3 | Invite code expiry | **RATIFIED 12-09 (AUQ):** 14d default at mint time (max 30d). |
| 4 | Audit / security log retention | **RATIFIED 12-09 (AUQ):** 90d in D1 `audit_events` (daily Cron prune); Workers Logs per CF Paid default. |
| 5 | Password KDF parameters | **RATIFIED 12-09; AMENDED 2026-12-12 (ruling A):** v1 = native WebCrypto PBKDF2-SHA256 **`100,000` iterations + SESSION_PEPPER password pepper** (`$pbkdf2-sha256-pep1$` PHC-stored) — the edge runtime caps PBKDF2 at 100k (600k throws, captured verbatim in prod; see §5.2). Argon2id WASM (`m=19456 KiB, t=2, p=1`, Workers-adapted package) deferred to v1.1 hardening via transparent lazy rehash on next login — `provisional(2026-12-09):` v1.1 acceptance = Phase 1 live accounts exist + benchmark <150 ms CPU. |
| 6 | Password policy floor | **RATIFIED 12-09 (AUQ):** min 12 / max 128 UTF-8 chars, no composition rules. |
| 7 | Step-up re-auth freshness window | **RATIFIED 12-09 (AUQ):** 10 minutes after fresh password or TOTP verification. |
| 8 | App refresh-token lifetime ceiling | **RATIFIED 12-09 (AUQ):** 30d rolling / 90d absolute (matching IdP session; device refresh tokens remain strictly 90d absolute). |
| 9 | Email collection, verification & reset | **RATIFIED 12-08 amendment (operator):** collect a contact email at registration (`accounts.email` UNIQUE lowercase; `email_verified_at` NULL until verified). Verification/sending infrastructure stays deferred until CF Email Service adoption; OIDC `email` claim reports `email_verified: false` until then. The §11.1 privacy-policy rewrite explicitly covers storing user emails. |
| 10 | Core Agent binding on device approval | **RATIFIED 12-09 (AUQ) as v1.1 path:** v1.1 option binding `devices.id` to an existing operator-minted Core `Agent` entity (`core_<uuid>`), preserving RFC-010 INV-1. |

## 14. Standards compliance & deviations

Operator presumption (2026-12-08): comply with prevailing web-auth RFCs;
deviations are documented here rather than discovered later.

| Standard | Status | Notes |
|---|---|---|
| RFC 6749 (OAuth 2.0) | Compliant | Owner-mismatch at `/authorize` returns the standard `access_denied` error (§4.1.2.1) — a policy refusal within the spec, not a protocol extension. |
| RFC 6750 (Bearer) | Compliant | `/userinfo` and resource-server token verification. |
| OIDC Core 1.0 + Discovery | Compliant | `openid` scope gates ID-token issuance; `nonce` echoed; discovery lists all REQUIRED metadata including `device_authorization_endpoint` (RFC 8628 §5). `at_hash` omitted — OPTIONAL for the code flow. |
| RFC 7636 (PKCE) | Compliant (BCP-strict) | `S256` mandatory, `plain` rejected. |
| RFC 8628 (device grant) | Compliant | 8-char Crockford `XXXX-XXXX` user_code per the RFC's legibility guidance; `slow_down` accumulates +5s per violation; `verification_uri_complete` supported. |
| RFC 7009 (revocation) | Compliant | Public-client revocation via `client_id` + token; family-wide revocation is stricter than required. |
| RFC 9068 (JWT access tokens) | Compliant | `typ: at+jwt` with `iss`/`sub`/`aud`/`exp`/`iat`/`jti`/`client_id`. |
| RFC 9207 (issuer identification) | ADOPTED (recommended addition) | `/authorize` responses carry `iss` — mix-up defense at zero cost. |
| RFC 6238 (TOTP) | Compliant | SHA-1 / 6-digit / 30s / ±1 step — deliberately the interoperable profile for authenticator apps; SHA-1 is not a known weakness in this construction. |
| OAuth 2.0 Security BCP (BCP 240 lineage) | Compliant | Refresh rotation with reuse detection, PKCE on every flow, no implicit/hybrid flows, byte-exact `redirect_uri` matching. |
| `state` parameter | Stricter than RFC (allowed) | REQUIRED for browser clients — BCP recommendation; RFC 6749 makes it only RECOMMENDED. |
| First-party consent UX | Policy deviation (allowed) | No consent screen: clients are owner-private, so `prompt=consent` is satisfied silently. Revisit when cross-user sharing lands (§2). |
| WebAuthn / passkeys | Deferred | Schema is passkey-ready (§5.1); will follow WebAuthn Level 3 at adoption. |

No REQUIRED-level deviation from any listed RFC exists. The two deviations
are: a stricter-than-RFC requirement (`state`), and a policy-level
restriction on who may authorize (private clients) — both invisible to
conformant client libraries beyond receiving `access_denied`.
