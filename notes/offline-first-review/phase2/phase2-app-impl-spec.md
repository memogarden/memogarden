# Phase 2 (Android satellite app) — implementation specification

**Status:** COMPLETE — parent-reviewed 2026-12-29. Reviewer verified
the wire contracts (§2a/§2b) line-by-line against the as-built core
(intake route + EnrollRequest fields, claim response, attestation_id
derivation, DrainRequest, identity proof string, empty-capabilities
warning) and all ten locked §12 constants against
`tests/test_satellite_vectors.py`; one correction applied (§4.6 step 6:
live vs vector key_id). Operator lookover items: §7.
**Written:** 2026-12-29. **Scope:** the standalone `:satellite` Gradle
application module in `memogarden-android` — registration, TLS listener,
handshake endpoint, capability gate, outbox + drain worker (mock-core
tested), drain-state, Compose UI. Live drain E2E is Phase 4 (ruling R2).
**Worktree:** `/home/kureshii/.wt/satellite-phase2-app` (branch
`feat/satellite-app`, base `0cfbcb2`, identical to `main` at writing
time). Subagents commit there; the parent reviews and pushes.
**Anchors:** `spec:L` = `plan/satellite_handshake_specification_v0_3.md`
(abs: `/home/kureshii/memogarden/plan/satellite_handshake_specification_v0_3.md`);
`core:<file>:L` = `/home/kureshii/memogarden/memogarden-api/<file>`;
`recon-core §X` = the parent-verified recon
`/home/kureshii/.wt/satellite-phase2-docs/notes/offline-first-review/phase2/phase2-recon-protocol-core.md`;
`recon-android §X` = `/home/kureshii/.wt/satellite-phase2-docs/notes/offline-first-review/phase2/phase2-recon-android-repo.md`.
App-repo file anchors are relative to the repo root
(`/home/kureshii/memogarden/memogarden-android/`). Every wire string is
either quoted with an anchor or marked `DEFINED-BY-THIS-SPEC`.

---

## 0. Artifacts of record + rulings

### 0.1 Committed artifacts of record (the semantic source of truth)

1. `plan/satellite_handshake_specification_v0_3.md` — WIRE TRUTH for
   everything the satellite serves or verifies: §3 (encodings, canonical
   strings, ext policy), §4 (registration payload, CA policy, custody),
   §5 (capability gate, drain-state obligation), §6 (discovery, port,
   EADDRINUSE), §7 (handshake: gate order, response doc, CORS, taxonomy),
   §8 (freshness/relay), §11 (lifecycle: specialUse FGS, cert lifecycle,
   TLS 1.2/1.3), §12 (LOCKED vectors — canonical strings, signatures,
   seeds, negatives). Implementers reproduce §12's canonical strings and
   signatures byte-for-byte from the published seeds.
2. Recon reports (parent-verified 2026-12-29, committed in this docs
   worktree): `recon-core` (registration sequence §A, crypto material
   §B, listener obligations §C, capability §D, drain-state §E,
   discovery §F, vectors §G, divergences §H, risks §I, deliverables §J)
   and `recon-android` (build facts §A, `:app` architecture §B,
   background execution §C, tests §D, spike walkthrough §E, Phase-0
   procedures §F, keystore platform facts §G, module-layout evidence §I).
3. Core as-built, api repo `main` (satellite work landed `562bc6c..e35a10f`):
   `api/enrollments.py` (intake gates, approval mint, claim response),
   `api/instance_identity.py` (canonical-string builders, grammars, leaf
   mint), `api/ed25519_group.py` (small-order hygiene reference),
   `api/semantic.py` (`POST /mg/drain` :234, `POST /mg/satellite-capability`
   :329), `api/handlers/drain.py` (drain semantics + per-record statuses),
   `api/schemas/drain.py` (`DrainRequest`), `api/schemas/enrollment.py`
   (`EnrollRequest`/`EnrollWants`/`ClaimRequest`), `api/middleware/platform.py`
   (`/-/identity` :717–779), `tests/test_satellite_vectors.py` (locked
   constants :54–169).
4. `plan/rfc_018_app_enrollment_v1.md` (enrollment lifecycle; 2026-12-28
   amendment block, satellite profile, flagged for operator lookover),
   `plan/rfc_004_package_deployment_v2.md` §12.2 (`type` field
   amendment), client-platform spec
   `plan/client_platform_specification_v0_1.md` §7.3 (`POST /mg/drain`
   contract — the drain grammar the satellite speaks).
5. Android repo `main` (`0cfbcb2`): `AGENTS.md` (house rules incl. the
   single-node-key ruling :10–12 and custody rule :22–24), `:app` build
   file (`app/build.gradle.kts`), custody precedent
   `app/src/main/java/net/memogarden/android/core/SecretStore.kt`
   (alias `mg-master`, AES-256-GCM, iv-prefixed `pairing.bin`),
   `core/IdpTokenStore.kt` (atomic temp+rename saves). Test style: 11
   pure-JVM JUnit 4 files, no Robolectric, no instrumented tests
   (recon-android §D).
6. Phase-0 records: `notes/offline-first-review/phase2/phase0-spike/protocol.md`
   (run-as transfer §8, exit codes §9, cautions §10/§11, gotchas App A)
   and `results.md` (P1–P5 ALL LIVE, freezer never bit, teardown);
   `notes/offline-first-review/phase2/platform-facts-android-keystore-2026-12-28.md`
   (Ed25519 API 35+, NEVER StrongBox, Conscrypt-only, digest pitfall);
   spike branch `feat/phase0-spike` commit `e89bde2` — read ONLY via
   `git -C /home/kureshii/memogarden/memogarden-android show feat/phase0-spike:<path>`.
7. Structural precedent: `notes/offline-first-review/phase2/phase1-core-impl-spec.md`
   (register/density model for this document).

### 0.2 Operator rulings of record (bind the design; verbatim intent)

**R1 — LAYOUT.** The satellite is a STANDALONE Gradle application module
`:satellite` in `memogarden-android` with its own `applicationId`,
process, UID and KeyStore namespace — the spike's proven shape. The
existing `:app` (media provider) stays UNTOUCHED: no foreground service,
no BouncyCastle, no manifest changes in `:app`. Small helpers are
duplicated into the satellite rather than extracted to a shared module.
A second enrolled key on the device is accepted; the repo's
"single node key ruling" (`memogarden-android/AGENTS.md:10-12`) is
re-taken for this case as: **a satellite is a server-class registration
by ratified spec design, not a per-lane provider key.** (Evidence for the
fork: recon-android §I — BC deps + FGS permission would attach to the
media app; keystore namespaces are per-app/per-UID; the spike already
proved a separate module builds in this repo with a one-line settings
change.)

**R2 — DRAIN LANE.** Phase 2 builds a REAL durable outbox, drain worker
and drain-state endpoint coded against the documented `POST /mg/drain`
contract (client-platform spec §7.3; core as-built
`api/handlers/drain.py` + `api/schemas/drain.py`), unit-tested with a
mock core. Live drain end-to-end lands in Phase 4 after a small core
slice admits satellite-class keys on that route — filed as **"follow-up
core slice: /mg/drain admits satellite-class keys"** = api repo issue
**#115** (do not design the
core change beyond stating the contract the device speaks, §2a.5).
Registration, TLS, handshake and the capability gate are verified live on
prod in this phase.

**R3 — RE-ATTESTATION.** Ship WITHOUT renewal. The app shows attestation
validity in its UI (DEGRADED when lapsed per A8) and keeps a
renewal-client interface stubbed; the core lane + device renewal client
is a follow-up slice = api repo issue **#116**. Evidence for
shipping without it: the re-attestation/leaf-re-issue lane has zero
core-side code (recon-core §A6/§H1, grep empty 2026-12-29); leaf validity
is 1825 d (`core:api/config.py:344-346`) and expiry never gates
recognition (A8) — a device works for years without the lane.

### 0.3 Parent defaults P1–P9 (adopt/deviate)

| # | Default | Verdict | Note |
|---|---|---|---|
| P1 | `applicationId`/namespace `net.memogarden.satellite`; minSdk 35, compile/target 35; Kotlin 2.0.21 / AGP 8.7.3 / Gradle 8.9; versionCode 1 / versionName "0.1.0"; `allowBackup=false` | **ADOPT** | minSdk 35 is forced by the platform facts: Ed25519 AndroidKeyStore keys are API 35+ (`platform-facts-android-keystore-2026-12-28.md:21-23`; spec:156-164). Version/tool pins match the repo (`recon-android §A`: root `build.gradle.kts:1-5`, `gradle-wrapper.properties:3`). |
| P2 | Core base URL operator-entered, default `https://mg.ngjunsiang.me`, system CAs only — no internal-CA/LAN front-door trust wiring this phase | **ADOPT** | The tunnel domain is the repo's existing UI default (`app/.../ui/DeviceFlowScreen.kt:47,75`, recon-android §B1); the phone has no resolvable LAN name and the raw-IP Host allowlist is closed (`memogarden-offline-first-phase1.md:43-46` via recon-android §H). |
| P3 | Origin allowlist = the configured core base URL's origin, always allowlisted, + operator-editable extra origins persisted in satellite state | **ADOPT** (source is DEFINED-BY-THIS-SPEC) | The spec requires the Origin gate but names no serving config ("the instance's app origins — tunnel + LAN names", spec:507-508); Phase-1 explicitly deferred "Origin allowlist serving config" (`phase1-core-impl-spec.md:313-319`). Match rule: exact scheme+host+port string match against the `Origin` header value. A core-served allowlist stays a future item (§6). |
| P4 | At claim, the device VERIFIES the attestation signature against the instance pubkey pinned from `GET /-/identity` (nonce proof verified) during the enrollment session, before storing anything | **ADOPT** (reading (b) of recon-core §H8) | Costs one signature check; makes the §5 offline anchor self-consistent (the device then KNOWS its held instance pubkey is instance-signed). The spec only says "stores the attestation" (spec:315-319); §2's TOFU rejection implies the device-side check. |
| P5 | Provisional defaults never hard-coded as assumptions: 7401 is the default port but a named constant; capability/attestation validity read from the documents, never assumed 7 d/90 d | **ADOPT** | Port, capability 7 d, attestation 90 d are all `provisional(2026-12-28)` (spec:445-447, 387-388, 321-323, 1253-1256, 1264-1267). The satellite never decides lapsed-ness from a constant — it compares document `expires_at` against the device clock. |
| P6 | NO read cache or pass-through read relay in Phase 2. Phase-2 data surface = outbox enqueue (`outbox` scope) + drain-state (`read` scope) only | **ADOPT** | Recon-core §D3: the data-API surface is deliberately out of the spec's scope; Phase 3 owns the read side once PWA read needs are known. Drain-state reads ride `read` (spec:431-432). |
| P7 | Thinnest viable storage per repo precedent: raw SQLite for the outbox (trellis `trellis_state.db` precedent), a KeyStore-wrapped state file for secrets (SecretStore.kt / pairing.bin precedent) | **ADOPT** | SecretStore pattern quoted verbatim in recon-android §B2; raw-SQLite precedent `trellis/TrellisState.kt` (schema v2, onUpgrade ALTER). |
| P8 | House style: pure-JVM framework-free protocol logic under JUnit; Android halves device-verified; org.json + OkHttp + BouncyCastle bcprov/bcpkix 1.78.1 + the spike's packaging exclude; no Ktor/DI/serialization plugin | **ADOPT with one addition** | Test-only addition: `com.squareup.okhttp3:mockwebserver:4.12.0` (same version train as OkHttp, testImplementation only) — R2 mandates mock-core drain tests and MockWebServer is the minimal harness for them; it is not a runtime framework and violates nothing the P8 list protects. Justified here rather than deviated. |
| P9 | Ed25519 signing key: AndroidKeyStore Ed25519 is PRIMARY, but keystore Ed25519 signing has never been exercised on the target device (Phase 0 used only the P-256 key). Design an explicit fallback + precise detection | **ADOPT — designed in D4 (§3 S2)** | Short version: attempt keystore Ed25519 generation + a sign/verify smoke round trip at first-run key creation; on failure fall back to a BouncyCastle SOFTWARE Ed25519 key sealed in the Keystore-wrapped state file (same custody lane as the API key), gated behind explicit operator consent in the UI, backing recorded in satellite state and surfaced. The algorithm NEVER changes — the core's mint verification is Ed25519-only (`core:api/instance_identity.py:509-513`), so a P-256 fallback would fail intake by construction; the fallback only changes WHERE the private key lives (software-wrapped, non-exportability lost, flagged). Full design + rationale at D4. Operator lookover item (§7.2). |

---

## 1. System shape

### 1.1 Module layout

A new Gradle application module `:satellite` in the `memogarden-android`
repo (ruling R1). The repo's `settings.gradle.kts` gains exactly one line
— `include(":satellite")` — mirroring the spike branch's one-line diff
(recon-android §A: "`git diff main feat/phase0-spike -- settings.gradle.kts`"
is one line). Root plugin versions are reusable as-is (declared
`apply false` at root, `recon-android §A`). `:app` is untouched. A
gitignored `local.properties` (`sdk.dir=/home/kureshii/.local/android-tools`)
must exist in the worktree or Gradle fails (`recon-android §A` end).

Source tree (paths relative to the repo root; all created fresh):

```
satellite/
  build.gradle.kts
  src/main/AndroidManifest.xml
  src/main/java/net/memogarden/satellite/
    proto/     CanonicalStrings.kt  Grammar.kt  Capability.kt  VectorFixtures.kt   (pure JVM)
    crypto/    IdentityKeys.kt  CsrBuilder.kt  Ed25519Verifier.kt              (AndroidKeyStore + BC)
    net/       CoreHttpClient.kt  EnrollmentClient.kt  InstancePin.kt  DrainClient.kt
    server/    Http.kt  SatelliteServer.kt  IdentityEndpoint.kt  DataEndpoints.kt
    store/     SatelliteState.kt  OutboxStore.kt
    drain/     DrainWorker.kt  DrainStateTracker.kt
    service/   SatelliteService.kt
    ui/        SatelliteActivity.kt  SatelliteScreen.kt  SatelliteViewModel.kt  theme/
  src/test/java/net/memogarden/satellite/
    proto/...  drain/...  server/...  store/...   (pure-JVM JUnit 4 + MockWebServer)
```

Layer rule (P8 house style): everything under `proto/` is pure JVM
(java.security, org.json, BouncyCastle lightweight API) and unit-tested;
`crypto/`, `server/` (socket half), `service/`, `store/` (SQLite half)
touch Android and are device-verified per repo convention
(`memogarden-android/AGENTS.md:71-74`).

### 1.2 Component list (one line each: responsibility / JVM-vs-Android / deps)

- `proto/CanonicalStrings.kt` — the four canonical-string builders +
  ext/attestation hashes + key_id derivation + the core identity-proof
  string. Pure JVM. Deps: none (java.security MessageDigest).
- `proto/Grammar.kt` — strict wire grammars (base64 decode→re-encode→
  compare, nonce, timestamp, uuid, port, key_id, participant, scopes,
  ext critical-key policy, small-order Ed25519 hygiene). Pure JVM.
  Deps: org.json (ext parse), BouncyCastle lightweight (point decode).
- `proto/Capability.kt` — capability document parse (from the
  `Authorization` header), the 5-step offline verifier, DEGRADED result.
  Pure JVM. Deps: org.json, Ed25519Verifier's interface.
- `proto/VectorFixtures.kt` — §12 seed→key/signature regeneration helpers
  (test-side). Pure JVM. Deps: BouncyCastle (Ed25519 from raw seed).
- `crypto/Ed25519Verifier.kt` — Ed25519 verify over raw 32-byte pubkey +
  64-byte sig via BouncyCastle `Ed25519Signer` (RFC 8032 strict on
  signature reduction — BC rejects S ≥ L; the verification rule of
  record, stated per spec:634-651). JVM-identical on device and in tests.
- `crypto/IdentityKeys.kt` — first-run key generation: AndroidKeyStore
  Ed25519 app identity key (+ software-wrapped fallback per P9/D4) and
  the separate EC P-256 TLS key entry; smoke sign/verify at creation;
  backing recorded. Android.
- `crypto/CsrBuilder.kt` — PKCS#10 CSR (EMPTY subject, no requested
  SANs, SHA256withECDSA) + SPKI sha256 hex. JVM-safe core (BouncyCastle
  pkcs/operator), handed AndroidKeyStore key objects on device.
- `store/SatelliteState.kt` — the Keystore-wrapped state file
  (`satellite-state.bin`, alias `mg-satellite-state`, AES-256-GCM,
  iv-prefixed, atomic temp+rename — SecretStore.kt/IdpTokenStore.kt
  pattern). Holds: core base URL, enrollment id, claim token (transient),
  api_key, api key_id, attestation doc + attestation_id, pinned instance
  pubkey/key_id/instance_id, extra origins, listen port, app-key backing.
  Android.
- `store/OutboxStore.kt` — raw SQLite `satellite_outbox.db` (drain-record
  rows + drain bookkeeping) behind an interface; in-memory impl for JVM
  tests. Android (SQLite) / pure impl in tests.
- `net/CoreHttpClient.kt` — one OkHttpClient (connect 15 s / read 30 s;
  system CAs only), base URL normalization (trim + trimEnd('/')),
  transport-vs-content failure classification (SyncFailure.kt idiom).
  JVM-safe logic, OkHttp.
- `net/EnrollmentClient.kt` — intake / poll / claim calls + response
  field mapping (§2a). OkHttp + org.json.
- `net/InstancePin.kt` — `/-/health` instance_id fetch + `/-/identity`
  nonce-proof pin acquisition + verification. OkHttp + Ed25519Verifier.
- `net/DrainClient.kt` — `POST /mg/drain` encoder + report decoder
  (per-record statuses), `X-API-Key` lane. OkHttp + org.json.
- `server/Http.kt` — bounded HTTP/1.1 request parser + response renderer
  (size caps, timeouts, one request per connection). Pure JVM logic
  (operates on streams); owned by the Android server.
- `server/SatelliteServer.kt` — SSLServerSocket accept loop (loopback
  bind, TLS 1.2/1.3 only, thread-per-connection pool, EADDRINUSE
  surfacing, port-of-record from the bound socket). Android.
- `server/IdentityEndpoint.kt` — the §7 handshake: gate order
  Host → Origin → key_id → nonce, document build, proof signing, headers
  + CORS + OPTIONS. Gate logic pure JVM; signing via the keystore key.
- `server/DataEndpoints.kt` — the Phase-2 data surface: capability gate
  router, outbox enqueue, drain-state (DEFINED-BY-THIS-SPEC, §2c.3–2c.5).
  Gate logic pure JVM.
- `drain/DrainWorker.kt` — outbox→core drain loop: participant-grouped
  batches, per-record status handling, idempotent replay, backoff.
  Pure JVM against OutboxStore + DrainClient interfaces.
- `drain/DrainStateTracker.kt` — last-success/pending/error bookkeeping
  feeding the drain-state endpoint and the UI's DEGRADED-STALE.
  Pure JVM.
- `service/SatelliteService.kt` — `specialUse` foreground service,
  persistent notification, START_STICKY restart, listener lifecycle,
  in-service drain loop scheduling, state broadcasts to the UI. Android.
- `ui/SatelliteScreen.kt` + `SatelliteViewModel.kt` + `SatelliteActivity.kt`
  — Compose Material3 single-screen app: state card, enrollment flow,
  listener start/stop, drain-state display, origin editor, attestation
  validity (DEGRADED when lapsed). Android.

### 1.3 App-level state machine

Persisted state lives in `SatelliteState` (wrapped file) and
`satellite_outbox.db`. "State" below is the UI-visible lifecycle state,
stored as a field in SatelliteState (the keystore keys are their own
persistence — their existence is part of the state).

```
UNREGISTERED ──(user enters core URL, taps Enroll; keys generated)──▶ KEYS_GENERATED
KEYS_GENERATED ──(intake 201)──▶ INTAKE_SUBMITTED ──(immediately, same flow)──▶ PENDING_APPROVAL
PENDING_APPROVAL ──(poll sees status=approved; claim 200 + attestation verified)──▶ CLAIMED
CLAIMED ──(user starts listener; bind OK)──▶ LISTENING
LISTENING ──(user stop / ACTION_STOP)──▶ STOPPED
STOPPED ──(user start)──▶ LISTENING
any of {CLAIMED, LISTENING, STOPPED} ──(device clock past attestation.expires_at)──▶ shows DEGRADED (recoverable only by renewal — out of scope, §6)
LISTENING/STOPPED ──(drain failing while outbox non-empty)──▶ shows DEGRADED-STALE (§2c.4 fields)
PENDING_APPROVAL ──(poll 404 / expired / rejected / claim error)──▶ ERROR (terminal for that enrollment; user can restart from UNREGISTERED with a fresh intake)
LISTENING ──(bind fails EADDRINUSE)──▶ ERROR(EADDRINUSE) ──(user retry after freeing the port)──▶ LISTENING
CLAIMED ──(leaf swap fails / keystore loss)──▶ ERROR(INTEGRITY)
```

Transition triggers + persistence + user-visible surface:

| State | Entered by | Persisted at entry | User sees |
|---|---|---|---|
| UNREGISTERED | fresh install / after ERROR dismissal with cleared state | nothing | URL entry (default `https://mg.ngjunsiang.me`) + Enroll button |
| KEYS_GENERATED | Ed25519 app key + P-256 TLS key created (smoke-verified), instance pin acquired (`/-/health`, `/-/identity` with nonce proof — §2b.1) | keystore aliases; backing flag; pinned instance pubkey/key_id/instance_id; core URL | "Keys ready — registering…" |
| INTAKE_SUBMITTED | `POST /auth/enrollments` 201 | `enrollment_id`; `claim_token` (in the wrapped state file, NEVER SharedPreferences/logs — house rule `AGENTS.md:22-24`) | "Submitted — approve on the console" |
| PENDING_APPROVAL | poll loop armed (5 s interval — `:app` pairing precedent `EnrollmentViewModel.kt:109`) | same as above | same + elapsed time |
| CLAIMED | poll sees `approved` → claim 200 → attestation verified (§2b.2) → leaf swapped into the TLS keystore entry → claim token discarded | api_key + key_id + attestation doc + attestation_id + instance pin + leaf in keystore | "Enrolled — Start listener" |
| LISTENING | foreground service start; `SSLServerSocket` bound on `127.0.0.1:<port>` | listen port; state field `LISTENING` | persistent FGS notification ("MemoGarden satellite — HTTPS on 127.0.0.1:<port>"); screen shows drain state + attestation validity |
| STOPPED | user stop (service `ACTION_STOP` — spike precedent `ListenerService.kt` `onStartCommand`) | state field `STOPPED` | "Stopped — Start listener" |
| DEGRADED (display) | `Clock.now() > attestation.expires_at` — computed at display/serve time, never persisted as a transition | nothing extra (document is already stored) | attestation card amber: "Attestation lapsed — renewal lane pending" (R3) |
| DEGRADED-STALE (display) | drain outcome not success while pending_count > 0 beyond the display threshold (provisional tuning, spec:1264-1267) | DrainStateTracker fields (§2c.4) | drain card amber: "Not draining — N pending, last error …" |
| ERROR | EADDRINUSE / poll 404 / expired / rejected / claim failure / attestation-verify failure at claim / leaf-swap failure | error kind + detail (no secrets) | explicit card, e.g. "Port 7401 already in use — another satellite (dev/prod?) holds it" (spec:478-481 EADDRINUSE duty) |

Failure nuances:

- Poll treats transient transport errors as keep-polling (the intake TTL
  ends it server-side — `:app` pairing precedent,
  `EnrollmentViewModel.kt:98-103`); `429 rate_limited` backs off (the
  limit is per-INSTANCE behind the tunnel, recon-core §H12).
- Claim-time attestation verification failure (P4) does NOT store the
  credential material → ERROR(ATTESTATION), user re-enrolls (fresh keys,
  new intake) — a mismatched attestation must never be persisted.
- The listener never enters from a state without a verified attestation:
  the proof signs `attestation_hash`, so CLAIMED is a hard prerequisite.

---

## 2. Wire contracts

### 2a. What the device EMITS to core

All calls ride `net/CoreHttpClient.kt`: one OkHttpClient, system CAs
only (P2), base URL = operator-entered (default
`https://mg.ngjunsiang.me`). No request retries inside the client beyond
explicit loops named below (house pattern, recon-android §B "HTTP
client").

**(1) Intake — `POST /auth/enrollments`** (UNAUTHENTICATED; the
platform-surface blueprint, recon-core §A1; route
`core:api/platform_enrollments.py:55-80`). Body grammar = `EnrollRequest`
with `extra="forbid"` (`core:api/schemas/enrollment.py:45-80`) — every
field below is from that schema except the three marked
DEFINED-BY-THIS-SPEC (the satellite's VALUE choices; the core accepts
any grammar-legal value):

```json
{"provider_name": "satellite",
 "display_name": "<device label>",
 "device_fingerprint": "<fingerprint>",
 "wants": {"capabilities": ["provider_push"],
           "provider_capabilities": [],
           "scope_grants": []},
 "target_class": "provider_node",
 "type": "satellite",
 "app_pubkey": "<44-char b64>",
 "mint_sig": "<88-char b64>",
 "ext": "{}",
 "tls_spki_hash": "<64 lowercase hex>",
 "csr_pem": "<PEM ASCII>"}
```

- `provider_name` = the constant `"satellite"`
  (DEFINED-BY-THIS-SPEC; grammar `^[a-z][a-z0-9_-]{0,63}$`,
  `core:api/schemas/enrollment.py:55`). A reinstall re-registers the
  same name → the OLD enrollment/provider row must be retired first
  (operator action, RFC-018 §18 one-tap-replace); a 409
  `name_conflict`-class rejection surfaces in the UI with exactly that
  instruction (`core:api/enrollments.py:392-396`).
- `display_name` = `Build.MANUFACTURER + " " + Build.MODEL` (duplicate
  of `:app`'s `Device.displayName()` helper per R1,
  `app/.../core/Device.kt:9-13`). `device_fingerprint` = duplicate of
  `Device.fingerprint()` = `"andro-" + ANDROID_ID.take(16)`
  (`Device.kt:15-20`) (both DEFINED-BY-THIS-SPEC value choices).
- `wants.capabilities` = `["provider_push"]` (recon-core §H13
  recommendation — the satellite is a push-transport provider node per
  the `satellite_target_class` error's own words; `app_drain` is a
  client_app vocabulary item the satellite cannot mint,
  `core:api/enrollments.py:84-90`). The operator may shrink/override at
  approval (`core:api/schemas/enrollment.py:19-21` note). NOTE: an EMPTY
  capabilities list would mint an UNRESTRICTED key — never send empty.
- `wants.provider_capabilities` / `scope_grants`: empty (unused this
  phase; scope_grants empty = the fail-closed triage default per the
  repo ruling `memogarden-android/AGENTS.md:10-12`).
- `target_class`: `"provider_node"` — REQUIRED (a `type: satellite`
  intake with any other target_class is a 400 `satellite_target_class`,
  `core:api/enrollments.py:451-460`).
- Payload prerequisites generated BEFORE the call: the Ed25519 app
  keypair (first-run, spec:153-156), the TLS P-256 key (§3), the CSR
  built from the TLS key (§2a prerequisites in D5), the mint signature
  over the rebuilt mint string with the pinned `instance_id` (§2b.1).
- 201 response consumed: `id`, `claim_token` (plaintext, shown once,
  `core:api/enrollments.py:520-523`), `expires_at` (pending TTL 60 min
  default, `core:api/config.py:181-183`).
- Error handling (all typed 400 codes named by the recon §A1):
  `satellite_target_class`, `satellite_payload_missing`, `satellite_grammar`,
  `ed25519_mint_reject`, `mint_grammar`, `mint_signature_invalid`,
  `ext_grammar`, `ext_critical`, `csr_grammar`, `csr_signature_invalid`,
  `csr_spki_mismatch` → ERROR with the code shown (these are device
  bugs, not user actions); 409 (name a REGISTERED provider) → UI
  instruction to retire the old row; 429 `rate_limited`/`queue_full` →
  backoff + retry (per-INSTANCE limit behind the tunnel, recon-core
  §H12; queue depth cap 10, `core:api/config.py:187-189`). Pydantic 422s
  arrive converted to 400 (`core:api/schemas/enrollment.py:8`).

**(2) Poll — `GET /auth/enrollments/<enrollment_id>`** (public, no
credential, `core:api/platform_enrollments.py:83-95`). Every 5 s until
`status == "approved"` (interval = `:app` pairing precedent POLL_MS).
Response consumed: `status` (+ `decided_at` informational); 200 fields
per `_public_manifest` (`core:api/enrollments.py:205-218`). 404 →
ERROR(poll-dead). Terminal `rejected`/`expired` → ERROR.

**(3) Claim — `POST /auth/enrollments/<enrollment_id>/claim`**, body
`{"claim_token": "<token>"}` (`ClaimRequest` extra="forbid",
`core:api/schemas/enrollment.py:108-119`; public,
`core:api/platform_enrollments.py:98-116`). Response 200 fields consumed
(exact names, `core:api/enrollments.py:1169-1190`): `api_key`,
`key_id`, `provider_name`, `capabilities`, `scope_grants`,
`attestation` (object `{instance_pubkey, sig, issued_at, expires_at,
ext}`, builder `core:api/instance_identity.py:544-551`),
`tls_leaf_pem` (LEAF ONLY — no CA chain field exists, recon-core §H2),
`attestation_id`. Errors: 403 `invalid_claim_token`; 404 unknown; 409
`already_claimed` / `rejected` / `not_approved`; 410 `expired` (claim
TTL 60 min default, `core:api/config.py:184-186`; approved-unclaimed
expiry ALSO revokes the minted key, `core:api/enrollments.py:1194-1210`).

**(4) Instance pin — `GET /-/health` then `GET
/-/identity?nonce=<nonce_hex>`** (both unauthenticated reserved paths;
`core:api/middleware/platform.py:662-714` and :717-779). Sequence: read
`instance_id` from `/-/health` (payload :703-711); generate a fresh
nonce (32–128 lowercase hex, §2d); GET `/-/identity?nonce=...`; consumed
fields (:759-775): `instance_id`, `pubkey` (44-char b64), `key_id`
(16 hex), and `proof` `{nonce, sig}`. Verification = §2b.1. NOTE: this
core endpoint carries NO §7 gate order — the platform Host allowlist is
its outer gate (`core:api/middleware/platform.py:748-752`, recon-core
§H9); the satellite does not send an Origin expectation here.

**(5) Drain — `POST /mg/drain`** (the R2 contract; Phase 2 codes it,
Phase 4 runs it live against prod). Auth lane: `X-API-Key: <the
satellite's no-expiry key>` (RFC-004 §12.2 header lane,
`plan/rfc_004_package_deployment_v2.md:864-866`). Body grammar =
`DrainRequest` extra="forbid" (`core:api/schemas/drain.py:13-30`),
byte-exact:

```json
{"app_id": "<participant slug>",
 "device_label": "<optional, max 128>",
 "batch_id": "<caller-chosen idempotency/echo id, max 128>",
 "records": [{"internal_uuid": "<app-local id>",
              "type": "<schema type>",
              "op": "create" | "amend" | "retire",
              "payload": {"...": "..."},
              "client_created_at": "<ISO-8601 optional>",
              "client_updated_at": "<ISO-8601 optional>"}]}
```

- `app_id` grammar `^[a-z][a-z0-9_-]{0,63}$`
  (`core:api/handlers/drain.py:169`, :1203-1207); Phase 2 sends the
  verified capability `participant` (§2c.5 — the stamping contract).
- Response 200 (report shape, NOT the /mg verb envelope —
  `core:api/semantic.py:253-256`): `{"batch_id": ..., "results":
  [{"internal_uuid", "status", "global_uuid"?, "reason"?, "via"?}]}`
  in request order. Statuses: `mapped` | `duplicate` | `deferred` |
  `rejected` (`core:api/handlers/drain.py:199`); `duplicate` is a
  success status (idempotent replay, client-platform spec §7.3
  normative); `via` is additive observability (`ref` | `adopt` |
  `mint`, `core:api/handlers/drain.py:210-215`) — tolerate unknown
  fields. Facts (`Event`/`Note`) drain create-only into Soil
  (`core:api/handlers/drain.py:180-185`); `retire` payloads must be
  empty (:396-397); payload must not carry the drain-owned `drain` key
  or `refs.<app_id>` (:401-411). Batch bound ≤ 1000 records
  (`MAX_DRAIN_BATCH_RECORDS`, :195).
- Known as-built gap (recorded, NOT designed here — ruling R2): the
  route's app-key lane currently requires the `app_drain` restricted-key
  class + a bound client-app Agent (`core:api/handlers/drain.py:852-903`),
  while a satellite (provider_node) can only enroll
  `provider_push|artifact_write` (`core:api/enrollments.py:84-90`) —
  this is exactly what "follow-up core slice: /mg/drain admits
  satellite-class keys" resolves. The device speaks the §2a.5 contract
  unchanged either way.
- Network failure → retry with backoff (§4 drain-worker tests); 401/403
  from core → the key was revoked/mis-scoped → DEGRADED-STALE visible,
  keep the outbox (never discard on auth failure).

### 2b. What the device VERIFIES

**(1) The `/-/identity` nonce proof (pin acquisition, §2a.4).** Order:
(a) response grammar — `pubkey` 44-char strict base64, `key_id` 16
lowercase hex, `instance_id` canonical lowercase UUID, `proof.nonce`
echo grammar-valid; (b) local `key_id` recomputation —
`sha256(decode(pubkey))[:16] == key_id` (recon-core §B3; derivation
§2d); (c) strict Ed25519 verify of `proof.sig` (88-char b64) over the
EXACT ASCII string `"<nonce-hex>:<instance_id>"` — the core's
`identity_proof_string` (`core:api/instance_identity.py:202-206`), key
= the returned `pubkey`. This is the PARENT spec's proof pattern, not
the satellite proof-v2 (deliberate divergence, spec:829-832). Any
failure → abort pinning (retry later; never store an unverified anchor).

**(2) The attestation at claim (P4 / recon-core §H8 reading (b)).**
After a 200 claim and BEFORE storing anything: (a) grammar — all four
base64 fields strict (44/88 chars), timestamps exactly
`YYYY-MM-DDTHH:MM:SSZ`, `ext` a JSON-object string passing §3's
verifier policy (spec:232-241); (b) rebuild the attestation canonical
string
`mg-satellite-attestation-v2:<instance_id>:satellite:<app_pubkey_b64>:<issued_at>:<expires_at>:<ext_hash>`
(spec:218-219) from the document's own field strings; (c) strict
Ed25519 verify of `sig` under the PINNED instance pubkey (from §2b.1 —
the enrollment session already proved it via nonce over system-CA TLS);
(d) field sanity — the attestation string's `app_pubkey_b64` equals OUR
app identity pubkey and `instance_id` equals the pinned instance_id;
(e) recompute `attestation_id` = first 16 hex of
sha256(canonical string) and match the claim response's `attestation_id`
(`core:api/instance_identity.py:553`). Failure at ANY step → do not
persist (ERROR(ATTESTATION), §1.3). On success persist and swap the
leaf into the TLS keystore entry.

**(3) The capability on every data request (normative 5-step order,
spec:391-417 — implemented once in `proto/Capability.kt`).**
1. **Shape + policy** — grammars (participant `^[a-z][a-z0-9-]*$`,
   scopes `^[a-z]+(,[a-z]+)*$` with every scope in the v1 vocabulary
   `read,outbox` — `core:api/instance_identity.py:82`, timestamps
   exact-form, strict base64, ext verifier policy: parse as JSON
   object; unknown keys ignored UNLESS listed under `"critical"` and
   not understood → REJECT; a v1 verifier understands no keys so ANY
   critical-listed key rejects).
2. **Anchor match** — `instance_pubkey` equals the instance pubkey the
   satellite HOLDS (from its stored attestation, §2b.2). The satellite
   anchors to ITS OWN HELD key, never a document field it is checking
   (the §12 rogue-anchor lesson, spec:1097).
3. **Signature** — strict Ed25519 verify of `sig` over the REBUILT
   `mg-satellite-capability-v1:<instance_id>:<participant>:<scopes>:<issued_at>:<expires_at>:<ext_hash>`
   (spec:222-223), key = the held instance pubkey. Offline check: no
   core contact, ever.
4. **Consistency + scope** — `instance_id` equals the satellite's own
   instance; the route's required scope is present in `scopes`.
5. **Expiry — NOT a failure** (A8): a lapsed capability AUTHORIZES with
   a DEGRADED surface (the response gains no cache/lockout; the UI
   reflects lapsed-ness). `issued_at` carries no not-before semantics
   (spec:632).

### 2c. What the device SERVES

#### 2c.1 The identity endpoint (spec §7 — normative, fully anchored)

`GET https://127.0.0.1:<port>/mg-satellite/identity?nonce=<nonce_hex>&key_id=<instance_key_id>`
(spec:492-499). Unauthenticated apart from the gates; HTTPS; loopback;
IP literal; default port 7401 (`provisional(2026-12-28)`, named
constant per P5).

**Gate order — Host → Origin → key_id → nonce, every gate server-side
in THIS order** (spec:503-519):

1. **Host gate** — reject any Host except exactly
   `127.0.0.1:<port>` (case-insensitive host, exact port) → 404.
   DNS-rebinding closure; the endpoint is the IP literal (spec:504-506;
   negative vector `neg/wrong-host`, spec:1114).
2. **Origin gate** — the request's `Origin` header MUST match the
   allowlist (P3: the configured core base URL origin + persisted extra
   origins, exact scheme+host+port string match) → 404 when absent or
   non-matching (spec:506-511; `neg/wrong-origin`, spec:1115). Native
   and blind callers fail here (§9).
3. **key_id gate** — missing, malformed (not 16 lowercase hex), or
   mismatched vs the instance key_id → 404, indistinguishable from an
   unknown path (spec:512-514, 519-527; `neg/wrong-key-id`, spec:1112).
4. **nonce gate** — missing, malformed, oversized, undersized, or
   UPPERCASE nonce → 400 with NO document (uppercase rejected, never
   normalized; spec:514-517; `neg/uppercase-nonce`, spec:1145).
   **A 400 from nonce validation must NEVER precede the key_id 404**
   (`neg/gate-order` vector: uppercase nonce + wrong key_id → 404,
   spec:1113, 1147).

Non-GET/OPTIONS methods and unknown paths → 405/404 respectively
(DEFINED-BY-THIS-SPEC; the spike served 405 else-branch,
recon-android §E — kept), with the same header rules as below. The
satellite generates NO nonce and keeps NO nonce cache; it is a signing
oracle bounded by the nonce grammar and signs the CLIENT's nonce exactly
once per request (recon-core §C4).

**Response on all gates passing (200):** the document (spec:573-588;
§12-filled version spec:1163-1176) — rebuild in Kotlin exactly:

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

- `attestation` is the STORED document re-served verbatim (minted by
  the core at approval; the satellite never re-signs it).
- `proof.sig` = the APP key over
  `mg-satellite-proof-v2:<nonce_hex>:<instance_id>:<port>:<attestation_hash>:<ext_hash>`
  (spec:220-221) where `attestation_hash` = lowercase hex sha256 of the
  exact attestation canonical string and `port` = the decimal port of
  the satellite's OWN BOUND SOCKET, never the Host header (spec:199-201,
  707-715). `key_id` in the document is decorative (MUST equal
  `sha256(app_pubkey)[:16]` if checked, spec:616-618) — the satellite
  fills it correctly.
- Headers: `Content-Type: application/json`; `Cache-Control: no-store`
  on every 200 (spec:528-531).
- **CORS on EVERY response** — 200, 400, 404 and errors to ALLOWLISTED
  origins carry `Access-Control-Allow-Origin` (allowlisted echo) +
  `Vary: Origin`; non-allowlisted origins get no ACAO (spec:531-537).
  **OPTIONS preflight** (any path) answered with
  `Access-Control-Allow-Origin` (allowlisted echo) +
  `Access-Control-Allow-Methods: GET, POST, OPTIONS` +
  `Access-Control-Allow-Headers` including `Authorization` + `Vary:
  Origin` (spec:537-543). The Host and Origin gates apply to preflights
  too — "every gate runs server-side in THIS order" (spec:503) and "the
  Origin gate rejected them server-side" (spec:534-536): an OPTIONS
  request from a non-allowlisted or absent Origin gets the blind 404,
  never a distinguishable 204 (parent review ruling 2026-12-29, applied
  to S3's listener in a fixup commit).
- TLS: 1.2/1.3 only (Android 15 bans 1.0/1.1 for targetSdk 35,
  `platform-facts:60`; spec:973-974). No client-certificate auth (A5
  deferred). Per-connection read timeout (D10).

#### 2c.2 Phase-2 data surface — routing summary (gate code shared with 2c.1)

After the Host and Origin gates (identical order and codes as above on
ALL satellite routes — DEFINED-BY-THIS-SPEC for the data paths, mirroring
spec §7's identity behavior), the data routes run the capability gate
(§2b.3) then route dispatch:

| Route | Method | Required scope | Handler |
|---|---|---|---|
| `/mg-satellite/identity` | GET | none (capability-free, spec:427-428) | §2c.1 |
| `/mg-satellite/outbox` | POST | `outbox` | §2c.3 |
| `/mg-satellite/drain-state` | GET | `read` | §2c.4 |

#### 2c.3 Outbox enqueue — `POST /mg-satellite/outbox` (DEFINED-BY-THIS-SPEC)

**Rationale:** the §5 access gate needs a concrete write route to guard;
P6 pins Phase-2's surface to outbox enqueue only. Naming follows the
spec's `mg-satellite-*` convention (the identity path's prefix,
spec:495).

- **Request:** `Authorization: MG-Satellite <capability-doc-json>`
  required (transport per spec:419-427 — a custom header, so every call
  is non-simple and preflighted). Body: JSON object
  `{"records": [<drain record>...]}` where each record is the EXACT
  §2a.5 record grammar (so the drain worker forwards verbatim — no
  re-shaping, no second grammar to maintain; rationale: the device
  speaks one record language end to end, client-platform spec §7.3
  shapes).
- **Semantics:** capability verified for scope `outbox`; the verified
  `participant` is STAMPED onto each accepted entry (§2c.5); entries are
  appended to `satellite_outbox.db` and acked immediately (durability
  before delivery — the outbox is the durable store, R2).
- **Response 202** (DEFINED-BY-THIS-SPEC): `{"accepted": <n>}`. The
  satellite is a queue, not a validator of record semantics — Core's
  per-record verdicts arrive via drain results and surface in
  drain-state; enqueue validates only record SHAPE (same checks as
  §2a.5: internal_uuid/type/op/payload types, retire-empty-payload,
  drain-owned-key guards — cheap local mirrors of
  `core:api/handlers/drain.py:_validate_record` :362-440) and rejects
  malformed records wholesale with 400 before persisting anything.
- **Status codes (the spec leaves rejection codes unspecified —
  recon-core §D3 "status code unspecified — design pass"):**
  - Missing/undecodable `Authorization` header → **401**
    `{"error": "capability_missing"}`.
  - Capability failing steps 1–4 (grammar, anchor, signature,
    instance-consistency) → **401** `{"error": "capability_invalid"}`.
  - Capability valid but `outbox` not in scopes → **403**
    `{"error": "scope_denied"}` (`neg/capability-wrong-scope`
    semantics, spec:1120).
  - Lapsed capability (step 5) → NOT a rejection: **202 accepted** with
    the DEGRADED surface flagged in §2c.4's state (A8).
  - Body > 1 MiB or > 1000 records → **413** (mirrors
    `MAX_DRAIN_BATCH_RECORDS`, `core:api/handlers/drain.py:195`;
    1 MiB cap is DEFINED-BY-THIS-SPEC, sized ~2× the largest realistic
    1000-record batch).
  - Malformed JSON / record shape → **400** `{"error": "record_shape"}`.
  - Host/Origin gate failures → **404** (as §2c.1 — never reveal the
    satellite to unallowed callers).
  All error bodies carry the §2c.1 CORS headers for allowlisted origins.

#### 2c.4 Drain-state — `GET /mg-satellite/drain-state` (DEFINED-BY-THIS-SPEC)

**Rationale:** spec §5/O11 obliges the satellite to expose drain state
(last successful drain, pending count, error state) on a capability-gated
endpoint riding `read` (spec:429-435); the exact path/shape is
UNSPECIFIED (recon-core §E) and is Phase-2 build surface. Naming follows
`mg-satellite-*`.

- Capability scope `read` (drain-state reads ride `read`, spec:432).
- **Response 200** `Cache-Control: no-store`:

```json
{"proto": "mg-satellite-drain-state-1",
 "last_successful_drain_at": "<YYYY-MM-DDTHH:MM:SSZ | null>",
 "pending_count": <int>,
 "error_state": "<string | null>",
 "degraded_stale": <bool>}
```

- `proto` value `mg-satellite-drain-state-1` is DEFINED-BY-THIS-SPEC
  (document versioning convention of §7's `mg-satellite-3`).
- `last_successful_drain_at` = device clock at the last batch whose
  results contained no transport failure (per-record `rejected` does
  NOT fail the batch — the report arrived; per-record verdicts surface
  via `error_state` detail).
- `degraded_stale` = true when the satellite has not drained while
  entries are pending (display threshold provisional tuning,
  spec:1264-1267; Phase 2 sets it: pending_count > 0 AND last attempt
  failed — visible immediately, threshold-free, since Phase 4 owns
  tuning).
- `error_state` carries the last transport/HTTP failure summary (e.g.
  `"core 401"`, `"connect timeout"`) — never key material.

#### 2c.5 Participant stamping contract (proposal — DEFINED-BY-THIS-SPEC)

The §5 audit fix: the satellite STAMPS the verified capability
`participant` into outbox entries so Core records the TRUE actor at
drain (spec:424-427). As-built Core drains under `app_id`
(`data.refs.<app_id>` mapping + `drain.lane` provenance,
`core:api/handlers/drain.py:443-473`). **Proposal:** the satellite
groups outbox entries by participant and issues one `POST /mg/drain`
batch per participant per tick, with `app_id = <participant>` — the
participant then IS the `refs`/provenance app identity Core already
records, zero core-side schema change. Consequences pinned here:
(a) `participant` grammar `^[a-z][a-z0-9-]*$` is a SUBSET of `app_id`'s
`^[a-z][a-z0-9_-]{0,63}$` — always legal (underscore slugs can never
arrive: they fail capability minting core-side, recon-core §H7);
(b) entries whose capability predates a participant change never mix
(stamping is per-entry at enqueue); (c) the drain report's
`internal_uuid` idempotency namespace is per-app_id, so per-participant
batching also isolates idempotency correctly. This rides the follow-up
core slice (R2) for live use; the mock-core tests (§4) assert the
grouping behavior now.

### 2d. Encodings table (all normative strings the device touches)

| Item | Encoding / grammar | Anchor |
|---|---|---|
| `pubkey` (Ed25519) | standard base64 WITH padding of raw 32 bytes — exactly 44 chars; strict = decode→re-encode→compare | spec:180-183, 202-204 |
| `sig` (Ed25519) | standard base64 WITH padding of 64 bytes — exactly 88 chars | spec:183-184 |
| `key_id` (either key) | first 16 hex chars of sha256(raw pubkey bytes), lowercase | spec:184-185; `core:api/instance_identity.py:88` |
| `tls_spki_hash` | lowercase hex sha256 of the DER SubjectPublicKeyInfo of the P-256 key | spec:186-188 |
| timestamps | exactly `YYYY-MM-DDTHH:MM:SSZ` (RFC 3339 UTC subset; FORM is the wire rule; MAY range-check) | spec:189-192 |
| `instance_id` | canonical lowercase UUID 8-4-4-4-12 | spec:193 |
| nonces | 32–128 LOWERCASE hex; uppercase REJECTED never normalized; single-use client-side | spec:193-198 |
| `port` (proof) | decimal string, no leading zero, 1–65535; from the OWN bound socket | spec:199-201 |
| base64 strictness | decode → re-encode → compare (lenient decoders accept whitespace/non-canonical trailing bits) | spec:202-204 |
| canonical strings | exact ASCII, `:` separators; REBUILD from parsed string fields, never split-on-colon | spec:205-210, 243-248 |
| `ext` | EXACT STRING = byte-exact JSON object serialization; `{}` in v1; `ext_hash` = lowercase hex sha256 of the string VALUE bytes; critical-key policy | spec:205-241 |
| document `proto` | `mg-satellite-3` exactly (stale `mg-satellite-2` fails grammar) | spec:250-253 |
| capability `proto` | `mg-satellite-capability-1` | spec:395 |
| participant | `^[a-z][a-z0-9-]*$` | spec:373 |
| scopes | `^[a-z]+(,[a-z]+)*$`, v1 vocabulary `read,outbox` (comma-separated, ordered) | spec:373-374; `core:api/instance_identity.py:82` |
| mint string | `mg-satellite-mint-v2:<instance_id>:<app_pubkey_b64>:<tls_spki_hash_hex>:<ext_hash>` | spec:216-217 |
| attestation string | `mg-satellite-attestation-v2:<instance_id>:satellite:<app_pubkey_b64>:<issued_at>:<expires_at>:<ext_hash>` | spec:218-219 |
| proof string | `mg-satellite-proof-v2:<nonce_hex>:<instance_id>:<port>:<attestation_hash>:<ext_hash>` | spec:220-221 |
| capability string | `mg-satellite-capability-v1:<instance_id>:<participant>:<scopes>:<issued_at>:<expires_at>:<ext_hash>` | spec:222-223 |
| core identity proof | `"<nonce-hex>:<instance_id>"` (parent-spec pattern) | `core:api/instance_identity.py:202-206` |
| Ed25519 verify rule | BouncyCastle `Ed25519Signer` verify — RFC 8032 canonical-S (BC rejects non-reduced S); small-order pubkeys closed at the MINT core-side (O13); satellite adds the §3 hygiene check on its own key | spec:634-651; `core:api/ed25519_group.py` |
| vector seeds | published hex scalars; Ed25519 deterministic — regenerate from seed | spec:1025-1033; `core:tests/test_satellite_vectors.py:179-204` |

Locked §12 values (constants to copy verbatim into
`proto/VectorFixtures.kt`; identical in-repo at
`core:tests/test_satellite_vectors.py:54-169`): seeds
`instance_seed_hex = 78fb7961d3f702c4707ab0565c4cf34ffa35e509d3879a5df7678dbd02666433`,
`app_seed_hex = 5ef2c4be3ad2451c1ab5e54fdd88074ec8bc696a2c66044cc492df437f49d0d6`,
`impostor_seed_hex = 52465b4d094d63432989cdfecb420ddec67c202cc122fc3e703ff82d60f47c2e`,
`rogue_seed_hex = eb01d7af26301129aa3f180356b597b95d34f0d250bd38079fdfe4301fc5de5b`,
`tls_seed_hex = 75439990f79064b34b0f22481728690f1c13cac3200bf826ba885e009d0730d4`,
`nonce_a_hex = d782f50dba7795488d1c646bcd906c9016a28b0bd7b2a88d`,
`nonce_b_hex = b1d329b3b190c60c7bd517d95d2865cc5e11d5fc99c05bc6`;
`instance_id = c80a7982-8a94-479d-ae7f-4d11c188a898`;
`instance_pubkey_b64 = tURmL1sGbqGQN9LBC9Iq8q45q4lrKTSchSt1AfGrT34=`;
`instance_key_id = 7be65783475b3819`;
`app_pubkey_b64 = QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAU=`;
`app_key_id = 001115f622565cc8`;
`impostor_pubkey_b64 = qoGMDthgiqHsfjZsHRvBy4nxN45uDdP5y8mfYFzgaqU=`;
`rogue_pubkey_b64 = mYXcNBZAm+daCAVHyBdi1xOsIly5udePrUygHWsxNm8=`;
`tls_spki_hash_hex = 7759729213f4924bfb46a69e414e45633c13ec8a951e6761a6885591d3d1def4`;
`ext_hash = 44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a`;
`attestation_hash = e7d19de0723bbcf7e880927bd9f0beae9487a8975d49b75a4e98bd2b0d228efe`;
`participant = billy`; `scopes = read,outbox`; port `7401`; timestamps
`2026-12-28T00:00:00Z` / `2027-03-28T00:00:00Z`. Canonical strings at
spec:1062-1065; positive signatures at spec:1068-1071; negative-vector
exact values at spec:1128-1155 (also
`core:tests/test_satellite_vectors.py:128-169`) — including rogue
attestation sig `kvEIFGYn2ssJcCgdE+TcuuKzqkTkQY7t9YWcijCjjW03xWr+FYf89krNSplT0etQBkZBIo74PgiVOUjHMLEqCw==`,
wrong-nonce proof sig `EPX3W/Q4pbaq7m9SFD2M+/osJXTgvodV0QlJD725K0PenZSB3y3N1ukN7sj6HieIZehFHHhx3De6wxIZEnruDg==`,
tampered attestation sig `Yra+SfatkTzl4DL33UtBahYYPnslZgHJrKvhQik4EIGT+6cgGZdTVuLque+ckL4Mj6hUL+QUR+np1oIs3IvEBA==`,
wrong-key proof sig `WmY7VsZgUXFcNF1tW+yLu0eH637TDABFTl2hgG5MN4tAsGeNDjW2MDBg94gDnGGTF14B8aA2z6JHbbf567ayDw==`,
lenient pubkey `QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAV=`,
malformed ts `2026-12-28 00:00:00Z`, malformed port `07401`, uppercase
nonce, small-order pubkey hex `01` + 31 zero bytes, impostor TLS SPKI
`f03ecaca980842e26490fe63e223b58d4df2d56c789d400650c30a168b16f6b7`.
The P-256 TLS vector key uses the documented rejection-free reduction
`scalar = int(sha256(tls_seed_hex), big-endian) mod n`
(spec:1046; `core:tests/test_satellite_vectors.py:198-204`).

---

## 3. Deliverables D1–D16, build slices S1–S4

Verification command shape for EVERY slice (parent-run; the worktree
must contain a gitignored `local.properties` with
`sdk.dir=/home/kureshii/.local/android-tools` — recon-android §A):

```
JAVA_HOME=/usr/lib/jvm/java-17-openjdk ./gradlew -p /home/kureshii/.wt/satellite-phase2-app <tasks>
```

Subagent deletion ban (binds every slice): NO deletions of any file or
block; no `rm`/`git clean`/`git restore`/worktree removal; no `/tmp`
scratch; commit only inside the worktree on `feat/satellite-app`; do
not push. Constraints §5 apply to all slices.

### S1 — module scaffold + pure-JVM protocol core

**Inputs:** none (first slice). **Verify:** `./gradlew -p
/home/kureshii/.wt/satellite-phase2-app :satellite:assembleDebug
:satellite:testDebugUnitTest` — both green. **Acceptance (read the
diff):** only NEW files under `satellite/` + the one-line
`settings.gradle.kts` include; zero changes under `app/`; every §12
canonical string and signature in D3 reproduces byte-exactly from the
seeds; no Android imports in `src/test` or `proto/`.

#### D1 — `:satellite` module scaffold

- **Purpose:** a buildable standalone application module per R1/P1.
- **Files:** `satellite/build.gradle.kts`; edit
  `settings.gradle.kts` (`include(":satellite")`);
  `satellite/src/main/AndroidManifest.xml` (minimal:
  `<application android:label="MemoGarden Satellite"
  android:allowBackup="false">` + launcher Activity placeholder — the
  full manifest lands in D12/D16);
  `satellite/src/main/res/values/strings.xml` (`app_name` = "MemoGarden
  Satellite"); theme placeholder.
- **build.gradle.kts contents (pinned):** namespace + applicationId
  `net.memogarden.satellite`; compileSdk 35 / minSdk 35 / targetSdk 35;
  versionCode 1 / versionName "0.1.0"; JVM 17 (source/target +
  `kotlinOptions.jvmTarget`); release `isMinifyEnabled = false` (repo
  convention, `recon-android §A`); `packaging { resources.excludes +=
  "META-INF/versions/9/OSGI-INF/MANIFEST.MF" }` (the spike's exclude —
  the three BC jars carry the same MR-JAR entry,
  `feat/phase0-spike:spike/build.gradle.kts:29-31`); dependencies:
  compose BOM `2024.12.01` + material3 + ui + activity-compose +
  lifecycle-runtime/viewmodel-compose (versions exactly as
  `app/build.gradle.kts:39-55`), `org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1`,
  `com.squareup.okhttp3:okhttp:4.12.0`,
  `org.bouncycastle:bcprov-jdk18on:1.78.1`,
  `org.bouncycastle:bcpkix-jdk18on:1.78.1` (spike's BC pair + reason
  comment: the platform BC copy lacks PKCS#10,
  `feat/phase0-spike:spike/build.gradle.kts:35-41`); test deps
  `junit:junit:4.13.2`, `org.json:json:20240303` ("Real org.json for
  local unit tests (android.jar's copy is stubbed)" — same comment),
  `com.squareup.okhttp3:mockwebserver:4.12.0` (P8 addition).
  NO WorkManager (the FGS holds the process; the drain loop lives in
  the service — see D15 rationale), NO serialization plugin, NO DI.
- **Tests:** none of its own; D3 proves the toolchain.

#### D2 — protocol core (`proto/CanonicalStrings.kt`, `proto/Grammar.kt`, `proto/Capability.kt`)

- **Purpose:** the pure-JVM wire engine — canonical strings, strict
  grammars, capability verification — shared by the listener (S3), the
  claim verifier (S2), and the tests.
- **Public surface (signatures pinned; Kotlin):**

```kotlin
// CanonicalStrings.kt
object Proto {
    const val PROTO_DOCUMENT = "mg-satellite-3"
    const val PROTO_CAPABILITY = "mg-satellite-capability-1"
    const val PROTO_DRAIN_STATE = "mg-satellite-drain-state-1"   // DEFINED-BY-THIS-SPEC (§2c.4)
    const val SCOPE_READ = "read"; const val SCOPE_OUTBOX = "outbox"
    const val SCOPES_V1 = "read,outbox"
    fun mintString(instanceId: String, appPubkeyB64: String,
                   tlsSpkiHashHex: String, extHashHex: String): String
    fun attestationString(instanceId: String, appPubkeyB64: String,
                          issuedAt: String, expiresAt: String, extHashHex: String): String
    fun proofString(nonceHex: String, instanceId: String, port: String,
                    attestationHashHex: String, extHashHex: String): String
    fun capabilityString(instanceId: String, participant: String, scopes: String,
                         issuedAt: String, expiresAt: String, extHashHex: String): String
    fun identityProofString(nonceHex: String, instanceId: String): String // "<nonce>:<instance_id>"
    fun sha256Hex(bytes: ByteArray): String          // lowercase hex
    fun extHash(ext: String): String                 // sha256Hex(ext.toByteArray(Charsets.US_ASCII))
    fun attestationHash(attCanonical: String): String
    fun keyId(pubkeyRaw: ByteArray): String          // sha256Hex(raw).take(16)
}
```

```kotlin
// Grammar.kt
sealed interface ExtVerdict { object Ok; data class Reject(val reason: String) }
object Grammar {
    fun isStrictBase64(s: String, decodedLen: Int): Boolean  // decode→re-encode→compare
    fun isNonce(s: String): Boolean          // 32–128 lowercase hex
    fun isTimestamp(s: String): Boolean      // exact YYYY-MM-DDTHH:MM:SSZ form + component range-check
    fun isCanonicalUuid(s: String): Boolean  // lowercase 8-4-4-4-12
    fun isPortString(s: String): Boolean     // digits only, no leading zero, 1–65535
    fun isKeyId(s: String): Boolean          // 16 lowercase hex
    fun isParticipant(s: String): Boolean    // ^[a-z][a-z0-9-]*$
    fun isScopes(s: String): Boolean         // ^[a-z]+(,[a-z]+)*$ AND all ∈ {read, outbox}
    fun extPolicy(ext: String): ExtVerdict   // §3 verifier policy: parse object; unknown critical → Reject
    fun isSmallOrderEd25519(pubkeyRaw: ByteArray): Boolean  // decode point; [8]P == identity → true
}
```

```kotlin
// Capability.kt
data class CapabilityDoc(val proto: String, val instanceId: String, val participant: String,
                         val scopes: String, val issuedAt: String, val expiresAt: String,
                         val ext: String, val instancePubkey: String, val sig: String)
sealed interface CapabilityResult {
    data class Verified(val participant: String, val scopes: Set<String>,
                        val lapsed: Boolean) : CapabilityResult
    data class Rejected(val step: Int, val reason: String) : CapabilityResult
}
object Capability {
    fun parseHeader(headerValue: String): CapabilityDoc?  // strips "MG-Satellite " prefix, parses JSON
    fun verify(doc: CapabilityDoc, heldInstancePubkeyRaw: ByteArray,
               ownInstanceId: String, requiredScope: String,
               nowInstant: java.time.Instant): CapabilityResult  // the 5 steps IN ORDER (§2b.3)
}
```

- **Behaviour pinning:** canonical strings are built by string
  concatenation of the parsed field values exactly — never re-serialized
  dates/numbers, never split-parse (spec:243-248). `extHash` hashes the
  string VALUE bytes (US_ASCII), not any transport form. `isTimestamp`
  enforces the exact form `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$` plus
  component ranges (validators MAY range-check, spec:189-192).
  `verify()` implements §2b.3 steps 1–5 in order and returns the first
  failure's step number; step 5 compares `expires_at` as a parsed
  instant against `nowInstant` and flags `lapsed` instead of rejecting.
  Small-order hygiene: pure-Kotlin RFC 8032 point decode + `[8]P`
  check, mirroring `core:api/ed25519_group.py` (defense-in-depth — the
  normative closure is core-side per O13, spec:634-651).
- **Tests:** see §4 (vector positives/negatives; grammar tables).

#### D3 — §12 vector fixtures + tests (`proto/VectorFixtures.kt` + test files)

- **Purpose:** prove the protocol core reproduces §12 byte-exactly —
  both verification (locked signatures verify) and generation (signatures
  regenerate from the published seeds).
- **Files:** `satellite/src/test/java/net/memogarden/satellite/proto/VectorFixtures.kt`
  (seed→keys via BouncyCastle `Ed25519PrivateKeyParameters(bytes.fromhex(seed), 0)`
  + `Ed25519Signer`; the P-256 TLS scalar reduction per §2d), plus the
  test classes of §4's first block.
- **Behaviour pinning:** the constants of §2d are copied VERBATIM into
  `VectorFixtures.kt` as `const val`s. Tests assert: each canonical
  string built by `Proto` equals the §12 literal; each regenerated
  signature equals the §12 literal; each locked signature verifies;
  each negative rejects at its expected step.

### S2 — keys + CSR + registration client + instance pin + state custody

**Inputs:** S1's `proto/` engine. **Verify:** `./gradlew -p
/home/kureshii/.wt/satellite-phase2-app :satellite:assembleDebug
:satellite:testDebugUnitTest` — green. **Acceptance:** the JVM-safe
halves (CSR builder with software keys, enrollment client request
bodies, pin verification logic, state-file codec) are unit-tested; the
AndroidKeyStore halves carry the repo's device-verify-only convention
(recon-android §D) and are exercised in the §4 smoke protocol; no
secret material in logs, SharedPreferences, or test fixtures.

#### D4 — keystore keys + Ed25519 backing detection (`crypto/IdentityKeys.kt`)

- **Purpose:** first-run generation of the two keys (spec §3) with the
  P9 fallback and an at-creation smoke test.
- **Public surface:**

```kotlin
enum class AppKeyBacking { KEYSTORE_ED25519, SOFTWARE_WRAPPED_ED25519 }
class AppIdentity(val backing: AppKeyBacking,
                  val pubkeyB64: String,            // 44-char
                  val keyId: String,                // 16 hex
                  fun sign(message: ByteArray): ByteArray)   // 64-byte sig; keystore or software
object IdentityKeys {
    const val APP_KEY_ALIAS = "mg-satellite-app"
    const val TLS_KEY_ALIAS = "mg-satellite-tls"
    fun ensureAppIdentity(context: Context, consentedFallback: Boolean): AppIdentity
    fun ensureTlsKey(context: Context)               // EC P-256 entry + placeholder cert
}
```

- **Behaviour pinning (the P9 design, precisely):**
  1. **Primary path** —
     `KeyPairGenerator.getInstance("Ed25519", "AndroidKeyStore")` +
     `KeyGenParameterSpec` with `PURPOSE_SIGN`, `setDigests(DIGEST_NONE)`
     (the platform-facts digest pitfall: keystore Ed25519 signs raw;
     spec:156-164, `platform-facts:21-23`). NEVER StrongBox
     (`platform-facts:28-30`; KeyMint prohibits Curve25519 there).
  2. **Smoke test at creation** — immediately sign a fixed probe
     message and verify it with `Ed25519Verifier` under the generated
     pubkey. If generation OR the smoke round trip throws (vendor HAL
     without Ed25519, KeyMint mismatch — never exercised on the target,
     P9), the primary path has failed.
  3. **Fallback path (only when `consentedFallback == true`)** —
     generate a BouncyCastle SOFTWARE Ed25519 keypair, store the private
     key bytes wrapped (AES-256-GCM under a dedicated AndroidKeyStore
     AES alias `mg-satellite-app-sw`, SecretStore pattern) inside
     SatelliteState; `sign()` unwraps + signs in memory each call.
     The ALGORITHM NEVER CHANGES — the core's mint verification is
     Ed25519-only (`core:api/instance_identity.py:509-513`), so a P-256
     fallback would fail intake by construction. What changes is
     custody: the key is software-reachable (non-exportability lost),
     which is why it is consent-gated.
  4. **Detection/record** — the active `AppKeyBacking` persists in
     SatelliteState and renders in the UI; a software-backed key shows
     a standing notice ("identity key is software-wrapped — device
     keystore could not host Ed25519"). A device that fails BOTH the
     primary path AND lacks consent stays UNREGISTERED with an
     explanatory card.
  5. **Hygiene** — run `Grammar.isSmallOrderEd25519` on the generated
     pubkey; reject (regenerate) on true. TLS key: EC P-256 via
     `ECGenParameterSpec("secp256r1")`, `PURPOSE_SIGN`,
     `DIGEST_NONE + DIGEST_SHA256` (exactly the spike's chain,
     `feat/phase0-spike:spike/.../MainActivity.kt:122-159`) — the two
     keys are separate entries; identity never touches TLS and vice
     versa (spec:168-176).
- **Tests:** JVM tests cover the software-fallback sign/verify round
  trip and the hygiene check (BouncyCastle is JVM-safe); the keystore
  paths are smoke-protocol items (§4.ii).

#### D5 — CSR builder (`crypto/CsrBuilder.kt`)

- **Purpose:** the §4 registration CSR — possession proof for the TLS
  key.
- **Public surface:**

```kotlin
object CsrBuilder {
    fun buildCsrPem(tlsPrivate: PrivateKey, tlsPublic: PublicKey): String
    fun spkiSha256Hex(tlsPublic: PublicKey): String
}
```

- **Behaviour pinning:** PKCS#10 via BouncyCastle
  `PKCS10CertificationRequestBuilder(X500Name(arrayOf<RDN>()), spki)` —
  EMPTY subject, NO requested extensions/SANs (spec:266-268; the
  core IGNORES subject/SANs anyway, `core:api/instance_identity.py:647-651`);
  signed `JcaContentSignerBuilder("SHA256withECDSA")` by the TLS key
  (the core does NOT pin the hash algorithm — it verifies with the
  CSR's own `signature_hash_algorithm`,
  `core:api/instance_identity.py:653-666`); PEM output
  `-----BEGIN CERTIFICATE REQUEST-----` framed with trailing newline
  (the vector/test generator's `Encoding.PEM` shape,
  `core:tests/test_satellite_vectors.py:207-219`). `spkiSha256Hex` =
  lowercase hex sha256 of the DER SPKI (== the mint string's
  `tls_spki_hash`).
- **Tests:** JVM: build with a software P-256 key → assert empty
  subject, parseable, self-signature verifies, SPKI hash matches
  `spkiSha256Hex`; a wrong-key SPKI does not match (the §12
  `neg/csr-wrong-key` shape).

#### D6 — state custody (`store/SatelliteState.kt`)

- **Purpose:** the satellite's secrets + lifecycle state, KeyStore-wrapped.
- **Public surface:**

```kotlin
data class SatelliteState(
    val coreBaseUrl: String,
    val listenPort: Int = DEFAULT_PORT,            // DEFAULT_PORT = 7401, named constant (P5)
    val appKeyBacking: AppKeyBacking? = null,
    val enrollmentId: String? = null,
    val claimToken: String? = null,                 // transient; nulled after claim
    val apiKey: String? = null,
    val apiKeyId: String? = null,
    val attestation: JSONObject? = null,            // stored verbatim; re-served verbatim
    val attestationId: String? = null,
    val pinnedInstanceId: String? = null,
    val pinnedInstancePubkeyB64: String? = null,
    val pinnedInstanceKeyId: String? = null,
    val extraOrigins: List<String> = emptyList(),   // P3
    val lifecycle: String? = null,                  // UNREGISTERED/…/ERROR + errorDetail
    val softwareKeyWrapped: ByteArray? = null       // only on SOFTWARE_WRAPPED_ED25519
)
class SatelliteStateStore(context: Context) {
    fun load(): SatelliteState?
    fun save(state: SatelliteState)                 // ATOMIC temp+rename
    fun clear()
}
```

- **Behaviour pinning:** file `filesDir/satellite-state.bin`, AES key
  alias `mg-satellite-state`, AES-256-GCM, 12-byte iv-prefixed — the
  SecretStore.kt builder chain verbatim
  (`app/.../core/SecretStore.kt:62-77, 91-95`, recon-android §B2);
  saves atomic temp+rename (IdpTokenStore.kt:31-39 discipline — claim
  token and api key must land before any use). Corrupt/keystore-loss →
  `load()` returns null (runCatching → null, SecretStore pattern). JSON
  codec via org.json (house style). NOTHING here ever reaches
  SharedPreferences, logs, or backups (`allowBackup=false`;
  `AGENTS.md:22-24`). The wrapped-file secret is DELETED-then-rewritten
  on clear (no plaintext linger) — content overwritten in the same
  save lane, no file deletions (per the deletion ban, `clear()` writes
  an empty-state file rather than unlinking).
- **Tests:** JVM: codec round trip incl. all fields; garbage → null.
  (The AES wrapping half is device-verified — §4.ii.)

#### D7 — registration client (`net/EnrollmentClient.kt`, `net/CoreHttpClient.kt`)

- **Purpose:** §2a.1–2a.3 calls + typed responses.
- **Public surface:**

```kotlin
class CoreHttpClient(baseUrl: String)   // OkHttp 15s/30s timeouts; URL normalize trim+trimEnd('/')
data class IntakeRequest(val appPubkeyB64: String, val mintSigB64: String,
                         val ext: String, val tlsSpkiHashHex: String, val csrPem: String,
                         val displayName: String, val deviceFingerprint: String)
data class IntakeResponse(val id: String, val claimToken: String, val expiresAt: String?)
data class ClaimResponse(val apiKey: String, val keyId: String, val providerName: String,
                         val capabilities: List<String>, val scopeGrants: List<String>,
                         val attestation: JSONObject, val tlsLeafPem: String,
                         val attestationId: String)
sealed interface EnrollError { data class Http(val code: Int, val code_: String?) ; object Network }
class EnrollmentClient(http: CoreHttpClient) {
    fun intake(req: IntakeRequest): Result<IntakeResponse>   // + error-code extraction from body {"error": {"code": ...}} shape
    fun status(enrollmentId: String): Result<StatusResponse>
    fun claim(enrollmentId: String, claimToken: String): Result<ClaimResponse>
}
```

- **Behaviour pinning:** paths exactly `/auth/enrollments`,
  `/auth/enrollments/<id>`, `/auth/enrollments/<id>/claim` (platform
  surface — recon-core §A1: "the Android satellite should use
  `/auth/enrollments`"); intake body EXACTLY §2a.1 (every field sent,
  `wants` present with the three arrays); error-code field read from
  the typed error bodies (`{"error": {"code": "satellite_grammar",
  ...}}` shape per `core:api/enrollments.py:308-330` and siblings —
  the client surfaces `code` strings verbatim to the UI). Parser
  tolerates the ADDITIVE claim-response shape (recon-core §H5: the
  satellite keys are appended only on `type: satellite` — a missing
  satellite key in the response is a parse ERROR, not a default).
- **Tests:** JVM + MockWebServer: intake happy path (assert the
  recorded request body equals §2a.1 grammar incl. field order
  independence), 400 typed-code extraction, 409/429 handling, claim
  parse of all eight fields, claim parse failure on a response missing
  satellite keys.

#### D8 — instance pin acquisition (`net/InstancePin.kt`)

- **Purpose:** §2a.4 + §2b.1 — the non-TOFU anchor for P4.
- **Public surface:**

```kotlin
data class InstancePin(val instanceId: String, val pubkeyB64: String, val keyId: String)
class InstancePinClient(http: CoreHttpClient) {
    fun fetchInstanceId(): Result<String>            // GET /-/health -> instance_id
    fun acquirePin(): Result<InstancePin>            // GET /-/identity?nonce=... + §2b.1 verify
}
```

- **Behaviour pinning:** fresh random nonce per attempt (16–64 bytes →
  lowercase hex); verification order EXACTLY §2b.1 (grammar → key_id
  recompute → strict Ed25519 verify over `"<nonce>:<instance_id>"`); a
  `key_id` mismatch or proof failure aborts (no pin persisted).
  System CAs only (P2).
- **Tests:** JVM + MockWebServer: happy path (sign the proof with a
  vector-seed key), each failure mode (bad grammar, wrong key_id,
  wrong signature over a different proof string).

### S3 — TLS listener + HTTP layer + identity endpoint + foreground service

**Inputs:** S1's `proto/`; S2's `IdentityKeys` (TLS entry + leaf swap
needs the claim path — the leaf-swap half of D9 is exercisable in tests
only after S2's claim flow exists; the listener itself needs only the
TLS key entry). **Verify:** `./gradlew -p
/home/kureshii/.wt/satellite-phase2-app :satellite:assembleDebug
:satellite:testDebugUnitTest` — green. **Acceptance:** the gate-order
table and CORS/OPTIONS behavior are table-tested at the
`IdentityEndpoint` level (pure JVM, no sockets); the byte-level parser
is tested with raw byte arrays; the socket half (TLS materialization,
bind, EADDRINUSE) is smoke-protocol material (§4.ii).

#### D9 — TLS materialization + cert lifecycle (inside `server/SatelliteServer.kt`)

- **Purpose:** the §3/§11 TLS channel: keystore-served TLS, loopback
  bind, leaf lifecycle.
- **Behaviour pinning:** materialization EXACTLY the spike's proven
  chain (`feat/phase0-spike:spike/.../ListenerService.kt:95-105`,
  recon-android §E): `KeyStore.getInstance("AndroidKeyStore")` →
  `KeyManagerFactory.getInstance(getDefaultAlgorithm())` →
  `SSLContext.getInstance("TLS")` →
  `sslContext.serverSocketFactory.createServerSocket(PORT, backlog=50,
  InetAddress.getByName("127.0.0.1"))`. Loopback-ONLY bind (the
  standing invariant, spec:443-445, 874-877). Protocols: explicitly
  `enabledProtocols = arrayOf("TLSv1.2", "TLSv1.3")` (Android 15 bans
  1.0/1.1 for targetSdk 35, `platform-facts:60`; spec:973-974). No
  client-certificate auth (`wantClientAuth=false`,
  `needClientAuth=false` — A5 deferred). **Leaf swap** at claim (D16
  wiring): parse `tls_leaf_pem` via `CertificateFactory`, then
  `ks.setKeyEntry(TLS_KEY_ALIAS, privateKey, null, arrayOf(leaf))` —
  the Phase-0-proven replacement behavior
  (`feat/phase0-spike:spike/.../MainActivity.kt:180-232`; spec:963-968:
  key generated once, certificate replaceable). The placeholder
  self-signed cert must never serve after claim: if the listener starts
  with the placeholder still in place (subject `CN=Fake`-shaped), the
  service logs and surfaces ERROR(INTEGRITY) instead of binding
  (DEFINED-BY-THIS-SPEC guard; rationale: serving an unvalidated
  self-signed channel would make UNREACHABLE the only symptom of a
  half-claimed state).
- **Tests:** none unit-side (AndroidKeyStore/SSL are device halves);
  leaf-swap logic is smoke-verified (§4.ii step 6).

#### D10 — bounded HTTP/1.1 layer (`server/Http.kt`) — DECISION + rationale

**Decision: spike-style `SSLServerSocket` + a hand-rolled, bounded
HTTP/1.1 layer. NOT an embedded server library.** Justification against
the required axes: (a) *loopback-only bind* — trivially guaranteed when
we own the `createServerSocket` call; a library would need audit to
confirm it never binds wide or opens extra ports; (b) *TLS 1.2/1.3
only* — one line on our socket (D9), versus library SSL configuration
surface; (c) *hard size limits* — the gate order's security posture
depends on rejecting oversized/malformed input BEFORE parsing; a
parser we own caps request line/headers/body exactly; (d) *per-connection
read timeouts* — one `soTimeout` set; (e) *no client cert auth* — D9's
socket flags. Library candidates all violate P8 (Ktor = framework +
DI-shaped complexity; NanoHTTPD = unmaintained, its TLS story predates
our keystore-only constraint). The spike proved this exact shape
on-device (Phase-0 (b) PASS, recon-android §E); what the spike lacked —
size caps, header caps, concurrency, keep-alive discipline — is added
here. Conscrypt-only note: keystore keys are usable ONLY through the
platform TLS stack (`platform-facts:58`), which `SSLServerSocket` is —
another reason a library with its own TLS engine (Netty/tcnative,
BC-JSSE) is disqualified.

- **Behaviour pinning (all caps DEFINED-BY-THIS-SPEC; sized for the
  loopback surface):** request line ≤ 2 KiB; ≤ 64 headers; each header
  ≤ 8 KiB; total header block ≤ 32 KiB; body ≤ 1 MiB (matches §2c.3's
  cap); per-connection `soTimeout` 8000 ms (the spike's value); read
  failure/limit exceeded → connection closed WITHOUT a response where
  the gate order hasn't run yet, or the gated 413 for the body cap on
  data routes; `Connection: close` on every response (one request per
  connection — no keep-alive state machine to get wrong; the PWA
  client profile is `credentials: "omit"` fetches where this costs
  nothing meaningful on loopback). Parser output:

```kotlin
data class ParsedRequest(val method: String, val path: String,
                         val query: Map<String, String>, val headers: Map<String, String>,
                         val bodyBytes: ByteArray?)
interface RequestHandler { fun handle(req: ParsedRequest, boundPort: Int): HttpResponse }
data class HttpResponse(val status: Int, val headers: List<Pair<String, String>>,
                        val body: ByteArray?)
```

  The parser is pure JVM (InputStream → ParsedRequest) so gate tests
  feed it byte arrays directly.
- **Concurrency:** a fixed thread pool (4 workers) accepts from the
  single `SSLServerSocket` — the spike's INLINE sequential handling is
  deliberately replaced (a slow client must not block identity
  responses; recon-android §E flags the spike gap). Signing is
  serialized through one keystore-backed signer object (AndroidKeyStore
  handles its own contention).

#### D11 — identity endpoint (`server/IdentityEndpoint.kt`)

- **Purpose:** §2c.1, byte-level.
- **Public surface:**

```kotlin
class IdentityEndpoint(
    private val state: () -> SatelliteState?,       // attestation + instance ids + key_ids
    private val appSigner: () -> ((ByteArray) -> ByteArray)?,  // proof signing (may be absent pre-claim)
    private val origins: () -> Set<String>,          // P3 allowlist: core origin + extra
    private val boundPort: Int,
) : RequestHandler
```

- **Behaviour pinning:** gate order Host → Origin → key_id → nonce,
  codes 404/404/404/400 exactly as §2c.1 (all four gates run
  server-side in order; `IdentityEndpoint.handle` is a pure function
  of `(ParsedRequest, boundPort)` + the providers above — table-testable
  without sockets). Host match: header equals `"127.0.0.1:<boundPort>"`
  case-insensitively. Origin match: exact string membership in the
  allowlist set. key_id gate: compare against
  `state().pinnedInstanceKeyId`. Nonce gate: `Grammar.isNonce`.
  Response doc built from the STORED attestation verbatim + a freshly
  signed proof; `port` = the `boundPort` constructor argument, which
  `SatelliteServer` feeds from `serverSocket.getLocalPort()` — NEVER
  from the Host header or a constant (spec:199-201). Headers + CORS +
  OPTIONS per §2c.1. A missing/unverified attestation (pre-claim
  listener start — prevented by the state machine, but defensive) →
  treat as key_id mismatch (404), never a 200 with partial material.
- **Tests:** §4 block 2 — the full gate-order table incl. the
  `neg/gate-order` vector (uppercase nonce + wrong key_id → 404),
  wrong-host, wrong-origin, both malformed families, document shape vs
  the §12 filled document (attestation verbatim, proof over
  `nonce_a_hex` with port `"7401"` verifying under the vector app key
  when the signer is vector-seeded in tests).

### S4 — capability gate + outbox + drain + drain-state + UI

**Inputs:** S1–S3. **Verify:** `./gradlew -p
/home/kureshii/.wt/satellite-phase2-app :satellite:assembleDebug
:satellite:testDebugUnitTest` — green. **Acceptance:** drain worker
tests pass against MockWebServer standing in for core (R2's mock-core
requirement); outbox store interface tested via the in-memory impl;
Compose UI compiles; no secret-bearing field ever rendered or logged.

#### D12 — specialUse foreground service (`service/SatelliteService.kt`)

- **Purpose:** the §11 lifecycle host for the listener + drain loop.
- **Files:** edit `satellite/src/main/AndroidManifest.xml` — add
  `INTERNET`, `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_SPECIAL_USE`,
  `POST_NOTIFICATIONS` permissions; declare the service EXACTLY as the
  spike (verbatim shape, `feat/phase0-spike:spike/src/main/AndroidManifest.xml:30-37`):

```xml
<service
    android:name=".service.SatelliteService"
    android:exported="false"
    android:foregroundServiceType="specialUse">
    <property
        android:name="android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE"
        android:value="satellite-loopback-listener" />
</service>
```

- **Behaviour pinning:** `startForeground(NOTIFICATION_ID, notification,
  ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)` on 34+ (spike
  `ListenerService.kt:63-71`); IMPORTANCE_LOW notification channel
  `mg-satellite` with the persistent text "HTTPS on
  127.0.0.1:<port>"; `START_STICKY` + restart re-bind on
  `onStartCommand` (improvement over the spike's start-if-not-running:
  a sticky restart after process death re-runs `startListenerLoop` and
  surfaces EADDRINUSE into state instead of dying silently);
  `ACTION_STOP` → stop foreground + `stopSelf` (spike pattern);
  POST_NOTIFICATIONS requested at first listener start on 33+ (spike
  `MainActivity.kt:239-247` — service starts regardless of grant
  result, matching the spike's proven flow). Freezer reality: no
  satellite-side hang handling — the client timeout is the guard
  (spec:885-897); the FGS held `curProcState=2` through P1–P5 on this
  device (Phase-0 results). EADDRINUSE: caught around the bind,
  surfaced as state ERROR(EADDRINUSE) + a notification-line update
  (spec:478-481).
- **Tests:** none unit-side (Android service half); smoke §4.ii.

#### D13 — capability gate router (`server/DataEndpoints.kt`)

- **Purpose:** §2c.2 routing table + §2b.3 verification on data routes.
- **Public surface:**

```kotlin
class DataEndpoints(
    private val state: () -> SatelliteState?,
    private val outbox: OutboxStore,
    private val drainState: () -> DrainStatus,
    private val origins: () -> Set<String>,
    private val boundPort: Int,
    private val clock: () -> java.time.Instant,
) : RequestHandler
```

- **Behaviour pinning:** Host + Origin gates first (identical order/codes
  as D11 — DEFINED-BY-THIS-SPEC for data routes, §2c.2), then
  `Capability.verify` per route scope (`outbox` for POST
  `/mg-satellite/outbox`, `read` for GET `/mg-satellite/drain-state`);
  status mapping exactly §2c.3 (401 capability_missing /
  capability_invalid, 403 scope_denied, 413 body cap, 400 record_shape,
  202 accepted, 200 drain-state); unknown paths → 404 with CORS-for-
  allowlisted-origins. Responses rendered via `Http` renderer; all
  carry `Cache-Control: no-store` (200s) and the §2c.1 CORS rules.
- **Tests:** §4 block 3.

#### D14 — outbox store + enqueue/drain-state data (`store/OutboxStore.kt`)

- **Purpose:** the durable outbox (R2) behind an interface.
- **Public surface:**

```kotlin
data class OutboxEntry(val rowId: Long, val participant: String,
                       val record: JSONObject,               // exact §2a.5 record shape
                       val queuedAt: String, val drainAttempts: Int,
                       val lastError: String?)
interface OutboxStore {
    fun enqueue(participant: String, records: List<JSONObject>): Int
    fun pendingByParticipant(): Map<String, List<OutboxEntry>>
    fun markDrained(rowIds: Collection<Long>)
    fun markFailed(rowIds: Collection<Long>, error: String)
    fun pendingCount(): Int
}
class SqliteOutboxStore(context: Context) : OutboxStore   // satellite_outbox.db
class InMemoryOutboxStore : OutboxStore                   // JVM tests
```

- **Behaviour pinning:** raw SQLite (P7; `trellis_state.db` precedent:
  `CREATE TABLE IF NOT EXISTS`, schema version + `onUpgrade` ALTER
  discipline, `recon-android §B` TrellisState row). Schema v1:
  `outbox(row_id INTEGER PRIMARY KEY AUTOINCREMENT, participant TEXT
  NOT NULL, record TEXT NOT NULL /*canonical JSON*/, queued_at TEXT
  NOT NULL, drain_attempts INTEGER NOT NULL DEFAULT 0, last_error
  TEXT)`; enqueue stamps the verified participant per entry (§2c.5) and
  is transactional (all-or-nothing per POST body — §2c.3's wholesale
  400 keeps the queue free of partial batches). Enqueue mirrors the
  cheap local shape checks (§2c.3). No TTL, no auto-discard: entries
  leave ONLY on a core-acknowledged drain result covering them
  (`markDrained` after a 200 whose `results` resolve those
  internal_uuids; `markFailed` on transport/auth failure with the
  error string — auth failure NEVER discards, §2a.5).
- **Tests:** JVM via `InMemoryOutboxStore`: enqueue/pending/mark
  transitions, per-participant grouping; the SQLite impl is
  device-verified (house convention) and smoke-checked (§4.ii step 8).

#### D15 — drain worker (`drain/DrainWorker.kt`, `drain/DrainStateTracker.kt`, `net/DrainClient.kt`)

- **Purpose:** outbox → core per the §2a.5 contract, R2's real worker,
  mock-core tested.
- **Public surface:**

```kotlin
data class DrainStatus(val lastSuccessfulDrainAt: String?, val pendingCount: Int,
                       val errorState: String?, val degradedStale: Boolean)
class DrainClient(http: CoreHttpClient, apiKeyProvider: () -> String?) {
    fun drain(appId: String, deviceLabel: String?, batchId: String,
              records: List<JSONObject>): Result<DrainReport>
}
data class DrainReport(val batchId: String, val results: List<DrainResult>)
data class DrainResult(val internalUuid: String?, val status: String /*mapped|duplicate|deferred|rejected*/,
                       val globalUuid: String?, val reason: String?, val via: String?)
class DrainWorker(private val outbox: OutboxStore, private val client: DrainClient,
                  private val tracker: DrainStateTracker, private val clock: () -> java.time.Instant) {
    suspend fun tick(): TickOutcome   // SUCCESS | AUTH_REJECTED | TRANSPORT_FAILED | IDLE
}
```

- **Behaviour pinning:** one tick = group pending by participant
  (§2c.5) → per participant: one `POST /mg/drain` batch (chunked ≤ 1000
  records, `core:api/handlers/drain.py:195`), `batch_id` = a fresh uuid
  per attempt, `device_label` = the enrollment display_name.
  Response handling: 200 → per-record bookkeeping — records whose
  `internal_uuid` appears in ANY result are settled (`markDrained`;
  `duplicate` IS success, `rejected` is settled-with-detail, `deferred`
  is settled-for-this-round and re-enqueued in the next batch by
  remaining pending — DEFERRED records stay in the outbox: markDrained
  applies ONLY to mapped/duplicate; deferred/rejected rows REMAIN
  pending with `last_error` updated, because a deferred record must
  retry in a later batch (client-platform spec §7.3) and a rejected
  record's verdict is surfaced via drain-state, never silently
  discarded); `last_successful_drain_at` = now (the report arrived);
  error_state = per-record failure summary if any. 401/403 →
  AUTH_REJECTED → tracker error `"core 401"/"core 403"` +
  `degradedStale = true` while pendingCount > 0; outbox retained. 
  Transport failure → TRANSPORT_FAILED → exponential backoff
  (base 30 s, ×2, cap 15 min; reset on success). Scheduling: a
  coroutine loop owned by `SatelliteService` (D12) ticking when the
  outbox is non-empty or a tick is due; single-flight Mutex (the
  trellis `RUNNING` Mutex idiom, `recon-android §C`); plus a manual
  "Drain now" UI trigger. DrainStateTracker state feeds D13's
  drain-state endpoint AND the UI (DEGRADED-STALE visibility — the
  §2a.5/§2c.4 revocation story).
- **Tests:** §4 block 4 — MockWebServer as the mock core: mapped /
  duplicate / deferred / rejected handling, per-record independence,
  401 → AUTH_REJECTED + DEGRADED-STALE visible + outbox retained,
  transport failure → backoff schedule assertions, participant
  grouping (two participants → two batches, `app_id` per batch),
  chunking > 1000.

#### D16 — Compose UI + wiring (`ui/SatelliteScreen.kt`, `ui/SatelliteViewModel.kt`, `ui/SatelliteActivity.kt`, theme; manifest Activity final form)

- **Purpose:** the state machine's face — §1.3's "user sees" column —
  plus the flows that drive it.
- **Behaviour pinning:** single-screen Material3 (house pattern:
  `MainActivity` state-driven composable, no navigation lib —
  recon-android §B "Navigation"): (a) state card (the lifecycle state +
  error detail); (b) core URL entry (default `https://mg.ngjunsiang.me`,
  P2) + Enroll button running the D7/D8 flow with per-step progress
  (intake → "approve on the console" poll card → claim); (c) 409 card
  with the retire-the-old-row instruction (§2a.1); (d) Start/Stop
  listener buttons driving `SatelliteService`; (e) attestation
  validity card — `expires_at` shown, DEGRADED amber when lapsed (R3;
  clock skew note §8); (f) drain card — last success, pending count,
  error state, DEGRADED-STALE amber (§2c.4); Drain now button;
  (g) origins editor — the P3 extra-origins list (add/remove, exact
  origin strings); (h) app-key backing notice (D4). ViewModel mirrors
  `:app`'s summary-Flow pattern (SyncBus StateFlow → UI). The
  renewal-client interface is STUBBED per R3:
  `interface RenewalClient { suspend fun reattest(): Result<Unit> }`
  with a `UnsupportedUntilCoreLane` implementation — the UI's DEGRADED
  card names it ("renewal lane pending — see §6 follow-ups").
- **Tests:** JVM: ViewModel state transitions against fake stores
  (state machine tests, §4 block 5). Compose rendering is device-
  reviewed (§4.ii step 10).

---

## 4. Test plan

All JVM tests run under `:satellite:testDebugUnitTest` (JUnit 4 +
org.json + mockwebserver; no Robolectric, house style recon-android
§D). Vector constants come from `VectorFixtures.kt` (§2d).

### 4.1 Block 1 — §12 vectors (D3; positives AND negatives)

Positives (each asserts BOTH generation-equals-literal and
verification-succeeds where applicable):

1. `pos/mint-selfsig` — `Proto.mintString(...)` == spec:1062 literal;
   regenerated mint sig == spec:1068 literal; verifies under the
   vector app pubkey.
2. `pos/csr-selfsig` — vector TLS key (P-256 reduction §2d): CSR
   parses, empty subject, SPKI hash == `77597292…def4`, self-sig
   verifies (BouncyCastle parse on JVM).
3. `pos/attestation-sig` — attestation string == spec:1063;
   regenerated + locked sigs match spec:1069; verify under the vector
   instance pubkey.
4. `pos/proof-sig` — proof string == spec:1064 (nonce_a, port
   "7401"); locked sig spec:1070 verifies.
5. `pos/capability-sig` — capability string == spec:1065; locked sig
   spec:1071 verifies under the instance pubkey.
6. `pos/degraded-flow` — an attestation with lapsed `expires_at`
   (re-signed from the seed with an earlier expiry) is RECOGNIZED
   with the DEGRADED flag, never rejected (A8).
7. `pos/capability-lapsed` — lapsed-but-signed capability →
   `Verified(lapsed=true)` authorizes (spec:1094).
8. `pos/ext-noncritical` — ext `{"future_field":"v1"}` re-signed →
   accepted + ignored (spec:1095).

Negatives (exact values from §2d / spec:1128-1155; each asserts the
expected REJECT step or wire code):

9. `neg/rogue-anchor` — rogue attestation (sig
   `kvEIFGYn…EqCw==`, anchor `mYXcNBZ…Nm8=`) REJECTED at step 2
   (anchor ≠ held key) — the machine-demonstrated naive self-anchor
   acceptance is also asserted to exist (mirror of spec:1097).
10. `neg/wrong-instance-id` — attested-but-wrong instance_id
    `6ae2e755-…-f6316210c562` REJECTED at step 4.
11. `neg/wrong-proto` — `mg-satellite-2` REJECTED at step 1
    (PWA-side analog; the satellite never SERVES a stale proto —
    asserted as a document-builder invariant).
12. `neg/wrong-role` — role `server` REJECTED at step 1.
13. `neg/malformed-timestamp` — `2026-12-28 00:00:00Z` fails
    `Grammar.isTimestamp` (step 1).
14. `neg/malformed-port` — `07401` fails `Grammar.isPortString`
    (leading zero, step 1).
15. `neg/ext-critical` — ext `{"critical":["future_field"],
    "future_field":"v1"}` re-signed → REJECTED at step 1 (a v1
    verifier understands no keys).
16. `neg/wrong-nonce` — proof signed over `nonce_b_hex` (sig
    `EPX3W/Q4…EnruDg==`) fails verification when rebuilt with
    `nonce_a_hex`; the echo is never trusted (step 5).
17. `neg/tampered-field` — instance_id substitution
    (`8b573825-…-96171ab90731`) fails at step 3.
18. `neg/tampered-sig` — last-byte-flipped attestation sig
    (`…IvEBA==`) fails under any rule set (step 3).
19. `neg/wrong-key` — impostor-key proof sig (`WmY7VsZg…ayDw==`)
    fails at step 5 (proof-of-possession).
20. `neg/missing-proof` — a document without `proof` is never
    recognition-grade (PWA analog: asserted as a builder invariant —
    the satellite ALWAYS serves a proof).
21. `neg/lenient-base64` — `QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAV=`
    fails `isStrictBase64` (re-encode differs, step 1).
22. `neg/mint-small-order` — pubkey hex `01`+`00`×31 flagged by
    `Grammar.isSmallOrderEd25519` (hygiene; the normative rejection
    is core-side, spec:1119).
23. `neg/capability-wrong-scope` — scopes `read` vs required `outbox`
    → `Rejected(step=4)` (spec:1120).
24. `neg/capability-wrong-key` — capability sig
    `Yb9S36eN…xPPCw==` under the impostor key fails at step 3.
25. `neg/csr-wrong-key` — a software-key CSR whose SPKI hash ≠ the
    mint's `tls_spki_hash` is detected (the SPKI-binding shape).
26. `neg/csr-badsig` — a byte-flipped CSR self-sig fails
    verification.

### 4.2 Block 2 — gate-order + endpoint table tests (D11)

Fed directly into `IdentityEndpoint.handle` via parsed requests (no
sockets):

1. `neg/wrong-host` — Host `attacker.example:7401` → 404 (first gate).
2. `neg/wrong-origin` — Origin `https://attacker.example` → 404, and
   the response carries NO ACAO header.
3. `neg/wrong-key-id` — well-formed 16-hex `001115f622565cc8` (the
   APP key id as the instance key_id) → 404.
4. `neg/uppercase-nonce` — uppercase nonce, correct key_id → 400, no
   document body.
5. `neg/gate-order` — uppercase nonce AND wrong key_id → **404** (the
   nonce 400 must never precede the key_id 404; spec:1113).
6. Success shape — a fully gated GET returns 200 with the exact §12
   document shape: `Content-Type: application/json`,
   `Cache-Control: no-store`, ACAO echo + `Vary: Origin`, attestation
   verbatim, proof verifying under the seeded app key with port
   `"7401"` (the boundPort fixture).
7. `missing` gates — absent Host / absent Origin / absent key_id /
   absent nonce → the same codes as 1–4 respectively.
8. OPTIONS preflight — any path: 204/200 with ACAO (allowlisted echo),
   `Access-Control-Allow-Methods: GET, POST, OPTIONS`,
   `Access-Control-Allow-Headers` containing `Authorization`,
   `Vary: Origin`.
9. CORS-on-errors — 400/404 responses to an allowlisted origin carry
   the same ACAO + Vary (spec:531-537).
10. Proof-port discipline — boundPort fixture `7401` with a Host
    header of `127.0.0.1:9999` (wrong-host 404) AND a variant server
    fixture bound at 7402: the served proof names `7402`, never the
    Host header (spec:199-201).

### 4.3 Block 3 — capability-gate tests (D13)

1. Scope routing — POST `/mg-satellite/outbox` with a `read`-only
   capability → 403 `scope_denied`; GET `/mg-satellite/drain-state`
   with an `outbox`-only capability → 403.
2. Missing header → 401 `capability_missing`; garbage header (not
   `MG-Satellite`-prefixed JSON) → 401 `capability_invalid`.
3. Anchor mismatch (rogue instance key) → 401 (step 2).
4. Lapsed capability on BOTH routes → 202/200 accepted (A8), never
   rejected.
5. Enqueue happy path → 202 `{"accepted": n}`, entries persisted with
   the stamped participant; drain-state reads back pending_count = n.
6. Enqueue record-shape guards: retire-with-payload → 400;
   `drain`-key payload → 400; > 1000 records → 413.
7. Host/Origin gates on data routes behave as block 2 (404s, no ACAO
   for non-allowlisted).

### 4.4 Block 4 — mock-core drain tests (D15; MockWebServer = the mock core)

1. Success — mapped results settle rows (`markDrained`),
   `last_successful_drain_at` set, `degradedStale` false.
2. Per-record statuses — `duplicate` settles (success, not error);
   `deferred` and `rejected` rows REMAIN pending with `last_error`
   detail (deferred retries next batch; rejected surfaces via
   drain-state, never discarded).
3. 401 and 403 revocation — AUTH_REJECTED; `error_state` = "core
   401"/"core 403"; DEGRADED-STALE visible (degraded_stale true);
   outbox retained (nothing discarded on auth failure).
4. Network failure — connect refused / socket timeout →
   TRANSPORT_FAILED; backoff schedule (30 s base ×2 cap 15 min)
   asserted via injected clock; success resets.
5. Participant grouping — two participants pending → exactly two
   batches with `app_id` = each participant (§2c.5); a mixed batch
   never crosses participants.
6. Chunking — 1001 records → two HTTP calls, each ≤ 1000.
7. Idempotent replay — re-ticking after a partial settle sends only
   unsettled rows; a `duplicate` verdict for a re-sent row settles it
   (client-platform §7.3 normative replay rule).
8. Request shape — recorded MockWebServer request asserts the exact
   §2a.5 body grammar + `X-API-Key` header.

### 4.5 Block 5 — state-machine tests (D16 ViewModel + fake stores)

1. Full happy path UNREGISTERED→…→LISTENING with a scripted fake
   core (MockWebServer) — each §1.3 transition asserted with its
   persisted fields (enrollment_id then claim material then lifecycle).
2. PENDING_APPROVAL transient-error keep-polling; 404 → ERROR.
3. Claim-time attestation-verify failure (tampered attestation from
   the mock core) → nothing persisted beyond the claim token
   (nulled), state ERROR(ATTESTATION).
4. EADDRINUSE injection → ERROR(EADDRINUSE) → retry path back to
   LISTENING.
5. 409 intake → the retire-instruction surface state.
6. DEGRADED computation — clock past `expires_at` flags the UI
   without persisting a state transition.

### 4.6 On-device smoke protocol (Phase-2 acceptance, live on prod)

Separates (i) what the OPERATOR physically does from (ii) what the
AGENT runs. Port of record: **7401**. Caution block first — all
Phase-0-derived:

> **CAUTIONS (bind both parties):**
> - NEVER click through a certificate interstitial on port 7401 — a
>   bypass-exception would pollute the positive test (Phase-0 protocol
>   :57-61). TLS failures on 7401 are recorded, never bypassed.
> - NEVER install the Phase-0 spike CA (`memospike-ca.pem`) — its key
>   is committed lane evidence and could forge arbitrary hostnames
>   (results :203-223; teardown verified uninstalled 12-28). The ONLY
>   CA in the phone's user store must be the operational
>   **MemoGarden Internal CA**.
> - Port 7401 is the port of record; probe ports 7403/7405 were
>   throwaway Phase-0 lanes, 7404 is VOID — none are used here.
> - `curl --cacert` needs an ABSOLUTE path on this host (gotchas
>   :63-67); the CA public cert lives at
>   `~/.config/memogarden/tls/ca.crt` on the server (host CA facts,
>   phase1-core-impl-spec §0.6) — copy it to the agent host read-only
>   location if curling from there, and never read `ca.key`.
> - ColorOS auto-REVOKES USB debugging after ~1 day — check `lsusb`
>   (expect `22d9:2046 OPPO RMX3780`) before any adb command and
>   re-enable on the phone if absent (gotchas :41-49).
> - `adb install` of a sideloaded APK stalls ~2 min on ColorOS
>   (security scan + on-screen "Continue installation") — expected,
>   not a hang (gotchas :58-62).
> - OEM battery dialogs: record verbatim + screenshot, do NOT blindly
>   dismiss (protocol :329-331). Kill nothing by name; if a scratch
>   process ever needs killing: recorded PID, own command (house
>   shell discipline).

**(i) Operator actions:**
1. Plug in the realme X11 5G (serial `EMMRVOWWWCBABYJV`, Android 15),
   unlock, confirm USB debugging is enabled (re-enable if ColorOS
   revoked it).
2. Approve the satellite enrollment on the console
   (`/console/enrollments`) when step ii.4 polls — the approval mints
   attestation + leaf (CA material present on prod since Phase 1).
3. Confirm the sideload install when the ColorOS dialog appears
   (~2 min).
4. Grant POST_NOTIFICATIONS when the satellite app prompts (first
   listener start). (LNA `loopback-network` is a BROWSER grant — it
   belongs to Phase 3's PWA work, not this app.)
5. Retire any prior `satellite` enrollment/provider row on the console
   before re-enrollment (the 409 path, §2a.1).

**(ii) Agent commands + expected observations:**
1. `lsusb` — expect `22d9:2046` (device present) before anything else.
2. `adb install -r /home/kureshii/.wt/satellite-phase2-app/satellite/build/outputs/apk/debug/satellite-debug.apk`
   — expect the ~2-min ColorOS pause + operator confirm; `Success`
   at the end.
3. Launch + enroll: drive the app UI (operator assists with taps, or
   `adb shell input`); the app shows KEYS_GENERATED → PENDING_APPROVAL.
   4. After the operator approves: poll completes → claim → CLAIMED.
   Expected logcat (`adb logcat -s Satellite`): intake 201, poll
   approved, claim 200, attestation-verified line, leaf-swap line.
5. Listener start → LISTENING. Expected: persistent notification
   "HTTPS on 127.0.0.1:7401"; logcat bind line; on repeated start with
   a dev satellite also bound: EADDRINUSE card (spec:478-481 duty).
6. `adb forward tcp:7401 tcp:7401`, then (URL quoted — `?`/`&` would
   glob/chain otherwise; Host and Origin headers REQUIRED for the
   gates; `<abs>` = absolute path of the MemoGarden Internal CA public
   cert copy):
   ```
   curl --cacert <abs>/ca.crt -H "Host: 127.0.0.1:7401" \
     -H "Origin: https://mg.ngjunsiang.me" \
     "https://127.0.0.1:7401/mg-satellite/identity?nonce=<fresh lowercase hex>&key_id=<LIVE instance key_id>"
   ```
   LIVE values (parent review correction 2026-12-29 — the first draft
   used the §12 VECTOR key_id, which belongs to the synthetic instance
   and would correctly 404 here): `<LIVE instance key_id>` is the prod
   instance's, read it from `curl -s https://<core>/-/identity | jq -r
   .key_id` (on 2026-12-29: `0155282d105cf53d`); the nonce is any fresh
   32–128 lowercase-hex string. Sending the vector key_id
   `7be65783475b3819` instead is itself a useful wrong-key_id gate check
   (expect 404, step 7). `<abs>/ca.crt` = the MemoGarden Internal CA
   PUBLIC cert on this host (the agent host IS the server);
   `ca.key` is never read.
   Expect exit 0, TLSv1.3 handshake, HTTP 200. Without an allowlisted
   Origin (drop the `-H "Origin: …"` line) → 404 (the gate working).
   Expected 200 body: the §7 document shape with
   `proto: "mg-satellite-3"` and a proof whose `port` is `"7401"`.
   Exit-code taxonomy (protocol §9): instant 200 = LIVE; abort-at-8s
   exit 28 = HANG (frozen — never observed in Phase 0); instant
   refusal exit 7 = DEAD; exit 35/56 = TLS failure, record verbatim.
7. Gate checks via curl: wrong key_id → 404; uppercase nonce → 400
   (only with the correct key_id); uppercase nonce + wrong key_id →
   404 (the gate-order rule); OPTIONS preflight → the §2c.1 headers.
8. Drain rehearsal against prod: enqueue a record via the outbox
   endpoint (capability copy minted from the console session per
   spec §5 mint — operator-assisted), observe drain-state show
   pending + (with R2's core slice absent) DEGRADED-STALE after the
   drain attempt 401s. This is the ONLY expected red card this phase.
9. Teardown: operator stops the listener; agent confirms `curl` exit 7
   (DEAD reference). NO uninstall (the enrollment is the lane's live
   registration). Nothing on the phone is deleted.

---

## 5. Constraints (bind every slice)

1. **Ruling set A2/A5/A7/A8** (spec §4/§5/§10 + change log): loopback
   TLS via the internal CA binds the channel (A2); the recognition
   handshake stays ONE-WAY and the capability is ACCESS CONTROL, not
   identity federation (A5 + O1's narrowing); the satellite mints
   nothing itself — attestation + leaf come from operator-approved
   registration (A7); expiry NEVER gates recognition — lapsed
   attestation/capability surface DEGRADED, never lockout (A8).
2. **O9 no-expiry key** — the satellite's drain credential is the
   enrolled no-expiry API key (`expires_at = NULL` mint,
   `core:api/enrollments.py:935-957`); no expiry logic may be added
   client-side.
3. **Recognition = successful handshake ONLY** — the satellite never
   gates recognition on expiry/lapse, never serves identity material
   outside a passed gate order, keeps the identity endpoint
   capability-free ("recognition only; the key_id gate stands",
   spec:427-428), and never treats TLS as identity (spec:699-706).
4. **No nonce cache, no nonce generation** — the satellite signs the
   client's nonce once per request and stores nothing (recon-core
   §C4).
5. **Proof port from the BOUND SOCKET, never the Host header**
   (spec:199-201, 707-715) — enforced by D11's constructor wiring.
6. **400 never before the key_id 404** — gate order Host → Origin →
   key_id → nonce, tested (block 2 test 5).
7. **Identity endpoint capability-free** (constraint 3 restated for
   the router: `/mg-satellite/identity` MUST NOT consult the
   Authorization header; a capability header on it is ignored).
8. **BouncyCastle packaging exclude** in `satellite/build.gradle.kts`
   (D1) — the three BC jars' shared MR-JAR manifest entry breaks
   otherwise (`feat/phase0-spike:spike/build.gradle.kts:29-31`).
9. **Secrets never in logs/SharedPreferences/backups** — api key,
   claim token, attestation-material writes, key handles: wrapped-file
   only (`AGENTS.md:22-24`; `allowBackup=false`; logcat lines carry
   statuses and codes, never material). Error strings surfaced to the
   UI are typed codes, not raw headers/bodies.
10. **Subagent deletion ban** — NO `rm`, `rmdir`, `unlink`, `shred`,
    `find -delete`, `git clean`, `git checkout -- <path>`,
    `git restore`, `git reset`, `git stash`, `git worktree remove`,
    `git branch -d/-D`, or any destructive command on any path; if
    something looks dead, LEAVE it and note it in the report.
11. **No /tmp scratch** — scratch files live under the worktree
    (gitignored build/ outputs are fine); nothing outside the
    assigned worktree is touched.
12. **Single-node-key re-take note** — the satellite enrollment
    creates a SECOND enrolled key on the device; ruling R1's re-take
    ("a satellite is a server-class registration by ratified spec
    design, not a per-lane provider key") must be recorded in
    `memogarden-android/AGENTS.md` alongside the original
    (`AGENTS.md:10-12`) as part of the parent's merge/landing step
    (subagents do NOT edit AGENTS.md; the parent does).
13. **`:app` untouched** (R1) — no edits, no manifest changes, no
    dependency changes, no test changes under `app/`.
14. **Command discipline** — no gradle/adb/build/test runs beyond the
    slice's declared verification; no kill/pkill; absolute paths +
    `git -C`; no `cd` inside compound commands.

## 6. Out of scope + follow-ups

1. **Follow-up core slice: /mg/drain admits satellite-class keys**
   (api issue, parent-filed) — R2; the device contract is §2a.5, the
   lane proposal §2c.5. NOT designed here beyond that.
2. **Re-attestation + leaf-renewal lane** (api issue, parent-filed) —
   core provider-update path re-running mint verification + fresh
   attestation/leaf (spec:315-328, §11 :963-968; as-built absent,
   recon-core §A6/§H1); device-side `RenewalClient` interface stubbed
   (D16). R3.
3. **LAN front-door trust wiring** — native trust of the internal CA
   (`network-security-config` or cert pinning) so the satellite can
   reach a LAN core without the tunnel; depends on the parked raw-IP
   lane (P2 note; recon-android §H).
4. **Read cache / pass-through read relay** — Phase 3, once PWA read
   needs are known (P6).
5. **mDNS discovery** — the app may DISCOVER the box's avahi
   advertisement (NsdManager, TXT attrs API 34+) but must NEVER
   advertise `memogarden.local` (RFC 6762 collision; recon-core §F);
   optional own-name advertisement undecided. Not built Phase 2.
6. **Renewal client implementation** — see 2; stub only.
7. **Optional `#sat-port` app-assisted handoff** — the app MAY pass
   the port fragment when launching a browser (spec:472-477); the
   port is fixed this phase so the fragment adds nothing; deferred.
8. **Port auto-fallback within 7401–7409** — §14.4 open question; v1
   pins one port + EADDRINUSE surfacing.
9. **Android key attestation as registration hardening** (§14.3) —
   recorded option, not built.
10. **PWA client library, CSP/CORS client amendments, on-phone E2E
    live drain, ratification** — Phases 3–5.

## 7. Operator lookover items

1. **NEW WIRE SURFACE (the big one):** three DEFINED-BY-THIS-SPEC
   artifacts extend the protocol's served surface beyond spec §7 —
   (a) `POST /mg-satellite/outbox` (enqueue grammar = §7.3 records;
   202 + the §2c.3 status-code family incl. the unspecified-elsewhere
   capability-rejection codes 401/403/413/400), (b)
   `GET /mg-satellite/drain-state` with proto
   `mg-satellite-drain-state-1` (the spec names the obligation but
   not the path/shape), (c) the participant-stamping drain contract
   proposal (§2c.5: `app_id = participant`, per-participant batches).
   Names follow `mg-satellite-*`; the spec's own boundary note
   (spec:436-439) delegates exactly this to the design pass — but the
   operator should see the spellings before PWAs (Phase 3) code
   against them.
2. **Ed25519 fallback design (P9/D4):** primary AndroidKeyStore
   Ed25519; fallback = BouncyCastle SOFTWARE Ed25519 key sealed in the
   Keystore-wrapped state file, consent-gated in the UI, backing
   surfaced. This trades non-exportability for availability on
   devices whose keystore HAL lacks working Ed25519 — an operator
   call whether the fallback should exist at all (alternative:
   fail-closed, device unsupported). Detection is at first-run
   generation + smoke sign/verify; recorded in state; shown in UI.
3. **Origin allowlist source (P3):** operator-editable extra origins
   persisted in satellite state (the core base URL origin always
   included). The spec says "the instance's app origins — tunnel +
   LAN names" (spec:507) but no serving config exists; a core-served
   allowlist is the cleaner long-term source (§6 future item).
4. **Intake value choices (§2a.1):** `provider_name = "satellite"`
   constant (409 on reinstall → operator retires the old row),
   `capabilities = ["provider_push"]`, empty `provider_capabilities`
   and `scope_grants`. All operator-adjustable at approval; flagged
   so the approval card's defaults are expected.
5. **HTTP-layer decision (D10):** hand-rolled bounded HTTP/1.1 over
   SSLServerSocket (spike-proven, P8-consistent) rather than an
   embedded server library — operator eyes on the cap values
   (2 KiB request line / 64 headers / 8 KiB each / 32 KiB header
   block / 1 MiB body / 8 s soTimeout / 4 worker threads).
6. **Drain-worker placement (D15):** in-service coroutine loop (not
   WorkManager) — the FGS already pins the process; a second
   scheduler adds surface without liveness benefit. Deviates from
   `:app`'s worker idiom by design (different liveness posture).
7. **MockWebServer test dependency (P8 note):** test-only addition
   riding the OkHttp 4.12.0 train; no runtime framework.
8. **Placeholder-cert guard (D9):** the listener refuses to bind
   while the TLS entry still holds the keystore's self-signed
   placeholder (post-claim) — an addition to spec text, surfaced here.
9. **No live drain this phase (R2):** the smoke protocol's step 8
   EXPECTS a 401/DEGRADED-STALE card until the core slice lands —
   confirmed intended.

## 8. Risks + open questions

1. **Keystore Ed25519 signing never exercised on the target (P9).**
   Evidence: Phase 0 used only the P-256 key; platform facts say API
   35+ framework support but per-device backing unverified
   (`platform-facts:21-23, 36-39`). Resolution path: the D4 smoke
   round trip at first run + the §4.ii smoke protocol; the D4
   fallback bounds the blast radius. Would be fully resolved by one
   successful enroll on the realme.
2. **Android 17 loopback + LAN permission changes** (spec §13
   :1198-1203) — unresolved for targetSdk 37; Phase 2 pins
   targetSdk 35, so out of sight; TEST before any future bump.
3. **Intake rate limit is per-instance behind the tunnel**
   (recon-core §H12) — device retries share 20/h with every client;
   mitigated by 429 backoff; risk only during operator-debugging
   loops.
4. **409-on-reinstall UX** — provider_name `"satellite"` means every
   re-registration needs the operator to retire the old row first
   (§2a.1). Alternative (fingerprint-suffixed names) rejected: stable
   naming beats friction for a single-satellite lane. Open question:
   whether RFC-018 §18's one-tap-replace can retire + re-approve in
   one gesture (core-side UX, not this phase).
5. **DEGRADED-STALE threshold** — Phase 2 uses the immediate rule
   (pending + last-attempt-failed); §14.9's display-threshold tuning
   is deferred to Phase 4 observation. Evidence: the spec's own
   `provisional(2026-12-28)` marker (spec:1264-1267).
6. **Clock skew affects DEGRADED display only** (A8 narrowed the
   question, spec:1250-1252) — a wrong device clock could show
   DEGRADED early/late or break tunnel TLS; no mitigation beyond
   observation; open per §14.5.
7. **Keystore hardware backing of the realme's keys unknown**
   (TEE vs software; recon-android "could not establish") —
   informational; key attestation (§14.3) is the recorded future
   check.
8. **Conscrypt Ed25519 SOFTWARE-key availability on device** — D13
   verification uses BouncyCastle (JVM-identical), so no risk to the
   wire; flagged only as a curiosity if the fallback path activates.
9. **Drain lane vocabulary tension** (recon-core §H11) — resolved BY
   the follow-up core slice; until then Phase 4 live drain waits.
   The device code is invariant to it.
10. **ColorOS install/USB friction** — known, documented in the smoke
    protocol cautions; no design mitigation (physical-lane facts).

---

## Subagent spec map (sections that together form each slice's standalone spec)

Environment facts EVERY slice author is given (in addition to the
sections below): worktree
`/home/kureshii/.wt/satellite-phase2-app` (branch `feat/satellite-app`,
base commit `0cfbcb2`, identical to `main`); a gitignored
`local.properties` with `sdk.dir=/home/kureshii/.local/android-tools`
MUST exist before any Gradle run (copy from
`/home/kureshii/memogarden/memogarden-android/local.properties`);
build/test command `JAVA_HOME=/usr/lib/jvm/java-17-openjdk ./gradlew
-p /home/kureshii/.wt/satellite-phase2-app :satellite:assembleDebug
:satellite:testDebugUnitTest`; commit locally, DO NOT push; §5
constraints apply verbatim (deletion ban, no /tmp, `:app` untouched);
spec = `/home/kureshii/memogarden/plan/satellite_handshake_specification_v0_3.md`
at the repo's plan tree; vector constants = §2d of this document.

- **S1** (module scaffold + pure-JVM protocol core): §0, §1.1–1.2,
  §2a (grammar context), §2b.3, §2c.1–2c.2 (route names),
  §2c.3–2c.4 (defined surface names), §2d (encodings + constants),
  §3 D1–D3, §4.1–4.2 (test targets), §5. No Android-framework work.
- **S2** (keys + CSR + registration client + pin + custody): §0
  (P2/P4/P7/P9), §1.3 (state machine), §2a.1–2a.4, §2b.1–2b.2,
  §2d, §3 D4–D8, §4.1 block-1 CSR vectors, §4.5, §5 (custody
  constraints 2, 9), §6 item 6 (renewal stub context). MockWebServer
  fixtures allowed.
- **S3** (TLS listener + HTTP layer + identity endpoint + FGS): §0
  (P3, P5), §1.2, §1.3 (LISTENING entry), §2b.3 (context), §2c.1–2c.2,
  §2d, §3 D9–D12, §4.2, §4.6 cautions (device halves are NOT their
  job — smoke is parent-run), §5 (constraints 3–8).
- **S4** (capability gate + outbox + drain + drain-state + UI): §0
  (P6, P7, R2, R3), §1.3, §2a.5, §2b.3, §2c.3–2c.5, §2d, §3 D13–D16,
  §4.3–4.5, §5 (constraints 1–2, 9), §6 items 1–2 (follow-up
  context for the stubs). MockWebServer fixtures required.

