# Report — api half: K1 + K2 + K3-lane (memogarden-api)

Arrived 2026-12-16 night; source: idpkeystone-api agent final report
(spec `~/.wt/idp-keystone-orch/specs/api-impl-spec.md`). Status: **ALL
PHASES LANDED + DEPLOYED + LIVE; identity_mode FLIPPED LIVE**.

## CHECKPOINT outcome

RESOLVED — by the operator ruling relayed mid-flight (12-15: platform
consolidates onto `mg.ngjunsiang.me`). The implementer's Phase-0 probes
independently confirmed the seam facts exactly as the spec stated them:
apex `ngjunsiang.me` unrouted (404 at the edge); IdP client accepts
byte-exactly the two registered URIs (live `/authorize` probes: readly/
artilab callbacks → 400 "redirect_uri does not match a registered URI";
apex/mg → 302 continue); host-only `mg_app_session` would not cross
subdomains. Under the original rules that was a STOP; the ruling retired
the per-subdomain model, so K1 wired to
`redirect_uri = https://mg.ngjunsiang.me/auth/callback` (already
registered) and `identity_mode` is FLIPPED LIVE. No residual §10–§11
blocker on a single host (cookie Path=/ covers all app paths; CSRF
double-submit + same-origin hold; typ-seal unaffected). One live finding
fixed: the IdP's Cloudflare edge 403s `Python-urllib/*` UAs (discovery
503'd) — outbound calls now carry a named UA (decision 11).

## 1. Phase status

- Phase 0 — landed (probes + resolution by operator ruling).
- K2 — landed, deployed, live-verified (phone subset pass-through +
  fail-closed posture on mg.ngjunsiang.me).
- K1 — landed, deployed, identity_mode flipped live; flow verified from
  login entry through IdP acceptance (real browser login with operator
  IdP credentials remains for the operator).
- K3-lane — landed (fixture-tested; accepted-aud includes the relayed
  `cli_device_operator`); live E2E pending — falls out of the android
  half's E2E (serve-both rule) or a parent-run device flow.

## 2. Commits — memogarden-api FF `762c8c5..3b9bb60` → origin/main (pushed)

| sha | message |
|---|---|
| `8f4b9b7` | feat(platform): K2 — serve the phone's API subset on the platform surface |
| `50e5f8e` | build(deps): pyjwt[crypto] — ES256 backend for IdP token validation |
| `be2bb9a` | feat(idp): K1 — IdP-mode login keystone (config, machinery, routes, tests) |
| `a4c86f7` | feat(auth): K3 — IdP access tokens as an operator-grade Bearer lane |
| `3b9bb60` | fix(idp): named UA for IdP outbound requests + hermetic test identity baseline |

Worktree `~/.wt/idpkeystone-api` (branch `feat/idp-keystone`): registered,
heartbeated, deregistered, removed; merged branch deleted. No other repo
touched.

## 3. Test counts

Before **1379** (parent-verified, re-run at start) → after **1407** (full
`./memogarden-api/run_tests.sh`, green before every merge). +28 net: 22 in
`tests/test_identity_idp.py`, 5 new/updated K2 sections in
`tests/test_platform_surface.py`, 1 UA-pin test; alignment in
`test_drain.py`/`test_enroll_app_local.py` (enrollments family now served
→ their router-404 assertions moved to still-blocked paths).

## 4. Live-verification transcript (command → expected → actual)

Post-deploy (all live):
- `curl https://mg.ngjunsiang.me/-/health` → 200 → **200**
  (`identity_mode: "accounts.memogarden.net"` advertised)
- `curl -X POST https://mg.ngjunsiang.me/api/v1/enrollments -d '{}'` →
  400 validation, not 404 → **400**
- `curl https://mg.ngjunsiang.me/api/v1/facts` → 404 → **404**
- `curl -X POST https://mg.ngjunsiang.me/api/v1/providers/x/push` →
  401/400 → **401**
- `curl https://mg.ngjunsiang.me/api/v1/enrollments` (unauth) → 401
  JWT-gate → **401**
- `curl -X POST .../api/v1/providers/x/files` → 404 → **404**; bare
  `/api/v1/providers` → 404 → **404**; `POST /mg` unauth → 401 → **401**
- `curl https://mg.ngjunsiang.me/auth/login` → 302 → **302** to
  `accounts.memogarden.net/authorize?response_type=code&client_id=cli_rEo4zcVMD5TCH6MJ&redirect_uri=https%3A%2F%2Fmg.ngjunsiang.me%2Fauth%2Fcallback&code_challenge=…&code_challenge_method=S256&state=…&nonce=…&scope=openid`
- authorize with flow cookies → IdP login page (flow accepted) → **302**
  to `/login?return_to=/authorize?…`
- `curl .../auth/callback?code=x&state=y` (no flow cookie) → 401 → **401**;
  missing params → 400 → **400**
- `curl http://127.0.0.1:8600/auth/login` → 405 → **405**;
  `:8600/auth/callback?…` → 404 → **404** (legacy byte-identity);
  `:8600/health` → 200 → **200**; `http://192.168.1.49:8600/health` →
  **200** (LAN bind survives)
- `curl -X POST https://mg.ngjunsiang.me/auth/session` (wrong creds) →
  401 → **401** (break-glass lane live; real-credential login is the
  operator's check)
- `curl https://mg.ngjunsiang.me/apps/readly/` + `/apps/artilab/` → 200 →
  **200 / 200** (parent re-verified: BOTH unauth — app shells serve, each
  app's own password form stays the default UI → no lockout path)
- binds after restart → 3 listens → **127.0.0.1:8600, 127.0.0.1:7400,
  192.168.1.49:8600**

## 5. Decisions-of-record

All `provisional(2026-12-15)` unless noted:
1. K1 seam resolution by operator ruling 12-15 (single host mg,
   `/apps/<slug>/`, apex retired to GitHub Pages, no IdP client
   mutation); `redirect_uri = https://mg.ngjunsiang.me/auth/callback` as
   `identity_redirect_uri` in live config (fallback: request-origin
   derivation when unset).
2. Served-subset mechanism: prefix entries for whole-blueprint families
   (`/api/v1/enrollments` joins `SERVED_API_PREFIXES`) + exact-shape
   regex for single endpoints (`^/api/v1/providers/[^/]+/push$`); methods
   stay Flask-routing-owned (405 parity). `/files` + `/run` stay
   fail-closed.
3. CSRF-lane ruling: `enforce_session_csrf` applies only to
   BFF-cookie-authenticated unsafe requests; phone subset rides
   key/public lanes (no CSRF); a cookie-lane approve IS CSRF-gated
   (test-pinned).
4. K1 subject→operator mapping: single-operator rule — fully-validated
   IdP token maps to THE admin users row (`service.get_admin_user`,
   exactly-one-admin; zero/multi fail closed with
   `idp_operator_mapping_failed`). No `idp_sub` binding (column absent;
   NO DDL fence). Revisit: second IdP user / second admin row /
   `idp_sub` migration.
5. K3 accepted-aud set: config `identity_token_audiences`; live =
   `["cli_rEo4zcVMD5TCH6MJ", "cli_device_operator"]`.
6. Bearer discrimination order: local HS256 first (secret-validated; no
   `iss` on local tokens); on failure, UNVERIFIED `iss` == configured
   issuer (IdP mode only) routes to the IdP ES256 lane (signature
   verified there); neither → unchanged 401 shapes (`invalid_token` /
   `token_expired`). `_authenticate_jwt` accepts the IdP lane too (§10.2
   enroll-app presents the device-flow token).
7. Flow store: stateless signed short-TTL cookie `mg_idp_flow` (HS256
   with the Core secret, 10 min, HttpOnly, SameSite=Lax, Path=/auth)
   carrying state/verifier/redirect_uri/nonce/next; one-time consumption
   = cleared at callback. No DDL, restart-safe.
8. RFC 9207 deviation: the IdP's `/token` body carries NO `iss` (verified
   in `TokenResponseBody`, idp HEAD `752195f`) — issuer assurance = the
   ES256-signed ID token's `iss`, validated strict.
9. IdP routes are platform-surface-only: legacy `:8600` keeps 405/404 in
   both modes.
10. Fail-fast config contract (`2026-12-16`): `identity_mode =
    accounts.memogarden.net` REQUIRES `identity_client_id`;
    `identity_redirect_uri` must be https; audiences must be non-empty —
    a misconfigured flip refuses to boot rather than 500ing logins.
11. Named UA for IdP outbound requests (`2026-12-16`): CF edge 403s
    `Python-urllib/*`; outbound calls carry `memogarden-api/0.11 (IdP
    keystone)`, test-pinned.
12. Test hermeticity (`2026-12-16`): conftest pins
    `MEMOGARDEN_IDENTITY_MODE=none` (env beats TOML) — live config keys
    cannot leak into the suite.
13. Break-glass retention: `POST /auth/session` untouched in both modes
    (fence).

## 6. Fence status — all HELD

No cutover steps/tada flip/runbook/tada.service (untouched); password
break-glass in both modes (code untouched, live 401-shape check,
test-pinned coexistence); NO DDL on api SQLite; legacy `:8600`
byte-identical + LAN bind survives (binds verified, legacy 405/404
checks, full legacy matrix green); phone re-pair = operator+parent (no
provider rows, no revocations, no direct-DB); foreign untracked
`.python-version` + `start-dev.sh` held (still untracked); live config
discipline (only the three identity keys added, comments, 0600, never
committed); no key material in code/docs/logs (client ids only — public
in OIDC); push everything, suites green before merges, FF with head
re-checks (range entirely mine `762c8c5..3b9bb60`); shell discipline
held (no kills needed; absolute-path deletes; worktree removed from
outside; no foreground sleeps).

## 7. Open items

1. Operator (before 17 Dec): real browser SSO check — visit
   `https://mg.ngjunsiang.me/auth/login` → accounts.memogarden.net login
   → lands back with a working session on the mg host → open
   `/apps/readly/` signed-in. Plus a break-glass check: the app's own
   password form (POST /auth/session) still logs in.
2. K3-lane live E2E: obtain a device token → Bearer to an operator
   endpoint → 200, tamper → 401. No api config change needed (audiences
   already include the device id). Falls out of the android half's E2E
   (serve-both rule) or a parent-run device flow.
3. Operator+parent: phone re-pair dance at `https://mg.ngjunsiang.me`
   (push endpoint verified reachable: 401 unauth); Cloudflare redirect
   rules for the old subdomains; PWA/device migration + read-state
   resets; `[platform] hostnames` cleanup deferred (old hostnames stay
   during transition).
4. Rollback path if needed: unset `identity_mode` in the live config +
   restart (the landed code is inert in none-mode).

Key files: `api/middleware/idp.py` (new), `api/middleware/platform.py`,
`api/middleware/decorators.py`, `api/middleware/service.py`,
`api/config.py`, `api/main.py`, `tests/test_identity_idp.py` (new),
`tests/conftest.py`.

Parent note appended 2026-12-16: SSO UI entry today = manual visit to
`/auth/login` (apps unchanged render their own password forms as the
default lane — that IS the break-glass UI). Apps adding "Sign in with
MemoGarden ID" links = post-deadline polish.
