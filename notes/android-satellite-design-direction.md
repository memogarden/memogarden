# Android satellite — design direction (operator, 2026-12-28)

**Status:** OPERATOR DIRECTION recorded 2026-12-28 (offline-first Phase-2
session, AUQ exchange) — the Android surface gets revisited in light of
the mDNS limitation before the raw-IP lane question is re-opened. Not yet
designed, not ratified: this note is the thread's home; it graduates into
a spec/design pass when scheduled. **Update (2026-12-28, later):** the
loopback recognition ruling LANDED (§ below) — the Android PWA fallback
path and the recognition rule are RULED; the scope/staleness design pass
and the satellite-identity question remain open. **External review
received (2026-12-28):**
`notes/satellite-handshake-review-fable-2026-12-28.md` (verbatim) —
verdict: trust chain sound, TOFU rejection correct; core structural
finding = the data path is unbound after recognition. Assessment +
redesign = follow-up session (handoff issued). **Redesign LANDED
(2026-12-28, later):** `plan/satellite_handshake_specification_v0_2.md`
(draft, supersedes v0.1; one change-log row per finding) — rulings of
record: A2 data path = loopback TLS via the internal CA (P-256 KeyStore
TLS key, IP SAN 127.0.0.1, port-in-proof kept as belt); A5 client auth
DEFERRED (installation consent + operator enrollment is the v1 gate;
client auth later with the identity layer); A7 mint = reuse
registration, manifest `type: satellite` + CSR-style self-sig (no new
verb); A8 expiry demoted to hygiene hint (recognition survives
indefinite offline). Platform facts verified same day (LNA + KeyStore
reports in `notes/offline-first-review/phase2/`); vectors v2
machine-verified, seeds published, synthetic instance_id. Awaiting
operator lookover (branch holds with the phase-2 docs). **Round-2
review (Opus, verbatim
`notes/satellite-handshake-review-opus-2026-12-28.md`) triaged + v0.3
LANDED (2026-12-28, later, `72db1ba`):**
`plan/satellite_handshake_specification_v0_3.md` — FINAL FOR
RATIFICATION pending the Phase-0 phone test (§13: Chrome user-CA leaf
on 127.0.0.1 / KeyStore TLS / SW fetch after grant / frozen-vs-killed
+ nameConstraint check — those decide whether the A2 ruling survives).
Key v0.3 additions: §5 satellite capability (core-signed per-app
data-API gate at pin acquisition — EXTENDS the A5 defer ruling via
the Soil append-only audit argument, flagged for lookover), CSR+SPKI
mint v2, CA policy (127.0.0.1 only-to-satellites + nameConstraints),
unreachable-state taxonomy + 5 s timeout, ext-as-exact-string +
critical policy, specialUse foreground service lifecycle, fetch
profile, drain-state/DEGRADED-STALE, satellite API key NO-EXPIRY per
RFC-018 R3, vectors 36/36 machine-verified from the published seeds
incl. the rogue-anchor attack. Implementation phases in the session
handoff; implementation proceeds in a FRESH session.

## What prompted it

- Android browsers cannot resolve mDNS `.local` (empirical, phase-1
  close-out 12-27); `.internal` needs router DNS (available here) or a
  hosts edit (root — closed). The LAN tier's phone story therefore needs
  config, an explicit IP URL (a Host-allowlist question), or the app.
- Operator direction: the MG Android app — currently scoped as provider
  node (RFC-018 pairing + scoped `X-API-Key` in AndroidKeyStore; capture
  + push lane; unified-notification trellis; SSO launcher arc) — will be
  **extended in subsequent phases as an MG satellite (secondary API
  source)**.

## Platform facts (answers of record, 2026-12-28)

1. **Android apps CAN serve HTTP APIs on loopback.** `INTERNET`
   permission + a `ServerSocket` on `127.0.0.1:<port>`; loopback is
   device-global (other apps and the on-device browser can connect).
   Chrome and Firefox treat `http://127.0.0.1` as a
   potentially-trustworthy origin (no mixed-content block), so an https
   PWA **on the same device** can fetch it — the satellite must serve
   CORS headers and Chrome Private-Network-Access preflight responses.
2. **Android apps CANNOT register static hostnames.** `/etc/hosts` is
   root-only (closed 12-27); apps cannot inject into the system resolver
   (VpnService DNS = the heavyweight exception, not planned). "Binding
   to a hostname" does not exist at the socket layer — sockets bind
   IP:port; names live at the resolution layer.
3. **mDNS: apps CAN discover and resolve in-process.** NsdManager
   browses/resolves `_memogarden._tcp`; TXT attributes need API 34+
   (the operator's device, Android 15, qualifies; DNS-SD libraries cover
   older devices). The app should **discover** the box's existing avahi
   advertisement (`_memogarden._tcp` + the handshake spec's identity
   TXT). The phone must NOT advertise `memogarden.local` itself — that
   collides with the box's avahi record (RFC 6762 name-conflict
   resolution would rename one side). Advertising the satellite's own
   service later, under its own name, is fine.
4. **Cert note:** "cert-based auth" does not require a DNS name — IP
   SANs work (proven 12-27: Chrome validated the leaf over the raw IP).
   What wants the name is the exact-name Host allowlist and PWA origin
   stability. A loopback satellite path needs NO hostname at all.

## Design tensions to resolve in the pass

- **RFC-018 §12 (HTTP-only; never a parallel truth):** a satellite is a
  second *server*, not a second *transport* — same verbs over HTTP. The
  precedent shape is the offline family (client-platform §6/§7: local
  store = cache + outbox, Core stays write-truth, drain when reachable).
  The satellite = that store, served over loopback. This reading is the
  recording agent's, to be confirmed in the design pass.
- **Scope:** which apps ride the satellite (same-device PWAs? provider
  capture?); custody of cached data; staleness posture (read-only cache
  vs outbox-accepting).
- **Handshake relationship:** the satellite app is enrolled (RFC-018)
  and verifies the instance like any client (handshake spec); PWAs reach
  it over loopback (trust = device-local), not over the network.
- **Raw-IP lane relationship:** app-assisted browser handoff (NSD →
  ACTION_VIEW with an explicit address) still lands on the Host
  allowlist; if the satellite supersedes browser-LAN reach, the lane may
  never be needed. **Lane PARKED (12-28, operator direction):** stays
  closed, provisional markers remain on file, revisit after this pass.
- **Near term:** the router DNS entry
  (`memogarden.internal A 192.168.1.49`) remains the standing operator
  action item (static DNS confirmed available on the home router
  12-28).

## Open questions

None decided here. For the pass: satellite scope + consistency model;
whether PWA fetch is satellite-first-then-server; whether NSD discovery
lands in the app earlier than the satellite itself; how app-assisted
handoff composes with the allowlist; PNA/CORS mechanics.

## Ruling landed (2026-12-28, later): loopback recognition

> "add 127.0.0.1 to Host allowlist, but consider it untrusted: any
> on-device app with requisite permissions can serve on 127.0.0.1 (and
> actually on any private hostname on non-android systems). Require
> successful handshake to be recognised as a Memogarden source. So any
> app scanning for memogarden sources should only display
> successfully-handshaken servers. This is the fallback path on Android
> for PWAs."

- **The Android PWA fallback path is RULED:** PWA → on-device satellite
  over loopback, gated by the recognition rule (handshake-verified
  sources only). Lands in handshake spec §8 (loopback profile) + §9,
  client-platform amendment (recognition rule), rulings-of-record §
  "Loopback recognition ruling". Server-side Host allowlist UNCHANGED
  (`127.0.0.1` already accepted on the loopback listener; the raw-IP
  lane stays parked).
- **mDNS roles clarified** (resolving the session's chat ambiguity): the
  BOX advertises — avahi, landed (address record `memogarden.local` →
  192.168.1.49 today; the DNS-SD `_memogarden._tcp` + identity TXT
  service advertisement is handshake-spec v1 work). The APP DISCOVERS
  (NsdManager browse/resolve). The app advertises only its OWN future
  services (e.g. the satellite) under their own names — never
  `memogarden.local` (RFC 6762 conflict with the box's record).
- **First design-pass question (elevated by the ruling): what does a
  satellite PROVE?** The instance identity key lives on the server, so a
  satellite cannot sign with it — the PWA→satellite handshake needs an
  APP identity. Recommended direction to evaluate: core-signed
  ATTESTATION of an app identity key (minted at enrollment into
  AndroidKeyStore) — the PWA verifies the attestation chain to its
  already-pinned instance key plus a live nonce proof from the satellite
  key; offline-verifiable, no new trust root. TOFU on loopback is NOT
  acceptable (an impostor present at first touch would get pinned).
