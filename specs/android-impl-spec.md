# Implementer spec — Android half: K3 sub-part 3 (RFC 8628 device-flow login lane)

Repo: `~/memogarden/memogarden-android` (Kotlin 2.0 + Compose, minSdk 29,
targetSdk 35, Gradle). Slice context: IdP keystone + remote phone, retreat
deadline 17 Dec (today is 2026-12-16). You own K3 sub-part 3 of the slice
spec: a device-flow (RFC 8628) login lane in the Android app as a SECOND
auth mode beside the existing RFC-018 pairing key — pairing stays available
and untouched. The IdP half (device flow on the IdP) is LANDED + DEPLOYED +
LIVE (see READ FIRST #2). The api-side IdP-token Bearer lane is being built
RIGHT NOW by another implementer (api half) and is NOT yet deployed — your
acceptance is therefore SPLIT (see WORK Phase 6): (a) device-flow E2E
against the LIVE IdP is fully yours; (b) api-side Bearer acceptance is
PENDING and must be marked as such in your report. K3 is best-effort and
does NOT gate the retreat — the phone keeps working via its RFC-018 key
through K2 regardless. Read this spec top to bottom before touching
anything; it is self-contained — everything cites committed artifacts or
facts pinned by the parent (IdP contract verified live 2026-12-15/16).

## READ FIRST

1. `/home/kureshii/memogarden/notes/idp-keystone-remote-phone-spec.md` —
   the slice spec. §K3 sub-part 3 is your scope ("a login lane offering
   IdP device flow — request device code, show verification_uri +
   user_code, poll /token with interval + slow_down, store tokens
   (Keystore), attach as bearer on ApiClient calls (a second auth mode
   beside the RFC-018 pairing key; pairing remains available)"). §K2 names
   `mg.ngjunsiang.me` as the operator-fixed public hostname the phone
   reaches MemoGarden through.
2. `/home/kureshii/.wt/idp-keystone-orch/reports/idp-half-report.md` —
   the LIVE IdP contract (endpoints deployed to prod, decisions-of-record,
   the exact device client id, poll semantics, token shape). Its facts are
   re-pinned verbatim in ENVIRONMENT below; the report is the source of
   record if anything here looks off (then STOP and report the conflict).
3. Android repo conventions (all paths verified at main `57d8c83`):
   - `AGENTS.md` + `README.md` (repo root) — provider-node + trellis
     overview, key-custody rules ("AndroidKeyStore AES-GCM wrapping
     `pairing.bin`; the API key and claim token must never hit
     SharedPreferences, logs, or backups (`allowBackup=false`)"), build +
     emulator recipes, single-node-key ruling.
   - `app/src/main/java/net/memogarden/android/core/ApiClient.kt` — the
     network layer you extend: suspend functions over
     `withContext(Dispatchers.IO)`, org.json payloads, `ApiError(code,
     body)` (body truncated to 300 chars in messages), OkHttp client
     (connect 15 s / read 120 s), `X-API-Key` header on authed calls.
   - `app/src/main/java/net/memogarden/android/core/SecretStore.kt` —
     the custody pattern you mirror for tokens: one AES-256-GCM key in
     AndroidKeyStore (`KEY_ALIAS = "mg-master"`), iv-prefixed ciphertext
     in a `filesDir` file (`pairing.bin`), never SharedPreferences.
   - `app/src/main/java/net/memogarden/android/enroll/EnrollmentViewModel.kt`
     — the state-machine + polling idiom you mirror: sealed `State`
     interface, `MutableStateFlow`, one cancellable poll `Job`
     (`pollJob?.cancel()` before restart), 5 s `delay` pacing, transient
     network errors keep polling, terminal statuses end the loop.
   - `app/src/main/java/net/memogarden/android/MainActivity.kt` — the
     auth gate (`Paired → HomeScreen`, else `PairingScreen`); your second
     mode extends this surface.
   - `app/src/main/java/net/memogarden/android/core/Device.kt` —
     `displayName()` (manufacturer + model) and `fingerprint()` — reuse
     for `device_name`.
   - `app/src/main/java/net/memogarden/android/trellis/` +
     `NotificationSyncWorker.kt` — the notification slice (v0.2.1, LIVE):
     must not regress; its auth comes from the pairing key today.
   - `app/src/test/java/net/memogarden/android/trellis/` — unit-test
     conventions: pure JVM JUnit 4, backtick test names, logic factored
     out of Android-framework classes so it tests on the JVM; real
     `org.json:json:20240303` test artifact (android.jar's copy is
     stubbed). Framework halves (projection, SQLite, network, Keystore
     crypto) are exercised on the emulator, not unit-tested.
   - `app/src/main/AndroidManifest.xml` — `allowBackup="false"`,
     `usesCleartextTraffic="true"` (LAN pairing http); device flow talks
     to the IdP over https so no manifest change is expected.
4. `~/memogarden/docs/agents.md` — the operating handbook: §2 credential
   lanes (**never print or copy key material into docs, logs, or
   replies**; agents authenticate with API keys, never operator JWTs —
   the `/link` sign-in + step-up credentials are OPERATOR-held; you never
   enter them), §3 verification, §5 citizenship rules (verify-then-write,
   commit per repo, register write work with `awt register`).
5. `~/sysinfo/sharing/android-emulator-tooling.md` — emulator tooling on
   this machine (SDK path via `local.properties`; launch the AVD
   directly — the ZCode plugin's `start_emulator` hangs on Linux).

## ENVIRONMENT

- Repo `/home/kureshii/memogarden/memogarden-android`, branch `main`,
  HEAD `57d8c83` at spec-authoring time (parent-verified; the trellis
  v0.2.1 field fix is the HEAD commit). Clean tree. Remote:
  `github.com/memogarden/memogarden-android` (private). Re-verify at
  start (`git -C ~/memogarden/memogarden-android log --oneline -1`) and
  do not build on a divergent base.
- **Notification slice LIVE (v0.2.1)** — the trellis watch is field-
  deployed on the operator's realme. Regression fence: its tests stay
  green and its behavior unchanged (see FENCES).
- **IdP device flow is LIVE on prod `accounts.memogarden.net`** (IdP half
  landed + deployed + live-verified 2026-12-15; IdP repo `memogarden-idp`
  `main` = `752195f`, deployed worker version `b4eaa9c7`). Contract,
  pinned verbatim (consume EXACTLY this):
  - Device client id (hardcode it; it is a public OIDC identifier, safe
    to commit): **`cli_device_operator`**. Public client — NO secret, no
    redirect URIs (registered with `'[]'` URIs).
  - `POST /device/authorize` (form-encoded): `client_id=cli_device_operator`
    + `device_name` (a human label). Response JSON: `device_code`
    (43-char opaque), `user_code` (Crockford `XXXX-XXXX` format, e.g.
    `GC6Y-Y1FV`), `verification_uri` =
    **`https://accounts.memogarden.net/link`**, `verification_uri_complete`
    = `https://accounts.memogarden.net/link?user_code=<urlencoded
    user_code>`, `expires_in`: 600, `interval`: 5.
  - Approval page: the operator (signed-in session + step-up) enters the
    user_code at `/link` and approves/denies. user_code guessing is
    rate-limited like a credential (RFC 8628 §5.4).
  - Token poll: `POST /token` (form-encoded), `grant_type=urn:ietf:params:oauth:grant-type:device_code`
    + `device_code` + `client_id` (`client_id` REQUIRED — the poll must
    present the initiating client; mismatch → `invalid_grant`). No
    `Authorization` header, no `client_secret` (public clients only;
    sending either → `invalid_client`).
  - Poll error vocabulary (HTTP 400, JSON `{error, error_description}`):
    `authorization_pending` (keep polling), `slow_down` (escalate your
    interval +5 s per violation — the server mirrors this by storing a
    per-code interval that escalates +5 s per violation, with the pacing
    clock restarting on every poll including slow_down polls),
    `access_denied` (terminal), `expired_token` (terminal — past
    `expires_in`), `invalid_grant` (unknown code / client mismatch /
    already-consumed replay — terminal for your flow).
  - Approved poll → HTTP 200 JSON: `access_token`, `token_type: "Bearer"`,
    `expires_in`, `refresh_token`, `scope`, optional `id_token`.
  - Access token: `at+jwt` ES256, TTL 15 min (`exp − iat = 900`), claims
    `iss=https://accounts.memogarden.net`, `aud=cli_device_operator`,
    `sub=acc_<uuid>`, `username=ngjunsiang`, `device_id=dev_<uuid>`,
    `jti`, `client_id`, `scope`.
  - Refresh tokens: 90-day ABSOLUTE NON-rolling (idle == absolute ==
    `devices.expires_at`; refreshing does NOT extend the window), with
    ROTATION on every use — each refresh returns a NEW refresh token and
    the old one is spent — and reuse-revokes-family (presenting a spent
    refresh token revokes the whole family + device). Consequence: you
    must persist each rotated refresh token ATOMICALLY BEFORE any use,
    or a crash mid-rotation kills the family on the next attempt.
  - `POST /revoke` (RFC 7009): form `token` + `client_id` (both
    required) → 200; revokes the device + its live refresh family.
  - Poll pacing server-side detail that constrains you: approved polls
    bypass pacing (the server answers immediately once approved), but a
    SECOND concurrent poller on the same code can hit the lost-consume
    race, whose posture REVOKES the winner's family + device — so run
    exactly ONE poller per flow (one cancellable `Job`).
  - Discovery `GET https://accounts.memogarden.net/.well-known/openid-configuration`
    is live and includes `device_authorization_endpoint` + `token_endpoint`.
- **api-side IdP-token Bearer lane: NOT deployed** — the api half
  implementer is building it right now (operator-grade Bearer lane in the
  api auth middleware). `mg.ngjunsiang.me` tunnel + `/mg` surface are
  live, but Bearer-IdP acceptance there is pending the api half's deploy.
  Your E2E must not depend on it; see WORK Phase 6 for the split
  acceptance and the serve-both rule.
- Build: `JAVA_HOME=/usr/lib/jvm/java-17-openjdk ./gradlew assembleDebug`
  and `JAVA_HOME=/usr/lib/jvm/java-17-openjdk ./gradlew testDebugUnitTest`
  (repo root). `local.properties` (repo root) is machine-local — never
  commit or edit it.
- Emulator: AVD `medium_phone` (API 35); launch the AVD directly (the
  ZCode plugin's `start_emulator` hangs on Linux; `QT_QPA_PLATFORM=xcb`
  required). From the emulator, the host loopback is `10.0.2.2`; the
  emulator browser reaches `https://accounts.memogarden.net` (public
  internet).
- Baseline test count: run `testDebugUnitTest` at start and record the
  actual number as YOUR before-count (trellis suite green at `57d8c83`).
- No `awt` claims on this repo at spec-authoring time (parent-checked
  `awt list --repo ~/memogarden/memogarden-android` → none); re-check at
  start (see SHELL DISCIPLINE + AWT).

## WORK

Work in a registered awt worktree (see SHELL DISCIPLINE + AWT); branch
`feat/device-flow`. Commit per phase; `assembleDebug` + the FULL unit
suite green after every phase; FF-merge to `main` with a head re-check;
push everything. Conventions are house style, not suggestions: no DI, no
Room, no serialization plugins — org.json payloads, OkHttp, raw
coroutines; pure-JVM-factor anything you want to unit-test.

### Phase 0 — Baseline

1. Re-verify base: `git log --oneline -1` == `57d8c83` (or STOP + report
   if moved and the parent has not re-based you).
2. `awt list --repo ~/memogarden/memogarden-android` — no in-flight
   claims; then create + register your worktree.
3. Run `assembleDebug` + `testDebugUnitTest`; record the before-count and
   that the trellis suite is green.

### Phase 1 — DeviceFlowClient (IdP network + poll state machine)

New file(s) in `core/` (e.g. `DeviceFlowClient.kt` + a framework-free
poll-state piece). Contract = the ENVIRONMENT IdP block, verbatim:

1. `POST /device/authorize` with `client_id=cli_device_operator` +
   `device_name` (use `Device.displayName()`; add a stable discriminator
   if you judge it useful — record the choice). Parse the full response
   (all six fields; `interval` defaults to 5 if absent, per RFC 8628).
2. Poll `POST /token` grant
   `urn:ietf:params:oauth:grant-type:device_code` with `device_code` +
   `client_id`, honoring `interval` between polls; on `slow_down` add
   5 s to the interval (escalation is cumulative per violation, mirroring
   the server); `authorization_pending` continues; `access_denied`,
   `expired_token`, `invalid_grant` are terminal; a local deadline at
   `expires_in` from flow start ends the loop even without a server
   verdict. Transient network errors: keep polling within the deadline
   (mirror `EnrollmentViewModel`).
3. On approval parse the token response (`access_token`, `token_type`,
   `expires_in`, `refresh_token`, `scope`) — never log any of it.
4. `POST /token` grant `refresh_token` (`refresh_token` + `client_id`,
   no `scope` param — do not risk a downgrade) and `POST /revoke`
   (`token` + `client_id`).
5. Own OkHttp instance with sane timeouts (executor choice; connect 15 s
   reads fine — this is small-form traffic, not file upload).
6. Factor the pacing/transition logic as a pure, framework-free state
   machine (next-wait computation, escalation, terminal classification,
   deadline) so it unit-tests on the JVM like the trellis logic does.

### Phase 2 — Token custody + refresh plumbing

1. Store tokens Keystore-encrypted, mirroring `SecretStore`'s pattern
   (AndroidKeyStore AES-256-GCM master key, iv-prefixed ciphertext in a
   `filesDir` file — e.g. `idp_tokens.bin`; reuse the existing
   `"mg-master"` key or generate a second alias — executor choice,
   decision-of-record). Persisted fields: access token, access expiry
   (compute `now + expires_in` at mint), refresh token, scope, device
   name, instance URL for this mode. Never SharedPreferences; never
   logs; `allowBackup=false` already covers the file.
2. Rotation discipline (hard requirement): after a refresh exchange,
   persist the NEW refresh token atomically BEFORE any further use of
   the family; a refresh failing `invalid_grant` means the family is
   dead (rotation-reuse or the 90-day absolute lapse) — clear the stored
   tokens and revert to logged-out; never retry with the spent token.
3. Refresh policy (decision-of-record, `provisional(2026-12-16)`):
   check at use time against a small skew allowance (executor picks,
   ~30–60 s) and refresh before expiry; fall back to refresh-on-401 for
   clock drift; on refresh failure per (2) → logged-out.
4. Unit tests: stored-blob JSON round-trip (schema), expiry/skew
   decision logic, `invalid_grant` → clear-and-logout path (pure logic;
   the Keystore crypto half is emulator-verified in Phase 6).

### Phase 3 — ApiClient Bearer support + auth-mode resolution

1. Introduce a small auth credential type (e.g. `ApiAuth` =
   `ApiKey(key)` | `Bearer(token)` — executor names/shapes it) and thread
   it through the authed `ApiClient` call sites (`queryActiveNotificationsPage`,
   `pushEvents`, `uploadFile`) so the header is `X-API-Key` under pairing
   and `Authorization: Bearer <token>` under the IdP mode. **Pairing
   path byte-behavior unchanged**: every existing call site in pairing
   mode sends exactly today's headers.
2. An auth resolver the workers can call from WorkManager context
   (both stores are file-backed — no process-state dependency): returns
   the active mode's credential; IdP mode refreshes an expired access
   token before handing it out (Phase 2 policy).
3. Unit tests: header selection per mode (pure), resolver logic with a
   fake store.

### Phase 4 — UI: second auth mode

1. Extend the auth surface (today: `MainActivity` gates
   `Paired → HomeScreen` else `PairingScreen`) so the first-run screen
   offers BOTH: RFC-018 pairing (byte-identical flow) and IdP device
   flow (a Compose screen in `ui/` mirroring `PairingScreen` idioms:
   instance-URL entry for this mode — `https://mg.ngjunsiang.me` is the
   operator-fixed public hostname per the slice spec; a "sign in with
   device flow" action). Exact layout/wording: executor choice,
   decision-of-record.
2. Device-flow screen shows `verification_uri` + `user_code` (and the
   `verification_uri_complete` as an ACTION_VIEW link opening the
   browser with the code pre-filled), then live poll status
   (`Waiting`/`SlowDown`/terminal/`SignedIn` — your sealed states).
   Approval happens OUTSIDE the app: the operator completes sign-in +
   step-up + approve at `https://accounts.memogarden.net/link` from any
   browser (their own device, or the emulator's browser — but the agent
   NEVER enters operator credentials; docs/agents.md §2).
3. Login state model: both credentials may coexist; an ACTIVE mode
   decides what workers send. IdP login/logout must never delete or
   alter the pairing credential (`SecretStore.Pairing` untouched);
   pairing must remain fully available without re-pairing after IdP
   logout. Logout in IdP mode = `POST /revoke` + clear stored tokens +
   revert to pairing or the auth surface. Show the active mode in the
   Home screen (small, honest label).
4. Bump `versionCode` (+1) and `versionName` in `app/build.gradle.kts`
   for the slice (decision-of-record).

### Phase 5 — Lane integration

`MediaSyncWorker` + `NotificationSyncWorker` resolve the credential at
call time via the Phase 3 resolver instead of the raw pairing key alone.
Minimal diff; **trellis behavior in pairing mode must be byte-identical**
(single-flight passes, reconcile, journaling, dedupe keys untouched).
In IdP mode the lanes carry Bearer; until the api half deploys its lane
these calls will 401 — that is EXPECTED and honest: let it surface
through the existing failure reporting (`recentFailures`); do NOT
special-case, suppress, or auto-switch modes to hide it.

### Phase 6 — E2E + merge

Acceptance is SPLIT by design:

**(a) Device-flow E2E against the LIVE IdP — yours, required:**

1. Install on the `medium_phone` AVD. In the app: IdP mode → enter
   instance URL → start device flow → the app displays
   `verification_uri` + `user_code` and polls.
2. Operator approves at `https://accounts.memogarden.net/link` with the
   displayed user_code (OPERATOR step — you never handle their
   credentials). If the operator is unavailable, capture the app state
   through the `authorization_pending` arc and report the flow as
   code-complete-pending-approval rather than blocking.
3. App polls to success: `SignedIn` state, tokens persisted (verify via
   app state / a debug file-exists check — NEVER print tokens).
4. Bearer-attachment proof WITHOUT the api lane: run a trivial loopback
   echo server on the host (e.g. python http.server variant that echoes
   the `Authorization` header, on `127.0.0.1:<port>`), point the app's
   IdP-mode instance URL at `http://10.0.2.2:<port>`, trigger an
   ApiClient call, and record that the header arrived as
   `Authorization: Bearer <jwt>` — record PRESENCE + shape only, redact
   the token itself.
5. Host-side live cross-check of the remaining contract (mirrors the
   IdP half's method): curl-driven second flow — `POST /device/authorize`
   → operator approves → poll 200 → `POST /token grant_type=refresh_token`
   → 200 with a NEW refresh token → optional `POST /revoke`. Stage any
   token material in 0600 temp files, delete after use, never print it.

**(b) api-side Bearer acceptance — PENDING, mark it so in the report:**

- At E2E time, check whether the api half's lane deployed: with a fresh
  host-side access token, `curl -X POST https://mg.ngjunsiang.me/mg
  -H "Authorization: Bearer <token>" -d '{"op":"query",...}'` → HTTP 200
  means the lane is live; 401 means not yet (or a bad token — treat 401
  as not-live and say so).
- **Serve-both rule**: if the lane IS live when your E2E runs, one
  device approval serves both halves — do your (a) checks AND one
  operator-grade Bearer check against the real api, then DO NOT revoke
  the E2E device: report the `device_name` + approval time so the parent
  can run the full api check and revoke afterwards. If the lane is NOT
  live, revoke the E2E device after the arc (hygiene, `POST /revoke`)
  and report it revoked.

Then: full suite green → FF-merge to `main` (head re-check immediately
before) → push. Report per REPORT FORMAT (write it to
`/home/kureshii/.wt/idp-keystone-orch/reports/android-half-report.md`
AND return it as your final message).

## FENCES

- **Notification slice must not regress**: the full unit suite (incl.
  all trellis tests) stays green; `trellis/` logic (reconcile, ShelfDiff,
  EventKeys, dedupe, single-flight) untouched except the minimal
  Phase-5 auth-resolution diff; pairing-mode behavior byte-identical.
- **Pairing mode byte-behavior unchanged**: `EnrollmentViewModel` flow,
  `SecretStore.Pairing` schema, and every existing call site's headers
  in pairing mode are exactly today's; UI changes are ADDITIVE only.
  IdP login/logout never deletes pairing credentials.
- **No secrets in git or logs**: no token material, device_codes, user
  codes under test, refresh tokens, or operator credentials in commits,
  logs, or reports (transcripts redact to presence/shape). Client ids
  (`cli_device_operator`) are public OIDC identifiers — safe to commit.
  Tokens live ONLY in AndroidKeyStore-encrypted storage;
  `allowBackup=false` stays.
- **One poller per device flow** (the lost-consume race revokes the
  winner's family + device — ENVIRONMENT contract).
- **Suites green before merge**; FF merge with a head re-check
  immediately before each merge; **push everything**.
- **Stop + report on foreign commits** in your push range — never push
  a concurrent session's commits.
- `local.properties` and any keystore/signing material are machine-local
  — never commit.
- K3 is best-effort: if the deadline cuts, landed phases stand alone —
  the phone keeps working via its RFC-018 key.

## SHELL DISCIPLINE + AWT

Ratified shell rules (from `~/.zcode/AGENTS.md` §"Shell discipline";
hooks are parent-session-scoped, so your shell may NOT be covered by the
bash-guard — these rules are the only guard, follow them exactly):

- Run kill/pkill in their OWN invocation — nothing after them in the
  same command. A mid-chain kill can silently void the entire remainder
  of the chain (exit 0, no output — reproduced 4×, 2026-11-30→12-04).
- Kill by explicit pid captured in a prior command. Scope `-f` patterns
  to unique identifiers (e.g. a scratch root path), never a module or
  binary name shared with live services — a broad `pkill -f` has killed
  a LIVE production daemon alongside a scratch one.
- Verify kills in a SEPARATE follow-up command using
  `ps -eo pid,cmd | grep "[p]attern"` — `pgrep -f` matches its own
  wrapper shell, so pgrep-based liveness checks lie.
- Recursive deletes (`rm -r*`, `git worktree remove`) use ABSOLUTE
  literal paths; never end a compound command inside a directory a
  later step deletes — `cd` out (or `git -C <abs>`) first; remove
  worktrees from outside the tree, after echoing `pwd`.
- No foreground `sleep` ≥25 s; wait on conditions with bounded polling
  loops in background tasks (the device-flow poll loop is coroutine
  `delay` inside the app — that is fine; this rule is about YOUR shell).

awt — the four obligations (from the `awt` skill; full protocol
`~/sysinfo/PROTOCOLS.md` §"Agent worktrees"):

1. Register every worktree you create, immediately:
   `git -C ~/memogarden/memogarden-android worktree add <path> -b
   feat/device-flow` then `awt register --path <path> --task "<task>"
   --agent zcode`.
2. Heartbeat long work: `awt heartbeat --path <path>` before ending any
   turn where you made progress, if the work may outlive the claim TTL.
3. Check for in-flight work BEFORE starting on the repo:
   `awt list --repo ~/memogarden/memogarden-android` — another agent may
   hold claims.
4. Deregister when done, whatever its fate: `awt deregister --path
   <path> --unlock`, then `git worktree remove <path>` ONLY if you
   created it and it is no longer needed. NEVER delete or `rm -rf` a
   worktree you did not create — stale ones go through the sweep flow
   (`awt sweep` → `awt ui` → user-approved `awt remove`).

## REPORT FORMAT

End with a structured report (file `reports/android-half-report.md` in
the orchestrator worktree + your final message) containing, in order:

1. **Phase status** — each of Phase 0–6: landed / blocked / not-started,
   one line why; acceptance (a) vs (b) states explicit — (b) is PENDING
   unless the serve-both rule fired.
2. **Commits** — repo (`memogarden-android`), branch, each sha, one-line
   message, pushed yes/no.
3. **Test counts** — before / after via `testDebugUnitTest`; note the
   trellis subset explicitly green.
4. **Live-verification transcript** — one line per check:
   `command → expected → actual`. Required lines: the app-driven device
   arc (request → user_code shown → operator approval → poll 200 →
   tokens stored), the Bearer-attachment echo proof (header presence,
   redacted), the host-side refresh-rotation cross-check, the
   api-lane-liveness probe (200 or 401), and the revoke disposition
   (revoked, or left un-revoked for the parent with device_name + time).
5. **Decisions-of-record** — each marked `provisional(2026-12-16)`:
   token-store mechanism + key alias, refresh policy (skew, at-use +
   401 fallback, invalid_grant → logout), auth credential type + worker
   resolution, UI shape (mode entry, active-mode label), device_name
   scheme, versionCode/Name bump, discovery-vs-hardcoded endpoint
   choice, plus any others you made.
6. **Fence status** — each fence: held / violated (NEVER silent about a
   violation).
7. **Open items** — anything left for the operator or parent: the
   pending api-side Bearer acceptance check (with the un-revoked device
   details if serve-both), operator UI-lookover of the new screens, the
   15-min access-TTL refresh arc if not live-exercised, trellis-in-IdP-
   mode 401 behavior until the api lane deploys, …
