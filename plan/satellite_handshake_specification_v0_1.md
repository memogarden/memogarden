# Satellite Handshake Specification

**Version:** 0.1
**Status:** DRAFT — prepared 2026-12-28 for EXTERNAL REVIEW (operator
directive); direction per `notes/android-satellite-design-direction.md`
(loopback recognition ruling, 2026-12-28); implements the attestation
direction recorded there; NOT ratified — open questions §12
**Last Updated:** 2026-12-28
**Parent:** the server-identity handshake spec
(`server_identity_handshake_specification_v0_1.md` §8 loopback profile)
+ the Android-satellite design direction
(`notes/android-satellite-design-direction.md`)
**Implements:** the PWA → satellite recognition protocol (the
"successful handshake" of the loopback recognition ruling, for
satellite-class sources)

---

## 1. Purpose and scope

MemoGarden is a personal-information platform whose clients (webapps,
native apps, agents) talk to one Core instance over HTTP, under an
offline-first stance: every app keeps working with no server reachable
at all. The platform's server-identity handshake spec defines how a
client verifies that a server is THE MemoGarden instance it is enrolled
with (an instance identity keypair, an identity document, enrollment
pinning). Its loopback recognition ruling (2026-12-28) extends the
posture: every source is untrusted by default — a source is MemoGarden
ONLY after a successful handshake (identity verification against pinned
keys), and apps scanning for MemoGarden sources display only
successfully-handshaken servers. On Android, the ruled fallback path for
PWAs is an on-device **satellite** (the MG Android app, extended per the
operator's direction as a "secondary API source"): a local store in the
offline family's cache + outbox shape (Core stays write-truth) served to
same-device PWAs over plain HTTP on loopback. This spec defines the
handshake by which a PWA recognizes a satellite — and ONLY a satellite
minted by its own instance. It is the answer to the direction note's
elevated first design question: what a satellite PROVES, given that the
instance identity key lives on the server and cannot sign on the
device's behalf.

**Actors:**

- **Core** — the MemoGarden instance (the server). It holds the
  instance identity keypair per parent spec §3 (Ed25519, minted at
  install; custody on the server, never on devices); its public key is
  what every client pins.
- **Satellite** — the enrolled MG Android app running the on-device
  store. It holds its own app identity keypair in AndroidKeyStore plus
  a core-signed attestation of that key (§4).
- **PWA** — a platform webapp (progressive web app) running in the
  device's browser. It holds a pinned instance pubkey acquired once
  over a verified core lane (§2), in its local storage.

**Non-goals (v1):**

- **Authorization** — what the PWA may do rides the app/store layer,
  not this handshake.
- **Data-channel integrity** — post-handshake traffic is plain loopback
  HTTP; §7 records honestly what that means and does not mean.
- **Any network transport** — loopback only; the satellite never binds
  a non-loopback interface (the standing invariant, §9).
- **Desktop satellites** — the recognition rule is universal (any local
  process can claim names/ports on any OS), but desktop satellite
  wiring is future work (§12).
- **TOFU** — trust-on-first-use is explicitly rejected (§2).

## 2. Trust model

- The ONLY long-term trust anchors are KEYS (the loopback recognition
  ruling): on-device, names, ports, and addresses are claims, not
  anchors. The PWA's anchor is the **pinned instance pubkey**, acquired
  by completing the core handshake once over a verified lane (LAN TLS
  with the internal CA, or the tunnel's web PKI — on ANDROID the core
  is never on-device, so the loopback lane of parent spec §8 applies to
  desktop clients only) and persisted in the PWA's local storage.
  Thereafter satellite recognition is fully OFFLINE-capable — all
  verification is local signature checking; no server contact is
  needed.
- The satellite's trust comes from an **attestation**: the CORE signs
  the satellite's app identity key (§4). The PWA verifies the
  attestation signature (against its pinned instance pubkey) plus a
  live proof-of-possession (against the attested app pubkey). No new
  trust root is introduced; the chain is PWA → pinned instance key →
  core-signed attestation → satellite key.
- **TOFU on loopback is REJECTED**: a first-touch pin would let an
  impostor present at first contact get pinned. There is no first-use
  trust anywhere in this protocol; every accepted satellite carries a
  core signature.

## 3. Cryptographic material

- **Satellite app identity keypair**: Ed25519, generated at the app's
  first run after enrollment (the one fixed timeline: enroll → first
  run generates the key → the app then presents the pubkey for
  attestation over its authenticated core lane, §4); the private key is
  NON-EXPORTABLE in AndroidKeyStore (StrongBox/TEE where available). The app key is
  independent of the RFC-018 API key (which stays the core-traffic
  credential — the app authenticates to the CORE with the API key, and
  to PWAs with this keypair).
- **Encodings** (pubkey and key_id per parent spec §3; nonces per
  parent spec §4; timestamps pinned here, this spec's own):
  - `pubkey` = standard base64 (with padding) of the raw 32-byte
    Ed25519 public key (44 chars).
  - `key_id` = first 16 hex chars of `sha256(raw pubkey bytes)`.
  - timestamps = RFC 3339 UTC with `Z`.
  - nonces = ≥16 bytes of client entropy, hex-encoded LOWERCASE,
    single-use client-side.
- **Canonical strings** are exact ASCII with `:` separators —
  byte-for-byte (§11's vectors lock them):
  - Attestation:
    `mg-satellite-attestation-v1:<instance_id>:satellite:<app_pubkey_b64>:<issued_at>:<expires_at>`
  - Proof: `mg-satellite-proof-v1:<nonce_hex>:<instance_id>`

  Verifiers MUST REBUILD canonical strings from the document's fields
  exactly as constructed above — never by splitting a string on colons
  (RFC 3339 timestamps contain colons; split-parsing is the classic
  malleability mistake).

## 4. Attestation (the core vouches for the satellite key)

- **Mint**: after first run (§3's timeline), the app presents its
  pubkey over an authenticated core lane — the app holds its RFC-018
  API key, and the lane itself must be pin-grade: the core's TLS
  certificate chains to a trust anchor the app already holds (the
  internal CA on LAN TLS, the tunnel's web PKI, or the parent spec §8
  loopback profile); plain HTTP without that layer is NOT pin-grade.
  The core signs the attestation string above with the INSTANCE
  identity key. The attestation binds: the instance (`instance_id`),
  the role (`satellite`), the subject key, and a validity window
  (default 90 days — open question §12). (Where the verb lives in the
  API surface = §12.6.)
- **Custody**: the satellite stores the attestation (public material)
  alongside its store. It re-attests opportunistically whenever the
  core is reachable once **30 days or fewer remain** (re-attestation =
  re-present the SAME pubkey for a fresh signature; key rotation = new
  key + fresh attestation, treated as a NEW satellite by PWAs until
  attested).
- **The long-offline consequence, acknowledged**: a device offline past
  `expires_at` lapses its attestation, and PWAs then treat its
  satellite as unrecognized until the satellite can reach the core and
  re-attest — availability lost purely by passage of time, in the
  exact scenario (long offline) this platform exists for. The PWA's
  fallback posture is its own local store (IndexedDB + outbox; §6
  failure inventory), never a dead end; whether v1 should instead
  accept expired attestations with a degraded indicator is a §12
  design-pass question, not silently decided here.
- **What the attestation does NOT assert**: device identity, app-binary
  integrity (Play-integrity-style attestation is out of scope —
  sideload-only platform, RFC-018 §12), or per-app scoping (one
  satellite serves the device's MG PWAs; whether per-app attestations
  are ever needed = open question §12).

## 5. Discovery (finding the satellite)

- The satellite serves HTTP on loopback only. Default port **7401**
  (`provisional(2026-12-28):` port allocation is a proposal; RFC-019
  §10.5 — the platform's port-allocation ruling — accepted ports
  7400–7409 for memogarden use after an IANA check (:7400 serves the
  core); the satellite takes :7401). The PWA tries its **persisted
  port first** (remembered from the last successful handshake); on a
  FAILED verification of the persisted port it tries the default port
  once; if that also fails, the satellite is absent.
- **App-assisted handoff**: when the MG app launches the browser, it
  MAY pass the port once (e.g. a query parameter on the launch URL);
  the PWA records it after a successful handshake and drops the
  parameter from the URL. A PWA that has never met a satellite simply
  falls back to its normal lanes (server-direct; local IndexedDB
  posture) — absence of a satellite is never a dead end
  (offline-first).
- Browsers cannot enumerate processes or ports; nothing beyond "try
  persisted/default port" is attempted. The handshake (§6) is what
  turns a candidate port into a RECOGNIZED source — a wrong or hostile
  listener fails verification and is treated as absent.

## 6. The handshake

Request:

```
GET http://127.0.0.1:<port>/mg-satellite/identity?nonce=<nonce_hex>
```

Unauthenticated (the `Cache-Control: no-store` above is a RESPONSE
header requirement). The nonce is the client's single-use value (§3
encodings). **Wire behavior (normative):** success = HTTP 200 with
`Content-Type: application/json` (verifiers MAY enforce the content
type); a missing, malformed (non-hex), or undersized (<16 bytes of
entropy) nonce → HTTP 400 with no document; documents with missing
required fields, duplicate JSON keys, or non-strict base64 (verifiers
MUST use strict standard-alphabet padded decoding) fail verification;
unknown extra fields are IGNORED (forward compatibility). Response
document:

```json
{"proto": "mg-satellite-1",
 "instance_id": "740d1e18-555b-4401-acdf-86622ee44af6",
 "role": "satellite",
 "app_pubkey": "<base64 ed25519>",
 "key_id": "<16 hex chars>",
 "attestation": {"instance_pubkey": "<base64 ed25519>",
                 "sig": "<base64 ed25519 signature>",
                 "issued_at": "<RFC3339>", "expires_at": "<RFC3339>"},
 "proof": {"nonce": "<echo>", "sig": "<base64 ed25519 signature>"}}
```

**PWA verification, in order — ANY failure = the source is NOT
MemoGarden** (treat as absent; do not display it, do not use it — the
recognition rule):

1. **Anchor match**: `attestation.instance_pubkey` equals the PWA's
   pinned instance pubkey (byte-for-byte after base64 decode).
2. **Attestation signature**: Ed25519 verify of `attestation.sig` over
   the exact attestation canonical string (rebuild it from the doc's
   fields: instance_id, role, app_pubkey, issued_at, expires_at), key =
   the pinned instance pubkey.
3. **Field sanity**: `proto` = `mg-satellite-1` exactly;
   `instance_id` equals the pinned instance's id; `role` =
   `satellite`; `expires_at` is in the future (device-clock based;
   expiry is a rotation bound, not a freshness oracle — clock skew
   tolerance is the consumer's policy, §12). `issued_at` carries NO
   not-before semantics in v1 (informational). `key_id` MAY be checked
   (it MUST equal `sha256(app_pubkey)[:16]` if checked) or ignored —
   it is decorative, the signatures are the anchors.
4. **Live proof**: Ed25519 verify of `proof.sig` over the exact proof
   canonical string (rebuild with the CLIENT's nonce and the doc's
   instance_id — NEVER from `proof.nonce`, which is an informational
   echo), key = `app_pubkey` (which step 2 already attested). The
   client nonce is single-use.

Only then is the satellite RECOGNIZED; the PWA persists (port,
app_pubkey, key_id, attestation expiry) for subsequent connects. On
later connects the full handshake repeats (cheap: one GET, local
crypto); the PWA NEVER trusts a cached recognition result — every
connection begins with a fresh handshake.

**Nonce-less serving mode (discovery-grade):** the endpoint also
answers a request WITHOUT a `nonce` parameter (HTTP 200, same document
shape) but OMITS the `proof` object entirely. Such a document is
DISCOVERY-GRADE only — it MUST NOT be used for recognition (a verifier
that finds `proof` missing in a document it intended to verify fails
verification, per the wire rules above).

**Failure inventory (offline-first):**

- **Port closed** → satellite absent; the PWA uses server-direct /
  local posture.
- **Verification failure** → treat as absent (recognition rule — and if
  a PREVIOUSLY recognized (port, key_id) suddenly fails, surface it to
  the user: possible port squatter or rotated key).
- **Attestation expired** → unrecognized until the satellite re-attests
  (its problem to fix, when the core is reachable).
- **No satellite at all** → the PWA's normal offline posture (IndexedDB
  + outbox), never a dead end.

**Surfacing rule (normative):** when a PREVIOUSLY recognized (port,
key_id) pair fails verification, the PWA surfaces this to the user ONCE
(on the first failure of that pair) and does not re-surface on
subsequent failures of the same pair within the session; it never
auto-re-pins or auto-recovers.

**Instance-key rotation interplay:** if the core rotates its instance
identity key, PWAs re-pin via the parent spec's user-confirmed gesture;
satellites re-attest under the new instance key when they next reach
the core. Satellite recognition recovers only after BOTH; until then,
anchor mismatch (§6 step 1) = unrecognized + surfaced (same rule as
above — a pin event, not a squatter event).

## 7. Freshness, replay, and relay

- The client nonce (≥16 bytes entropy, hex, single-use) makes the proof
  unforgeable-by-replay: a recorded response fails on the next
  handshake's fresh nonce.
- **Relay honesty**: signatures authenticate WHO holds keys, never
  WHERE a response came from. A local impostor that relays a real
  satellite's responses passes verification while proxying the data
  path — and a same-instance cross-DEVICE relay (impostor on device A
  piping to the satellite on device B) passes verification too (same
  instance_id, valid signatures). The first requires a malicious local
  process on the PWA's device (device compromise, out of the threat
  model — parent spec §9; the loopback recognition ruling records the
  same boundary); the second requires BOTH devices compromised, since
  device B's satellite must be forwarded off-device, violating the
  loopback-only invariant (§9) — stated for completeness, not because
  it is reachable in-model. An external reviewer should see these
  stated, not discover them.

## 8. Threat model (honesty of record)

**Defends against:**

- **Loopback impostors** — a hostile app binding the port fails
  verification: it has neither the app key nor the instance key, and
  TOFU is rejected, so there is no first-contact trust to steal.
- **Attestation forgery** — Ed25519 under the pinned instance key.
- **Replay** — fresh nonce per handshake.
- **Rogue-source display** — the recognition rule: only handshaken
  sources are shown.

**Does NOT defend against:**

- **Device compromise** — a malicious local process can tamper
  non-identity traffic while relaying valid proofs, read any app's
  storage, or hold the user's unlocked device.
- **Satellite key extraction** — AndroidKeyStore non-exportability is
  the mitigation (hardware-backed where available).
- **A compromised CORE** — it signs rogue attestations; the same trust
  root as everything else.
- **A compromised MG origin** — an XSS'd or hijacked app page sits
  inside the §10 origin allowlist and gets whatever the data API
  grants; the handshake authenticates the SATELLITE to the PWA, never
  the reverse.
- **Denial of service** — a squatter can occupy the port; the PWA then
  just sees "no satellite" (§6 failure inventory).

**Privacy:** the identity document without a nonce is discovery-grade
public material (instance_id, pubkeys — same posture as the parent
spec's `/-/identity`); the satellite-side CORS allowlist (§10) further
limits which pages can even ask.

## 9. Relationship to standing docs

- **Parent spec** (`server_identity_handshake_specification_v0_1.md` —
  the server-identity handshake: discovery → connect → verify →
  authenticate → operate, against an instance identity Ed25519 keypair
  and its `/-/identity` document): this spec is the concrete protocol
  under its §8 loopback profile and the recognition rule; same
  primitives/encodings (§3); the identity-document shape mirrors
  `/-/identity`.
- **RFC-018** (`plan/rfc_018_app_enrollment_v1.md` — the app-enrollment
  protocol: an operator-consented grant flow whose approval mints a
  provider row + a scoped API key): enrollment remains the custody
  anchor (the app key is generated by an ENROLLED app; the attestation
  mint rides the authenticated core lane); §12 HTTP-only holds — this
  protocol is HTTP, on a different SERVER (the satellite), and
  introduces no parallel TRUTH: the satellite is the offline family's
  local store (cache + outbox, Core stays write-truth), served. (That
  reading is this draft's design position — the direction note records
  it as pending the design pass's confirmation.)
- **The loopback recognition ruling + the Android-satellite direction
  note** (`notes/android-satellite-design-direction.md` — the operator
  direction making the MG app the satellite, plus the platform facts:
  Android apps can serve HTTP on loopback and the on-device browser can
  fetch it; apps cannot register hostnames): this spec IS that note's
  elevated first question (what a satellite proves), answered.
- **The front-door memo + standing invariant**
  (`notes/offline-first-review/phase2/front-door-design.md` — platform
  law from the offline-first review: no MemoGarden component ever
  binds a non-loopback interface; LAN exposure exists only through the
  front door): the satellite binds loopback only; it never widens LAN
  exposure.

## 10. Implementation notes (non-normative)

- Satellite HTTP responses must carry CORS headers allowing the
  instance's app origins (the platform origins: tunnel + LAN names),
  plus Chrome Private-Network-Access preflight responses
  (`Access-Control-Allow-Private-Network: true`) — pages on public/
  tunnel origins fetch loopback. Private-Network Access is
  Chrome-specific — Firefox and Safari lack it (the origin allowlist
  still gates reads; the practical posture is Chrome-first, mirroring
  the LAN browser of record). A Host-header check on the satellite
  (reject any Host except `127.0.0.1:<port>`) is a cheap explicit
  DNS-rebinding closure and is recommended.
- A `provisional(2026-12-28):` satellite-side origin allowlist (only MG
  origins may call the data API) is recommended; note browsers cannot
  verify an https caller's identity to a plain-HTTP server beyond
  Origin headers (which are set by the browser, not spoofable from
  pages).
- The data API after recognition (what the satellite serves, staleness,
  outbox acceptance) is the satellite design pass's remaining scope —
  this spec deliberately stops at recognition.

## 11. Test vectors (appendix — LOCK the canonical strings)

Generated + self-verified 2026-12-28 (Ed25519; keys are throwaway,
instance_id is the live dev instance's id for realism). These vectors
are part of the spec — implementations must reproduce them exactly.

- `instance_pubkey_b64` =
  `TbcGuLUK/aGHgMq8my3wjqtwtP25ZKTxZa4VUmeEmpQ=`
- `satellite_pubkey_b64` =
  `vKLJC/i1DnCaXipiXK0jpJoS+FR2riIvVs6axOqcEWM=`
- `key_id` = `3ba76c86d4f4fdf7`
- `nonce_hex` = `5e9dc0ee913b2148db3314dacdb8e913`
- `issued_at` = `2026-12-28T00:00:00Z`,
  `expires_at` = `2027-03-28T00:00:00Z`
- `attestation_string` =
  `mg-satellite-attestation-v1:740d1e18-555b-4401-acdf-86622ee44af6:satellite:vKLJC/i1DnCaXipiXK0jpJoS+FR2riIvVs6axOqcEWM=:2026-12-28T00:00:00Z:2027-03-28T00:00:00Z`
- `attestation_sig_b64` =
  `X3hW1sSVYfriUz5MUtr68gRcjGnTg2wuM0d2NkJmUcrCH/QxdecUoYBav/9ir9wQHHI0Aa4824iGNeIcqleBAQ==`
- `proof_string` =
  `mg-satellite-proof-v1:5e9dc0ee913b2148db3314dacdb8e913:740d1e18-555b-4401-acdf-86622ee44af6`
- `proof_sig_b64` =
  `nzb+sROrPSgJ/CwAWeZTsU/JHRFBnKilFTRWSHycbRGtTdhiloKH9U+qL81qL5nColOOEk+YoGqqKSrQDa1xDw==`

Full identity-document example (§6's shape, filled with these exact
vector values):

```json
{"proto": "mg-satellite-1",
 "instance_id": "740d1e18-555b-4401-acdf-86622ee44af6",
 "role": "satellite",
 "app_pubkey": "vKLJC/i1DnCaXipiXK0jpJoS+FR2riIvVs6axOqcEWM=",
 "key_id": "3ba76c86d4f4fdf7",
 "attestation": {"instance_pubkey": "TbcGuLUK/aGHgMq8my3wjqtwtP25ZKTxZa4VUmeEmpQ=",
                 "sig": "X3hW1sSVYfriUz5MUtr68gRcjGnTg2wuM0d2NkJmUcrCH/QxdecUoYBav/9ir9wQHHI0Aa4824iGNeIcqleBAQ==",
                 "issued_at": "2026-12-28T00:00:00Z", "expires_at": "2027-03-28T00:00:00Z"},
 "proof": {"nonce": "5e9dc0ee913b2148db3314dacdb8e913",
           "sig": "nzb+sROrPSgJ/CwAWeZTsU/JHRFBnKilFTRWSHycbRGtTdhiloKH9U+qL81qL5nColOOEk+YoGqqKSrQDa1xDw=="}}
```

## 12. Open questions

1. `provisional(2026-12-28):` default port 7401 + the
   port-persistence/discovery rules (§5).
2. Attestation lifetime default (90 d proposed) + whether expiry is the
   only revocation story (a core-published revocation list fetchable
   when reachable = future work; compromise of the satellite key is
   device-compromise territory, which softens the need).
3. Whether attestations ever need per-app scoping (v1: one satellite
   per device, role only).
4. Clock-skew policy for `expires_at` checks.
5. Satellite-side origin allowlist exact mechanism (CORS + PNA
   headers, §10).
6. Where attestation mint lives in the API surface: an RFC-018
   enrollment-amendment field vs a separate authenticated core verb.
7. Desktop satellites (Electron shell serving the same protocol) —
   future; the recognition rule is universal but nothing
   desktop-specific is designed here.
