# Report — IdP half: RFC 8628 device flow (memogarden-idp) — FINAL

Supersedes the interim report (git history keeps it). Arrived 2026-12-15
night; source: idpkeystone-idp agent final report. Status: **LANDED +
DEPLOYED + LIVE-VERIFIED**.

**Pinned device-client id: `cli_device_operator`** (api-half `aud`
allowlist + Android half consume this exact string).

## 1. Phase status — device flow: LANDED + DEPLOYED

| WORK item | Status |
|---|---|
| 1. Migration 0002 | done — applied to prod D1 (additive `scope` + `family_id` on `device_codes`; tables pre-existed in 0001) |
| 2. Constants | done |
| 3. `/device/authorize` | done — live-verified RFC 8628 shape |
| 4. `/link` approval page | done — operator approved a real code through it live (sign-in + step-up + approve); UI lookover operator-verified pending |
| 5. `/token` device grant | done — live: pending→200-token arc observed over ~9 min |
| 6. Discovery | done — live-verified |
| 7. `/devices` UI | done — device row live in D1; browser page view operator-verified pending |
| 8. Cron sweep | done |
| 9. Device client | done — row live in prod D1 (idempotent INSERT, verified single row, `'[]'` URIs) |
| 10. Tests | done — 47 green (was 35) |
| 11. Deploy + live verify | done — see §4 |

## 2. Commits + deploy

- `memogarden-idp` `feat/device-flow` sha `752195f` → FF-merged to `main`
  (head re-check clean) → pushed (`origin/main = 752195f`).
- Deploy sha `752195f`; worker version `b4eaa9c7-b122-41ad-8460-00326a63f17a`;
  migration applied: `0002_device_flow.sql` (remote ✅); device client row
  bootstrapped (idempotent, verified).

## 3. Test counts

Before 35 / after **47** (all green; typecheck clean; re-verified on merged
main).

## 4. Live-verification transcript (command → expected → actual)

Deploy (gate lifted by parent):
- `wrangler d1 migrations apply --remote` → 0002 applied → ✅
- `wrangler d1 execute` (device client INSERT) → 1 row → verified
  `cli_device_operator`, `'[]'` URIs
- `wrangler deploy` → version `b4eaa9c7`, Worker Startup 3 ms

Phase 1 regression (agent-verified via curl):
- `GET /.well-known/openid-configuration` → all 11 checked fields exact
  (issuer, 4 endpoints, `device_authorization_endpoint`, 3 grant types,
  S256, ES256, none, iss-param true)
- `GET /login` → 200 → 200
- `GET /.well-known/jwks.json` → 1 public ES256 key, private `d` absent → exact
- `POST /token grant_type=password` → `unsupported_grant_type` (Phase 1
  string byte-identical) → exact
- `POST /token auth_code missing fields` → 400 `invalid_request` → exact
- `POST /token client_secret` → 400 `invalid_client` → exact
- `GET /link`, `GET /devices` unauth → 302 → `/login?return_to=…` → exact
- REAL interactive login check: **operator-verified LIVE** (the operator
  signed in + step-up + approved the device through /link on prod — parent
  note: this satisfies the regression; screenshot on record in session)

Device E2E (agent-verified, live):
- `POST /device/authorize client_id=cli_device_operator
  device_name=e2e-verify-host` → RFC 8628 shape exact: 43-char device_code,
  Crockford `GC6Y-Y1FV`, `verification_uri` + `verification_uri_complete`,
  `expires_in: 600`, `interval: 5` (also proves the client row; first code
  `50NW-PPND` superseded — its device_code deliberately never persisted)
- bounded background poll (captured pid 341157, kill verified separately;
  one earlier launch died pre-flight on a bash syntax error — no requests
  sent) → `authorization_pending` ×98 at 5 s pacing (zero slow_downs
  needed) → **HTTP 200 at 15:57:57 after operator approval**
- jose-verify access token vs LIVE JWKS → `typ: at+jwt`, ES256, `iss`,
  `aud=cli_device_operator`, `sub=acc_82127987…`, `username=ngjunsiang`,
  `device_id=dev_51f91cbf…`, exp−iat=900 → all exact
- D1 devices row → name `e2e-verify-host`, 90-day cap, `core_agent_id`
  NULL, `revoked_at` NULL → exact
- `POST /token grant_type=refresh_token` (rotation) → 200, new 43-char
  refresh, D1: 2 family rows, both `idle==absolute` (non-rolling), old
  spent → exact
- `POST /revoke` (RFC 7009) → 200 → D1: `device_revoked=1`,
  `live_family=0` → exact
- refresh with revoked token → 400 `invalid_grant` → exact; device_code
  replay post-TTL → 400 `expired_token` → exact; rt1 reuse → 400
  `invalid_grant` → exact
- D1 audit trail → `device.authorized` ×2, `device.approved` (info) → exact
- `/link` approve + step-up in browser: done live by operator; `/devices`
  page view + revoke-button click: operator lookover pending (family
  revocation proven via RFC 7009 + reuse instead)

## 5. Decisions-of-record (all `provisional(2026-12-15)`)

1. Client id `cli_device_operator` via bootstrap script; no redirect URIs;
   web client `cli_rEo4zcVMD5TCH6MJ` untouched.
2. No Turnstile on /link (session + CSRF/same-origin + step-up suffice).
3. slow_down = per-code stored interval, +5 s per violation, clock restarts
   each poll.
4. `verification_uri_complete` shipped.
5. Family minted at first approved poll (hash-only-at-rest); 90d anchor =
   `devices.expires_at` (idle == absolute, non-rolling).
6. Consumed-code replay → plain `invalid_grant`, family keeps refreshing.
7. Approved polls bypass pacing.
8. Revoke/revoke-all without step-up.
9. Foreign-code entry = generic no-existence message (no oracle).
10. Migration 0002 additive-only.
11. Superseded first E2E code (device_code deliberately kept out of
    transcript); re-authorized once as permitted.

## 6. Fence status

All held: staging stayed down; Phase 1 byte-behavior (curl-identical error
shapes, discovery superset); §9.2 untouched (web client error shapes
re-verified live); step-up enforced on approve (exercised live by the
operator); `core_agent_id` NULL live; no secret material committed/printed
(device_code/refresh tokens staged in 0600 tmp files, deleted after use);
deploy gate honored (deploy only after parent lift, suite-green + merged +
pushed first); zero foreign commits; shell discipline held (pid-captured
poller, separate kill verification; absolute-path worktree removal from
outside; no foreground sleep ≥25 s).

## 7. Open items

1. Operator UI lookover (optional): `/devices` page + revoke-button click.
2. api half: accepted-`aud` includes `cli_device_operator` (relayed).
3. Android half: hardcode `cli_device_operator`; poll semantics as
   implemented (interval 5, +5 s per slow_down; `authorization_pending` /
   `access_denied` / `expired_token` / `invalid_grant`).
4. E2E device row `dev_51f91cbf…` revoked; harmless residue (cron prunes).
5. Cosmetic, no action: `/token` fall-through `unsupported_grant_type`
   description string still reads "authorization_code, refresh_token." —
   Phase-1-identical by fence; device grant handled above it.
6. awt: deregistered; worktree `/home/kureshii/.wt/idp-device-flow`
   removed (from outside, absolute paths); local branch deleted;
   `origin/feat/device-flow` retained as record.
