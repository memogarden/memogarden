# Server-Identity Handshake Specification

**Version:** 0.1
**Status:** DRAFT — direction RATIFIED 2026-12-28 (rulings of record:
`notes/offline-first-review/rulings-of-record.md` §"Phase-2 thread
resolutions (2026-12-28)", commit `0aa51a8`); two operator-ruling items
flagged inline (§4 host lane, §5 D2 router DNS); no implementation yet
(§2 records what is live)
**Last Updated:** 2026-12-28
**Parent:** the offline-first review
(`notes/offline-first-review/rulings-of-record.md`; Phase-2 planning
session; Phase-1 ground truth in
`notes/offline-first-review/phase1-close-out.md`)
**Implements:** the OQ-2 + OQ-4 + OQ-5 answer (discovery → identity
verification → negotiated connection)

---

## 1. Purpose and scope

This document specifies the **server-identity handshake**: the protocol by
which a MemoGarden client discovers an instance, verifies that it is THE
instance the client is enrolled with, and only then authenticates and
operates. It is the design of record for three converging open questions
(`notes/offline-first-review/rulings-of-record.md`, R1 outcome):

- **OQ-2 (gate placement)** — verification happens BEFORE connection:
  "detect presence of memogarden server on LAN, query server identity etc
  and see if it is a server the app has registered with before attempting
  connection."
- **OQ-4 (wrong-server prevention)** — "apps should verify memogarden
  server identity before attempting connection"; the prior-art survey is
  recorded there and its conclusions are absorbed here (§5, §9).
- **OQ-5 (pattern scope)** — one shared front door: "apps only need to
  know standard hostnames, verify server identity, then authenticate."

ONE protocol, spanning three discovery lanes (§5) and three reach lanes
(LAN proxy / tunnel / loopback). Process spec per the house rule (A-1:
implementation details don't belong in RFCs); RFC-021 is NOT minted — the
number stays free. Pointer amendments land in RFC-018, RFC-019, and the
client-platform spec alongside this document.

**Non-goals (v1):**

- **Multi-instance-per-LAN naming** — the design center is one instance
  per LAN. DNS-SD supports multiple service instances natively if ever
  needed; the revisit trigger is recorded in §11.
- **A second transport** — RFC-018 §12's HTTP-only ruling stands; the
  handshake rides the same transport as everything else (§10).
- **Replacing authentication** — the handshake gates WHICH server the
  existing authn lanes talk to; the lanes themselves are unchanged (§6
  AUTHENTICATE).
- **TLS-exporter channel binding** — optional hardening, deferred to §11
  (v2).

## 2. The increment ladder (live vs designed — honesty of record)

- **v0 — LIVE TODAY.** TLS CA-chain validation against the internal CA +
  `/-/health` `instance_id` match. Empirically proven 2026-12-27 (the
  phone 403-proof: Chrome on Android over the LAN proxy, user CA trusted,
  IP SAN matched, reached `https://192.168.1.49:8443/-/health` and got the
  deliberate fail-closed `InvalidHost` guard — TLS + IP-SAN + reachability
  proven end-to-end; `phase1-close-out.md` addendum).
- **v1 — THIS SPEC** (the design of record, awaiting an implementation
  slice): the instance identity keypair (§3), `/-/identity` (§4), DNS-SD
  identity advertisement (§5), enrollment `server_identity` pins (§7),
  registry pin fields (§7). NONE of this exists server-side today —
  `instance_id` is a bare UUID with no keypair behind it; minting it is
  this spec's v1 work.
- **v2 — optional hardening:** TLS-exporter channel binding (§11).

## 3. Identity material (server side)

- A **separate instance identity keypair**: Ed25519, minted at
  install/first boot. Custody `~/.config/memogarden/identity/` (dir 0700,
  keys 0600); HACM when live — the same lane as the TLS keys. The Phase-1
  file-custody deviation (HACM not operationally live; keys are 0600
  files; `phase1-close-out.md` deviations #1) applies here identically
  until HACM migration.
- **NOT the TLS leaf key, and why:** identity must outlive leaf rotation.
  The leaf re-mints on SAN churn (e.g. a LAN IP change — ruled independent
  of the CA, Thread C C-4) and MUST NOT rotate instance identity.
  Precedent: Tailscale / HomeKit-Matter — identity is a long-term key,
  never a network location.
- **`instance_id` (the UUID, already served by `/-/health`) stays the
  instance's IDENTIFIER; the keypair is its AUTHENTICATOR** — proof of
  which instance speaks. The pair (identifier, authenticator) is pinned
  together (§7).
- **Encodings of record (pinned):**
  - `pubkey` = standard base64 (with padding) of the raw 32-byte Ed25519
    public key (44 chars).
  - `key_id` = first 16 hex chars of `sha256(raw pubkey bytes)`.
  - `tls_ca_fingerprint` / `tls_leaf_fingerprint` = lowercase hex sha256
    of the DER-encoded certificate.
- **TLS facts of record** (live; `phase1-close-out.md`): ECDSA P-256
  internal CA, ≈10 y (to ≈2036-12), name-constrained to
  `memogarden.local` / `.internal` / `.localhost` + `localhost` + private
  IP ranges; leaf ≈5 y (to ≈2031-12), SANs = the four tier names +
  `localhost` + `127.0.0.1` + `192.168.1.49` + `::1`; leaf key on the
  proxy only; the leaf re-mints independently of the CA. Thread C ratified
  this approach by execution (minted + live 2026-12-26).

## 4. The identity document — `/-/identity`

A new **unauthenticated reserved path** (the reserved-path registry
amendments land in client-platform §11.1 and RFC-019 §11.1 alongside this
spec). Served on the same listener family as `/-/health`: loopback :7400
direct, the LAN proxy :8443, the tunnel origin. Public material only.
`Cache-Control: no-store`.

Response (JSON sketch):

```json
{"instance_id": "740d1e18-…", "instance_name": "js-xiaomi",
 "pubkey": "<base64 ed25519>", "key_id": "<16 hex chars>",
 "tls_ca_fingerprint": "<hex sha256 DER>", "tls_leaf_fingerprint": "<hex sha256 DER>",
 "api_version": "0.11", "identity_mode": "accounts.memogarden.net",
 "proof": {"nonce": "<echo>", "sig": "<base64 ed25519 signature>"}}
```

**Active proof:** `GET /-/identity?nonce=<client-random>` — nonce = ≥16
bytes of client entropy, hex-encoded, single-use client-side; `sig` =
Ed25519 signature over the exact ASCII string `"<nonce-hex>:<instance_id>"`
with the instance identity key. This binds the key to THIS server's
response: a replayed document from another instance fails the pin match.

**Usage rule of record:** the server ALWAYS accepts optional `nonce`;
clients ALWAYS send it when establishing or refreshing a pin (first
contact, enrollment capture, re-pin); steady-state reconnect MAY verify
via the `/-/health` `instance_id` match alone between full verifications.

**Loopback profile (ruling 2026-12-28):** on loopback the transport may
be plain HTTP — there is no network adversary on-device (§9), so TLS is
not the load-bearing layer there; the nonce proof is. A loopback source
is recognized as MemoGarden ONLY if its identity response validates
against pinned keys. What a SATELLITE (an on-device app serving a
replica) proves — it cannot hold the instance key — is the Android
satellite design pass's first question
(`notes/android-satellite-design-direction.md`).

The Host allowlist applies unchanged (exact names). The raw-IP path exists
only inside the `provisional(2026-12-28):` identity-verified host lane
pending operator ruling (Thread C C-3; §11).

## 5. Discovery lanes (feeds the handshake)

- **D1 — DNS-SD (mDNS-capable platforms).** Service
  `_memogarden._tcp.local.`, TXT keys of record: `instance` (uuid), `pk`
  (base64 pubkey), `name` (instance_name), `ver` (api_version), `idm`
  (identity_mode), `tls` (1|0), `port` (8443 — the LAN proxy listener;
  supersedes client-platform §9.2's list, incl. port 7400→8443). TXT is
  ADVERTISEMENT (unauthenticated) — the handshake (§6) verifies.
  Advertiser of record = **avahi** (landed Phase-1, operator-gated; the
  address record `memogarden.local` → 192.168.1.49 is live today; the
  DNS-SD service advertisement is this spec's v1 work). Android BROWSERS
  cannot use D1 (empirical, 12-27 addendum); NSD-capable native apps
  could — noted, not required.
- **D2 — static names.** `memogarden.internal` resolved by router DNS —
  the RECOMMENDED config-once step covering every LAN device incl. phones
  (operator action item, Thread C C-3) — or a desktop hosts-file entry.
- **D3 — typed/first-touch.** The user enters a URL or raw IP once; the
  handshake verifies over it; the (address, identity) pair is recorded
  (client-platform §8.1 `discovered_via`).
- **Stored-config reconnect:** no discovery at all — steps CONNECT +
  VERIFY only (client-platform §9.3's no-IdP-round-trip rule stands).
- **Tunnel lane:** known public hostname (the enrollment origin) — a
  reach lane, not discovery (RFC-019 §10.3's tunnel-first rejection
  stands).

## 6. The handshake state machine

`DISCOVER → CONNECT → VERIFY → AUTHENTICATE → OPERATE`, with `FAIL_CLOSED`
reachable from any state.

- **DISCOVER.** Obtain a candidate (address, port, advertised identity)
  from D1/D2/D3 or stored config. Failure → stay on stored config or the
  local/offline posture — never a dead end.
- **CONNECT (TLS).** Validate: the cert chains to a trusted anchor
  (installed internal CA, or a pinned `tls_ca_fingerprint`) AND the
  hostname/IP-SAN matches the address in use. Tunnel profile: standard
  web-PKI validation of the CF edge cert. Fail = abort. There is NO
  fallback to an unverified transport for session-bearing traffic.
- **VERIFY.** `GET /-/identity` (+ nonce per §4's usage rule) → match
  EVERY pinned field (`instance_id`, `pubkey`, `tls_ca_fingerprint`;
  `tls_leaf_fingerprint` is informative — leaf re-mints are normal, §3).
  Mismatch → FAIL_CLOSED: refuse, surface to the user, re-pin = explicit
  user-confirmed gesture (this extends client-platform §8.1's
  `instance_id` fail-closed rule to the full pin set). Never auto-re-pin.
- **AUTHENTICATE.** The existing lanes, unchanged — BFF session (webapp),
  scoped api key (native/drain), tunnel JWT (remote). The handshake's
  output is the verified (address, identity) pair those lanes ride.
- **OPERATE.** Normal traffic, mode-aware via `/-/health` `mode`
  (online/offline/degraded — ruling R2's vocabulary).

**Failure inventory (small, offline-first):**

| Failure | Posture |
|---|---|
| discovery-no-result | stored config / local posture |
| TLS-fail | abort + local posture |
| verify-mismatch | FAIL_CLOSED + user-confirmed re-pin gesture |
| identity-doc-unavailable (pre-v1 server) | v0-grade verification (`/-/health` `instance_id` + CA chain) |
| authn-fail | the app family's cached/offline posture |

No step ever auto-re-enrolls (re-enrollment = operator act, RFC-018 §6).

## 7. Enrollment pinning (the wire detail)

- The RFC-018 §6 step-5 completion payload (the single-show response)
  gains a `server_identity` block:
  `{instance_id, pubkey, key_id, tls_ca_fingerprint, tls_leaf_fingerprint}`.
  This is instance PUBLIC metadata served by the instance — NOT an
  operator-minted grant (RFC-018 §7's mint list is unchanged; the RFC-018
  amendment block records this).
- **Client behavior:** record the block into the connection registry
  (client-platform §8.1 gains the four pin fields beside `instance_id`);
  the fail-closed rule extends to ANY pin-field change → surface +
  user-confirmed re-pin.
- **First-touch pre-enrollment capture:** the identity document is public
  metadata — an app MAY capture it at first contact (TOFU-style pre-pin);
  the enrollment completion's `server_identity` MUST match the captured
  pin; mismatch = abort + operator surface. Enrollment completes only
  over a pin-grade channel (§8).
- **Trust bootstrap per client class:** browsers = installed user CA
  (device trust store — proven on the phone 2026-12-27); native/Electron =
  enrollment-delivered `tls_ca_fingerprint` + TOFU-SPKI fallback where no
  CA is installed (Thread C keeps TOFU-SPKI as the native-app fallback);
  agents = the key-custody lane (HACM).

## 8. Verification profiles per lane

- **LAN:** internal-CA chain + name/IP-SAN validation + instance pin
  (+nonce proof).
- **Tunnel:** web PKI (CF edge cert) + instance pin (+nonce proof). Note
  honestly: CF terminates TLS, so on this lane the INSTANCE PIN is the
  load-bearing identity check (`tls_ca_fingerprint` does not apply).
- **Plain-HTTP fallback:** DISCOVERY ONLY, never verification — an
  identity document served over plain HTTP is unauthenticated;
  verification REQUIRES the TLS+CA layer. The scoped-key-only rule (no
  full-authority keys on plaintext LAN) is unchanged. In the landed
  topology no LAN plain-HTTP hop exists: the proxy is TLS-only and the
  core is loopback-only — this profile exists for the posture's honesty,
  not as a live path.
- **Loopback (ruling 2026-12-28):** plain HTTP allowed; verification =
  identity nonce proof (TLS not required — no network adversary
  on-device). A source that fails the proof is NOT MemoGarden, whatever
  its address; apps scanning for MemoGarden sources display ONLY
  successfully-handshaken servers (the recognition rule, client-platform
  amendment 2026-12-28).

**What each layer proves:**

| Layer | Proves |
|---|---|
| TLS + CA chain | a holder of a leaf under OUR CA is answering |
| nonce proof | the holder of the instance key produced THIS response |
| pins | this is THE enrolled instance |

## 9. Threat model (honesty of record)

**Defends against:**

- wrong-server contact (a decoy or second MemoGarden instance on the LAN);
- passive LAN MITM (TLS);
- active MITM without the CA key (chain validation fails);
- name/IP churn (identity outlives addressing).

**Does NOT defend against:**

- compromise of the CA key or instance key (custody controls are the
  mitigation — the HACM lane);
- MITM at a plain-HTTP first touch (bootstrap for pin-trust must be TLS;
  plain-HTTP first touch is discovery-grade only, §8);
- malicious enrolled apps (the authn plane's problem);
- device-level compromise.

**Loopback / on-device (ruling 2026-12-28):** on any device, any local
process can bind a loopback port, and on desktop systems any local
process can claim any hostname (hosts-file). On-device, neither names,
ports, nor addresses are trust anchors — recognition is HANDSHAKE-ONLY
(§8 loopback profile) and the trust anchors are keys. Residual risk over
plain-HTTP loopback: a local process able to intercept non-proof
payloads could tamper data while relaying valid proofs — treated as
device compromise (out of model, above).

**Anti-pattern avoided:** SSDP/UPnP-style discovery without identity (the
survey's ruling; R1 outcome). Prior art absorbed: DNS-SD TXT
advertisement, HomeKit/Matter commissioning (pairing → pinned Ed25519
identity — the closest analogue to RFC-018 enrollment), the Tailscale
identity model, Matrix `.well-known`.

## 10. What stays unchanged

- RFC-018 §12 (HTTP-only) — the handshake rides the same transport; no
  second transport.
- RFC-019 §10.3 (tunnel-first / DNS-01 rejections; Tailscale optional,
  never required).
- Client-platform §9.3 (reconnect needs no IdP round-trip).
- Client-platform §11.4 (cookie rules).
- The Phase-1 structural split (core loopback-only; the proxy owns LAN
  TLS).
- RFC-019 §10.5 (port allocations — the LAN-reachable surface is the
  proxy's 8443).

## 11. Open questions

1. `provisional(2026-12-28):` the **identity-verified host lane** (Thread
   C C-3 proposal) — pending operator ruling; if ruled in, §4/§6 gain the
   raw-IP verified path. **PARKED 2026-12-28 (operator direction):** the
   lane stays closed pending the Android-satellite revisit
   (`notes/android-satellite-design-direction.md`) — app-assisted NSD
   discovery and a loopback satellite may supersede browser-on-raw-IP
   reach entirely.
2. **Nonce-proof frequency default** (§4's usage rule: required at pin
   events, optional steady-state) — revisit only if live use shows
   friction.
3. **avahi DNS-SD implementation shape** (`avahi-publish -s` vs D-Bus API
   vs a python-zeroconf alternative) = the implementation slice's call.
4. **RFC-018 §18 Q1 interplay (enrolled-key TTL):** pin lifetime is
   INDEPENDENT of key expiry — pins describe the server, not the app
   credential; noted so the two counters don't get conflated.
5. **Multi-instance-per-LAN:** non-goal v1; revisit trigger = a real
   second instance on one LAN.
