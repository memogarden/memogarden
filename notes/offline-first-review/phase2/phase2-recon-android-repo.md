# Phase-2 recon anchors — memogarden-android repo + Phase-0 spike

**Status:** read-only recon report, 2026-12-29. Sources: repo `main`
(`/home/kureshii/memogarden/memogarden-android`, HEAD branch `main`),
spike branch `feat/phase0-spike` (commit `e89bde2`, read via `git show`
only — no checkout), Phase-0 records
(`notes/offline-first-review/phase2/phase0-spike/`), platform-facts note
(`platform-facts-android-keystore-2026-12-28.md`), Phase-1 records
(skims), and ZCode project memory notes. Repo file anchors are
`path:line` relative to the repo root unless prefixed with an absolute
path; spike anchors are `feat/phase0-spike:<path>:<line>`. Secrets were
NOT read (kit/out CA keys, keystore files — custody facts only).

## Bottom line

- `:app` is a single-module Kotlin 2.0.21 / AGP 8.7.3 / Gradle 8.9
  Compose app (applicationId `net.memogarden.android`, minSdk 29,
  target/compileSdk 35, versionCode 4 / versionName "0.3.0"); no
  serialization, no DataStore, no DI — OkHttp 4.12.0 + org.json +
  raw SQLite + WorkManager 2.9.1.
- The app has TWO credential lanes today: RFC-018 pairing (`X-API-Key`,
  `pairing.bin` wrapped by AndroidKeyStore AES key alias `mg-master`)
  and the IdP RFC-8628 device flow (`Authorization: Bearer`,
  `idp_tokens.bin`, alias `mg-idp`, pinned issuer
  `https://accounts.memogarden.net`, client `cli_device_operator`).
- TLS posture: NO `network_security_config.xml`, no pinning, no custom
  trust manager; `usesCleartextTraffic="true"`; the app trusts system
  CAs (public web PKI) and reaches core via the tunnel domain — the
  default URL in the UI is `https://mg.ngjunsiang.me`. The internal CA
  lives only in the phone's user store for the BROWSER lane; apps
  targeting 24+ ignore user CAs (spec item O6), so `:app` cannot use the
  Caddy :8443 front door without new trust wiring.
- Background execution today: two CoroutineWorkers (media + trellis),
  one manifest BroadcastReceiver (DismissReceiver), NO Service at all.
  The spike's specialUse FGS would be the app's first — README v1
  explicitly said "No foreground service in v1".
- The spike (`:spike`, applicationId `me.memogarden.spike`) is
  standalone and proven on-device end to end: P-256 AndroidKeyStore key
  (alias `spike-tls`, PURPOSE_SIGN, digests NONE+SHA256), BouncyCastle
  empty-subject CSR, `setKeyEntry` leaf replacement, SSLContext←
  KeyManagerFactory server on 127.0.0.1:7401, specialUse FGS —
  Phase-0 (b)/(d) PASS, P1–P5 LIVE, freezer never bit.
- `:app` does NOT ship BouncyCastle; the spike needs bcprov-jdk18on +
  bcpkix-jdk18on 1.78.1 (platform BC lacks PKCS#10) plus one packaging
  exclude.
- Tests are pure-JVM JUnit 4 over deliberately framework-free logic;
  there is no Robolectric, no instrumented tests, and NO TLS/KeyStore
  test harness — the keystore/SSL halves are emulator/device-verified
  by house convention.
- Module-layout fork: same-applicationId module = install-over
  (state-preserving `install -r` proven) + free code reuse but adds BC
  deps + an FGS permission to the shipped media app; separate app =
  spike-precedented isolation but duplicates enrollment/custody code
  and puts a second enrolled key on the device either way.
- The single-node-key ruling (`AGENTS.md:10-12`) constrains BOTH
  options: a satellite registration creates a second enrolled key on
  the same device — the ruling must be re-taken regardless of layout.
- Build env: Java 17 (`JAVA_HOME=/usr/lib/jvm/java-17-openjdk`),
  `sdk.dir=/home/kureshii/.local/android-tools` via a gitignored
  `local.properties` that every new worktree must copy.

## A. BUILD + MODULE FACTS (as-built on main)

- Root `build.gradle.kts:1-5` — plugins `com.android.application`
  version **8.7.3**, `org.jetbrains.kotlin.android` version **2.0.21**,
  `org.jetbrains.kotlin.plugin.compose` version **2.0.21**, all
  `apply false`.
- `gradle/wrapper/gradle-wrapper.properties:3` —
  `distributionUrl=https\://services.gradle.org/distributions/gradle-8.9-bin.zip`
  (Gradle **8.9**). `gradle/wrapper/gradle-wrapper.jar` present in git
  (see `git ls-tree feat/phase0-spike` — binary, not inspected).
- `app/build.gradle.kts:7-17` — `namespace = "net.memogarden.android"`,
  `compileSdk = 35`, `applicationId = "net.memogarden.android"`,
  `minSdk = 29`, `targetSdk = 35`, `versionCode = 4`,
  `versionName = "0.3.0"`.
- Build types `app/build.gradle.kts:19-23` — only `release { isMinifyEnabled = false }`.
  **No `signingConfigs` block anywhere** → AGP produces an unsigned
  release APK; distribution is debug-build-only in practice (GitHub
  prerelease `v0.1.0-debug` app-debug.apk per project memory
  `memogarden-android-exploration.md:74`; releases `v0.2.0-debug`,
  `v0.2.1-debug` at :78). Debug builds use the machine's default debug
  keystore (standard AGP behavior; not configured in-repo).
- JVM: `sourceCompatibility/targetCompatibility = VERSION_17`
  (`app/build.gradle.kts:25-28`), `kotlinOptions.jvmTarget = "17"`
  (:30-32). JDK: **Java 17** — `JAVA_HOME=/usr/lib/jvm/java-17-openjdk`
  (`AGENTS.md:61-62`).
- `gradle.properties:1-4` — `-Xmx2048m`, `android.useAndroidX=true`,
  `android.nonTransitiveRClass=true`, `kotlin.code.style=official`.
- `settings.gradle.kts:1-18` — google()/mavenCentral()/gradlePluginPortal()
  plugin repos (:1-7); `repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)`
  (:10); `rootProject.name = "memogarden-android"` (:17);
  **`include(":app")` is the only module** (:18). No version catalog —
  versions are inline.
- Every dependency with version (`app/build.gradle.kts:39-55`):
  - `androidx.compose:compose-bom:2024.12.01` (platform, :40)
  - `androidx.core:core-ktx:1.15.0` (:41)
  - `androidx.activity:activity-compose:1.9.3` (:42)
  - `androidx.compose.ui:ui` (BOM-managed, :43)
  - `androidx.compose.material3:material3` (BOM-managed, :44)
  - `androidx.compose.ui:ui-tooling-preview` (BOM-managed, :45)
  - `androidx.lifecycle:lifecycle-runtime-compose:2.8.7` (:46)
  - `androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7` (:47)
  - `androidx.work:work-runtime-ktx:2.9.1` (:48)
  - `com.squareup.okhttp3:okhttp:4.12.0` (:49)
  - `org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1` (:50)
  - test: `junit:junit:4.13.2` (:51), `org.json:json:20240303` —
    "Real org.json for local unit tests (android.jar's copy is
    stubbed)" (:52-53)
  - debug: `androidx.compose.ui:ui-tooling` (:54)
- Presence checklist: Kotlin serialization **ABSENT**; coroutines
  **present** (1.8.1); OkHttp **present** (4.12.0); WorkManager
  **present** (2.9.1); DataStore **ABSENT**; **BouncyCastle ABSENT
  from :app** (it exists only in the spike — `feat/phase0-spike:spike/build.gradle.kts:40-41`).
- Packaging excludes: **none in :app** (no `packaging {}` block). The
  spike has one: `packaging { resources.excludes += "META-INF/versions/9/OSGI-INF/MANIFEST.MF" }`
  (`feat/phase0-spike:spike/build.gradle.kts:29-31` — the three
  BouncyCastle jars each carry the same MR-JAR OSGi manifest entry).
- `.gitignore:1-11` — `.gradle/`, `build/`, `.idea/`, `*.iml`,
  `local.properties`, `.kotlin/`. `local.properties` content is only
  `sdk.dir=/home/kureshii/.local/android-tools`.
- Adding a second module would touch: `settings.gradle.kts` (one
  `include(":spike")`-style line — the spike branch shows exactly this
  one-line change, `git diff main feat/phase0-spike -- settings.gradle.kts`),
  a new module dir + its `build.gradle.kts` (root plugin versions are
  reusable as-is since they are declared `apply false` at root), and
  documentation (`AGENTS.md`/`README.md` describe a single app). No
  version catalog to update; `.gitignore` already covers `build/`.
  Worktree caveat: a gitignored `local.properties` must be COPIED into
  every new android worktree or gradle fails
  (`memogarden-android-satellite-direction.md:425-427`).

## B. EXISTING `:app` ARCHITECTURE

### Source tree (app/src/main/java/net/memogarden/android/, one-line role each)

- `MgApp.kt` — Application: seeds UI from persisted summaries, MediaStore
  ContentObserver → one-shot sync (:47-58), trellis ensure-scheduled when a
  credential exists (:63-65), process-lifetime NetworkCallback anchoring a
  reconnect flush (OF-39; :29-36 and :67-90 — the callback is a `private val`
  class property after the inline-anonymous version died after its first edge).
- `MainActivity.kt` — auth-gate Compose host: DeviceFlowScreen if opened,
  HomeScreen once EITHER lane holds a credential, else AuthScreen (:51-73).
- `auth/DeviceFlowViewModel.kt` — RFC 8628 device-flow login: one cancellable
  poll Job (:50, :62-95), logout = revoke + clear + revert workers to
  pairing (:98-106), signIn persists tokens + flips `authMode` + schedules
  workers (:156-163).
- `core/ApiAuth.kt` — sealed credential type: `ApiKey` → `X-API-Key`,
  `Bearer` → `Authorization: Bearer <jwt>` (:10-19).
- `core/ApiClient.kt` — thin OkHttp client: enrollment intake/status/claim
  (:42-88), streamed file upload (:101-147), `/mg` query pages
  (:165-195), event push (:202-220); OkHttp timeouts connect 15 s /
  read 120 s (:35-38); `CAPABILITIES = listOf("provider_push", "artifact_write")`
  (:243-246).
- `core/AuthResolver.kt` — worker-credential resolution: `AuthDecision.effectiveMode`
  pure table (:13-26); `resolve()` picks pairing vs IdP with at-use refresh
  (:50-65); `afterAuthRejected` = one forced IdP refresh on 401 (:72-82);
  `OncePerPass` budget (:98-102); `withAuthRetry` = exactly one 401 fallback
  retry (:112-127).
- `core/Device.kt` — `displayName()` = MANUFACTURER + MODEL (:9-13);
  `fingerprint()` = `"andro-" + ANDROID_ID.take(16)` (:15-20).
- `core/DeviceFlowClient.kt` — RFC 8628 transport pinned to the live IdP:
  endpoints `/device/authorize`, `/token`, `/revoke` (:78-138); `CLIENT_ID = "cli_device_operator"`
  (:190), `DEFAULT_BASE_URL = "https://accounts.memogarden.net"` (:193);
  refresh tokens rotate on every use; a 200 without a rotated refresh token
  throws `RefreshRotationException` (:154-166); OkHttp 15 s/30 s (:72-75).
- `core/DeviceFlowPoll.kt` — pure poll pacing machine (framework-free):
  interval-first pacing, slow_down +5 s cumulative, local deadline, terminal
  reasons (:19-81).
- `core/IdpSession.kt` — IdP session: file-backed, rotation discipline
  (new refresh persisted BEFORE use, :77-111), `FamilyDead` clears tokens,
  logout clears first then best-effort revoke (:113-123).
- `core/IdpSessionPolicy.kt` — pure refresh policy: 60 s skew window
  (:15-18); `invalid_grant`/rotation-unsafe ⇒ FAMILY_DEAD (:32-34).
- `core/IdpTokenStore.kt` — `idp_tokens.bin` AES-256-GCM under AndroidKeyStore
  alias **`mg-idp`** (:83), ATOMIC temp-file+rename saves (:31-39).
- `core/IdpTokens.kt` — token data class + JSON codec (`instance_url`,
  `access_token`, `access_expires_at_ms`, `refresh_token`, `scope`,
  `device_name`; :25-45).
- `core/LaneConfig.kt` — SharedPreferences `"lanes"`: lane toggles, SAF tree
  uri, summaries, `auth_mode` (:6-42).
- `core/SecretStore.kt` — `pairing.bin` AES-256-GCM under alias **`mg-master`**
  (:92); JSON fields `instance_url`, `api_key`, `key_id`, `provider_name`,
  `capabilities` (:33-38).
- `core/SyncBus.kt` — StateFlow summary publication worker→UI (:7-14).
- `core/SyncFailure.kt` — pure TRANSPORT vs CONTENT classifier for WorkManager
  endings (OF-39; :26-52).
- `core/SyncState.kt` — SQLite `sync_state.db` v1: `uploaded(uri,lane,last_modified,size,uploaded_at,file_uuid)`
  + `failed` ledger (:25-35).
- `enroll/EnrollmentViewModel.kt` — RFC-018 auto-claim pairing state machine
  (see below).
- `lanes/Candidate.kt` — one uploadable file descriptor (:5-15).
- `lanes/DownloadsLane.kt` — persistable SAF tree walk, depth 6 (:12-68).
- `lanes/MediaStoreLane.kt` — MediaStore images; Pictures EXCLUDES
  `%Screenshot%`, Screenshots = LIKE (:21-63) — the disjoint-lane invariant.
- `lanes/MediaSyncWorker.kt` — CoroutineWorker scan+upload+ledger; CONNECTED
  constraint (:151-153), periodic UPDATE (:163-175), one-shot KEEP
  (:177-189), `MAX_UPLOAD_BYTES = 25 MiB` (:145), transport-fail → `Result.retry()`
  (:119).
- `trellis/DismissReceiver.kt` — deleteIntent target: local sticky dismissal +
  journal + `flushNow` (:19-47); OEM note: can be BLOCKED by realme auto-launch
  management (:13-16).
- `trellis/NotificationEventFactory.kt` — NotificationEvent fact JSON
  (`type/data/metadata`; data = `notification_uuid`, `emitter` ("trellis-android"),
  `device`, `action`, `realized_at`) (:30-52).
- `trellis/NotificationProjector.kt` — shelf projection: channel **"memogarden"**
  (:101), tag = uuid, tap = ACTION_VIEW deep link, deleteIntent (:37-71),
  `canPost()` gate (:27-30), `activeTags()` for the shelf-diff (:85-88).
- `trellis/NotificationSyncWorker.kt` — trellis watch: pull ACTIVE
  Notification list → Reconcile → post/update/retract + ShelfDiff + event
  flush; `RUNNING` Mutex single-flight (:319); unique names
  `notification-sync-periodic` / `notification-sync-now` / `notification-flush`
  (:301-303); CONNECTED constraint (:327-329).
- `trellis/Reconcile.kt` — pure list-reconcile + `DeepLink.platformUrl`
  (`<origin>/apps/...` composition, :60-79) + `EventKeys` dedupe identity
  (:87-102).
- `trellis/ShelfDiff.kt` — OEM-proof dismissal detection (active upstream +
  not dismissed + missing from shelf ⇒ `dismiss_reason: "shelf_missing"`)
  (:16-36).
- `trellis/TrellisState.kt` — SQLite `trellis_state.db` v2: `projected(uuid,
  etag, posted_at, dismissed)` + `event_pending` + `event_sent`; onUpgrade
  ALTER for v2 (:43-51).
- `ui/AuthScreen.kt` — first-run mode switch pairing↔device-flow (:27-62).
- `ui/DeviceFlowScreen.kt` — device-flow UI; **default URL
  `https://mg.ngjunsiang.me`** (:47), placeholder same (:75), opens
  `verification_uri(_complete)` in the browser (:93-100).
- `ui/HomeScreen.kt` — lane toggles, permission cards (media :87-102;
  POST_NOTIFICATIONS :159-164), Sync now (:175-178), failures list
  (:184-196), PairedCard + AuthModeCard (:200-257).
- `ui/HomeViewModel.kt` — toggles persisted via LaneConfig; `syncNow()` kicks
  both workers (:85-88).
- `ui/PairingScreen.kt` — instance-URL entry + pairing status cards
  (:29-93; placeholder `https://mg.example.me` :54).
- `ui/theme/Theme.kt` — dynamic-color Material3 theme (:13-29).
- Res: `res/values/strings.xml:3` `app_name` = "MemoGarden";
  `themes.xml:3` `Theme.MgAndroid` = `android:Theme.Material.Light.NoActionBar`;
  `colors.xml:3` launcher bg `#2E7D32`. **No `res/xml/` directory exists**
  (no network_security_config — see B1).

### Navigation + screens

No Compose Navigation library (not in deps). `MainActivity.kt:51-73` is a
three-way state if/else: `DeviceFlowScreen` (when opened from Home) →
`HomeScreen` (when `pairing != null || signedIn != null`) → `AuthScreen`
(which internally switches `PairingScreen`/`DeviceFlowScreen`,
`AuthScreen.kt:53-56`). Four screens total.

### Settings storage (what persists where)

- SharedPreferences `"lanes"` (`LaneConfig.kt:7`): `pictures_enabled`,
  `screenshots_enabled`, `downloads_enabled`, `downloads_tree_uri`,
  `last_summary`, `notif_summary`, `auth_mode` (:9-41). NOT secret-bearing
  (:34-38).
- `filesDir/pairing.bin` — pairing credential ciphertext (SecretStore).
- `filesDir/idp_tokens.bin` — IdP tokens ciphertext (IdpTokenStore).
- SQLite `sync_state.db` (media ledger) and `trellis_state.db` v2
  (projection ledger + outbox).
- AndroidKeyStore: aliases `mg-master`, `mg-idp` (AES-256-GCM wrapping keys).

### HTTP client

`ApiClient` wraps one OkHttpClient per instance: connect 15 s / read 120 s
(`ApiClient.kt:35-38`); base URL is a constructor param fed from the
resolved credential's `instanceUrl` (`AuthResolver.kt:57, 86` — pairing's
stored URL or the IdP tokens' URL). The URL is user-entered at pairing /
device-flow start (`EnrollmentViewModel.kt:44-49`,
`DeviceFlowViewModel.kt:63-68`), normalized trim+trimEnd('/'), and stored
only inside the encrypted pairing/token files — changing servers =
re-pair. No retry inside the client: transport vs content classification
(`SyncFailure.kt`) drives WorkManager `Result.retry()` + exponential
backoff under a CONNECTED constraint, and `MgApp`'s NetworkCallback
enqueues KEEP-deduped catch-up one-shots on every `onAvailable` edge
(`MgApp.kt:67-90`). 401 handling: one forced refresh per pass in IdP mode
only (`AuthResolver.kt:112-127`).

### Auth model — credentials and flows

Three credential classes exist:
1. **RFC-018 pairing key** — `SecretStore.Pairing(instanceUrl, apiKey,
   keyId, providerName, capabilities)`; sent as `X-API-Key`
   (`ApiAuth.kt:16`); providerName is the constant `PROVIDER_NAME = "mg-android"`
   (`EnrollmentViewModel.kt:108`).
2. **IdP session tokens** — `IdpTokens`; access sent as Bearer; refresh
   rotates on every use (family-death discipline).
3. **(satellite, future)** — none yet in the repo.

**RFC-018 enrollment END TO END in code:**
- User enters the instance URL on `PairingScreen` → `startPairing`
  (`EnrollmentViewModel.kt:42-65`) → `ApiClient.intake` POSTs
  `/api/v1/enrollments` with body fields **`provider_name`,
  `display_name`, `device_fingerprint`, `wants.capabilities`**
  (`ApiClient.kt:47-56`); response read as **`id`** + **`claim_token`**
  (:57). The claim token lives only in the view-model state, never
  persisted.
- Poll loop every 5 s (`POLL_MS`, `EnrollmentViewModel.kt:109`): GET
  `/api/v1/enrollments/<id>` → `status` (:62-64). On **`approved`** →
  POST `/api/v1/enrollments/<id>/claim` with body **`claim_token`**
  (:73-79); response fields **`api_key`, `key_id`, `provider_name`,
  `capabilities`** (:80-87). On `rejected`/`expired` → Failed (:92-94);
  transient errors keep polling — the intake TTL ends it server-side
  (:98-103).
- Stored: `SecretStore.save(pairing)` (Keystore-encrypted JSON;
  `EnrollmentViewModel.kt:79-86`); then both workers are scheduled
  (:87-88). The claim token is discarded (nothing retains it).
- API-key attachment: every authed call carries `ApiAuth.header()` —
  `X-API-Key: <key>` (pairing) or `Authorization: Bearer <jwt>` (IdP)
  (`ApiClient.kt:129, 222-227, 208-213`).
- Operator side (context): approve on `/console/enrollments`; fresh
  enrollments need a one-time server-side PATCH to grant `mg_api`
  (`AGENTS.md:51-56`, `README.md:47-50`).

**IdP device-flow lane:** `DeviceFlowViewModel.startDeviceFlow` →
`DeviceFlowClient.authorize(deviceName)` → `DeviceFlowPoll` pacing →
`pollToken` until Approved/Denied; approval happens OUTSIDE the app at
the IdP `/link` page (`DeviceFlowViewModel.kt:26-30`); tokens persisted
via `IdpSession.signIn` + `authMode = "idp"` (:156-163); endpoints
pinned to `https://accounts.memogarden.net`, client
`cli_device_operator` (`DeviceFlowClient.kt:188-197`).

### B1. How the app reaches core over TLS

- **No `network_security_config.xml` exists** — `app/src/main/res/`
  contains only `drawable/`, `mipmap-anydpi-v26/`, `values/` (verified
  by directory listing). No TrustManager customization, no certificate
  pinning, no `networkSecurityConfig` attribute anywhere in
  `AndroidManifest.xml` or the Kotlin sources.
- `AndroidManifest.xml:25` — `android:usesCleartextTraffic="true"` on
  `<application>`: cleartext is deliberate "for LAN/dev pairing, plain
  `http://<host>:8600` works" (`README.md:78-79`).
- Therefore the app's TLS trust = the platform default for a targetSdk
  35 app: **system CAs only (public web PKI)**. The phone's user-store
  `MemoGarden Internal CA` (the operational Phase-1 CA — teardown record
  confirms "the store retains ONLY the operational `MemoGarden Internal
  CA`", `phase0-spike/results.md:216-217`) is a BROWSER-lane trust
  anchor (Chrome honors user CAs; Firefox ignores them —
  `android-device-automation-gotchas.md:33-39`). Native apps targeting
  24+ ignore user CAs — recorded as spec item O6 "API 24+ ignore user
  CAs" (`memogarden-android-satellite-direction.md:100-101`), which is
  why "native clients EXCLUDED v1". UNVERIFIED in-repo: no
  code/test/label demonstrates OkHttp's user-CA behavior on this build;
  the O6 note + the absence of any trust config is the evidence.
- URL the operator's phone uses for core today: the tunnel domain —
  **`https://mg.ngjunsiang.me`** is the default/placeholder instance URL
  in the UI (`ui/DeviceFlowScreen.kt:47,75`) and the sample in tests
  (`IdpTokensJsonTest.kt:21`). LAN alternatives recorded in notes:
  Caddy wildcard `*:8443` TLS → loopback :7400, firewalld-gated to
  192.168.1.0/24 (`phase1-recon-anchors.md:137-139`; topology in
  `memogarden-offline-first-phase1.md:17-26`); raw-IP `https://192.168.1.49:8443`
  is TLS-valid (leaf SAN carries the IP) but the Host allowlist answers
  `InvalidHost` 403 by design (`memogarden-offline-first-phase1.md:43-46`),
  `memogarden.local` does not resolve in Android browsers (:40-42), and
  the router-DNS `memogarden.internal` un-park lane was DROPPED 12-29
  (`memogarden-offline-first-phase2.md:88-103`). The loopback-only core
  binds `127.0.0.1:8600,127.0.0.1:7400` on the server
  (`memogarden-offline-first-phase1.md:17-19`).

### B2. Credential custody (AndroidKeyStore) — exact quotes

**`mg-master`** (`core/SecretStore.kt:62-77, 91-95`):
```kotlin
private fun masterKey(): SecretKey {
    val keystore = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
    (keystore.getKey(KEY_ALIAS, null) as? SecretKey)?.let { return it }
    val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
    generator.init(
        KeyGenParameterSpec.Builder(
            KEY_ALIAS,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
        )
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .build()
    )
    return generator.generateKey()
}
```
with `KEY_ALIAS = "mg-master"`, `TRANSFORMATION = "AES/GCM/NoPadding"`,
`IV_LEN = 12` (:91-95); ciphertext = iv-prefixed `filesDir/pairing.bin`
(:30, :79-89). Wrap path `save()` :32-40; unwrap path `load()` :42-56
(runCatching → null on corrupt/keystore loss).

**`mg-idp`** (`core/IdpTokenStore.kt:53-68`) — the identical builder
chain (PURPOSE_ENCRYPT|DECRYPT, GCM, NoPadding, keySize 256) under
`KEY_ALIAS = "mg-idp"`, `FILE_NAME = "idp_tokens.bin"` (:82-87); saves
are ATOMIC temp+rename because refresh rotation must land the NEW token
before any use (:20-26, :31-39).

**Repo custody rules** (`AGENTS.md:22-24`, verbatim): " **Key custody**:
AndroidKeyStore AES-GCM wrapping `pairing.bin`. The API key and claim
token must never hit SharedPreferences, logs, or backups
(`allowBackup=false`)." Enforced by `AndroidManifest.xml:24`
(`android:allowBackup="false"`). The IdP store mirrors this ("Tokens
never land in SharedPreferences, logs, or backups",
`IdpTokenStore.kt:15-19`); `IdpSession` adds "NEVER logs token
material" (`IdpSession.kt:10`).

## C. BACKGROUND EXECUTION

- **Services: NONE in `:app`.** The only Service in the repo is the
  spike's `ListenerService` (separate app). `README.md:85-87` (v1
  ruling): "No foreground service in v1 — OEM battery optimization
  (HyperOS etc.) may delay periodic runs; lane-by-lane special-access
  onboarding is a later slice." A new always-on specialUse FGS would be
  the app's first foreground service; nothing existing collides — the
  complement is real: a specialUse FGS held the process at
  `curProcState=2`, outside the cached class the freezer targets
  (`phase0-spike/results.md:176-177`), which should only help the
  existing WorkManager streams on this device.
- **Workers** (WorkManager, not manifest-declared):
  - `MediaSyncWorker` — unique periodic `media-sync-periodic` +
    one-shot `media-sync-now` (`MediaSyncWorker.kt:141-142`); CONNECTED
    constraint, deliberately NOT UNMETERED (:147-153); periodic
    `ExistingPeriodicWorkPolicy.UPDATE` (:163-175), one-shot
    `ExistingWorkPolicy.KEEP` (:177-189); exponential backoff
    (:166-170).
  - `NotificationSyncWorker` — unique names `notification-sync-periodic`,
    `notification-sync-now`, `notification-flush`
    (`NotificationSyncWorker.kt:301-303`); same CONNECTED constraint
    (:327-329); **single-flight via `RUNNING = Mutex()` tryLock-skip**
    (:319, :68-77) — the 0.2.0 field race double-pushed one event
    (:44-47). `flushNow` = flush-only one-shot (:364-383).
- **BroadcastReceiver:** `DismissReceiver` — manifest
  `AndroidManifest.xml:38-40`, `android:exported="false"`; action
  `net.memogarden.android.trellis.DISMISSED` (`DismissReceiver.kt:50`);
  records sticky dismissal + journals + `flushNow`. Known-blockable by
  realme-class auto-launch management; `ShelfDiff` is the fallback
  (:13-16).
- **Process-lifetime callbacks** in `MgApp`: MediaStore Images
  ContentObserver → one-shot media sync (:47-58); `ConnectivityManager.NetworkCallback`
  `onAvailable` → both `syncNow` streams (:29-36, :81-90) — anchored as
  a class property because OEM battery managers drop unanchored ones
  (:24-28).
- **Notification channels:** `"memogarden"` (IMPORTANCE_DEFAULT,
  `NotificationProjector.kt:94-105`). The spike adds its own
  `"spike-listener"` IMPORTANCE_LOW channel (separate app).
- **Scheduling pattern:** 15-min periodic floor + reconcile-on-app-start
  + manual "Sync now" + observer/network edges
  (`README.md:17, 83-84`). Single-flight: trellis uses the Mutex; media
  relies on KEEP dedupe for one-shots.
- **POST_NOTIFICATIONS:** manifest `AndroidManifest.xml:16`; runtime
  card at 33+ (`HomeScreen.kt:159-164`); without the grant posts are
  withheld and NEVER ledgered (`README.md:49-50`,
  `NotificationProjector.kt:27-35`). A foreground-service notification
  (the satellite's) needs this grant to be visible — the spike
  requests it at first listener start
  (`feat/phase0-spike:spike/src/main/java/me/memogarden/spike/MainActivity.kt:239-247`;
  results confirm the dialog appeared before FGS start,
  `phase0-spike/results.md:140-142`).
- **Battery/autostart (realme/ColorOS):** auto-launch management blocks
  the deleteIntent broadcast (`DismissReceiver.kt:13-16`); OEM
  management may defer WorkManager one-shots; the 15-min periodic is
  the capture floor and battery-exemption onboarding is explicitly a
  LATER slice (`README.md:39-46`). ColorOS `adb install` needs an
  on-screen confirm (~2 min) and run-as file WRITES to shared_prefs are
  SELinux-denied on this device (`memogarden-android-exploration.md:83`).

## D. TESTS

- Files under `app/src/test/java/net/memogarden/android/` (11):
  - `core/ApiAuthTest.kt` — header selection (X-API-Key / Bearer).
  - `core/AuthDecisionTest.kt` — mode-resolution table incl. dead-IdP
    revert and fresh-install ordering edge.
  - `core/DeviceFlowPollTest.kt` — RFC 8628 pacing/slow_down/deadline/
    terminal reasons.
  - `core/IdpSessionPolicyTest.kt` — refresh skew window + FAMILY_DEAD
    vs TRANSIENT classification.
  - `core/IdpTokensJsonTest.kt` — token JSON round-trip + garbage→null.
  - `core/SyncFailureTest.kt` — TRANSPORT/CONTENT classification incl.
    cause-chain precedence and SSLException as transport.
  - `trellis/DeepLinkTest.kt` — platform-URL composition.
  - `trellis/EventKeysTest.kt` — dedupe-key identity + action enum.
  - `trellis/NotificationEventFactoryTest.kt` — exact five-field fact
    shape vs the schema.
  - `trellis/ReconcileTest.kt` — post/update/retract plan table.
  - `trellis/ShelfDiffTest.kt` — OEM-proof dismissal detection.
- Framework/versions: **JUnit 4.13.2** + **org.json:json:20240303**
  (test deps only — `app/build.gradle.kts:51-53`). **No Robolectric,
  no instrumented (androidTest) source set exists.**
- How tests run (`AGENTS.md:62`):
  `JAVA_HOME=/usr/lib/jvm/java-17-openjdk ./gradlew testDebugUnitTest`.
- Style: the tested seams are deliberately framework-free pure
  Kotlin (objects/data classes) — "pure JVM (JUnit) … The
  Android-framework halves (projection, SQLite, network) are exercised
  on the emulator, not unit-tested" (`AGENTS.md:71-74`).
- **Absence of any TLS/KeyStore test harness: confirmed.** Nothing in
  `app/src/test` touches `javax.net.ssl`, `java.security.KeyStore`, or
  BouncyCastle. Pure-JVM crypto/protocol logic that does NOT need the
  Android provider (canonical-string building, base64 grammar checks,
  CSR DER/PEM assembly via BouncyCastle, JSON envelopes) would fit the
  existing style fine — BouncyCastle jdk18on is ordinary JVM-usable and
  could be a `testImplementation` too — but anything instantiating
  AndroidKeyStore or an Android SSLContext cannot run on the JVM and
  has no harness today.

## E. THE SPIKE, FILE BY FILE (branch `feat/phase0-spike`, commit `e89bde2`)

Module wiring: `settings.gradle.kts` gains exactly `include(":spike")`
(diff vs main is one line). `feat/phase0-spike:spike/build.gradle.kts`:
namespace+applicationId `me.memogarden.spike` (:7, :11), compileSdk 35 /
minSdk 29 / targetSdk 35 / versionCode 1 / versionName "0.1.0"
(:8-15), JVM 17 (:18-25), the packaging exclude (:29-31), and
dependencies **`org.bouncycastle:bcprov-jdk18on:1.78.1`** +
**`org.bouncycastle:bcpkix-jdk18on:1.78.1`** (:40-41) with the reason
in comments (:35-39): "the Android platform BouncyCastle copy lacks the
PKCS#10 classes, so the full library rides along. bcpkix carries
org.bouncycastle.pkcs (PKCS10CertificationRequestBuilder) and
org.bouncycastle.operator (JcaContentSignerBuilder); bcprov stays
pinned for the asn1 + pem classes."

### `spike/src/main/AndroidManifest.xml`

Permissions: INTERNET (:5), FOREGROUND_SERVICE (:7),
FOREGROUND_SERVICE_SPECIAL_USE (:9), POST_NOTIFICATIONS (:12, with the
comment "Runtime-granted at first listener start on 33+ so the FGS
notification is visible"). `<application>` has label/theme/
`allowBackup="false"` (:14-17) — **no `android:name` Application class,
no cleartext flag**. Launcher activity `.MainActivity` exported (:19-26).
Service (:30-37):
```xml
<service
    android:name=".ListenerService"
    android:exported="false"
    android:foregroundServiceType="specialUse">
    <property
        android:name="android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE"
        android:value="satellite-loopback-listener" />
</service>
```

### `spike/src/main/java/me/memogarden/spike/MainActivity.kt` (266 lines)

Plain `Activity` (not ComponentActivity), hand-built Views, four
buttons (:76-79) + a monospace log view polled every 400 ms (:48-53).

**Key generation** — `generateKeyAndCsr()` (:122-159). The full
KeyGenParameterSpec builder chain (:125-134), verbatim:
```kotlin
val generator = KeyPairGenerator.getInstance("EC", "AndroidKeyStore")
val spec = KeyGenParameterSpec.Builder(
    KEY_ALIAS,
    KeyProperties.PURPOSE_SIGN,
)
    .setAlgorithmParameterSpec(ECGenParameterSpec("secp256r1"))
    .setDigests(KeyProperties.DIGEST_NONE, KeyProperties.DIGEST_SHA256)
    .build()
generator.initialize(spec)
val keyPair = generator.generateKeyPair()
```
Alias = **`spike-tls`** (`companion object`, :262). Digests NONE+SHA256
"so both raw-DIGEST TLS signing and SHA256withECDSA CSR signing are
authorized" (docstring :117-120). It then logs
`private extractable=${keyPair.private.format != null}` (:135-138 —
live result `false`, `phase0-spike/results.md:124-126`), reads the
auto-generated placeholder cert (:140-146 — subject `CN=Fake`,
results :126), and writes the CSR to `filesDir/spike.csr` (:148-154).

**CSR build** — `buildCsrPem()` (:161-172), verbatim BouncyCastle usage:
```kotlin
val subject = X500Name(arrayOf<RDN>()) // EMPTY subject (spec §4 shape)
val spki = SubjectPublicKeyInfo.getInstance(publicKey.encoded)
val builder = PKCS10CertificationRequestBuilder(subject, spki)
val signer = JcaContentSignerBuilder("SHA256withECDSA").build(privateKey)
val csr = builder.build(signer)
```
then `PemObject("CERTIFICATE REQUEST", csr.encoded)` through a
`PemWriter` (:167-171). Subject EMPTY; **no requested extensions/SANs**
(:119-120, :153). BouncyCastle classes used:
`org.bouncycastle.asn1.x500.RDN`, `...x500.X500Name`,
`...x509.SubjectPublicKeyInfo`,
`org.bouncycastle.operator.jcajce.JcaContentSignerBuilder`,
`org.bouncycastle.pkcs.PKCS10CertificationRequestBuilder`,
`org.bouncycastle.util.io.pem.PemObject`/`PemWriter` (:29-35).
Signature algorithm: **SHA256withECDSA**, signed BY the non-exportable
keystore key (:165).

**Leaf install** — `installLeaf()` (:180-232): reads
`filesDir/spike-leaf.pem` (:183-189), parses via
`CertificateFactory.getInstance("X.509")` (:191-194), loads
AndroidKeyStore and fetches `ks.getKey(KEY_ALIAS, null)` (:200-209),
then **`ks.setKeyEntry(KEY_ALIAS, privateKey, null, arrayOf(leaf))`**
(:210) — the cert-replacement behavior under test — and reads the
chain back from a fresh KeyStore instance, logging each cert's
subject/issuer (:213-227). Chain shape after replacement: length 1,
leaf subject `CN=MEMOSPIKE-LEAF <hex>` / issuer `CN=MEMOSPIKE <hex>`
(results :135-139).

**Service start/stop** — `startListener()` (:238-250) requests
POST_NOTIFICATIONS on 33+ then `startForegroundService(Intent(this,
ListenerService::class.java))`; `stopListener()` (:253-259) sends an
`ACTION_STOP`-flagged `startService` intent. Logging = `SpikeLog`
singleton (below); every outcome also `Log.d("SpikeSrv", …)`.

### `spike/src/main/java/me/memogarden/spike/ListenerService.kt` (253 lines)

Constants (:37-42): `ACTION_STOP = "me.memogarden.spike.ACTION_STOP"`,
`PORT = 7401`, `CHANNEL_ID = "spike-listener"`,
`NOTIFICATION_ID = 7401`.

**Foreground promotion** — `onCreate()` (:49-73) creates the
IMPORTANCE_LOW channel then builds the notification
(`android.R.drawable.ic_lock_lock`, "Spike listener", "HTTPS on
127.0.0.1:7401", ongoing) and calls:
```kotlin
if (Build.VERSION.SDK_INT >= 34) {
    startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
} else {
    startForeground(NOTIFICATION_ID, notification)
}
```
(:63-71). The service-type constant is
`ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE` (:67).

**TLS materialization** — `startListenerLoop()` (:91-139), verbatim core:
```kotlin
val ks = KeyStore.getInstance("AndroidKeyStore")
ks.load(null)
val kmf = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm())
kmf.init(ks, null)
val sslContext = SSLContext.getInstance("TLS")
sslContext.init(kmf.keyManagers, null, null)
val socket = sslContext.serverSocketFactory
    .createServerSocket(PORT, 50, InetAddress.getByName("127.0.0.1")) as SSLServerSocket
```
(:95-105). No explicit protocols/cipher configuration — platform
defaults (live result TLSv1.3 / TLS_AES_256_GCM_SHA384,
`phase0-spike/results.md:149-152`). Bind address **127.0.0.1**, port
**7401**, backlog **50**.

**Accept loop + threading** — one worker `Thread` (:93-138), sequential
`socket.accept() as SSLSocket` (:109-117; `SocketException` while
running logs and breaks). Each connection handled INLINE on the same
thread (`handleConnection`, :141-205): `soTimeout = 8000` (:143),
hand-rolled HTTP request-line + header read (:145-155), then GET
→ 200 HTML (`indexPage()` :207-216: "satellite spike alive" + served
time + cert subject/issuer via `servedLeaf()` :218-231), OPTIONS
→ 204 preflight set (Allow-Origin *, Methods GET/POST/OPTIONS,
Headers Authorization/Content-Type, Vary: Origin; :162-173), else 405
(:189-198). All responses carry `Connection: close`.

**Exception handling** — `BindException` surfaced as a distinct status
line "BIND FAILED: port $PORT already in use (EADDRINUSE)" (:118-124,
protocol §8 requirement); other exceptions logged and the loop dies
(:125-127); `finally` closes the socket swallowing exceptions
(:128-137). `stopListener()` (:233-242) sets the `@Volatile running`
flag and closes the socket; `onDestroy` mirrors it (:244-252).
`onStartCommand` (:75-89): ACTION_STOP → stop + `stopForeground(STOP_FOREGROUND_REMOVE)`
+ `stopSelf` + `START_NOT_STICKY`; otherwise start-if-not-running +
`START_STICKY`.

**Logging** — `SpikeLog.kt` (:14-26): process-wide `ArrayList<String>`
append-only, `@Synchronized`, every line mirrored to logcat under
`SpikeSrv`; the activity renders `SpikeLog.text()` on a 400 ms poll.

### Everything NOT production-ready in the spike

- **Debuggable-only transfer lane:** CSR out / leaf in via
  `adb shell run-as` (`MainActivity.kt:186-188` "push it in via adb
  run-as first"; protocol `phase0-spike/protocol.md:273-281`) — works
  only because the debug APK is debuggable; a release build cannot use
  run-as at all.
- **Hard-coded port** 7401 (`ListenerService.kt:39`) and file names
  `spike.csr` / `spike-leaf.pem` (`MainActivity.kt:263-264`); no
  config, no per-instance port.
- **No handshake protocol:** GET / returns a placeholder HTML page;
  no `Authorization: MG-Satellite` verification, no mint/attestation
  strings, no drain-state endpoint — the wire protocol is entirely
  absent (commit message `e89bde2` scopes it to protocol §8/§9).
- **Signed by the throwaway MEMOSPIKE CA** via `sign_csr.sh`, not the
  MemoGarden core — no core registration path is exercised.
- **Single-threaded, sequential connection handling** (accept loop
  handles inline); no per-connection thread/executor; a slow client
  blocks the listener.
- **Hand-rolled HTTP:** one request per connection (`Connection:
  close`), no request-size limits, no header limits, no keep-alive,
  no graceful drain; `readLine()` on a socket with only an 8 s soTimeout.
- **Swallowed exceptions:** socket close `catch (_: Exception) {}`
  (:130-133, :247-249); `servedLeaf()` reduces any failure to
  "(error: …)" strings (:228-230).
- **Lifecycle gaps:** `START_STICKY` but no restart re-bind logic beyond
  `if (!running)`; POST_NOTIFICATIONS is requested but the service
  starts regardless of the grant result (`MainActivity.kt:239-249`);
  no handling of task-removal/reboot; no STOP on unpair.
- **Test-only UI:** buttons + 400 ms log polling; log is in-memory and
  unbounded (`SpikeLog.kt:15`), lost on process death; notification
  uses a platform drawable, not the app icon.
- **CORS `Access-Control-Allow-Origin: *`** on every response
  (:165, :181, :193) — fine for the probe, unacceptable as a default.
- GET response echoes cert subject/issuer to any loopback client
  (:207-216) — information disclosure to keep out of production.
- BouncyCastle jdk18on (two full jars) shipped in the APK with only the
  OSGi manifest excluded.

## F. PHASE-0 PROCEDURES

All anchors relative to `phase0-spike/` under
`notes/offline-first-review/phase2/` (paths below abbreviated;
absolute root: `/home/kureshii/memogarden/notes/offline-first-review/phase2/phase0-spike/`).

- **CSR transfer (run-as push/pull)** — protocol.md §8 steps 3-4
  (:268-281): pull CSR `adb shell run-as <pkg> cat files/spike.csr > …/app.csr`
  (:273-275, "the spike app is debuggable — `run-as` is the whole
  point"); push leaf `adb push … /data/local/tmp/spike-leaf.pem` then
  `adb shell run-as <pkg> cp /data/local/tmp/spike-leaf.pem files/spike-leaf.pem`
  (:277-281).
- **`sign_csr.sh` contract** (`kit/sign_csr.sh`, read; CA keys NOT read):
  usage `sign_csr.sh <csr.pem> <out-leaf.pem>` (:4-6); signs with the
  CONSTRAINED CA (`out/ca.pem` + `out/ca-key.pem`, :31-36); **ignores
  any CSR-requested SANs** and stamps exactly
  `subjectAltName = IP:127.0.0.1` (:44-51); replaces the subject with
  opaque `CN=MEMOSPIKE-LEAF <openssl rand -hex 6>` (:38, :43); EKU
  serverAuth, `basicConstraints = critical,CA:FALSE`,
  `keyUsage = critical,digitalSignature`, 825 days (:40-49). Contract
  statement in protocol.md §3.2 (:108-111): "signs a supplied PKCS#10
  CSR into a leaf, IGNORING any requested SANs and stamping
  `IP:127.0.0.1` only — mirrors spec §4 'Core sets the leaf's SANs
  ITSELF'". The Phase-1 core implementation mirrors this (CSR-requested
  SANs ignored, `phase1-core-impl-spec.md:159-161`).
- **adb wiring + verification** — protocol.md §2 (:63-73): host tests
  use `adb reverse tcp:7401 tcp:7401`; on-device listener tests must
  FIRST remove the reverse + stop the host server, then
  `adb forward tcp:7401 tcp:7401`; verification curls:
  `curl --cacert kit/out/ca.pem https://127.0.0.1:7401/…`
  (:207-209, :291-295).
- **Exit-code classification table** — protocol.md §9 (:310-314):
  instant 200 (exit 0) = **LISTENER LIVE**; connects then aborts at 8 s
  (exit 28) = **HANG** (frozen); instant connection-refused/reset
  (exit 7) = **DEAD**; TLS-level failure (exit 35/56) = record
  verbatim.
- **P1–P6 lifecycle matrix + measured results** — protocol.md (:318-326)
  defines P1 foreground / P2 HOME ~10 s / P3 bg ~60 s / P4 screen-off
  60 s / P5 soak 5 min / P6 `am force-stop`; results.md (:172-190):
  **P1–P5 ALL LIVE (exit 0)** with `curProcState=2` at P2 — the FGS
  holds the app out of the cached class; P6 DEAD (exit 35 through the
  forward — a dead device port reads as a TLS connect error, not bare
  refusal). No frozen-listener hang ever materialized; the spec's 5 s
  client timeout "stands as a reasonable defensive guard"
  (:182-186).
- **"Never do this" cautions** (protocol.md + results.md):
  - **NEVER click through a certificate interstitial on 7401** — the
    bypass state would pollute the positive test; throwaway 7403 is the
    click-through port (protocol.md :57-61).
  - **Kill by recorded PID, in its own command; never pkill by name**
    (protocol.md :180-183).
  - **Biometric gates = dark screen = hand to the operator**; check
    `dumpsys power` mWakefulness first (protocol.md Appendix A
    :363-378; gotchas memo :17-23).
  - **The spike CA private key is committed in git history on the
    branch — the CA must NEVER be installed on any device**; amplified
    by the (nc) finding: while `memospike-ca.pem` is installed, its key
    could forge leaves for ARBITRARY hostnames this phone's Chrome
    trusts (results.md :203-223). Teardown VERIFIED 12-28: CA
    uninstalled, spike app uninstalled (keystore alias destroyed with
    the install), pushed files removed (:212-222).
  - **Probe ports:** 7403 = throwaway nc-probe; 7404 = VOID (design
    miss — leaf lacked a 127.0.0.1 SAN so it was a plain hostname
    mismatch, not an NC test); 7405 = the clean dual-IP probe
    (results.md :56-57).
  - Operator-interaction points enumerated in protocol.md §11 (:353-361).
  - If a realme/OEM battery dialog appears, record verbatim +
    screenshot, do NOT blindly dismiss (protocol.md :329-331).

## G. PLATFORM FACTS CONSTRAINING THE ANDROID IMPLEMENTATION

All anchors into `platform-facts-android-keystore-2026-12-28.md`:

- **EC P-256: baseline since API 23**; curve via
  `setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))` (:19).
- **ECDH (`PURPOSE_AGREE_KEY`) only from API 31** (:20).
- **Ed25519/X25519 keystore GENERATION only from Android 15 (API 35)**
  — HAL existed from KeyMint 2.0/Android 13 but the framework landed
  later; no `KEY_ALGORITHM_ED25519` KeyProperties constants; generate
  via `KeyPairGenerator.getInstance("Ed25519", "AndroidKeyStore")` +
  `ECGenParameterSpec("ed25519")` + `DIGEST_NONE` (:21-23).
- **StrongBox: min API 28; NEVER Curve25519 (KeyMint-spec prohibition);
  algorithm subset capped — ECDSA/ECDH P-256 is the elliptic ceiling**;
  detect via `PackageManager.FEATURE_STRONGBOX_KEYSTORE`; fall back on
  `StrongBoxUnavailableException` (:28-30). Security levels via
  `KeyInfo.getSecurityLevel()` (:32). Net: "If the spec wants a single
  algorithm that is TEE- or StrongBox-backed everywhere, EC P-256 is
  the only candidate" (:65).
- **Curve25519 hardware backing: TEE-mandated from KeyMint 2.0+
  devices; upgraded devices with old KeyMint are vendor-dependent;
  verify per-device via attestation, never assume** (:36-39).
- **Key attestation works with NO Play services** — pure platform
  feature; `setAttestationChallenge` + chain from
  `getCertificateChain`; verify offline against pinned Google roots +
  cacheable revocation list; gate on `attestationSecurityLevel ∈
  {TrustedEnvironment, StrongBox}` and `attestationApplicationId`
  matching package name + signing-cert digest (:43-46, :66).
- **Play Integrity is inapplicable to a sideloaded app** (no
  PLAY_RECOGNIZED/LICENSED possible) (:50-51).
- **TLS-from-KeyStore: works via Conscrypt** — `SSLContext` ←
  `KeyManagerFactory` over `AndroidKeyStore`, both roles; cert
  replacement documented ("may be replaced … by a certificate signed
  by a certificate authority", via `setKeyEntry`); LIKELY-not-VERIFIED
  in the note, now empirically PASS on-device (Phase-0 (b)) (:55-56).
- **Conscrypt-only:** non-extractable keystore keys are usable ONLY by
  Conscrypt — NDK BoringSSL/OpenSSL, Netty/tcnative, BouncyCastle JSSE
  cannot (:58).
- **Digest authorization pitfall:** TLS stacks compute the digest
  themselves then sign → generate EC keys with
  `DIGEST_NONE`+`DIGEST_SHA256` (exactly the spike's setting) (:59).
- **Android 15 bans TLS 1.0/1.1 for targetSdk-35 apps** (:60).
- **TLS server cert key: use EC P-256**; Ed25519 certificates have
  poor browser/server coverage — fine only for private-PKI loopback (:56).
- **IP-SAN leaf certs:** cert validation does NOT need a DNS name —
  IP SANs proven on this phone 12-27 (protocol.md :33-36) and the
  internal CA's permitted IP subtrees include 127/8
  (`phase1-recon-anchors.md:126-135`).
- **Foreground-service specialUse + freezer:** the keystore facts note
  does not cover FGS; the operative facts are Phase-0's: manifest
  needs `FOREGROUND_SERVICE_SPECIAL_USE` +
  `foregroundServiceType="specialUse"` + `PROPERTY_SPECIAL_USE_FGS_SUBTYPE`
  (spike manifest :7-9, :30-37); `startForeground` with
  `ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE` on 34+; the
  freezer may stop a CACHED app ~10 s after caching (protocol.md
  :321-322), and the specialUse FGS held the app at `curProcState=2`
  through P1–P5 (results.md :176-184). Also from the lane record: FGS
  type `dataSync` was REJECTED in design (6 h/day cap) in favor of
  specialUse (`memogarden-android-satellite-direction.md:97-99`).
- **Target device:** realme X11 5G (lsusb `22d9:2046 OPPO RMX3780`),
  Android 15 (API 35), serial `EMMRVOWWWCBABYJV`, sideloaded over USB
  (no Play) (protocol.md :40-43; gotchas memo :46; results.md :4).

## H. OPERATOR-DEVICE CONTEXT (source 6 = memory notes)

- **Automation gotchas** (`android-device-automation-gotchas.md`):
  biometric gates make dark screenshots → hand to the operator
  (:17-23); wake with KEYCODE_WAKEUP before screencap (:24-25);
  multiply tap coordinates ×1.2 (screencaps render 900×2000 vs device
  1080×2400) (:26-28); SAF picker hides adb-pushed files → use SEARCH
  (:29-32); Firefox ignores user CAs, pin Chrome with
  `-p com.android.chrome` (:33-39); ColorOS auto-revokes USB debugging
  after ~1 day — lsusb first, re-enable on the phone (:41-49); pinyin
  IME intercepts `input text` (:50-53); Chrome permission dialogs
  render inside the tab — detect via screencap diff (:54-57); **adb
  install of a sideloaded APK stalls ~2 min on ColorOS** (security
  scan + "Continue installation" dialog; shade may cover it) (:58-62);
  curl --cacert needs absolute paths on this host (:63-67); raise +
  restore screen timeout / `svc power stayon` hygiene (:68-71).
- **How the existing app is installed/updated:** debug APKs over USB
  with **`adb install -r`** — "the operator's realme upgraded in place
  via `install -r`" (`AGENTS.md:50-51`; `trellis_state.db` v2
  onUpgrade exercised by exactly that path). Signature = the machine's
  debug keystore (all shipped APKs are debug builds — §A). ColorOS
  confirm dialog applies to every streamed install
  (`memogarden-android-exploration.md:83`, gotchas :58-62). Distribution
  channel of record: GitHub prereleases + Obtainium later
  (`AGENTS.md:83-84`; `memogarden-android-exploration.md:74`).
- **TLS front-door facts** (`memogarden-offline-first-phase1.md:17-34`):
  `memogarden.service` permanently loopback-only
  (`127.0.0.1:8600,127.0.0.1:7400`); `memogarden-proxy.service` =
  Caddy 2.11.7 USER unit, wildcard `*:8443` TLS → loopback :7400,
  `admin off`, no :80 redirect; firewalld tcp/8443 from 192.168.1.0/24
  ONLY (the tcp/8600 LAN rule RETIRED); avahi +
  `memogarden-mdns.service` publishing `memogarden.local → 192.168.1.49`;
  CA = ECDSA P-256, 3650 d, `CN=MemoGarden Internal CA`,
  name-constrained, at `~/.config/memogarden/tls/` with 0600
  `ca.key` (`phase1-recon-anchors.md:122-135` — satellite loopback
  leaves chain to THIS CA; IP 127.0.0.1 is inside its permitted
  subtrees). Phone-side: `memogarden.local` does NOT resolve in
  Android browsers; `.internal` router-DNS lane DROPPED 12-29 (firmware
  can't set custom DNS — assume ordinary users cannot either)
  (`memogarden-offline-first-phase2.md:88-103`); the phone's working
  core path is the tunnel domain (`https://mg.ngjunsiang.me`, the UI
  default). **Consequence for a phone satellite:** it would NOT reach
  core over LAN by name today (no resolvable name on Android, raw-IP
  Host allowlist closed) — the loopback-only core + Caddy :8443 is
  browser-reachable on LAN only with a resolvable name; the on-device
  satellite exists precisely as the phone's offline fallback source
  (`memogarden-android-satellite-direction.md:44-58` — "Android PWA
  fallback path RULED: PWA → on-device satellite over loopback";
  loopback recognition only after a successful handshake, 127.0.0.1 =
  candidate, never trust).

## I. MODULE-LAYOUT EVIDENCE (facts for/against; no decision)

### Facts favoring (1) a module inside the existing `:app` (same applicationId `net.memogarden.android`, install over the operator's app)

- **Install-over is proven and state-preserving:** the operator's phone
  already upgrades this exact applicationId via `adb install -r`
  (`AGENTS.md:50-51`), keeping filesDir (`pairing.bin`, `idp_tokens.bin`),
  SharedPreferences, both SQLite DBs (v2 onUpgrade ran in the field),
  and the AndroidKeyStore aliases. A satellite living in `:app` could
  reuse the EXISTING pairing credential and stores with zero migration.
- **Shared code is free:** `AuthResolver`, `ApiAuth`, `ApiClient`,
  `SecretStore`/`IdpTokenStore` custody pattern, `Device.fingerprint`,
  the trellis single-flight/connectivity idioms, and `MgApp`'s process
  lifetime are all in-process and importable as-is; the spike is ~600
  lines that would land as one new package + one service declaration +
  manifest permissions.
- **Versioning/identity simplicity:** one versionCode train (currently
  4 / "0.3.0"), one Obtainium/GitHub-release channel, one notification
  channel surface, one enrollment relationship per provider registry.
- **No manifest "collisions" in the package-merge sense:** adding the
  service + FGS permissions to `:app`'s manifest is an additive merge
  into the SAME final manifest; there is no second package to collide.
- **minSdk/compileSdk identical** (29/35 in both modules) — no
  friction; the spike's build file can be folded in near-verbatim
  (minus its applicationId).

### Facts against (1) / favoring (2) a separate app

- **Dependency weight:** `:app` ships NO BouncyCastle today
  (`app/build.gradle.kts:39-55`); the satellite needs
  `bcprov-jdk18on:1.78.1` + `bcpkix-jdk18on:1.78.1` plus the packaging
  exclude (`feat/phase0-spike:spike/build.gradle.kts:29-41`). Two full
  jars ride along solely for PKCS#10/ASN.1/PEM (the platform's BC copy
  lacks the PKCS#10 classes). In `:app` every media user ships them.
- **Permission-surface expansion:** `FOREGROUND_SERVICE` +
  `FOREGROUND_SERVICE_SPECIAL_USE` + an always-on notification would
  attach to the media app's permission story (v1 explicitly ruled "No
  foreground service in v1", `README.md:85-87` — that posture changes
  for the whole app under option 1).
- **Blast radius / OEM kill radius:** an always-on listener in the same
  process as the sync workers couples their fates (a crash or an OEM
  app-stop takes out both); Phase-0 measured the FGS as freezer-proof
  on THIS device but single-device (`phase0-spike/results.md:182-186`).
  A separate app isolates install/uninstall too — the spike teardown
  destroyed its keystore alias by uninstalling one app
  (results.md :217-219).
- **Credential custody separation:** AndroidKeyStore entries are
  per-app (per-UID); a separate app gets an independent keystore
  namespace, matching the spec's satellite custody story (own P-256
  TLS key + own enrollment) and O6's "native clients EXCLUDED v1"
  posture (`memogarden-android-satellite-direction.md:100-101`) — the
  satellite serves the PWA over loopback, not the native app. Under
  option 1 the two credential sets share one keystore namespace and one
  `allowBackup=false` data dir.
- **Spike precedent:** the spike is already a separate module +
  applicationId (`me.memogarden.spike`), proven buildable in this repo
  with a one-line settings change; "a real app replaces the spike;
  feat/phase0-spike is reference" (`memogarden-android-satellite-direction.md:393-394`).
- **Against option 2 (the costs):** no shared-code convention exists —
  `:app` is the only module (`settings.gradle.kts:18`); anything reused
  (fingerprint, secret-store pattern, JSON idioms, failure
  classification) must be extracted to a shared module or duplicated.
  The operator installs and pairs TWO apps. Repo docs describe one app
  (`AGENTS.md`, `README.md`), and memogarden-android is not yet in the
  workspace AGENTS.md sibling list at all
  (`memogarden-android-satellite-direction.md:185-187`).
- **Test harness implications (both options):** the pure-JVM JUnit
  style carries over unchanged; CSR/protocol wire logic (BouncyCastle,
  canonical strings, base64 grammar) is JVM-testable, but the
  AndroidKeyStore + SSLServerSocket halves remain device-verified-only
  with NO existing harness (§D). Option 2's module can adopt the same
  `testImplementation` set (junit + org.json) plus bcprov/bcpkix as
  JVM-safe test deps.

### THE RULING THAT BINDS EITHER OPTION (verbatim)

`AGENTS.md:10-12`:
> - **Single node key ruling (2026-12-11)**: one enrollment (`mg-android`),
>   capabilities `provider_push` + `artifact_write`, no scope grants (fail-closed
>   triage default). Don't split per-lane keys without re-taking the ruling.

A satellite registration creates a SECOND enrolled key on the same
device (satellite = provider manifest `type: satellite` with its own
`app_pubkey` + no-expiry key — `phase1-core-impl-spec.md:87-93, 139-146`;
"satellite API key minted NO-EXPIRY",
`memogarden-android-satellite-direction.md:102-104`). Under option 1
that is a second enrollment inside the one app; under option 2 it is a
second app+key. Either way "Don't split per-lane keys without
re-taking the ruling" applies — the layout choice does not dodge it.

### Signing/install constraint facts

- No release signing config exists in-repo (§A) → both options
  distribute debug-signed APKs; `install -r` over the existing app
  works only with the SAME applicationId AND same debug signature
  (option 1); a separate app (option 2) is a fresh install with its own
  identity (the spike used applicationId `me.memogarden.spike`,
  versionCode 1 / "0.1.0").
- ColorOS install friction (security scan + confirm, ~2 min) applies to
  any sideloaded APK on this phone (gotchas :58-62) — two installs for
  option 2.

## Facts I could not establish

- **Whether the operator's phone currently pairs/reaches core at
  `https://mg.ngjunsiang.me` in live use** — recorded only as the UI
  default (`DeviceFlowScreen.kt:47`) and in memory notes; the actual
  stored `instance_url` lives inside the encrypted `pairing.bin` on the
  phone and was not read (secret).
- **The spike listener's exact negotiated protocol/cipher SET** — the
  code sets none (`ListenerService.kt:100-105`); the one live datum is
  TLSv1.3 / TLS_AES_256_GCM_SHA384 via curl (results.md :149-152).
  Default `SSLServerSocket` enabled-protocol list on this device was
  not enumerated.
- **Whether `:app`'s OkHttp stack would trust the user-store MemoGarden
  Internal CA on this build** — no test/config exists to demonstrate
  it; the API-24+ default (system CAs only) plus the O6 note is
  recorded as the evidence, not an executed check.
- **Keystore hardware backing (TEE vs StrongBox vs software) of the
  realme's keys** — no attestation has been run/recorded; the
  platform-facts note says to verify per-device via attestation
  (platform-facts :38-39).
- **Gradle wrapper jar integrity/version beyond the properties file**
  (binary not inspected).
- **`local.properties` in the `~/.wt/satellite-phase2-app` code
  worktree** (whether it was copied yet) — outside my read scope; the
  requirement is recorded (`memogarden-android-satellite-direction.md:425-427`).
- Note (not a fact gap): `AGENTS.md:58-69` contains a duplicated
  "## Build / test" heading (two blocks, the second build-only) —
  standing content, left untouched per the read-only mandate.
