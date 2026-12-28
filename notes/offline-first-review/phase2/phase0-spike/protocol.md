# Phase-0 spike protocol — satellite handshake (phone feasibility)

**Status:** operational protocol for Phase 0 of the satellite-handshake
lane, assembled 2026-12-28. Executing this spike GATES RATIFICATION of
`plan/satellite_handshake_specification_v0_3.md` per its §13 — the four
real-device checks (a)–(d) "decide whether the A2 ruling survives", and
the §4 nameConstraint-enforcement check rides the same phone session.
Branch of record: `agent/offline-first-phase2/design-threads`. The
parent session owns device execution and the public-origin deployment;
the kit and the `:spike` app are authored by subagents against §3 and
Appendix B. Deliverable: `results.md` in this directory. A FAIL is a
finding, not a protocol failure — record honestly (§10). Out of scope:
handshake/crypto vectors (§12 already machine-verified), server-side
Core changes, design recommendations — this spike RECORDS what the
platform does.

## 1. Scope

| ID | Test (spec §13 unless noted) | Decides |
|---|---|---|
| (a) | Chrome accepts the user-CA leaf on `https://127.0.0.1` | the A2 channel binding's browser leg |
| (nc) | §4 live-test dependency: Chrome on Android enforces the CA's nameConstraints | whether §4's CA policy holds as written |
| (b) | KeyStore-backed TLS serving: P-256 key in AndroidKeyStore, cert replaced via `KeyStore.setKeyEntry`, served via Conscrypt/`SSLContext`/`KeyManagerFactory` | the satellite's TLS materialization (§3/§11) |
| (c) | Service-worker fetch to loopback after a foreground LNA grant (`loopback-network`) | the grant-first-drain-later pattern (§11) |
| (d) | Frozen-vs-killed listener matrix under a `specialUse` foreground service | §11 lifecycle + the 5 s client-timeout tuning (§14 open question 6) |

**Out of scope (N/A on this device):** Android 17
`USE_LOOPBACK_INTERFACE` watch item (§13) — N/A: this phone runs
Android 15 (API 35); re-tested if targetSdk 37 is raised. SDK 37 LAN
runtime permission (§13) — N/A: not targeted here.

**Prior partial evidence:** IP-SAN cert validation on THIS phone was
proven 2026-12-27 (phase-1 verify; see the android-device-automation
gotchas memory). Phase 0 re-proves (a) formally under the REAL CA
policy — nameConstraints + opaque subject — which phase 1 did not
exercise.

## 2. Environment pins (machine facts)

- **Phone:** realme X11 5G, Android 15 (API 35), 1080×2400. adb at
  `/home/kureshii/.local/bin/adb`. Chrome driven EXPLICITLY: every
  `am start` pins `-p com.android.chrome` (Firefox on Android ignores
  user CAs — Appendix A).
- **Design worktree:** `/home/kureshii/.wt/offline-first-phase2`
  (branch `agent/offline-first-phase2/design-threads`). Kit, protocol,
  `results.md`, and screenshots live under `<spike-dir>` (`kit/`,
  `shots/`) where `<spike-dir>` =
  `/home/kureshii/.wt/offline-first-phase2/notes/offline-first-review/phase2/phase0-spike`.
- **Android worktree:** `/home/kureshii/.wt/satellite-phase0-spike`
  (repo `memogarden-android`, branch `feat/phase0-spike`). The spike
  app is a NEW gradle module `:spike` there; the repo's `:app` module
  is untouched.
- **Android SDK:** `/home/kureshii/.local/android-tools` — the repo's
  `local.properties` value; the worktree needs its own
  `local.properties` copy. Gradle wrapper 8.9; Java 17 installed.
- **Ports:** `7401` is the loopback port of record (spec §14 open
  question 4 default); the host spike server mirrors both ports below.
  `7403` is a THROWAWAY port for the (nc) probe — NEVER click through
  a certificate interstitial on 7401 (bypass state would pollute the
  positive test); if a click-through observation is ever wanted, use
  7403.

**adb wiring rules (the ports must not collide):**

- Host-served tests (a)/(nc)/(c): `adb reverse tcp:7401 tcp:7401` and
  `adb reverse tcp:7403 tcp:7403` — device fetches to loopback land on
  the host server. (The reverse makes adbd LISTEN on the device port,
  so it must be gone before the on-device app binds.)
- On-device listener tests (b)/(d): remove the 7401 reverse first
  (`adb reverse --remove tcp:7401`; verify `adb reverse --list` empty)
  AND stop the host server on 7401 (it holds the host port), then
  `adb forward tcp:7401 tcp:7401` — host curl probes land on the
  device listener.

## 3. Kit inventory (behavior contracts; a subagent builds these next)

Artifacts land in `<spike-dir>/kit/`; the procedures reference these
names — keep them (`out/ca.pem`, `out/host-leaf.pem` + key,
`out/nc-violation-leaf.pem` + key, `out/ca-noconstraints.pem`,
`out/app-leaf.pem`).

### 3.1 `kit/make_ca.sh` — the spike internal CA

- EC P-256, ~10 y validity. Subject OPAQUE and non-DNS — e.g.
  `CN=MEMOSPIKE <random-hex>`; NO O/OU that could look like a name.
- `basicConstraints CA:TRUE critical`; `keyUsage critical`
  (keyCertSign); `nameConstraints` with permitted subtree `IP:127.0.0.1`
  ONLY — no DNS subtrees (what makes any DNS SAN in a leaf a violation,
  and what (nc) tests).
- ALSO emits a diagnostic CA variant WITHOUT nameConstraints, named
  `ca-noconstraints.*`, marked "diagnostic only — not used unless (a)
  fails under the constrained CA, to discriminate a nameConstraints bug
  from an (a) failure".

### 3.2 `kit/make_leaves.sh` + `kit/sign_csr.sh` — leaves

Issued from the CONSTRAINED CA:

1. `host-leaf` (for the host spike server): EC P-256 key, SAN
   `IP:127.0.0.1` ONLY, opaque subject, EKU serverAuth,
   `basicConstraints CA:FALSE critical`, ~825 d validity.
2. `nc-violation-leaf` (for port 7403): SAN
   `IP:127.0.0.1, DNS:nc-probe.example.invalid` — the IP SAN MATCHES
   the hostname the browser will use, the DNS SAN violates the CA's
   nameConstraints; a rejection here isolates nameConstraints
   enforcement, NOT a hostname mismatch.

CSR mode: `kit/sign_csr.sh <csr.pem> <out-leaf.pem>` signs a supplied
PKCS#10 CSR into a leaf, IGNORING any requested SANs and stamping
`IP:127.0.0.1` only — mirrors spec §4 "Core sets the leaf's SANs
ITSELF". Leaf subject stays opaque/non-identifying (spec §4 CA policy).

### 3.3 `kit/spike_server.py` — the host HTTPS server

Stdlib-only python, run on the HOST. Flags: `--port` (default 7401),
`--cert`/`--key` (host leaf), `--chain` (CA cert, for completeness).
TLS 1.2/1.3 minimum. Serves from any cwd; every request logged to
`kit/spike-server.log` (absolute path, or a `--log` override — use a
separate log file for the 7403 instance). Endpoints:

- `GET /spike/fg-probe` and `GET /spike/sw-probe` → `200` JSON
  `{"ok":true,"endpoint":"...","ts":"<iso>"}` with
  `Access-Control-Allow-Origin: *`.
- `POST /spike/results` → log the body verbatim, reply `204` with CORS.
- `OPTIONS <any>` → `204` + `Access-Control-Allow-Origin: *` +
  `Access-Control-Allow-Methods: GET, POST, OPTIONS` +
  `Access-Control-Allow-Headers: Authorization, Content-Type` +
  `Vary: Origin`.

The OPTIONS lane is deliberate: the spec's `Authorization:
MG-Satellite` transport header (spec §5) is exactly a preflight-forcing
header, so the preflight path must be observed working (spec §7
CORS-on-preflight; exercised by (c) step 6).

### 3.4 `kit/page/index.html` + `kit/page/sw.js` — the (c) test page

Deployed LATER to the approved public https origin (deployment is
parent-run and operator-approved; the kit only provides files). Page
behavior, in order — every step appends to an on-page log:

1. Display `navigator.userAgent` (pins the Chrome build in evidence).
2. `navigator.permissions.query({name:'loopback-network'})`, with the
   legacy-alias query as fallback inside try/catch (the documented
   pattern — never a bare legacy-name query: it crashes old
   renderers). Display the state.
3. Register `sw.js` (scope `./`); display registration state.
4. SW probe #1: postMessage the SW to
   `fetch('https://127.0.0.1:7401/spike/sw-probe', {cache:'no-store'})`
   — EXPECT failure pre-grant; record the exact error (name/message).
5. Foreground probe: document-level
   `fetch('https://127.0.0.1:7401/spike/fg-probe', {cache:'no-store'})`
   — THIS triggers the LNA prompt (operator taps Allow); record
   success + parsed JSON.
6. Preflight probe: same fg endpoint with a custom header
   `Authorization: MG-Satellite spike-test` (forces an OPTIONS
   preflight); record outcome.
7. SW probe #2 — EXPECT success post-grant (the carry-over this test
   exists for).
8. Query the permission state again; display it.

All step outcomes also POST to `https://127.0.0.1:7401/spike/results`
— via the SERVICE WORKER channel (postMessage relay), NOT
document-level: a document-level loopback POST would trigger the LNA
prompt at step 1 and destroy the step-5 prompt observation, while
SW-mediated fetches fail pre-grant without prompting (the very fact
under test) and succeed once the grant exists. Failures of this POST
are non-fatal. `sw.js`: on message, perform the fetch as instructed,
postMessage back `{ok, status, error}`. No other network activity.

## 4. Session pre-flight

1. `/home/kureshii/.local/bin/adb devices` → exactly ONE device, state
   `device`. Otherwise stop and resolve with the operator.
2. Build kit artifacts (§3.1–3.2); spot-check with
   `openssl x509 -in out/ca.pem -noout -text`: nameConstraints shows
   permitted `IP:127.0.0.1`; the leaves show the intended SANs.
3. Start the host server on 7401 (a second instance on 7403 comes at
   (nc)): `python3 <spike-dir>/kit/spike_server.py --port 7401 --cert
   <spike-dir>/kit/out/host-leaf.pem --key
   <spike-dir>/kit/out/host-leaf-key.pem --chain
   <spike-dir>/kit/out/ca.pem`. Record its PID: if it must be stopped
   later, kill that PID in its OWN command; never pkill by name.
4. `adb reverse tcp:7401 tcp:7401`.
5. Screenshots go to `<spike-dir>/shots/`, named `<test>-<step>.png`
   (e.g. `a1-negative-interstitial.png`); capture via
   `adb exec-out screencap -p`, waking the screen first if off
   (Appendix A).

## 5. Test (a) — Chrome accepts the user-CA leaf on https://127.0.0.1

1. **Negative control (BEFORE any CA is installed):** phone Chrome
   (pinned) opens the probe —
   `adb shell am start -a android.intent.action.VIEW -d "https://127.0.0.1:7401/spike/fg-probe" -p com.android.chrome` —
   EXPECT a certificate interstitial. Screenshot (`shots/a1-*.png`).
   DO NOT click through (7401 rule, §2).
2. **CA install:** `adb push kit/out/ca.pem /sdcard/Download/memospike-ca.pem`; drive Settings → Security & privacy →
   Encryption & credentials → Install a certificate → CA certificate.
   The flow hits a biometric gate — the screen goes dark = waiting for
   the OPERATOR (Appendix A: check `dumpsys power` mWakefulness, then
   STOP and hand over). In the picker, use SEARCH for the filename
   (adb-pushed files hide from folder listings).
3. **Positive:** reload `https://127.0.0.1:7401/spike/fg-probe` —
   EXPECT the probe JSON with NO interstitial and a trusted lock
   indicator. Screenshot (`shots/a3-*.png`). If the interstitial
   persists on a correct chain, force-stop `com.android.chrome` and
   relaunch once (user-CA pickup), then retry.
4. **Host-side sanity:** `curl --cacert kit/out/ca.pem
   https://127.0.0.1:7401/spike/fg-probe` → green — the chain is valid
   independent of Chrome.

**PASS =** the negative control shows the interstitial AND the positive
loads clean. Evidence: both screenshots + both quoted outcomes.

## 6. nameConstraints enforcement check (rides the session; spec §4)

1. `adb reverse tcp:7403 tcp:7403`; start a second server instance on
   7403 serving the nc-violation leaf (separate `--log`).
2. Phone Chrome opens `https://127.0.0.1:7403/spike/fg-probe` — EXPECT
   a certificate interstitial: the IP SAN matches `127.0.0.1`, so a
   hostname mismatch is NOT the possible cause — the DNS SAN
   `nc-probe.example.invalid` violates the CA's nameConstraints.
3. Expand "Details"; screenshot the EXACT `net::ERR_*` code
   (`shots/nc-*.png`).
4. Host-side corroboration: `curl --cacert kit/out/ca.pem
   https://127.0.0.1:7403/` — record the outcome too (OpenSSL-class
   verifiers enforce nameConstraints; isolates a Chrome-only gap if
   there is one).

**PASS =** Chrome REJECTS the compliant-hostname leaf. A page LOAD here
= Chrome-Android does NOT enforce nameConstraints = a recorded finding
that weakens the §4 CA policy — NOT silent: it goes to the results note
and the spec's §4 as a caveat.

## 7. Test (c) — service-worker fetch after a foreground LNA grant

1. Deploy `kit/page/` to the approved public https origin (parent
   step, operator-approved; record the URL in `results.md`). APPROVED
   2026-12-28: a TEMPORARY Cloudflare Worker on workers.dev (throwaway
   subdomain, deleted right after the spike) — `wrangler` is authed.
2. Keep the 7401 reverse + spike server running. Phone Chrome opens
   the page (pinned, `-p com.android.chrome`).
3. Walk the page's 8 steps (§3.4). The operator taps Allow when the
   LNA prompt appears at step 5. Record every step outcome; screenshot
   the prompt and the final page state (`shots/c5-prompt.png`,
   `shots/c8-final.png`). Outcomes that made it through also appear in
   `kit/spike-server.log` — quote the log excerpt.

**PASS =** SW probe #1 FAILS pre-grant (fail-fast network error, NOT a
silent success) AND SW probe #2 SUCCEEDS post-grant (the foreground
carry-over).

**Interpretation notes to record:** if the permission state shows
`granted` before any probe (stale grant), note it and re-run on the
second port or a fresh profile — the pre-grant FAIL observation is what
matters; a run without it is PARTIAL, not PASS.

## 8. Test (b) — KeyStore-backed TLS serving

1. **Tear down host wiring:** remove the 7401 reverse (verify
   `adb reverse --list` empty), stop the host 7401 server by its
   recorded PID (own command).
2. **Install the APK:** build
   `/home/kureshii/.wt/satellite-phase0-spike/gradlew -p
   /home/kureshii/.wt/satellite-phase0-spike :spike:assembleDebug`
   (own `local.properties` → SDK path), then `adb install -r <abs apk>`.
   `<pkg>` = the `:spike` applicationId — pinned by the app subagent's
   report, recorded in `results.md`.
3. **Key + CSR:** launch the app; generate the P-256 AndroidKeyStore
   TLS key (the auto self-signed placeholder certificate is issued at
   generation — what `setKeyEntry` will replace). The app writes its
   PKCS#10 CSR (empty subject, no requested SANs — spec §4 shape) to its
   files dir; pull it out WITHOUT the SAF picker:
   `adb shell run-as <pkg> cat files/spike.csr >
   <spike-dir>/kit/out/app.csr` (the spike app is debuggable —
   `run-as` is the whole point).
4. **Core sets the SANs:** host signs it — `kit/sign_csr.sh
   kit/out/app.csr kit/out/app-leaf.pem` (stamps `IP:127.0.0.1` only,
   ignores requested SANs); push it in:
   `adb push kit/out/app-leaf.pem /data/local/tmp/spike-leaf.pem` then
   `adb shell run-as <pkg> cp /data/local/tmp/spike-leaf.pem
   files/spike-leaf.pem`.
5. **Cert replacement + listener:** in-app — install the CA leaf via
   `KeyStore.setKeyEntry` (THE behavior under test), then start the
   TLS listener on `127.0.0.1:7401` via `SSLContext` ←
   `KeyManagerFactory` over AndroidKeyStore. The app UI/log shows each
   stage; record it.
6. **Device-side evidence:** `adb forward tcp:7401 tcp:7401` (§2
   wiring); phone Chrome opens `https://127.0.0.1:7401/` — EXPECT no
   interstitial and the app-served page rendering. Screenshot
   (`shots/b6-*.png`).
7. **Host-side evidence:** `curl -v --cacert kit/out/ca.pem
   https://127.0.0.1:7401/` — record the served cert's ISSUER (must be
   the spike CA — proving the CA leaf replaced the auto-generated
   placeholder) and the negotiated TLS version (must be ≥ 1.2; Android
   15 bans 1.0/1.1 at targetSdk 35 anyway).

**PASS =** the listener binds + Chrome green + issuer = spike CA +
TLS ≥ 1.2. Evidence: screenshot + quoted curl -v output.

## 9. Test (d) — frozen-vs-killed listener matrix

The `:spike` listener runs inside a foreground service with type
`specialUse`: manifest carries the `FOREGROUND_SERVICE_SPECIAL_USE`
permission, `foregroundServiceType="specialUse"`, and a
`PROPERTY_SPECIAL_USE_FGS_SUBTYPE` property with value
`satellite-loopback-listener`; the app requests `POST_NOTIFICATIONS`
at first start and shows the FGS notification. Keep the `adb forward`
from (b) active throughout.

**Probe** (host side): `curl -m 8 -v --cacert kit/out/ca.pem
https://127.0.0.1:7401/`. Classification: instant `200` (exit 0) =
**LISTENER LIVE**; connects (`Connected to` in -v) then aborts at 8 s
(exit 28) = **HANG** (frozen); instant connection-refused/reset
(exit 7) = **DEAD**; TLS-level failure (exit 35/56) = record verbatim.

**Matrix:**

| Phase | State | Probe result |
|---|---|---|
| P1 | app foreground, screen on | expect LIVE |
| P2 | press HOME, wait ~10 s (spec §11: the freezer may stop a CACHED app ~10 s after caching) | probe |
| P3 | backgrounded ~60 s | probe |
| P4 | screen off ~60 s → KEYCODE_WAKEUP | probe |
| P5 | optional soak: screen off ~5 min → wake | probe |
| P6 | `adb shell am force-stop <pkg>` | expect DEAD (the killed reference signature) |

At each phase ALSO capture and quote: the `dumpsys activity processes`
lines for `<pkg>` (frozen flag + oom adj) and `dumpsys power`
wakefulness. Screen off = `input keyevent KEYCODE_SLEEP`; wake before
any capture (Appendix A). If a realme/OEM battery dialog appears,
record it verbatim + screenshot — do NOT blindly dismiss; the operator
decides.

**PASS =** P2–P4 LIVE (the FGS keeps the listener responsive). Any
HANG/KILL is a recorded finding feeding the 5 s client-timeout tuning
(spec §14 open question 6) — a hang is NOT automatically fatal to
ratification (spec §11's client-side timeout is the designed guard) but must
land in the results note honestly.

## 10. Recording protocol

- `results.md` in this directory holds ONE SECTION PER TEST — verdict
  (PASS / FAIL / PARTIAL), evidence links (`shots/` paths, log
  excerpts), interpretation — in this file's section order.
- Commit after each test completes (results persist as they arrive,
  never only in session context): results/shots in the design worktree,
  `:spike` app code in the android worktree (`feat/phase0-spike`).
- The parent session owns device execution; kit/app subagents never
  touch the phone.
- `results.md` records two session-local pins: the `:spike`
  applicationId and the public-origin URL used for (c).

## 11. Operator-interaction points (one shared session)

Everything else is adb-driven. The operator is needed only for:
connecting the phone (USB debugging); the biometric unlock at the
CA-install picker (dark screen — test (a) step 2); tapping Allow on
the LNA prompt (test (c) step 5); the `POST_NOTIFICATIONS` runtime
dialog at first listener start (test (b)/(d) first run); any realme
battery dialogs (test (d)) — operator decides, recorded verbatim
either way; phone unlock for any interactive Chrome step.

## Appendix A — device-driving gotchas (condensed)

Full memo:
`~/.zcode/cli/memories/projects/memogarden-f40cb8d6f24299e1/memory/android-device-automation-gotchas.md`
(2026-12-27, this phone).

- Dark screenshot = likely a biometric gate → check
  `dumpsys power` mWakefulness, then STOP and hand to the operator.
  (A genuinely-off screen captures pure black — wake with
  `input keyevent KEYCODE_WAKEUP` before screencap.)
- Multiply screenshot coordinates by 1.2 for `input tap` (device is
  1080×2400; screenshots render to the agent at 900×2000).
- SAF picker hides adb-pushed files → use the picker's SEARCH field
  (`input text`), never folder scrolling.
- Firefox on Android ignores user CAs → pin Chrome with
  `-p com.android.chrome` on EVERY `am start`.

## Appendix B — subagent discipline (kit + `:spike` app authoring)

- NO deletions of anything: `rm`, `rmdir`, `git clean`, and clean-up
  scripts are all banned. Absolute paths in every command. `kill` /
  `pkill` never used.
- Scratch builds go in the kit dir or the android worktree only —
  nothing outside `phase0-spike/` and `:spike` is created or touched;
  the repo's `:app` module stays untouched.
- Long files are re-read after writing to verify integrity (generation
  corruption is a standing hazard; the parent re-verifies too).
