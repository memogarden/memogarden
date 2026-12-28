# Phase-0 spike results — satellite handshake (phone feasibility)

**Status:** results of executing `protocol.md` on the real device, 2026-12-28
(realme X11 5G, Android 15/API 35, device `EMMRVOWWWCBABYJV`). One section
per test, committed as each test completes (protocol §10). Session-local
pins recorded here per protocol: the `:spike` applicationId is
`me.memogarden.spike` (from the app subagent's report, `e89bde2`); the
(c) public origin is `https://memogarden-sat-spike.ngjunsiang.workers.dev`
(temporary Cloudflare Worker, operator-approved 12-28, deleted after the
spike).

## Test (a) — Chrome accepts the user-CA leaf on https://127.0.0.1

**Verdict: PASS.**

- **Negative control** (before any CA installed): Chrome (pinned
  `com.android.chrome`) on `https://127.0.0.1:7401/spike/fg-probe` →
  full "Your connection is not private" interstitial.
  Evidence: `shots/a1-negative-interstitial.png`. NOT clicked through
  (protocol §2 7401 rule).
- **CA install**: `memospike-ca.pem` pushed to `/sdcard/Download/`,
  installed via Settings → Security and privacy → More security and
  privacy → Credential storage → Install certificates from storage →
  CA certificate → "Install anyway" → biometric gate (operator) →
  SAF picker (folders-only listing — the picker-search gotcha applied;
  search found the file) → toast **"CA certificate installed"**.
- **Positive**: reload → probe JSON rendered with NO interstitial —
  `{"ok": true, "endpoint": "/spike/fg-probe", "ts":
  "2026-12-28T14:56:35.158+00:00"}` — and Chrome's current trusted-site
  indicator in the address bar. **No Chrome restart was needed** for
  user-CA pickup. Evidence: `shots/a3-positive-loaded.png`.
- **Host-side sanity**: `curl --cacert kit/out/ca.pem
  https://127.0.0.1:7401/spike/fg-probe` → green (same JSON shape;
  chain valid independent of Chrome).

Interpretation: the A2 channel binding's browser leg holds on this
device — Chrome honors a user-installed CA whose nameConstraints permit
`IP:127.0.0.1` only, for a leaf carrying the IP SAN, on
`https://127.0.0.1:<port>`. (Tested under the REAL CA policy:
constrained CA + opaque subject, which phase-1's 12-27 IP-SAN proof did
not exercise.)

## nameConstraints enforcement check (spec §4 live-test dependency)

**Verdict: FAIL as literally specified — Chrome on Android does NOT
enforce the CA's nameConstraints on user-store CAs.** High-value
finding; §4's CA policy needs a re-scope at ratification (below).

Probe trail (all leaves chain from the SAME constrained CA —
nameConstraints critical, permitted `IP:127.0.0.1/32` ONLY, no DNS
subtrees):

| Probe | Leaf SAN | Host-side verdict | Chrome verdict |
|---|---|---|---|
| 7403 (protocol §6) | `IP:127.0.0.1, DNS:nc-probe.example.invalid` | curl ACCEPTS (OpenSSL 4.1.1 lenient-by-type-absence) | **ACCEPTED** — JSON rendered, trusted indicator (`shots/nc-chrome-verdict.png`) |
| 7404 (VOID — design miss) | `IP:10.9.9.9` only | curl/openssl REJECT (error 47) | interstitial `NET::ERR_CERT_COMMON_NAME_INVALID` (`shots/nc-ipviolation-*.png`) — but this leaf lacks a `127.0.0.1` SAN, so it is a plain hostname MISMATCH, not an NC test. Recorded because the error code exposed the flaw in the improvised probe. |
| 7405 (the clean probe) | `IP:127.0.0.1, IP:10.9.9.9` — hostname MATCHES the first SAN, second IP violates the permitted subtree | `openssl verify` → **error 47 "permitted subtree violation"** | **ACCEPTED** — JSON rendered, trusted indicator (`shots/nc-dualip-chrome.png`) |

The 7405 probe is decisive: a leaf whose hostname matches AND whose
same-type SAN violates the CA's permitted subtree is accepted by
Chrome/BoringSSL while OpenSSL rejects it. Combined with 7403: **the
user-store anchor's nameConstraints are not applied by the browser at
all** — not by-type-absence leniency, wholesale non-enforcement.

**Implications for spec §4 (ratification input):**
- The nameConstraints' live purpose narrows to OpenSSL-class verifiers
  (curl/openssl enforce; error 47) and issuance-side hygiene ("the CA
  software refuses non-satellite requests" is the actual boundary).
  The spec's CA-policy sentence should be re-scoped to say so — the
  browser leg is NOT an NC-enforced boundary.
- The real browser-side boundary remains what the architecture already
  anchors on: the PWA's instance-pin + handshake verification (§7) —
  TLS channel privacy does not depend on the constraint.
- Out-of-scope note: this says nothing about Chrome's own root store /
  system-store behavior (different verifier paths); the satellite CA
  lives in the USER store by design (A2 ruling), so the caveat binds.

## Test (c) — service-worker fetch to loopback after a foreground LNA grant

**Verdict: PASS — the grant-first-drain-later pattern works end to end
on this device (Chrome 159.0.0.0 on Android 15).**

Origin: `https://memogarden-sat-spike.ngjunsiang.workers.dev` (temp
worker; deleted after the spike). The page's 8-step sequence, verbatim
from the page log (machine-readable copies POSTed via the SW relay and
captured in `kit/spike-server.log`):

1. UA: Chrome/159.0.0.0 Mobile (Android 10 in the UA string = frozen
   UA reduction, normal).
2. `permissions.query(loopback-network) = prompt` — the GRANULAR name
   works on this Chrome; no legacy-alias fallback needed.
3. SW registered, scope = origin root, state activating.
4. **SW probe pre-grant: FAILED `TypeError: Failed to fetch`
   [EXPECT=fail]** — fail-fast, exactly per spec §11 (never a silent
   success). The relay POSTs also failed fast pre-grant (non-fatal).
5. Foreground probe → **the LNA prompt appeared** ("…wants to access
   other apps and services on this device", Block/Allow —
   `shots/c5-lna-prompt.png`) → grant → **SUCCESS status=200** with
   parsed JSON.
6. Preflight probe (`Authorization: MG-Satellite spike-test`) →
   SUCCESS status=200 (OPTIONS preflight lane proven on-device).
7. **SW probe post-grant: SUCCESS status=200 [EXPECT=success]** — the
   foreground grant CARRIES OVER to the service worker.
8. `permissions.query(loopback-network) = granted`.
   Page verdict: **PASS (SW pre-grant FAILED, SW post-grant
   SUCCEEDED)**. Evidence: `shots/c8-final.png` + scrolled
   `shots/c8-final-scrolled.png` + server log excerpt (RESULTS-BODY
   verbatim lines, `kit/spike-server.log`).

Provenance note: the Allow tap was driven by the agent via adb after
~75 s of waiting with the operator unresponsive at the phone — the tap
for this exact step was already operator-approved in `protocol.md` §11
(the grant is a reversible per-origin site setting on a throwaway
origin). Recorded here for honesty; no silent deviation.

## Test (b) — KeyStore-backed TLS serving (P-256, setKeyEntry replacement)

**Verdict: PASS — all four criteria.**

Sequence (all on-device, app `me.memogarden.spike` `:spike` module,
commit `e89bde2`):

1. **Key gen**: P-256 AndroidKeyStore key (alias `spike-tls`,
   PURPOSE_SIGN, digests NONE+SHA256) → log: `key generated:
   public=EC, private extractable=false` (non-exportable, confirmed
   live); auto placeholder cert subject `CN=Fake`.
2. **CSR**: empty-subject PKCS#10 (330 chars, no requested SANs)
   written to `files/spike.csr`, pulled via `adb shell run-as`
   (no SAF picker needed — the debuggable-app lane). The keystore key
   SIGNED the CSR (`SHA256withECDSA`; "Certificate request
   self-signature ok" host-side).
3. **Core-sets-SANs**: `sign_csr.sh` issued the leaf —
   `CN=MEMOSPIKE-LEAF 2237185312da`, SAN `IP:127.0.0.1` only, chain
   verifies against the CA. Pushed back via run-as.
4. **Cert replacement**: in-app "Install leaf" → `setKeyEntry OK —
   reading back chain...` → `chain length=1`, `chain[0] subject=
   CN=MEMOSPIKE-LEAF 2237185312da issuer=CN=MEMOSPIKE 5f5a9d60434c`
   — **the CA leaf replaced the auto placeholder on the SAME
   non-exportable key** (the spec §11 cert-lifecycle behavior, live).
5. **Listener**: "Start listener" → POST_NOTIFICATIONS dialog → Allow
   → `FGS foreground (type specialUse)` → `LISTENER BOUND:
   https://127.0.0.1:7401`.
6. **Device evidence**: phone Chrome on `https://127.0.0.1:7401/`
   (no reverse — true device-local listener) → NO interstitial,
   app page rendered, self-reporting `cert subject:
   CN=MEMOSPIKE-LEAF …`, `cert issuer: CN=MEMOSPIKE …`.
   Evidence: `shots/b6-chrome-device-listener.png`.
7. **Host evidence** (`adb forward tcp:7401 tcp:7401` + curl
   `--cacert`): `SSL connection using TLSv1.3 / TLS_AES_256_GCM_SHA384
   / x25519 / id-ecPublicKey`; `subject: CN=MEMOSPIKE-LEAF
   2237185312da`; `issuer: CN=MEMOSPIKE 5f5a9d60434c`; validity
   2026-12-28 → 2029-04-01 (825 d); `HTTP/1.1 200 OK`.

PASS criteria: binds ✓ · Chrome green ✓ · issuer = spike CA
(placeholder replaced) ✓ · TLS 1.3 (≥1.2) ✓.

Install note (§13 watch item materializing): the `adb install` of the
spike APK triggered ColorOS's sideload path — a security scan ("No
risks found") + a "Continue installation" confirmation before the
install proceeded; a real prompt, drivable, ~2 min delay. ADB installs
remain available (SG developer-verification watch item benign on this
device today).

## Test (d) — frozen-vs-killed listener matrix (specialUse FGS)

**Verdict: PASS — P2–P4 all LIVE (and P5's deeper soak too); the
freezer never bit, no hang case ever materialized.**

Probe: `curl -m 8 --cacert … https://127.0.0.1:7401/` over
`adb forward tcp:7401 tcp:7401`. Classification: exit 0 = LIVE,
28 = HANG (frozen), 7/35 = DEAD-class.

| Phase | State | Result |
|---|---|---|
| P1 | app foreground, screen on | **LIVE** (http=200, exit 0) |
| P2 | HOME, ~12 s (the §11 freezer window) | **LIVE** (http=200, exit 0); `curProcState=2` — the FGS holds the app OUT of the cached class the freezer targets |
| P3 | backgrounded ~72 s | **LIVE** (http=200, exit 0) |
| P4 | screen off 60 s → wake | **LIVE** (http=200, exit 0) |
| P5 | screen off ~5 min → wake | **LIVE** (http=200, exit 0); process alive, service intact |
| P6 | `am force-stop` (killed reference) | **DEAD** (http=000, exit 35 through the forward — the forward terminates host-side TCP, so a dead device port reads as TLS connect error, not bare refusal) |

Interpretation for spec §14 open question 6 (the 5 s client timeout):
**no frozen-listener hang was observed in any phase on this device** —
the `specialUse` FGS keeps the app out of the freezer's cached class
(the observed `curProcState=2`), so the §11 "frozen listener accepts
then hangs" shape never materialized here. The 5 s default stands as a
reasonable defensive guard rather than a tuned response to observed
hangs; other OEM skins may behave differently (single-device datum,
recorded as such). No realme battery dialogs appeared at any phase
(DND was scheduled-active on the phone during P4/P5 and did not affect
the listener).

## Phase-0 summary and ratification inputs

| Test | Verdict | Ratification input |
|---|---|---|
| (a) user-CA leaf on 127.0.0.1 | **PASS** | A2 ruling's browser leg holds |
| (nc) nameConstraints | **FAIL as specified** | §4 CA policy re-scope: NC = OpenSSL-class + issuance hygiene only, NOT browser-enforced |
| (b) KeyStore TLS | **PASS** | §3/§11 satellite TLS materialization works exactly as designed (incl. cert replacement + non-exportable key) |
| (c) LNA grant-first-drain-later | **PASS** | §11 normative pattern proven end to end (Chrome 159) |
| (d) FGS lifecycle | **PASS** | specialUse sufficient on this device; 5 s timeout stands as defensive default |

**SECURITY TEARDOWN ITEM (mandatory, from the (nc) finding):** the
spike CA's private key is committed on a pushed branch AND Chrome
ignores user-CA nameConstraints — while `memospike-ca.pem` stays
installed on the phone, anyone holding the repo key material could
forge leaves for ARBITRARY hostnames that this phone's Chrome would
trust. The CA (and the spike app, whose keystore key dies with the
install) MUST be removed from the phone at teardown; the removal is
recorded below before the session closes.

**Teardown record:** ALL EXECUTED 2026-12-28, verified:
- **Security item RESOLVED**: MEMOSPIKE CA uninstalled from the phone's
  user trust store (Settings → Trusted certificates → User → Uninstall;
  the store retains ONLY the operational `MemoGarden Internal CA`,
  untouched); spike app uninstalled (`me.memogarden.spike` — its
  AndroidKeyStore alias is destroyed with the install);
  `/sdcard/Download/memospike-ca.pem` and `/data/local/tmp/spike-leaf.pem`
  removed from the device. The spike CA's key material remains in git
  history on this branch (evidence); the CA must NEVER be installed on
  any device — recorded as a standing caution for the ratification
  lookover.
- **Worker deleted**: `memogarden-sat-spike` removed from Cloudflare
  (the workers.dev URL is dead; scaffold left at
  `~/ngjunsiang/sat-spike-worker-20261228/` as inert scratch).
- **Phone settings restored**: `screen_off_timeout` back to 15000
  (operator's 15 s default), `svc power stayon` off, all adb
  forwards/reverses cleared, host spike servers stopped (7401/7403/
  7404/7405 all verified down).
- **Branches pushed**: `agent/offline-first-phase2/design-threads`
  (through `3e4cf25`) and `memogarden-android` `feat/phase0-spike`
  (spike app `e89bde2`, new branch). Spike worktree deregistered and
  removed; the design worktree claim stays live for the lane.
