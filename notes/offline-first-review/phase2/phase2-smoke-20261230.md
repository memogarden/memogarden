# Phase 2 smoke — live on prod, 2026-12-30 (Realme RMX3780, Android 15)

**Result: PASS.** The satellite registered against prod (enrollment →
attestation + leaf minted by the Phase-1 core), serves
`https://127.0.0.1:7401` TLS from the AndroidKeyStore key, and the §7
identity endpoint passed the full gate battery 8/8 with the wire document
self-validating. Live drain rehearsal was deferred to Phase 4 (below).

**Branch of record:** `feat/satellite-app` through `ab0b850` (all pushed).
**Evidence dir:** `~/ngjunsiang/satellite-phase2-smoke-20261230/`
(screenshots, logcat captures, wire-happy.json, retired-row backups).
**Operator participation:** device plug-in/unlocks, three console
approvals, install-dialog confirms, the providers-row retirement checks.

## What ran

1. **Install + enroll** (install → Enroll → P9 consent card → intake 201
   → PENDING_APPROVAL → operator approves → claim → attestation verified
   → leaf swap → CLAIMED → Start listener → LISTENING on 127.0.0.1:7401).
   Enrollment re-ran three times: (1) the first enrollment pre-dated the
   leaf persistence; (2) the second hit the designed 409 name-conflict
   card; (3) the final enrollment is the live one.
2. **Identity wire battery (8/8)** over `adb forward tcp:7401` with
   `curl --cacert ~/.config/memogarden/tls/ca.crt`:

   | # | Case | Expected | Got |
   |---|---|---|---|
   | 1 | happy path (Host+Origin+live key_id+fresh nonce) | 200 | **200** |
   | 2 | no Origin header | 404 | **404** |
   | 3 | vector (wrong) key_id | 404 | **404** |
   | 4 | uppercase nonce + correct key_id | 400 | **400** |
   | 5 | uppercase nonce + wrong key_id (gate order) | 404 | **404** |
   | 6 | wrong Host | 404 | **404** |
   | 7 | OPTIONS allowlisted origin | 204 + normative headers | **204** (ACAM `GET, POST, OPTIONS`, ACAH incl. `Authorization`, ACAO echo, `Vary: Origin`) |
   | 8 | OPTIONS foreign origin | 404 | **404** |

   Happy document: `proto mg-satellite-3`, role `satellite`, instance
   `d9c30013-7cf7-4697-9d8a-7467b5e6f9bd` (prod), attestation expires
   2027-03-29T23:50:28Z (the provisional 90 d), `proof.port == "7401"`
   (the bound socket), `proof.nonce` == the sent nonce (client entropy),
   document `key_id == sha256(app_pubkey)[:16]` self-consistent.
   Served certificate: `CN=MemoGarden Satellite` /
   `CN=MemoGarden Internal CA, O=MemoGarden`, IP SAN 127.0.0.1, 1825 d.
3. **Sticky-restart / lifecycle paths** exercised repeatedly via the
   force-stop → relaunch → Stop → Start cycle (the UI-vs-persisted-state
   drift below was found and worked through; the machine self-heals with
   a Drain-now refresh + Stop/Start).

## Findings (all fixed on the branch the same session)

- **F1 — NetworkOnMainThreadException at enroll** (`f1817e6`): the
  machine ran blocking OkHttp on `Dispatchers.Main.immediate`; all six
  `machineScope.launch` sites now use `Dispatchers.IO`. JVM tests cannot
  catch this class — device-only.
- **F2 — PinnedAliasKeyManager broke the handshake** (`70f739b` →
  `b0383a2`): delegate-consulting `choose*` overrides starved Conscrypt's
  keyType negotiation (server-side internal_error on every connection).
- **F3 — THE DECISIVE ONE: the platform chooser serves the
  alphabetically-first private-key alias.** `mg-satellite-app` (the
  Ed25519 identity key, with its own self-signed auto certificate,
  `CN=Fake`) beats `mg-satellite-tls`. Everything observed through the
  KeyManager was the IDENTITY key's placeholder; the claim-time leaf swap
  worked on the TLS entry all along (the guard's table readback saw it).
  With the chain override wired the handshake reached CertificateVerify
  and failed with Ed25519-signing-vs-P-256-leaf (client: `provider
  signature failure`) — proving the chooser, not the swap.
  **Fix** (`ab0b850`): `LeafChainKeyManager` — pins the TLS alias by
  CONSTANT NAME (never consults the delegate for a choice), serves the
  STATE's persisted leaf via `getCertificateChain`, delegates
  `getPrivateKey` for the TLS alias (the keystore key signs;
  non-exportability preserved); client aliases never.
- **F4 — the leaf is now persisted in state** (`b619252`):
  `SatelliteState.tlsLeafPem` (public material, additive codec field) —
  the serving chain override reads it; the keystore-table swap stays as
  hygiene. First enrollment's leaf was unrecoverable (pre-persistence) —
  re-enrolled (see F5).
- **F5 — provider-name retirement has no console lane** — the Providers
  page has run/disable only (DELE = RFC-015 "delegatable", not delete).
  Retired by direct prod-DB surgery (rows backed up:
  `retired-satellite-row{,-2}.sql.json`; provider row deleted, enrolled
  key revoked). **Follow-up: a provider unregister lane (api) or console
  retire button.**
- **F6 — UI-vs-reality drift after installer force-stops**: the machine
  restores `lifecycle=LISTENING` from persisted state while the service
  is dead (Start renders disabled, taps no-op). Self-heals via
  Drain-now (refresh) → Stop → Start. **Follow-up: reconcile listener
  state with the live service at machine init.**
- **F7 — keystore Ed25519 confirmed absent on this device** — the P9
  consent-gated software fallback fired exactly as designed (consent
  card, custody surfaced: "software key, keystore-wrapped (device lacks
  keystore Ed25519)"), including after every state discard.
- **F8 — ColorOS install friction measured**: each `adb install -r`
  stalls on the security scan + "Continue installation" (~2-5 min; the
  first one waits behind the lock screen). `pm clear` via adb is
  SecurityException-blocked on this build.

## Deferred / notes

- **Live drain rehearsal (§4.6 step ii.8) deferred to Phase 4**: the
  outbox enqueue needs a capability minted via the console session, and
  the drain lane goes live behind api#115 (`/mg/drain` admits
  satellite-class keys — in flight in a parallel session). The drain
  worker/outbox/drain-state machinery is fully mock-core unit-tested.
- The listener was left RUNNING on the phone (the lane's live
  registration; teardown per protocol = operator stops it, NO uninstall).
- `screen_off_timeout` was raised to 600000 ms for the smoke and
  **restored to 15000** (operator default).
- The swapLeaf length probe (VM log line) is kept as smoke diagnostics.
- Host clock note retracted: all clocks consistent (the session ran
  through the night).

## Code state at smoke end

`feat/satellite-app` = base `0cfbcb2` + 15 commits (S1–S4 + review/live
fixes) through `ab0b850`, all pushed; `:satellite` 231 unit tests +
`:app` 57 green (parent fresh runs); impl spec + recon + this record on
`feat/satellite-phase2-docs` (`0191f70`, `983d445`, this commit).
