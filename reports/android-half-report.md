# Android half report — K3 sub-part 3 (RFC 8628 device-flow login lane)

Repo `memogarden/android` (memogarden-android), branch `feat/device-flow`,
merged FF to `main` and pushed. Recovery session: predecessor landed
Phases 1–5 as six commits before dying (host app restart); this session
audited them, landed one audit fix, ran Phase 6, merged, pushed.

## 1. Phase status

- **Phase 0 (baseline)** — landed (predecessor; this session re-verified
  base `57d8c83`, clean tree, sole awt claim). The predecessor's
  before-count is unrecoverable; this session's working count recorded
  below.
- **Phase 1 (DeviceFlowClient + pure poll machine)** — landed
  (`9d58f60`), audited against the pinned IdP contract: all six
  /device/authorize fields parsed (interval defaults 5, expires 600),
  poll sends grant+device_code+client_id with NO Authorization header /
  NO client_secret, slow_down escalates +5 s cumulatively, terminal
  vocabulary + local deadline + transient-keep-polling, refresh grant
  carries no scope param, RFC 7009 revoke. PASS.
- **Phase 2 (token custody + refresh plumbing)** — landed (`49a92f5`),
  audited: AndroidKeyStore AES-256-GCM (own alias `mg-idp`),
  iv-prefixed ciphertext in `filesDir/idp_tokens.bin`, never
  SharedPreferences/logs; atomic temp+rename saves so a rotated refresh
  token lands BEFORE any further use; `invalid_grant`/rotation-unsafe →
  clear + logged out; 60 s at-use skew + 401 fallback policy. PASS.
- **Phase 3 (ApiAuth + resolver)** — landed (`36ba6eb`), audited: sealed
  `ApiAuth` (ApiKey → `X-API-Key`, Bearer → `Authorization`), pairing
  path wire-identical, file-backed `AuthResolver` callable from
  WorkManager, single 401-fallback refresh+retry with a once-per-pass
  budget. PASS.
- **Phase 4 (UI: second auth mode)** — landed (`4ec9466`), audited:
  first-run AuthScreen offers both lanes behind a compact switch
  (default pairing, byte-identical), DeviceFlowScreen shows
  verification_uri + user_code + ACTION_VIEW link on
  verification_uri_complete + live poll status, Home gains an
  active-mode label + IdP sign-out, IdP login/logout never touch
  `SecretStore.Pairing`. **versionCode/Name bump WAS landed: 3 → 4,
  0.2.1 → 0.3.0.** PASS.
- **Phase 5 (lane integration)** — landed (`2f13962` + `154d4cf`),
  audited: both workers resolve via AuthResolver at call time; trellis
  logic (reconcile, ShelfDiff, EventKeys, dedupe, single-flight)
  untouched; 401s surface through existing failure reporting, never
  suppressed. PASS.
- **Audit fix (this session)** — `f867b23`: the device-flow poll loop
  swallowed `CancellationException` (mirrored idiom), turning a cancelled
  600 s poll Job into a hot spin on Main; both catches now rethrow.
- **Phase 6(a) device-flow E2E** — app half **DONE live** (below); the
  host-side refresh-rotation cross-check is **PENDING-APPROVAL** (three
  host codes expired unapproved; the operator approved once, then went
  unreachable). Terminal arcs (expired_token, local deadline, in-app
  failure state) were live-verified on the expired codes.
- **Phase 6(b) api-side Bearer acceptance** — **PENDING-APPROVAL**. The
  api lane IS deployed + live (api half report: accepted-aud includes
  `cli_device_operator`), but no usable host-side token could be minted
  without an operator approval, so the liveness probe with a real Bearer
  token did NOT run. No device was left un-revoked: the one approved E2E
  device was revoked through the app's own logout arc (details below),
  so the parent must mint a fresh device for the full check.
- **Merge/push** — done: FF `57d8c83..f867b23` onto main (head re-check
  immediately before: main at `57d8c83`, clean), pushed main + branch.

## 2. Commits

Repo `memogarden-android`. Branch `feat/device-flow` (all pushed; main
FF-merged to `f867b23` and pushed):

| sha | message | author | pushed |
|---|---|---|---|
| `9d58f60` | feat: RFC 8628 device-flow client + pure poll state machine | predecessor | yes |
| `49a92f5` | feat: IdP token custody + refresh plumbing | predecessor | yes |
| `36ba6eb` | feat: ApiAuth credential type + auth resolver; ApiClient carries either header | predecessor | yes |
| `4ec9466` | feat: device-flow login UI — second auth mode beside pairing (versionCode 4, 0.3.0) | predecessor | yes |
| `2f13962` | feat: lanes resolve the active credential at call time | predecessor | yes |
| `154d4cf` | feat: reach the IdP lane from a paired Home screen | predecessor | yes |
| `f867b23` | fix: rethrow CancellationException in the device-flow poll loop | recovery session | yes |

No foreign commits in the push range (`57d8c83..f867b23` all part of this
task).

## 3. Test counts

`testDebugUnitTest` (Gradle, JVM): **52 tests, 0 failures** — this
session's working count (the predecessor's before-count is
unrecoverable; `52 − 27 new = 25`, matching the spec's "trellis suite
green at 57d8c83", so the trellis baseline was 25).

- Trellis subset explicitly green (25): ReconcileTest 7, EventKeysTest 5,
  ShelfDiffTest 5, DeepLinkTest 4, NotificationEventFactoryTest 4.
- New device-flow subset (27): DeviceFlowPollTest 11, IdpSessionPolicyTest 5,
  IdpTokensJsonTest 4, AuthDecisionTest 5, ApiAuthTest 2.

## 4. Live-verification transcript

Times are host time 2026-12-16 (emulator device clock runs −8 h).

| check | command/act | expected | actual |
|---|---|---|---|
| App device arc — request | Install v4 APK on medium_phone; app → sign-in card → device-flow screen → instance URL → start flow | /device/authorize 200, six fields, code displayed | code shown (Crockford XXXX-XXXX), status "waiting — open the approval page…", poll interval honored |
| App device arc — approval + poll 200 | Operator approved at accounts.memogarden.net/link ~02:03 (their session/step-up; agent never touched credentials) | next app poll → 200 → SignedIn | SignedIn reached < 60 s after code display; Home label "MemoGarden account (device flow) · unknown Android SDK built for x86_64"; `idp_tokens.bin` (0600) in filesDir |
| Bearer-attachment echo proof | App IdP-mode instance URL = `http://10.0.2.2:8765` (host echo server, 127.0.0.1); trellis reconcile-on-start pass | `Authorization: Bearer <jwt>` arrives on both authed call sites | capture.log (0600): `POST /mg auth=PRESENT scheme=Bearer token_len=594 token_head=eyJhbG... [REDACTED]` and same for `/api/v1/providers/mg-android/push`; two full pass pairs captured |
| Trellis pass in IdP mode | Same pass, against echo | well-formed empty result processed | `notifs: active=0 shelf=0 posted=0 updated=0 retracted=2 events=0` (retracted 2 stale shelf entries; no special-casing) |
| Logout arc | Home → "Sign out of the MemoGarden account" (~02:24) | POST /revoke best-effort + tokens cleared + revert to pairing; pairing untouched | label reverted to "Pairing key"; `idp_tokens.bin` GONE; `pairing.bin` intact (mtime predates session); workers revert to pairing |
| Poll pending arc (host) | curl POST /token device grant (contract-exact form) | 400 `authorization_pending` while unapproved | observed ×200+ across three flows |
| Poll terminal arc (server) | poll past expires_in | 400 `{"error":"expired_token"}` | observed twice (one-shot curl on an expired code; poller's 108th poll caught it at the wire, ahead of the local deadline) |
| App terminal arc | app flow left unapproved past expiry | in-app failure state | "Sign-in failed: The code expired — start again for a fresh one"; overlay stays, Cancel works |
| /device/authorize contract (host) | curl, `client_id=cli_device_operator` + device_name | 43-char device_code, interval 5, expires 600, all six fields | exact |
| **api-lane liveness probe (6b)** | **NOT RUN — no usable host-side token (approval never came)** | 200 from an operator endpoint with fresh Bearer | **PENDING-APPROVAL** (lane itself confirmed live by api half: accepted-aud includes `cli_device_operator`) |
| **Refresh-rotation cross-check (host)** | **NOT RUN — pending approval** | 200 with a NEW refresh token | **PENDING-APPROVAL** (rotation covered by 9 JVM tests; IdP half verified it live) |
| Revoke disposition | logout arc revoked the single approved E2E device | n/a | device `unknown Android SDK built for x86_64` (emulator displayName), approved ~02:03, **REVOKED ~02:24 via app logout** — nothing left un-revoked |

## 5. Decisions-of-record (all `provisional(2026-12-16)`)

- **Token-store mechanism + key alias**: second AndroidKeyStore alias
  `mg-idp` (independent of pairing's `mg-master`), ciphertext in
  `filesDir/idp_tokens.bin`, atomic temp+rename saves (rotation must
  land before use).
- **Refresh policy**: at-use refresh inside a 60 s skew window;
  refresh-on-401 fallback (one forced refresh + one retry per op,
  once-per-pass budget per worker pass); `invalid_grant` or a 200
  without rotation → family dead → clear tokens + logged out; other
  failures transient, stored tokens kept.
- **Auth credential type + worker resolution**: sealed `ApiAuth`
  (`ApiKey` → `X-API-Key` / `Bearer` → `Authorization: Bearer`), pure
  `header()`; `AuthResolver` (file-backed, WorkManager-safe) resolves
  the active mode from a non-secret `auth_mode` pref + credential
  presence; dead IdP family reverts to pairing.
- **UI shape**: first-run AuthScreen = compact mode switch, default
  pairing (byte-identical PairingScreen); paired Home gains an additive
  "Also sign in with a MemoGarden account" overlay entry (auto-dismiss
  on SignedIn, Cancel affordance); Home "Sign-in" card = honest
  active-mode label + sign-out / sign-in actions; instance URL field
  prefilled `https://mg.ngjunsiang.me`.
- **device_name scheme**: `Device.displayName()` plain (manufacturer +
  model), no discriminator — emulator reported as "unknown Android SDK
  built for x86_64". Limitation noted: two identical phone models
  produce identical names; the IdP's device_id distinguishes them
  server-side. Host-side cross-check flows used `android-e2e-host`
  (never approved).
- **versionCode/Name**: 3 → 4, 0.2.1 → 0.3.0 (landed by predecessor,
  audited).
- **Discovery vs hardcoded endpoints**: HARDCODED to the pinned issuer
  `https://accounts.memogarden.net` (single-operator deployment;
  discovery not consulted at runtime; approval URLs always come from
  the /device/authorize response).
- **Poll pacing**: wait the negotiated interval before every poll
  including the first; `slow_down` escalates +5 s cumulatively; local
  deadline at flow-start + expires_in; a server verdict at the wire
  wins over local expiry; exactly ONE cancellable poll Job per flow
  (`DeviceFlowViewModel`), CancellationException rethrown (f867b23).
- **IdP logout order**: clear stored tokens FIRST (clean when offline),
  then best-effort POST /revoke with the refresh token.

## 6. Fence status

- **Notification slice must not regress** — HELD (trellis logic
  untouched except the auth-resolution diff; 25 trellis tests green;
  live pairing-mode pass behavior unchanged).
- **Pairing mode byte-behavior unchanged** — HELD (`X-API-Key`
  wire-identical via ApiAuth.ApiKey; `SecretStore.Pairing` schema
  untouched; `pairing.bin` byte-count + mtime intact through the whole
  live arc; EnrollmentViewModel untouched; UI changes additive).
- **No secrets in git or logs** — HELD for commits, logs, and this
  report: no token material, device codes, or user codes; echo capture
  redacts to scheme+shape at capture time. NOTE: user codes of
  in-flight flows were relayed through INTERIM coordinator messages on
  the parent's explicit instruction (the RFC 8628 approval channel);
  all such codes expired unconsumed except the one the operator
  approved.
- **One poller per device flow** — HELD (app: one cancellable Job; host:
  one poller script per code; expired-code probes were single one-shot
  polls on dead codes).
- **Suites green before merge; FF with head re-check; push everything** —
  HELD.
- **Stop + report on foreign commits** — HELD (none found).
- **local.properties / signing material machine-local** — HELD
  (untouched).

## 7. Open items

1. **api-side Bearer acceptance (parent)**: mint a fresh device
   (operator approval at accounts.memogarden.net/link), then
   `curl -X POST https://mg.ngjunsiang.me/mg -H "Authorization: Bearer <at>" -d '<operator op body>'`
   → expect 200; exercise refresh rotation host-side
   (`grant_type=refresh_token`, new refresh token ≠ old — never present
   the spent one); `POST /revoke` afterwards. The lane is confirmed
   live (api half report, accepted-aud includes `cli_device_operator`).
2. **Operator UI lookover** of the three new surfaces (first-run mode
   switch, DeviceFlowScreen, Home Sign-in card) before this ships to
   the realme — merge is done; UI gating is operator-lookover per the
   working agreement.
3. **15-min access-TTL refresh arc** not live-exercised (tokens are
   sealed in Keystore; rotation logic unit-tested; IdP half verified
   refresh live). First real IdP-mode session on a physical device will
   exercise it.
4. **Trellis-in-IdP-mode against the real api**: expected to work now
   that the lane is live, but only observed against the loopback echo.
   A real IdP-mode session will confirm (any failures surface honestly
   through `recentFailures`).
5. **Pending-approval attempts for the record**: three host-side codes
   (`android-e2e-host` ×2) and one second app code expired unapproved
   between ~02:20–02:47; the operator approved the first app code
   within a minute (watching the emulator window) then went
   unreachable. Per spec the flow parked as code-complete-pending-
   approval instead of blocking.
6. **AVD state**: medium_phone retains the untouched pairing credential
   (instance `http://10.0.2.2:17400`, dev-only) + the v4 APK. E2E
   scratch (`/tmp/mg-hostflow`) deleted; echo evidence kept at
   `/tmp/mg-echo/capture.log` (0600, redacted); emulator shut down.
