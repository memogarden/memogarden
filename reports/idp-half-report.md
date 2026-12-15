# Report — IdP half: RFC 8628 device flow (memogarden-idp)

Arrived 2026-12-15 night (parent-transcribed; source: idpkeystone-idp agent
final report). Status: LANDED, deploy parent-gated.

**Pinned device-client id: `cli_device_operator`** — public in OIDC; the api
half's accepted-`aud` allowlist and the Android half's hardcoded client id
consume this exact string.

## 1. Phase status — device flow: LANDED (deploy parent-gated)

| WORK item | Status |
|---|---|
| 1. Migration 0002 | done — **spec revision**: `devices` + `device_codes` already existed in `0001_initial.sql` §9/§10 ("schema ready in Phase 1", all §8.2 columns + indexes). 0002 is additive only: `device_codes.scope` (granted scope must survive to poll-time family minting) + `device_codes.family_id` (atomic-consume race guard, `auth_codes` pattern). No table DDL. |
| 2. Config constants | done — `DEVICE_CODE_TTL_SEC=600`, `DEVICE_POLL_INTERVAL_SEC=5`, `DEVICE_SLOW_DOWN_INCREMENT_SEC=5`, `DEVICE_USER_CODE_LENGTH=8`, Crockford alphabet + normalization map (I→1, L→1, O→0, U→V) in `src/config.ts` |
| 3. POST /device/authorize | done — new `src/flows/device.ts`; RFC 8628 §3.2 shape, per-IP progressive lockout on bad client probes |
| 4. GET/POST /link | done — session-gated; step-up REQUIRED on approve (`requireStepUpRedirect`); deny step-up-free; CSRF + same-origin + rate-limited code entry; metadata review (device name, client, requested_ip, scopes, expiry) |
| 5. /token device grant | done — replaced only the existing stub branch in `oidc_token.ts`; `authorization_code`/`refresh_token` paths byte-untouched |
| 6. Discovery | done — `device_authorization_endpoint` + device grant URI in `grant_types_supported` (two Phase 1 test assertions updated accordingly) |
| 7. /devices UI | done — `GET /devices`, `POST /devices/<id>/revoke` (spec §8.2 path style), `/devices/revoke-all`; immediate family kill; nav link added |
| 8. Cron | done — `sweepExpiredDevices` (90d-cap revocation + family pruning) in daily maintenance; `device_codes` pruning already existed |
| 9. Device client | done — `scripts/bootstrap-device-client.mjs` prints idempotent INSERT (fixed id `cli_device_operator`, `'[]'` redirect URIs, operator's verified domain); SQL emitted, NOT yet applied (gated) |
| 10. Tests | done — new `test/device-flow.test.ts` (12 tests); suite 35 → **47 green**, typecheck green |
| 11. Deploy + live verify | **NOT RUN — parent-gated** |

## 2. Commits — repo memogarden-idp (pushed: YES)

Branch `feat/device-flow` → sha `752195f` "feat: RFC 8628 device flow —
/device/authorize, /link approval, device grant, /devices UI" → FF-merged to
`main` (head re-check: `main == origin/main == 8941e87` before merge, zero
foreign commits) → pushed (`origin/main = 752195f`); branch also pushed.
Deploy sha: pending gate. Migration pending: `0002_device_flow.sql`
(2 additive ALTERs).

## 3. Test counts

Before 35 / after **47** (`npm run test`, 6 files, all green;
`npm run typecheck` clean, re-verified on merged main).

## 4. Live-verification transcript

NOT EXECUTED — gated. Resume checklist (in order):
1. `npx wrangler d1 migrations apply memogarden-idp-db --remote` (applies 0002)
2. `node scripts/bootstrap-device-client.mjs` → apply printed SQL:
   `npx wrangler d1 execute memogarden-idp-db --remote --command "<SQL>"`
   (idempotent)
3. `npx wrangler deploy`
4. Phase 1 login regression at `https://accounts.memogarden.net`, then
   device E2E (curl `/device/authorize` → `/link` browser
   sign-in/step-up/approve → poll tokens → `/devices` → revoke kills
   family). Rollback = redeploy `8941e87`.

## 5. Decisions-of-record (all `provisional(2026-12-15)`)

1. Device-client identity: bootstrap-script mechanism; exact id
   `cli_device_operator`; no redirect URIs; bound to operator's verified
   `ngjunsiang.me`; platform web client `cli_rEo4zcVMD5TCH6MJ` untouched.
2. Turnstile on /link: NOT applied — /link sits behind session +
   CSRF/same-origin + step-up; §10's mandatory list unchanged.
3. slow_down accounting: server stores a per-code `poll_interval` (starts
   5); poll sooner than `last_polled_at + poll_interval` → `slow_down`,
   interval escalates +5s per violation, `last_polled_at` restarts on every
   poll incl. slow_down.
4. `verification_uri_complete`: shipped (`${ISSUER}/link?user_code=XXXX-XXXX`).
5. Token-family mint timing: approval mints `devices` row (90d anchor);
   first refresh-token member minted at first approved poll
   (hash-only-at-rest); idle == absolute == `devices.expires_at` → 90d
   absolute non-rolling from approval preserved.
6. Consumed-code replay: plain `invalid_grant`, NO family revocation
   (task spec pins "a consumed code's family keeps refreshing per §6.3";
   differs from Phase 1's auth-code replay-revokes posture, deliberately).
7. Approved polls bypass pacing (tokens granted regardless of timing once
   approved).
8. /devices revocation needs no step-up (not in §6.2's list).
9. Foreign-user code entry returns the same generic not-found message (no
   code-existence oracle).
10. Migration 0002 scope: additive-only ALTERs as above.

## 6. Fence status

All held: staging stays down; Phase 1 byte-behavior (device grant landed in
the pre-existing isolated stub branch); §9.2 redirect rules (no URIs added,
web client untouched); step-up on approval REQUIRED (tested); IdP never
mints Core entities (`core_agent_id` NULL, tested); no secret material;
deploy gating (nothing deployed); push everything (zero foreign commits,
both branches pushed).

## 7. Open items

1. Deploy + live regression — parent-gated; operator presence needed for
   the Phase 1 login check.
2. Device client row not yet in prod D1 — `/device/authorize` will 401
   `unauthorized_client` until bootstrap applied.
3. api-half coordination: use `aud = cli_device_operator`; reconcile via
   slice report if the api half pinned differently.
4. Android device-flow lane: pending (parent).
5. awt worktree `~/.wt/idp-device-flow` + claim KEPT registered for the
   deploy resume; deregister after WORK 11 completes.
