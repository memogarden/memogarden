# Satellite Handshake Specification

**Version:** 0.3
**Status:** DRAFT — FINAL FOR RATIFICATION pending the Phase-0 phone test
(§13 — the four real-device checks gate ratification, not drafting).
Prepared 2026-12-28 from the round-2 review triage
(`notes/offline-first-review/phase2/satellite-spec-v03-authoring-brief.md`,
dispositions for `notes/satellite-handshake-review-opus-2026-12-28.md`,
verbatim) on top of the v0.2 redesign. Not ratified — open questions §14.
Machine-verified vectors §12 (canonical strings v0.3).
**Supersedes:** `satellite_handshake_specification_v0_2.md` — the round-2
review target, retained untouched as history; its round-1 change-log rows
carry forward verbatim below. v0.2 superseded
`satellite_handshake_specification_v0_1.md` — the reviewed v0.1 draft.
**Last Updated:** 2026-12-28
**Parent:** the server-identity handshake spec
(`server_identity_handshake_specification_v0_1.md` §8 loopback profile)
+ the Android-satellite design direction
(`notes/android-satellite-design-direction.md`)
**Implements:** the PWA → satellite recognition protocol (the
"successful handshake" of the loopback recognition ruling, for
satellite-class sources) + the satellite capability, the data-API
access gate (§5)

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
same-device PWAs on loopback. This spec defines the handshake by which a
PWA recognizes a satellite — and ONLY a satellite minted by its own
instance. It is the answer to the direction note's elevated first design
question: what a satellite PROVES, given that the instance identity key
lives on the server and cannot sign on the device's behalf.

v0.2 was the round-1 review-driven redesign: the satellite serves
**HTTPS on loopback** under the internal CA (A2), minting is gated at
registration with a possession proof (A7), hard expiry is demoted to a
hygiene hint (A8). v0.3 is the final-draft revision from the round-2
review (Opus): the data-API write direction is settled with the
**satellite capability** (§5 — a core-signed per-app access capability;
this EXTENDS the A5 defer ruling and is flagged for operator lookover in
the change log); registration gains the TLS key's CSR + SPKI binding
(§4); the browser-observable failure model collapses to ONE pre-response
state under a normative client timeout (§6/§7/§11); the app-process
lifecycle is specified (§11); `ext` is rebuilt as an exact string with a
critical-key policy (§3); native clients are excluded from the v1 client
class (non-goals below); and the vector suite is extended to the
verifier-side mutations the round-1 suite missed (§12). TLS still binds
the CHANNEL; the Ed25519 handshake still binds the IDENTITY — a random
CA-signed listener is not a satellite. One row per review finding in the
change log (both rounds).

**Actors:**

- **Core** — the MemoGarden instance (the server). It holds the
  instance identity keypair per parent spec §3 (Ed25519, minted at
  install; custody on the server, never on devices); its public key is
  what every client pins. It also runs the platform's internal CA, signs
  satellite attestations + TLS leaves at registration, and mints
  satellite capabilities at pin acquisition (§5).
- **Satellite** — the enrolled MG Android app running the on-device
  store. It holds TWO non-exportable AndroidKeyStore keys: its app
  identity keypair (Ed25519) plus a core-signed attestation of that key
  (§4), and its TLS server key (EC P-256) with the CA-issued loopback
  leaf certificate (§3). From the attestation it also knows the instance
  pubkey, which is how it verifies capabilities OFFLINE (§5).
- **PWA** — a platform webapp (progressive web app) running in the
  device's browser. It holds a pinned instance pubkey acquired once over
  a verified core lane (§2), PER ORIGIN, in IndexedDB, plus a per-app
  capability minted at pin acquisition (§5).

**Non-goals (v1):**

- **Route-level authorization** — the capability (§5) gates WHO may call
  the data API; WHAT the data API serves (verbs, staleness, route-level
  authorization semantics) rides the satellite design pass — this spec
  defines the access gate, not the API surface (§5's boundary note).
- **Native clients** — v1's client class is the device's platform PWAs
  ONLY (review O6). Native apps send no Origin by default (v0.3 makes
  Origin REQUIRED + allowlisted server-side — §7; a native caller
  without an allowlisted Origin is rejected), and apps built for API 24+
  ignore user-installed CAs unless `network-security-config` opts in —
  they fail the satellite's TLS regardless. A native-client profile is
  future work (§14).
- **Client authentication (identity-layer)** — DEFERRED BY RULING (A5,
  2026-12-28): the recognition handshake stays ONE-WAY (satellite →
  PWA). The capability is ACCESS CONTROL, not identity federation — it
  does not reopen this deferral. App access to the SATELLITE role is
  gated on user consent for installation, hence operator enrollment
  (RFC-018); client authentication to the server will be designed LATER,
  together with the identity layer (the IdP convergence, RFC-018 §13).
  §9 records honestly what the capability covers and what it does not.
- **Any non-loopback transport** — loopback only; the satellite never
  binds a non-loopback interface (the standing invariant, §10). HTTPS on
  loopback does not change this.
- **Desktop satellites** — the recognition rule is universal (any local
  process can claim names/ports on any OS), but desktop satellite
  wiring is future work (§14).
- **TOFU** — trust-on-first-use is explicitly rejected (§2).

## 2. Trust model

- The ONLY long-term trust anchors are KEYS (the loopback recognition
  ruling): on-device, names, ports, and addresses are claims, not
  anchors. The PWA's anchor is the **pinned instance pubkey**, acquired
  by completing the core handshake once over a verified lane (LAN TLS
  with the internal CA, or the tunnel's web PKI — on ANDROID the core
  is never on-device, so the loopback lane of parent spec §8 applies to
  desktop clients only) and persisted in the PWA's IndexedDB **per
  origin** (§11: the tunnel origin and the LAN origin are different
  origins with separate storage; each acquires its own pin). Thereafter
  satellite recognition is fully OFFLINE-capable — all verification is
  local signature checking; no server contact is needed.
- The satellite's TLS adds a second anchor, channel-scoped: the
  **internal CA** in the device trust store (parent spec §7's browser
  lane — installed user CA). A PWA on a device without the internal CA
  installed (a tunnel-only device) cannot validate the satellite's TLS
  and gets NO satellite — it falls back to its local posture, never a
  dead end; CA distribution stays the existing client-platform story.
- The satellite's identity trust comes from an **attestation**: the
  CORE signs the satellite's app identity key (§4). The PWA verifies
  the attestation signature (against its pinned instance pubkey) plus a
  live proof-of-possession (against the attested app pubkey). No new
  trust root is introduced; the chain is PWA → pinned instance key →
  core-signed attestation → satellite key.
- The data API's trust comes from the **capability** (§5, review O1):
  the CORE signs a per-app access capability at pin acquisition; the
  satellite verifies it offline against the instance pubkey it already
  holds from its attestation. No new trust root here either; the chain
  is core → instance-signed capability → satellite-side offline
  verification.
- **TOFU on loopback is REJECTED**: a first-touch pin would let an
  impostor present at first contact get pinned. There is no first-use
  trust anywhere in this protocol; every accepted satellite carries a
  core signature.

## 3. Cryptographic material

- **Satellite app identity keypair**: Ed25519, generated at the app's
  first run (before enrollment completes — the registration payload
  must carry the pubkey, §4); the private key is NON-EXPORTABLE in
  AndroidKeyStore. Facts of record (verified 2026-12-28,
  `platform-facts-android-keystore-2026-12-28.md`; they replace v0.1's
  algorithm claims): framework support for Ed25519 keystore keys is
  **API 35+ (Android 15)**; hardware backing is TEE-mandated only on
  KeyMint 2.0+ hardware — a software-backed outcome is possible on
  upgraded devices, so backing is verified per device via key
  attestation, NEVER assumed; and **NEVER StrongBox** — the KeyMint
  spec prohibits Curve25519 in StrongBox (StrongBox = P-256 only). The
  target device is Android 15; older devices are future work, out of
  scope v1. The app key is independent of the RFC-018 API key (which
  stays the core-traffic credential — the app authenticates to the CORE
  with the API key, and to PWAs with this keypair).
- **TLS server key**: a SEPARATE EC P-256 key, also NON-EXPORTABLE in
  AndroidKeyStore (baseline since API 23), in its own keystore entry —
  different algorithm, different role: the identity key never touches
  TLS, the TLS key never signs identity material. Conscrypt serves TLS
  from the keystore entry via the standard JCA path (`SSLContext` ←
  `KeyManagerFactory` ← `AndroidKeyStore`); the entry's certificate is
  replaceable — the auto-generated self-signed placeholder is swapped
  for the CA-issued leaf via `KeyStore.setKeyEntry` (§11 cert
  lifecycle).
- **Encodings** (pubkey, key_id per parent spec §3; the rest pinned
  here — grammars are WIRE rules, checked BEFORE any canonical-string
  rebuild, review C5):
  - `pubkey` = standard base64 (with padding) of the raw 32-byte
    Ed25519 public key — exactly 44 chars.
  - `sig` = standard base64 (with padding) of the 64-byte Ed25519
    signature — exactly 88 chars.
  - `key_id` = first 16 hex chars of `sha256(raw pubkey bytes)`,
    lowercase.
  - `tls_spki_hash` = lowercase hex sha256 of the DER
    SubjectPublicKeyInfo of the P-256 TLS key (review O2; the same
    fingerprint pattern as the parent spec's `tls_ca_fingerprint`).
  - timestamps = exactly `YYYY-MM-DDTHH:MM:SSZ` — an RFC 3339 UTC
    subset, NOT arbitrary offsets. The FORM is the wire rule
    (canonical-string rebuild uses the exact bytes); validators MAY
    additionally range-check the components.
  - `instance_id` = canonical lowercase UUID, 8-4-4-4-12.
  - nonces = **32–128 lowercase hex chars** (16–64 bytes of client
    entropy), single-use client-side; uppercase hex is REJECTED, never
    normalized. The bound keeps the signed transcript bounded — the
    endpoint is a signing oracle for attacker-chosen nonces (review
    C3), so the grammar caps what it will sign.
  - `port` (inside the proof) = the decimal listening port as a string
    of digits (no leading zero), value 1–65535 (review O18), taken from
    the satellite's OWN bound socket, never the Host header.
  - strict base64 = **decode → re-encode → compare** (atob and
    b64decode are lenient: they accept whitespace and non-canonical
    trailing bits that re-encode differently — review C4).
- **Canonical strings** are exact ASCII with `:` separators —
  byte-for-byte (§12's vectors lock them). Each signed object carries
  its own `ext` — an EXACT STRING whose value is the byte-exact JSON
  serialization of a JSON object of future extensions, `{}` in v1
  documents (review O5 redesign — in v0.2 `ext` was a JSON object and
  verifiers required `{}` exactly, so no future field could ever be
  carried; as a string it is format-stable) — whose hash is INSIDE
  every signed string, so future fields (per-app scoping, attestation
  ID, algorithm) do not force a format bump (review C6):
  - Mint (v2 — bumped from v1 by the O2/O5 redesign: v0.2's mint string
    carried no `ext_hash` despite §3's every-signed-string rule, and did
    not bind the TLS key):
    `mg-satellite-mint-v2:<instance_id>:<app_pubkey_b64>:<tls_spki_hash_hex>:<ext_hash>`
  - Attestation:
    `mg-satellite-attestation-v2:<instance_id>:satellite:<app_pubkey_b64>:<issued_at>:<expires_at>:<ext_hash>`
  - Proof (transcript-bound, review C3):
    `mg-satellite-proof-v2:<nonce_hex>:<instance_id>:<port>:<attestation_hash>:<ext_hash>`
  - Capability (new, review O1 — §5):
    `mg-satellite-capability-v1:<instance_id>:<participant>:<scopes>:<issued_at>:<expires_at>:<ext_hash>`

  where `ext_hash` = lowercase hex sha256 of the ext STRING VALUE bytes
  — the decoded string itself, NOT its JSON-escaped transport form
  (ext = `{}` → hash of the 2-byte string `{}`),
  `attestation_hash` = lowercase hex sha256 of the exact attestation
  canonical string, and `tls_spki_hash` binds the TLS key so the
  identity key VOUCHES FOR it (§4).

  **Verifier ext policy (normative, review O5):** parse the ext string
  as JSON (failure to parse, or a non-object → grammar failure). Unknown
  keys are IGNORED unless marked critical: if the object carries a
  `"critical"` array of key names and any listed key is not understood
  by the verifier → REJECT. Unknown non-critical keys → accept and
  ignore. The hash still protects against stripping and downgrade — any
  ext change breaks the signature, so an ignored key cannot be added or
  removed under a valid signature. A v1 verifier understands no ext
  keys, so ANY critical-listed key rejects under v1 (§12's ext vectors
  pin both policies).

  Verifiers MUST check field grammars first and MUST REBUILD canonical
  strings from the document's fields exactly as constructed above —
  never by splitting a string on colons (RFC 3339 timestamps contain
  colons; split-parsing is the classic malleability mistake). Rebuild
  uses the parsed STRING values exactly (never re-serialized dates or
  numbers).

- **Document `proto` = `mg-satellite-3`** (bumped from
  `mg-satellite-2`: the `ext` field's TYPE changed from object to
  string — a wire-format change; stale-proto documents fail the grammar
  gate, §7).

## 4. Attestation, CSR, and TLS issuance at registration

- **Mint is gated at registration (A7 ruling — reuse registration, no
  new verb).** The app declares its TYPE in the provider manifest:
  `type: satellite` (a new manifest field — the RFC-004 §12.2 /
  RFC-018 amendment; `type: server | satellite | app`).
- **The registration payload covers BOTH keys (review O2).** The
  enrollment registration payload (RFC-018 §6 step 1) carries: the app
  pubkey plus an Ed25519 self-signature over the MINT STRING (v2) — a
  CSR-style possession proof: single-shot, no challenge round trip;
  the `instance_id` binding prevents cross-instance replay — AND the
  TLS key's PKCS#10 CSR, signed by the P-256 keystore key (empty
  subject, no requested SANs). The mint string's `tls_spki_hash` makes
  the identity key VOUCH FOR the TLS key: the CSR proves possession of
  that key, the mint string binds it to the app identity. The core
  verifies the mint self-signature AND the CSR's self-signature, and
  checks the CSR's SPKI hash equals the mint string's `tls_spki_hash`,
  BEFORE signing anything (§12 machine-checks all three — a third
  key's self-sig is rejected, an unvouched TLS key is rejected, a
  broken CSR self-signature is rejected). **Core sets the leaf's SANs
  ITSELF: IP SAN `127.0.0.1` ONLY — SANs requested inside the CSR are
  IGNORED, never honored** (a CSR cannot widen where the satellite
  serves).
- **CA policy (review O10/O21; Phase-0 outcome folded).** The internal
  CA issues IP SAN `127.0.0.1` leaves ONLY to registered satellites —
  the CA software REFUSES such requests outside satellite registration
  (a random CA-certified loopback listener is not possible; this is
  what makes §8's channel statement true). **This ISSUANCE-SIDE
  refusal is the CA's real boundary.** The CA also carries
  nameConstraints (MemoGarden names + loopback IP), but the Phase-0
  phone spike measured its validation-side role and it is LIMITED:
  Chrome on Android (the v1 client) does NOT enforce nameConstraints
  on user-store CAs at all, and OpenSSL-class verifiers enforce a name
  type only when a permitted subtree for that type exists. The
  constraint is therefore kept as defense-in-depth for non-browser
  verifiers + issuance hygiene — NOT a browser-enforced boundary; the
  v0.3 claim "a stolen CA key cannot vouch for arbitrary sites" is
  narrowed accordingly. Against a stolen CA key, the PWA's working
  boundary is the instance pin + handshake verification (§7) on top of
  the issuance refusal — TLS-layer name constraints add nothing on the
  browser leg. Leaves stay NON-IDENTIFYING: opaque serial, no device
  name in the subject (review O7 — the leaf is visible to any caller
  once TLS completes). Live-test dependency RESOLVED 2026-12-28,
  negative: Chrome accepted a hostname-matching leaf whose SAN
  violated the CA's permitted subtree (`IP:127.0.0.1, IP:10.9.9.9`)
  while `openssl verify` rejected it ("permitted subtree violation") —
  full probe trail in
  `notes/offline-first-review/phase2/phase0-spike/results.md`.
- **The satellite's API key carries NO EXPIRY (review O9; RFC-018 R3
  amendment point).** RFC-001 v5 defaults API keys to 30-day
  auto-rotation; applied to a satellite's key it would kill the drain
  path at day 30 — a long-offline satellite would be recognized but
  unable to drain, re-creating the long-offline trap through the key
  door. The RFC-018 registration profile for satellites therefore
  MINTS THE API KEY WITH NO EXPIRY (R3 permits: enrolled keys "can
  carry expiry like any key" — i.e., may deliberately carry NONE).
  Revocation remains the compromise story (existing key machinery).
  The amendment lands in RFC-018 alongside this spec; whether the
  no-expiry profile extends beyond satellites is RFC-001's question,
  not this spec's (§14).
- **Custody + re-attestation (hygiene only, post-A8).** The satellite
  stores the attestation (public material) alongside its store — this
  is also where the instance pubkey comes from for offline capability
  verification (§5). Re-attestation rides the existing provider-update
  path: re-present the SAME pubkey with a fresh self-signature over the
  mint string, receive a fresh attestation.
  `provisional(2026-12-28):` the satellite re-attests opportunistically
  once 30 days or fewer remain, against a 90-day default validity
  window (open question §14). Key rotation = new key = a NEW satellite
  registration; the operator retires the old row (RFC-018 §18's
  one-tap-replace recommendation applies). The mint lane itself is
  pin-grade authenticated (the app's RFC-018 API key over TLS with
  CA-chain validation — plain HTTP is NOT pin-grade).
- **Expiry is a hygiene hint, not a recognition gate (A8 ruling,
  2026-12-28; claim scoped per review O9).** `expires_at` stays in the
  attestation string (compatibility + a hygiene signal), but a lapsed
  attestation surfaces as a DEGRADED indicator, not a recognition
  failure: the ATTESTATION never gates recognition — recognition never
  fails on expiry alone (the long-offline availability trap of v0.1
  stays gone by ruling). What v0.2 claimed away wholesale —
  "recognition survives indefinite offline" — is now scoped honestly:
  the OTHER long-offline horizons are real and recorded — the TLS leaf
  hard-expires (re-issued on core contact; the ≈5 y leaf precedent
  gives years of slack), TLS validation needs a sane device clock, and
  the drain path depends on the API key (the no-expiry registration
  profile above is what keeps the drain path open). Real revocation =
  the core refusing that device's outbox drain (API-key revocation,
  existing machinery) PLUS the drain-state exposure of §5 (review
  O11). The clock-skew policy question narrows accordingly: it now
  concerns only how the degraded indicator is displayed (§14).
- **What the attestation does NOT assert**: device identity, app-binary
  integrity (AndroidKeyStore key attestation is a RECORDED OPTION for
  hardening at registration — it works sideloaded with no Play
  dependency and verifies offline against pinned Google roots; §14 —
  and it is NOT Play Integrity, which is inapplicable on this
  sideload-only platform), or per-app scoping (one satellite serves
  the device's MG PWAs; whether per-app attestations are ever needed =
  open question §14).

## 5. The satellite capability (data-API access gate)

**Why (review O1 — accepted; EXTENDS the A5 ruling, flagged for
operator lookover):** v0.2 deferred client authentication by ruling
(A5) and left the data path ungated. The round-2 review showed what
that costs: loopback is open to anything on the phone holding the
ordinary INTERNET permission, native apps can forge Origin, and writes
drained to Core under the SATELLITE's API key would permanently record
the WRONG ACTOR in append-only Soil — breaking the auditability
commitment and Core-as-write-truth. The fix needs no new identity
infrastructure: a **core-signed per-app capability**, minted at pin
acquisition, verified OFFLINE at the satellite.

- **What:** a core-signed per-app access capability. Canonical string
  `mg-satellite-capability-v1:<instance_id>:<participant>:<scopes>:<issued_at>:<expires_at>:<ext_hash>`
  signed by the INSTANCE identity key (§3). `participant` = the
  platform app slug (`billy` / `tada` / `readly` / `artilab` / …);
  `scopes` = comma-separated ordered vocabulary, v1 = `read,outbox`
  (`read` = cached reads; `outbox` = enqueue writes; drain-state reads
  ride `read`). Grammars are wire rules: participant =
  `^[a-z][a-z0-9-]*$`; scopes = `^[a-z]+(,[a-z]+)*$`, every scope in
  the v1 vocabulary; timestamps and ext per §3.
- **Mint:** at PIN ACQUISITION, per origin — the PWA completes the core
  handshake + authentication over the verified core lane; the BFF
  session identifies the app (→ participant), and the core returns the
  capability in the same response flow. Re-minted on every core contact
  (the PWA talks to core anyway when reachable); each origin's verified
  lane mints its own.
- **Semantics (A8-consistent):** `expires_at` is a HYGIENE hint — a
  lapsed capability surfaces DEGRADED, never a lockout: the satellite
  ACCEPTS lapsed-but-valid-signature capabilities (same-device,
  offline-first: expiry bounds little, availability matters — the
  long-offline trap must not return through the capability door).
  `provisional(2026-12-28):` short default lifetime (7 d) keeps
  staleness visible via the DEGRADED indicator (tuning, §14).
  Revocation: core contact refreshes; drain refusal + drain-state
  exposure bound a retired satellite (below).
- **Capability document** (what the satellite receives; the satellite
  verifies in order — normative):

  ```json
  {"proto": "mg-satellite-capability-1",
   "instance_id": "<uuid>",
   "participant": "<app slug>",
   "scopes": "<comma-separated ordered scopes>",
   "issued_at": "<YYYY-MM-DDTHH:MM:SSZ>",
   "expires_at": "<YYYY-MM-DDTHH:MM:SSZ>",
   "ext": "{}",
   "instance_pubkey": "<base64 ed25519>",
   "sig": "<base64 ed25519 signature>"}
  ```

  1. **Shape + policy** — grammars above; ext per §3's verifier policy
     (unknown non-critical keys ignored; critical-listed unknowns →
     REJECT).
  2. **Anchor match** — `instance_pubkey` equals the instance pubkey
     the satellite HOLDS (from its attestation, §4).
  3. **Signature** — strict Ed25519 verify of `sig` over the REBUILT
     capability canonical string, key = the held instance pubkey. This
     is the satellite's OFFLINE check: no core contact, ever.
  4. **Consistency + scope** — `instance_id` equals the satellite's own
     instance; the route's required scope is in `scopes`.
  5. **Expiry — NOT a failure**: a lapsed capability AUTHORIZES with a
     DEGRADED surface (same A8 logic as the attestation).

- **Transport:** every data-API request carries
  `Authorization: MG-Satellite <capability-doc-json>`. Authorization is
  a custom header → ALL writes are non-simple → preflight → the
  satellite's OPTIONS/Origin rules bind (§7; this COMPOSES with reviews
  O16/O17 — the capability IS the preflight-forcing header). The
  satellite verifies offline, checks scopes per route, and **STAMPS the
  participant into outbox entries** so Core records the TRUE actor at
  drain — the audit fix that motivates this section.
- **The handshake is unchanged:** the identity endpoint (§7) stays
  capability-free — recognition only; the key_id gate stands.
- **Drain-state endpoint (review O11):** the satellite exposes DRAIN
  STATE — last successful drain, pending count, error state — on a
  capability-gated data-API endpoint (drain-state reads ride the
  `read` scope). PWAs surface a stale/degraded indicator — the
  **DEGRADED-STALE** status — when the satellite has not drained:
  silent write-divergence into a retired satellite's outbox is made
  VISIBLE instead of waiting for a drain refusal nobody can see.
- **Boundary (v0.2's, kept):** the data API surface itself (verbs,
  staleness semantics, route-level authorization) remains the satellite
  design pass's scope — this spec defines the ACCESS GATE (who may
  call, how verified), not the API.

## 6. Discovery (finding the satellite)

- The satellite serves HTTPS on loopback only — it never binds a
  non-loopback interface (the standing invariant). Default port
  **7401** (`provisional(2026-12-28):` port allocation is a proposal;
  RFC-019 §10.5 — the platform's port-allocation ruling — accepted
  ports 7400–7409 for memogarden use after an IANA check (:7400 serves
  the core); the satellite takes :7401). Port grammar = 1–65535
  decimal (§3 wire rule). v1 = **ONE satellite per device**: dev and
  prod satellites on one phone collide by design — EADDRINUSE surfaces
  it (below). Whether the satellite may auto-fallback within
  7401–7409 is an open question (§14).
- **Candidate order is PINNED (review O18):** the PWA tries, in order —
  (1) a **fresh fragment port** (app-assisted handoff, this launch);
  (2) its **persisted port** (remembered from the last successful
  handshake, per origin); (3) the **default port 7401** once. Failure
  at one candidate falls through to the next; all failing = the
  satellite is absent.
- **UNREACHABLE — the one pre-response state (review O3).** Every
  pre-response failure — connection refusal (nothing listening), TLS
  failure, missing CORS headers, LNA denial, a hung read — surfaces
  from fetch() as the SAME opaque error; the browser gives no
  distinguishing signal. The client model has ONE pre-response state:
  UNREACHABLE = the satellite is absent (local posture, no alarm), with
  the NORMATIVE client timeout (§7) folding hangs in. The permissions
  query (`loopback-network`, §11) MAY separate LNA denial for
  remediation UI — a client-side signal, not a fetch outcome. Distinct
  outcomes exist ONLY once an HTTP response arrives (§7's taxonomy). A
  port squatter presents as absence — stated as the honest consequence,
  not papered over; only the satellite app can tell a squatter from
  absence (EADDRINUSE, below).
- **App-assisted handoff travels in the URL FRAGMENT, never the query**
  (review C-item): when the MG app launches the browser it MAY pass the
  port once as a fragment (`...#sat-port=7401`) — a fragment reaches no
  server, no history sync, no Referer header. The PWA records the port
  after a SUCCESSFUL handshake only, and drops the fragment from the
  URL. A failed handshake persists nothing.
- **EADDRINUSE is surfaced by the satellite app** (review C-item): when
  its bind fails, the app says so in its UI — it is the only party that
  can tell a port squatter from absence (the PWA sees the same
  UNREACHABLE outcome for both).
- A PWA that has never met a satellite simply falls back to its normal
  lanes (server-direct; local IndexedDB posture) — absence of a
  satellite is never a dead end (offline-first).
- Browsers cannot enumerate processes or ports; nothing beyond the
  pinned candidate order is attempted. The handshake (§7) is what turns
  a candidate port into a RECOGNIZED source — a wrong or hostile
  listener fails verification and is treated per the taxonomy.

## 7. The handshake

Request:

```
GET https://127.0.0.1:<port>/mg-satellite/identity?nonce=<nonce_hex>&key_id=<instance_key_id>
```

Over TLS (§3) — the endpoint is HTTPS, loopback, IP-literal.
Unauthenticated apart from the gates below.

**Wire rules (normative):**

- **Gate order (review O8, normative): Host → Origin → key_id → nonce.**
  Every gate runs server-side in THIS order. **Host gate**: reject any
  Host except `127.0.0.1:<port>` (explicit DNS-rebinding closure; the
  endpoint is the IP literal). **Origin gate**: the request's Origin
  MUST be allowlisted (the instance's app origins — tunnel + LAN names);
  browsers send Origin on every cross-origin fetch, and a request
  without an allowlisted Origin is rejected server-side (review C8 —
  CORS only withholds responses, simple requests still EXECUTE; the
  gate is the real bar — native apps and blind callers fail here, §9).
  **key_id gate**: missing, malformed, or mismatched → 404. **nonce
  gate**: missing, malformed, oversized, undersized, or UPPERCASE nonce
  → 400 with no document (uppercase REJECTED, never normalized —
  grammar §3). **A 400 from nonce validation must NEVER precede the
  key_id 404** — the 400 itself would reveal a satellite lives there;
  the key_id bar comes first (§12's gate-order vector machine-checks
  this: uppercase nonce + wrong key_id → 404, not 400).
- **key_id gate details (review C2; claim scoped by review O7):** the
  request MUST carry the pinned instance's `key_id` (16 lowercase hex).
  The 404 is **indistinguishable from an unknown path on an
  unknown-but-CA-certified server** — TLS completes first and the leaf
  is visible to any caller, so the absence claim is scoped to the PATH;
  only callers already enrolled with this instance can elicit the
  document. The leaf stays non-identifying by CA policy (§4). This
  blunts cross-app fingerprinting (the key_id is a bar, not a secret —
  §9 privacy).
- **Success** = HTTP 200 with `Content-Type: application/json`
  (verifiers MAY enforce the content type) and **`Cache-Control:
  no-store`** — a RESPONSE-header requirement on every 200.
- **CORS on every response (review O16, normative):** 200, 400, 404,
  and error responses to ALLOWLISTED origins carry the same CORS
  headers (`Access-Control-Allow-Origin` + `Vary: Origin`) — otherwise
  the PWA cannot read the error and every failure collapses into the
  opaque fetch error. Non-allowlisted origins get no ACAO (the Origin
  gate rejected them server-side; the browser blocks the read anyway).
  **OPTIONS preflight answered normatively:**
  `Access-Control-Allow-Origin` (allowlisted echo) +
  `Access-Control-Allow-Methods` (GET, POST, OPTIONS) +
  `Access-Control-Allow-Headers` (including `Authorization` — §5's
  capability rides it, so every data-API write is non-simple and
  preflighted) + `Vary: Origin`.
- **Client fetch profile (review O17, normative):** every satellite
  fetch carries `credentials: "omit"`, `redirect: "error"`,
  `cache: "no-store"`, and the **normative client timeout** (below).
  Reasons: cookies on 127.0.0.1 are NOT port-scoped — any local
  server's cookies would ride a satellite fetch; redirects must never
  forward handshake queries outward; identity documents are never
  cached.
- **Client timeout (review O4, normative):** the handshake fetch MUST
  enforce a client-side timeout —
  `provisional(2026-12-28):` 5 s default (loopback operations complete
  in milliseconds; the timeout bounds the frozen-listener hang, §11 —
  tuning, §14). A timed-out fetch = UNREACHABLE (§6) — never a
  verification failure, never an alarm.
- **Document grammar**: documents with missing required fields, or any
  field failing its grammar (§3), fail verification. `ext` in BOTH the
  attestation and the proof is a JSON STRING applying §3's verifier
  policy (v1 documents pin `{}`). Duplicate JSON keys are NOT a
  verification failure (JSON.parse keeps the last value;
  rebuild-from-parsed-fields makes duplicates harmless — review C4).
  Strict base64 = decode → re-encode → compare. Unknown extra fields
  are IGNORED and carry NO weight — they are unsigned; future signed
  fields arrive inside `ext` (review C6).
- **The nonce-less serving mode of v0.1 is DELETED** (review C3): it
  contradicted v0.1's own wire rules, had no consumer (recognition
  always needs a proof), and handed a stable identifier to any caller.
  A document without a `proof` object is not recognition-grade and
  fails verification (§12's missing-proof vector).

Response document:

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

**PWA verification, in order — ANY failure at steps 1–5 = the source is
NOT MemoGarden** (treat per the taxonomy below; do not display it, do
not use it — the recognition rule):

1. **Grammar + shape + ext policy** (BEFORE any rebuild — review C5):
   `proto` = `mg-satellite-3` exactly; `instance_id` a canonical
   lowercase UUID; `role` = `satellite`; both attestation timestamps in
   the exact `YYYY-MM-DDTHH:MM:SSZ` form; strict base64 on all four
   base64 fields (44-char pubkeys, 88-char sigs); `ext` a JSON string
   in BOTH the attestation and the proof, applying §3's verifier
   policy; `proof.port` a valid decimal port string (1–65535, no
   leading zero); the `proof.nonce` echo satisfies the nonce grammar
   (its VALUE is never trusted — informational echo).
2. **Anchor match**: `attestation.instance_pubkey` equals the PWA's
   PINNED instance pubkey (byte-for-byte after strict decode) — the
   PINNED key, NEVER the document's own field as the verification
   anchor. §12's rogue-anchor vector exists precisely because a
   verifier that self-anchors accepts a rogue instance outright — the
   MITM this spec exists to stop (review O14).
3. **Attestation signature**: strict Ed25519 verify of
   `attestation.sig` over the REBUILT attestation canonical string
   (from the doc's fields: instance_id, role, app_pubkey, issued_at,
   expires_at, ext_hash computed from the `attestation.ext` STRING
   value), key = the pinned instance pubkey.
4. **Field sanity**: `instance_id` equals the pinned instance's id;
   `proof.port` equals the port the PWA DIALLED (the relay closure —
   §8); `key_id` MAY be checked (it MUST equal
   `sha256(app_pubkey)[:16]` if checked) or ignored — it is
   decorative, the signatures are the anchors.
5. **Live proof**: strict Ed25519 verify of `proof.sig` over the
   REBUILT proof canonical string, built with the CLIENT's nonce
   (NEVER from `proof.nonce`, which is an informational echo; the PWA
   MAY additionally check the echo equals its nonce, but the
   load-bearing check is the signature), the doc's `instance_id`,
   `proof.port`, `attestation_hash` = sha256 of the rebuilt
   attestation string, and `ext_hash` from the `proof.ext` STRING
   value; key = `app_pubkey` (which step 3 already attested). The
   client nonce is single-use.
6. **Expiry — NOT a failure (A8)**: if `expires_at` has lapsed, the
   satellite is RECOGNIZED and flagged **DEGRADED** (hygiene
   indicator; re-attestation is the satellite's to fix when the core
   is reachable). Recognition never fails on expiry alone.
   `issued_at` carries NO not-before semantics in v1 (informational).

**Ed25519 verifier strictness (PWA-side — reworked by review O13):**
implementations MUST state which validation rule they use (RFC 8032
strict vs ZIP-215-style lenient) and MUST reject non-canonical
SIGNATURES (canonical S). Mainstream verifiers have been shown to
accept small-order keys with forged signatures (the round-2 review
tested Python's `cryptography` and Node 22's WebCrypto — both accept);
full strict point validation is UNENFORCEABLE across WebCrypto engines,
so the normative PWA MUST-strict of v0.2 is DROPPED and the attack
surface closes at the MINT instead: **core-side mint/pin validation
REJECTS small-order and non-canonical pubkeys (normative, §4)** — every
pubkey a PWA ever verifies against (the app key via attestation; the
instance key via the pin) passed through Core, and the proof string's
transcript binding forecloses signature-substitution. PWA-side strict
point validation remains best-effort. §12's vectors pin the accepted
set: the positive vectors verify under either rule set; the
tampered-signature negative fails under both; the small-order-key
negative is a MINT-side rejection (the identity-element encoding,
machine-checked with real group arithmetic).

Only after steps 1–5 pass is the satellite RECOGNIZED; the PWA
persists (port, app_pubkey, key_id, attestation expiry) **per origin**
in IndexedDB for subsequent connects (§11). The full handshake repeats
at every recognition point (§8); the PWA NEVER trusts a cached
recognition result.

**Failure taxonomy (normative, reviews C-item/O3/O11/O12):**

| Outcome | Meaning | Surface |
|---|---|---|
| Unreachable | ANY pre-response failure: connection refused, TLS failure, missing CORS, LNA denial, hang (client timeout) | absent — local posture; no alarm (LNA remediation UI via the permissions query where available) |
| Not-a-satellite | wrong `key_id` → 404; wrong shape; grammar failure | absent (not MemoGarden); no alarm |
| Wrong instance | anchor mismatch (attestation from a different instance) | "satellite unrecognized" ONLY; no alarm |
| Degraded | lapsed attestation under an otherwise-valid chain (A8) | RECOGNIZED + DEGRADED indicator; no alarm |
| Degraded-stale | satellite recognized but not draining (drain-state endpoint, §5) | RECOGNIZED + DEGRADED-STALE indicator; no alarm — but visible |
| Bad signature | signature fails under the right instance (anchor + instance_id match, sig invalid) | ALARM |
| Changed key (valid chain) | a previously recognized (port, key_id) now presents a DIFFERENT key, and steps 1–5 pass under it (a NEW attested key) | NOTICE — "satellite key changed — reinstall or rotation?"; NOT an alarm: a valid new key means the core attested it, and operator consent is the anchor (review O12); the PWA updates its persisted record |
| Changed key (invalid chain) | the new key FAILS steps 1–5 | falls into Bad signature (ALARM) or the matching failure row |

ALARM means: surface to the user immediately (once per (port, key_id)
pair per session) and never auto-recover or auto-re-pin. Everything
else is absent/degraded STATUS — no alarm.

**Re-pin rule (normative, review C-item):** satellite-side evidence
NEVER prompts a re-pin. An anchor mismatch surfaces ONLY as "satellite
unrecognized" — any loopback listener can present a different
instance_pubkey, so a re-pin flow triggered by satellite evidence is a
phishing lever. Re-pin flows start ONLY from the verified core lane
(the parent spec's user-confirmed gesture). (A rotation certificate —
the old instance key signing the new, carried by the satellite so
offline PWAs could follow a rotation — is a §14 open question.)

**Instance-key rotation interplay:** if the core rotates its instance
identity key, PWAs re-pin via the parent spec's user-confirmed gesture
FROM THE VERIFIED CORE LANE (never from satellite evidence, per the
rule above); satellites re-attest under the new instance key when they
next reach the core. Satellite recognition recovers only after BOTH;
until then the satellite is unrecognized at the old pin (§7 taxonomy:
wrong instance — status, not alarm).

## 8. Freshness, replay, and relay

- The client nonce (32–128 lowercase hex, single-use) makes the proof
  unforgeable-by-replay: a recorded response fails on the next
  handshake's fresh nonce (the proof rebuilds with the CLIENT's nonce;
  §12's wrong-nonce vector demonstrates the failure).
- **The data channel is bound to the handshake (A2 ruling).** The
  satellite serves HTTPS with a certificate the browser validates
  end-to-end (internal CA, IP SAN `127.0.0.1` — §3/§4): a relay
  impostor is a blind ciphertext pipe; a port squatter without a
  CA-signed leaf fails TLS outright. The handshake still runs and is
  still the recognition act: TLS binds the CHANNEL; the Ed25519
  handshake binds the IDENTITY — a random CA-signed listener is not a
  satellite.
- **The port is inside the proof (belt-and-braces — landed regardless
  of the TLS ruling).** The satellite signs the port taken from its
  OWN bound socket (never the Host header) and the PWA checks it
  equals the port it dialled (§7 step 4). The kernel grants one socket
  owner per (127.0.0.1, port): a relay impostor on port A fronting a
  real satellite on port B completes TLS as a blind pipe but FAILS the
  handshake — the proof names B, the PWA dialled A (§12's relay-port
  vector machine-checks this: internally consistent signatures, closed
  by the dialled-port comparison).
- **Recognition points, honestly bounded (review O19).** v0.1 claimed
  "every connection begins with a fresh handshake" — fetch() gives the
  PWA no control over TCP connections, so the claim was unverifiable
  and is DELETED (review A-item). v0.2's "session start" was undefined
  for service workers, which restart constantly — v0.3 defines
  RECOGNITION POINTS per EXECUTION CONTEXT: (a) each **service-worker
  start** that begins satellite operations; (b) each **page
  (re)foregrounding**; (c) **validation of a persisted port**
  (reconnect after absence); (d) **recovery from DEGRADED** (after
  re-attestation or capability refresh). The handshake runs fresh at
  each recognition point and the PWA never trusts a cached recognition
  result; between points the TLS channel carries the guarantee — the
  browser enforces that a holder of SOME leaf under the internal CA
  with IP SAN `127.0.0.1` keeps answering, and §4's CA policy makes
  that class EXACTLY the registered satellites (only they can obtain
  such a leaf), which is what makes the statement true (review O10).
  A satellite process death closes the channel (network errors → the
  offline posture); a squatter taking the freed port cannot complete
  TLS (no CA-signed leaf) or the handshake (no keys).
- **Cross-device relay** (impostor on device A piping to the satellite
  on device B): same instance_id, valid signatures — but device B's
  satellite must be forwarded off-device, violating the loopback-only
  invariant (§10); it requires BOTH devices compromised. Stated for
  completeness, not because it is reachable in-model — the same
  boundary the parent spec §9 records.

## 9. Threat model (honesty of record)

**Defends against:**

- **Loopback impostors — IN-MODEL since v0.2** (review A1; v0.1's
  §7/§8 contradiction is resolved, not argued past): a hostile app
  binding the port fails TLS (it has no CA-signed leaf — those are
  minted only at operator-approved registration, and §4's CA policy
  refuses loopback-leaf requests outside satellite registration); a
  blind-pipe relay of a real satellite fails the dialled-port
  comparison (§7 step 4). Either way the handshake fails and the
  source is not recognized.
- **Attestation forgery** — Ed25519 under the pinned instance key.
- **Replay** — fresh single-use nonce per handshake.
- **Rogue-source display** — the recognition rule: only handshaken
  sources are shown.
- **Unauthorized data-API callers (review O1 — the A5 gap, answered):**
  the data API is capability-gated (§5). A hostile app without a
  capability is rejected at the satellite; stealing one requires
  reading Chrome's per-origin IndexedDB — device compromise, out of
  model. The capability's participant is stamped into outbox entries,
  so writes drain under the TRUE actor (append-only Soil records the
  right thing — the round-2 review's central Soil argument, closed).
- **Blind simple-request writes** — the capability rides the
  `Authorization` header (§5), making every data-API write a non-simple
  request that dies in preflight, plus server-side Origin rejection in
  the gate order (§7): a blind POST from a native app dies in
  preflight or at the Origin gate, not merely without a readable
  response.

**Does NOT defend against:**

- **Device compromise** — a malicious local process with device-level
  reach can read the PWA's own IndexedDB (including pins AND
  capabilities), tamper the browser environment, or hold the user's
  unlocked device; TLS protects the channel, not a compromised
  endpoint. The capability's guarantee PRESUMES Chrome's per-origin
  IndexedDB isolation — same boundary as the pin.
- **Satellite key extraction** — AndroidKeyStore non-exportability is
  the mitigation (hardware-backed where attested, §3).
- **A compromised CORE** — it signs rogue attestations, issues rogue
  TLS leaves, and mints rogue capabilities; the same trust root as
  everything else.
- **A compromised MG origin** — an XSS'd or hijacked app page sits
  inside the origin allowlist and gets whatever the data API grants
  its participant; the handshake authenticates the SATELLITE to the
  PWA, never the reverse.
- **Denial of service** — a squatter can occupy the port; the PWA then
  sees UNREACHABLE (§6/§7 taxonomy). A frozen satellite listener
  presents the same way (the client timeout folds the hang in, §11).

**On client authentication (A5 attribution kept; narrowed by O1):**
the recognition handshake is ONE-WAY; it authenticates the satellite to
the PWA. v0.2 recorded the resulting access gap honestly; v0.3 closes
the DATA-API direction with the capability (§5) — a hostile app cannot
read the cache or write the outbox without a capability minted through
the verified core lane for its participant. What REMAINS deferred is
client authentication at the IDENTITY LAYER (the A5 ruling's actual
subject, RFC-018 §13): the capability is access control, not identity
federation — it asserts "the core minted this capability for
participant X", not "this caller IS a federated identity". Satellite
ENROLLMENT stays gated on operator consent (RFC-018): only
operator-approved apps get the API key, the attestation, and the TLS
leaf — a third party cannot become a recognized satellite unattended.
The "wild west" framing narrows accordingly: user-created apps must now
obtain a capability through the same verified-core-lane flow to touch
the data API at all.

**Privacy:** the identity document is gated by the `key_id` query
(§7): a caller that does not present the instance's key_id gets a 404
indistinguishable from an unknown path on an unknown-but-CA-certified
server — only enrolled callers can elicit `instance_id` and the
pubkeys. That is a fingerprinting BAR, not a secret (the key_id
travels in URLs a caller already knows); the TLS leaf, which IS
visible to any caller, is kept non-identifying by CA policy (§4 —
opaque serial, no device name in the subject). The document remains
the same public-material class as the parent spec's `/-/identity`, now
harder to elicit blindly.

## 10. Relationship to standing docs

- **Parent spec** (`server_identity_handshake_specification_v0_1.md` —
  the server-identity handshake: discovery → connect → verify →
  authenticate → operate, against an instance identity Ed25519 keypair
  and its `/-/identity` document): this spec is the concrete protocol
  under its §8 loopback profile and the recognition rule; same
  primitives/encodings (§3); the identity-document shape mirrors
  `/-/identity`. Two deliberate divergences, recorded (review
  alignment note): (1) the satellite's proof string is INDEPENDENT of
  the parent's `/-/identity` proof — different key, different actor;
  the parent's proof pattern was NOT changed. (2) The parent's §8
  loopback profile (plain HTTP + nonce proof for the CORE's own
  loopback surface) is UNCHANGED; the satellite profile TIGHTENS the
  loopback posture for the satellite class — TLS required — a
  deliberate per-class profile (the satellite serves personal data to
  a browser context; the core's loopback surface serves health and
  identity to local processes).
- **RFC-018** (`plan/rfc_018_app_enrollment_v1.md` — the
  app-enrollment protocol: an operator-consented grant flow whose
  approval mints a provider row + a scoped API key): enrollment is now
  ALSO the mint gate and the mint path (§4 — A7), AND the capability
  mint point (§5 — the pin-acquisition flow returns the capability in
  the same response flow). §12's HTTP-only ruling HOLDS, stated
  explicitly (handoff requirement): TLS on the satellite is HTTP over
  TLS — a transport security layer on the SAME HTTP contract, not a
  second transport and not a parallel truth; §12's ban on OS-native
  side channels stands, and the binder-shim precedent (transport +
  consent forwarding to the HTTP API) is unaffected. **Amendment
  points landing alongside this spec:** the `type: satellite` manifest
  field (RFC-004 §12.2), the CSR + SPKI registration payload (§4),
  and the satellite registration profile MINTING THE API KEY WITH NO
  EXPIRY (§4 — R3 permits carrying none; an operator-approval detail,
  §14).
- **RFC-001 v5** (`plan/rfc_001_security_operations_v5.md` — API-key
  lifecycle): its 30-day auto-rotation DEFAULT is NOT applied to
  satellite keys (§4, review O9 — the default would kill the drain
  path); the default-for-all-keys question stays RFC-001's.
- **RFC-004 §12.2** — the provider manifest gains
  `type: server | satellite | app` (the A7 amendment; a
  `type: satellite` registration is what mints an attestation + TLS
  leaf, §4). The amendment lands in RFC-004 §12.2 / RFC-018 alongside
  this spec.
- **The loopback recognition ruling + the Android-satellite direction
  note** (`notes/android-satellite-design-direction.md` — the operator
  direction making the MG app the satellite, plus the platform facts:
  Android apps can serve HTTP on loopback and the on-device browser can
  fetch it; apps cannot register hostnames): this spec IS that note's
  elevated first question (what a satellite proves), answered — and
  re-answered after two review rounds.
- **The front-door memo + standing invariant**
  (`notes/offline-first-review/phase2/front-door-design.md` — platform
  law from the offline-first review: no MemoGarden component ever
  binds a non-loopback interface; LAN exposure exists only through the
  front door): the satellite binds loopback only; HTTPS on loopback
  does not widen LAN exposure — the leaf's IP SAN names loopback
  because that is all the satellite serves.
- **Client-platform amendment** — the recognition rule (display only
  successfully-handshaken sources), per-origin pins, persistent
  storage (IndexedDB — §11), and the CSP `connect-src` amendment
  (§11) land as a client-platform amendment alongside this spec.

## 11. Implementation notes (non-normative unless marked)

- **Satellite lifecycle — the app process (review O4).** The satellite
  runs as an Android **foreground service with type `specialUse`**
  (`dataSync` is REJECTED — its 6 h/day budget breaks an
  always-available local store). A foreground service carries a
  persistent notification per the platform's foreground-service
  rules. The freezer reality, recorded honestly: ~10 s after the app
  becomes CACHED the freezer may stop it — a frozen listener can
  ACCEPT TCP then hang the read (the round-2 review demonstrated the
  shape on Linux: connect succeeds, read never returns). The satellite
  cannot distinguish or signal its own frozen state, so the guard is
  CLIENT-side: the NORMATIVE client timeout (§7) folds the hang into
  UNREACHABLE. There is no satellite-side hang case in the taxonomy —
  the client timeout is the only hang handling.
- **Local Network Access (LNA) — v0.1's PNA guidance is DELETED**
  (review B1; verified 2026-12-28:
  `platform-facts-chrome-lna-webcrypto-2026-12-28.md`). Private
  Network Access preflight headers are dead — Chrome's guidance says
  DO NOT rely on them (`Access-Control-Request-Private-Network` /
  `Access-Control-Allow-Private-Network` were never enforced as
  blocking requirements). The governing mechanism since Chrome 142
  (stable 2025-10-28) is the **LNA permission**: a local network
  request is any request from a public website to a local IP or
  loopback, or from a local website to loopback — so BOTH platform
  origins are in scope (the tunnel origin: public → loopback; the LAN
  origin: local → loopback). The permission covers local → loopback;
  **enforcement state varies by Chrome version — code against the
  grant** (review O22's de-staled wording; no snapshot-prone
  "currently unenforced" claim). The permission name is
  **`loopback-network`** (`navigator.permissions.query({name:
  "loopback-network"})` — never query the legacy combined name
  `local-network-access`: in older Chrome versions that query crashes
  the renderer; granular-name-then-legacy-alias in try/catch is the
  documented pattern).
- **The LNA permission fires only from a foreground document — NEVER
  from a service worker** (service-worker-initiated loopback fetches
  fail as network errors unless the origin was granted previously).
  **Normative pattern — grant first, drain later:** the first
  foreground visit explains and triggers the prompt with a real
  loopback fetch (the handshake itself qualifies: an IP-literal HTTPS
  fetch to `127.0.0.1` from a secure context); background outbox
  drains REQUIRE a previously granted origin; the PWA queries the
  `loopback-network` state up front and surfaces remediation UI when
  `denied` (denial folds into UNREACHABLE in §6's model — the
  permissions query is what MAY label it); ungranted service-worker
  drains fail fast and queue for retry after a foreground grant.
  Iframes need `allow="loopback-network"` delegation.
- **CORS + Origin**: the satellite sends normal CORS headers allowing
  the instance's app origins (tunnel + LAN names) — that is all a
  cross-origin read needs under LNA (no PNA headers; a server that
  still sends them does no harm, but nothing needs them). The
  server-side Origin gate, its place in the gate order, CORS-on-errors,
  OPTIONS preflight handling, and the client fetch profile are
  NORMATIVE in §7 — this bullet is the pointer.
- **Host check** — normative in §7 (reject any Host except
  `127.0.0.1:<port>`); implement it cheaply at the listener.
- **EADDRINUSE** — surface it in the satellite app's UI (§6): only the
  app can tell a squatter from absence. Under one-satellite-per-device
  (§6), a dev satellite colliding with a prod satellite presents as
  EADDRINUSE in whichever app binds second.
- **Client storage is IndexedDB — NORMATIVE (review O15).** ALL
  satellite-adjacent client state lives in IndexedDB: pins,
  capabilities, outbox. Service workers cannot read `localStorage`, so
  any localStorage-held pin would be invisible to background drains —
  the background outbox drain (the whole point of the satellite) could
  not reach it. No localStorage-based wording remains in this document;
  eviction and persistence still apply (below).
- **Per-origin pins + persistent storage** (review C-item): tunnel and
  LAN names are different origins with separate storage (separate
  IndexedDB databases — partitioned per origin) — EACH acquires its
  own instance pin and performs its own first handshake; losing one
  origin's storage does not lose the other's. PWAs request persistent
  storage (`navigator.storage.persist()`): browser storage is
  evictable, and eviction silently discards pins — re-acquisition
  rides the verified core lane (which re-mints the capability in the
  same flow, §5), a chore, not a security event.
- **CSP (review O20):** platform PWAs' `connect-src` must include
  `https://127.0.0.1:*` — a client-platform amendment point; without
  it the handshake fetch dies in the page's CSP before any gate runs.
- **Cert lifecycle**: the TLS leaf is minted at registration approval
  (§4) and lives in the keystore entry: key generation creates an
  auto-generated self-signed placeholder certificate, replaced by the
  CA-issued leaf via `KeyStore.setKeyEntry` — the KEY is generated
  once and long-lived; the CERTIFICATE is replaceable. Leaf re-issue
  (expiry, CA churn) rides the same provider-update lane as
  re-attestation — no new key, no re-enrollment. The leaf's SANs name
  loopback only (IP SAN `127.0.0.1` — no hostname is needed or
  possible, direction-note platform facts); validity follows the
  internal CA's practice (the core's leaf ≈5 y precedent); subject and
  issuer stay non-identifying (§4 CA policy). TLS 1.2/1.3 only
  (Android 15 disallows TLS 1.0/1.1 for apps targeting API 35).
- **WebCrypto availability** (PWA side): the handshake needs only
  Ed25519 VERIFY (`importKey` raw + `verify`) — shipped enabled by
  default in Chrome 137 (desktop + Android, May 2025), long stable;
  `crypto.subtle` is secure-context-only (both platform origins are
  https).
- The data API after recognition (what the satellite serves,
  staleness, outbox acceptance, route-level authorization) is the
  satellite design pass's remaining scope — this spec deliberately
  stops at the ACCESS GATE (§5).

## 12. Test vectors (appendix — LOCK the canonical strings)

Generated + machine-verified 2026-12-28 by the throwaway script
`/tmp/sat-vectors-v03/generate_vectors.py` (library: `cryptography`
51.0.1, strict Ed25519 verification; the round-1 artifacts under
`/tmp/sat-vectors/` are untouched). The seeds are PUBLISHED — the
signing side is reproducible from them (review D1); the `instance_id`
is SYNTHETIC (review D3 — no real instance's id appears in this
document); the keys are throwaway and attest nothing. Canonical
strings v0.3 lock these exact byte sequences: implementations must
reproduce them exactly (verification) and can reproduce the signatures
from the seeds (generation). The script machine-checked, in one run:
the positive flows (mint v2 self-sig, CSR self-sig + SPKI binding,
attestation, proof, capability, full document end-to-end in §7's
ordered steps behind the wire gate, the A8 degraded flow, lapsed
capability accepted, ext non-critical policy accepted) and EVERY
negative at its expected step — including the round-2 additions (the
rogue-anchor self-consistent document, attested-but-wrong-instance_id,
wrong proto/role, malformed timestamp/port, the ext policy pair, the
gate-order/host/origin wire gates, the CSR negatives, the mint-side
small-order rejection, and the capability vectors). The attestation
and proof strings + signatures are UNCHANGED from v0.2 — the script
asserts the byte-match (printed line below).

### Published seeds (including the two NEW v0.3 seeds)

```
=== generator ===
script: /tmp/sat-vectors-v03/generate_vectors.py
library: cryptography 51.0.1
ed25519 note (O13): mainstream verifiers accept small-order keys with forged
  signatures, so PWA-side strict point validation is best-effort and the
  normative closure is the MINT: core-side validation rejects small-order /
  non-canonical pubkeys (ed25519_mint_reject: decode + [8]P == identity),
  machine-checked below; the tampered-signature negative still fails under
  any rule set. The [l]P == identity self-check validates the group
  arithmetic used by the small-order test.
generated: 2026-12-28
unchanged-string assertion: attestation/proof strings + signatures byte-match v0.2 = True

=== published seeds (throwaway; the signing side is reproducible from these) ===
instance_seed_hex = 78fb7961d3f702c4707ab0565c4cf34ffa35e509d3879a5df7678dbd02666433
app_seed_hex      = 5ef2c4be3ad2451c1ab5e54fdd88074ec8bc696a2c66044cc492df437f49d0d6
impostor_seed_hex = 52465b4d094d63432989cdfecb420ddec67c202cc122fc3e703ff82d60f47c2e   (negative-vector key only; not a protocol participant)
rogue_seed_hex    = eb01d7af26301129aa3f180356b597b95d34f0d250bd38079fdfe4301fc5de5b   (NEW v0.3; rogue-instance key for the rogue-anchor vector; negative vector only)
tls_seed_hex      = 75439990f79064b34b0f22481728690f1c13cac3200bf826ba885e009d0730d4   (NEW v0.3; seeds the P-256 TLS keypair)
nonce_a_hex (client, single-use) = d782f50dba7795488d1c646bcd906c9016a28b0bd7b2a88d   (48 hex chars = 24 bytes entropy; grammar 32-128 lowercase hex)
nonce_b_hex (stale/recorded)     = b1d329b3b190c60c7bd517d95d2865cc5e11d5fc99c05bc6   (negative vector only)
```

### Keys and scalars

```
=== keys ===
instance_id          = c80a7982-8a94-479d-ae7f-4d11c188a898   (synthetic UUID4, derived from instance_seed_hex; NOT a real instance)
instance_pubkey_b64  = tURmL1sGbqGQN9LBC9Iq8q45q4lrKTSchSt1AfGrT34=   (44 chars, raw 32-byte Ed25519)
instance_key_id      = 7be65783475b3819   (first 16 hex of sha256(raw pubkey))
app_pubkey_b64       = QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAU=
app_key_id           = 001115f622565cc8
impostor_pubkey_b64  = qoGMDthgiqHsfjZsHRvBy4nxN45uDdP5y8mfYFzgaqU=   (negative vector only)
rogue_pubkey_b64     = mYXcNBZAm+daCAVHyBdi1xOsIly5udePrUygHWsxNm8=   (NEW v0.3; rogue-anchor negative vector only)
tls_spki_hash_hex    = 7759729213f4924bfb46a69e414e45633c13ec8a951e6761a6885591d3d1def4   (lowercase hex sha256 of the DER SubjectPublicKeyInfo of the P-256 TLS key; scalar = int(sha256(tls_seed_hex), big-endian) mod n, n = the SECP256R1 order -- rejection-free reduction, stated exactly per the brief)

=== scalars ===
port             = 7401   (provisional default; the satellite signs its OWN bound socket's port)
issued_at        = 2026-12-28T00:00:00Z
expires_at       = 2027-03-28T00:00:00Z
ext_hash         = 44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a   (lowercase hex sha256 of the ext STRING value bytes; ext = "{}" = the 2-byte string, NOT its JSON-escaped transport form)
attestation_hash = e7d19de0723bbcf7e880927bd9f0beae9487a8975d49b75a4e98bd2b0d228efe   (lowercase hex sha256 of the attestation canonical string below)
participant      = billy   (platform app slug)
scopes           = read,outbox   (comma-separated ordered vocabulary: read = cached reads, outbox = enqueue writes)
```

### Canonical strings and signatures

```
=== canonical strings (exact ASCII; the vectors lock them) ===
mint_string        = mg-satellite-mint-v2:c80a7982-8a94-479d-ae7f-4d11c188a898:QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAU=:7759729213f4924bfb46a69e414e45633c13ec8a951e6761a6885591d3d1def4:44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a
attestation_string = mg-satellite-attestation-v2:c80a7982-8a94-479d-ae7f-4d11c188a898:satellite:QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAU=:2026-12-28T00:00:00Z:2027-03-28T00:00:00Z:44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a
proof_string       = mg-satellite-proof-v2:d782f50dba7795488d1c646bcd906c9016a28b0bd7b2a88d:c80a7982-8a94-479d-ae7f-4d11c188a898:7401:e7d19de0723bbcf7e880927bd9f0beae9487a8975d49b75a4e98bd2b0d228efe:44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a
capability_string  = mg-satellite-capability-v1:c80a7982-8a94-479d-ae7f-4d11c188a898:billy:read,outbox:2026-12-28T00:00:00Z:2027-03-28T00:00:00Z:44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a

=== signatures (64-byte Ed25519, standard base64 with padding = 88 chars) ===
mint_sig_b64        = CaIieqD3//VbINGrt9OtEMA0aVqZkrrLM7RzxGUsWoewxNODdiI677XzldkQSAVIgxFmmYxLeP9dA3Y+plAiCA==
attestation_sig_b64 = Yra+SfatkTzl4DL33UtBahYYPnslZgHJrKvhQik4EIGT+6cgGZdTVuLque+ckL4Mj6hUL+QUR+np1oIs3IvEBQ==
proof_sig_b64       = kq18C+VlAyPHlW87WKIj6HV4Kc/H0+wporHmkEaEZaiu13xkOP9/44nAJdAvG3x8IWw1GdJSteAfy3yuw/TQAA==
capability_sig_b64  = eVXFu8Rla/+OFLNUmD3qq7/SHOBmilyVo70cVj1ZOaOopBBhfQ8hqIKupsQT/a4QPcgoz+K9UoAke83XVIQDCQ==
```

### Request and authorization header (vector-filled)

```
=== request URL + authorization header (vector-filled) ===
https://127.0.0.1:7401/mg-satellite/identity?nonce=d782f50dba7795488d1c646bcd906c9016a28b0bd7b2a88d&key_id=7be65783475b3819
Authorization: MG-Satellite {"proto":"mg-satellite-capability-1","instance_id":"c80a7982-8a94-479d-ae7f-4d11c188a898","participant":"billy","scopes":"read,outbox","issued_at":"2026-12-28T00:00:00Z","expires_at":"2027-03-28T00:00:00Z","ext":"{}","instance_pubkey":"tURmL1sGbqGQN9LBC9Iq8q45q4lrKTSchSt1AfGrT34=","sig":"eVXFu8Rla/+OFLNUmD3qq7/SHOBmilyVo70cVj1ZOaOopBBhfQ8hqIKupsQT/a4QPcgoz+K9UoAke83XVIQDCQ=="}
```

### Machine verification (the script's checks, verbatim)

```
=== verification checks (one PASS/FAIL line per check; PASS = the check's requirement satisfied) ===
PASS  pos/mint-selfsig        mint v2 self-signature verifies under the app pubkey (carries tls_spki_hash + ext_hash)  [A7 verify-before-sign; O2/O5 mint-string bump]
PASS  pos/csr-selfsig         TLS CSR self-signature verifies and its SPKI hash equals the mint string's tls_spki_hash  [O2: the identity key vouches for the TLS key; possession proved by the CSR]
PASS  pos/attestation-sig     attestation signature verifies under the pinned instance pubkey (strict; string UNCHANGED from v0.2)  [step 3 material]
PASS  pos/proof-sig           proof signature verifies under the attested app pubkey (strict; string UNCHANGED from v0.2)  [step 5 material]
PASS  pos/capability-sig      capability signature verifies under the instance pubkey  [O1: offline verification at the satellite]
PASS  pos/document-end-to-end  wire gate Host/Origin/key_id/nonce -> 200; full document re-verifies in v0.3 section 7 order -> recognized (steps 1-5 passed)  [steps 1-5 passed, expiry not lapsed]
PASS  pos/degraded-flow       expired-but-signed attestation -> degraded (steps 1-5 passed)  [A8: recognition never fails on expiry alone]
PASS  pos/capability-valid    capability authorizes the outbox route -> authorized (capability checks passed; participant billy stamped)  [O1: valid capability accepted; scopes checked per route]
PASS  pos/capability-lapsed   lapsed-but-signed capability -> degraded (capability checks passed)  [O1: expiry is a hygiene hint, never a lockout (A8-consistent)]
PASS  pos/ext-noncritical     non-empty ext with an unknown NON-critical key -> recognized (steps 1-5 passed; ext = {"future_field":"v1"} accepted + ignored)  [O5 policy: unknown keys carry no weight; the ext_hash still binds the transcript]
PASS  pos/mint-key-hygiene    app/instance/rogue pubkeys pass the mint-side pubkey check (canonical, on-curve, prime-order)  [O13 mint hygiene sanity: the check accepts real keys]
PASS  neg/rogue-anchor        document REJECTED at step 2 (anchor mismatch: attestation.instance_pubkey != pinned instance pubkey)  [O14 central attack: fully self-consistent rogue document -- a third instance key signs the attestation and the anchor field names that key; naive self-anchored verification WOULD accept it (machine-demonstrated), the correct verifier checks the PINNED key]
PASS  neg/wrong-instance-id   document REJECTED at step 4 (instance_id does not equal the pinned instance's id)  [O14: validly attested but wrong instance_id -- anchor + signatures valid; only the pinned-id comparison catches it]
PASS  neg/wrong-proto         document REJECTED at step 1 (proto mismatch)  [O14: stale proto mg-satellite-2 fails the grammar gate]
PASS  neg/wrong-role          document REJECTED at step 1 (role mismatch)  [O14: role != satellite fails the grammar gate]
PASS  neg/malformed-timestamp  document REJECTED at step 1 (timestamps not in the exact YYYY-MM-DDTHH:MM:SSZ form)  [O14: timestamps not in the exact YYYY-MM-DDTHH:MM:SSZ form fail the grammar gate]
PASS  neg/malformed-port      document REJECTED at step 1 (proof.port is not a valid decimal port string (1-65535, no leading zero))  [O14: leading-zero port fails the decimal port grammar (1-65535, no leading zero)]
PASS  neg/ext-critical        document REJECTED at step 1 (ext declares critical key 'future_field' the verifier does not understand)  [O5 policy: ext lists 'future_field' under critical and a v1 verifier understands no keys -> REJECT (re-signed, so only the policy decides)]
PASS  neg/wrong-nonce         document REJECTED at step 5 (proof signature invalid (wrong nonce / wrong key / tampered transcript))  [proof signed over the stale nonce_b; the client's nonce governs; the echo stays nonce_b and is never trusted]
PASS  neg/tampered-field      document REJECTED at step 3 (attestation signature invalid over the rebuilt string)  [grammar-valid but unsigned instance_id substitution dies at the attestation signature]
PASS  neg/tampered-sig        document REJECTED at step 3 (attestation signature invalid over the rebuilt string)  [byte-flipped attestation.sig rejected by strict verification under any rule set]
PASS  neg/wrong-key           document REJECTED at step 5 (proof signature invalid (wrong nonce / wrong key / tampered transcript))  [proof by an unattested key fails proof-of-possession (step 5 verifies against the attested app pubkey)]
PASS  neg/missing-proof       document REJECTED at step 1 (proof object missing (recognition requires a live proof; the nonce-less mode is deleted))  [a document without a live proof is never recognition-grade (nonce-less mode deleted)]
PASS  neg/lenient-base64      document REJECTED at step 1 (app_pubkey fails the strict base64 check)  [non-canonical trailing bits: lenient decode yields the same 32 bytes, strict decode->re-encode->compare rejects]
PASS  neg/relay-port          document REJECTED at step 4 (proof.port does not equal the dialled port (relay indicator))  [blind-pipe relay of a genuine satellite on another port: signatures valid, but the proof names its OWN socket and the dialled-port comparison closes the relay (port-in-proof)]
PASS  neg/uppercase-nonce     wire gate returned 400 at the nonce gate (expected 400 at the nonce gate)  [uppercase hex REJECTED at the wire gate, never normalized]
PASS  neg/wrong-key-id        wire gate returned 404 at the key_id gate (expected 404 at the key_id gate)  [well-formed 16-hex that is not the instance key_id -> 404, indistinguishable from an unknown path]
PASS  neg/gate-order          wire gate returned 404 at the key_id gate (expected 404 at the key_id gate)  [O8: uppercase nonce + wrong key_id -> 404 at the key_id gate, NOT the nonce 400 (a 400 must never precede the key_id 404)]
PASS  neg/wrong-host          wire gate returned 404 at the host gate (expected 404 at the host gate)  [O8: wrong Host rejected first (DNS-rebinding closure), before any identity material]
PASS  neg/wrong-origin        wire gate returned 404 at the origin gate (expected 404 at the origin gate)  [O8/C8: non-allowlisted Origin rejected server-side, before the key_id gate (CORS is not access control)]
PASS  neg/mint-wrong-key      mint self-sig by a third key is rejected under the app pubkey  [verify-before-sign must fail closed]
PASS  neg/csr-wrong-key       impostor CSR is well-formed (self-sig valid: True) but its SPKI hash does not match the mint string's tls_spki_hash -> rejected at registration  [O2: core ignores/rejects a TLS key the mint string does not vouch for]
PASS  neg/csr-badsig          byte flipped inside the tbsCertificate: the core-side self-signature check (verify tbs + sig under the CSR's own public key) fails -> rejected at registration  [O14: CSR self-sig negative]
PASS  neg/mint-small-order    identity element encoding 0100..00 -> mint REJECTED (small-order point ([8]P == identity))  [O13: small-order pubkeys are rejected AT MINT (core-side normative) -- construct: the neutral element's encoding]
PASS  neg/capability-wrong-scope  capability REJECTED at step 4 (route scope 'outbox' not granted (scopes = read))  [O1: capability carrying scopes 'read' only is rejected for the outbox route (scope check)]
PASS  neg/capability-wrong-key  capability REJECTED at step 3 (capability signature invalid over the rebuilt string)  [O1: capability signed by a non-instance key fails the satellite-side signature check]

OVERALL: ALL CHECKS PASS
```

### Negative vectors (each a must-REJECT case; values exact)

| Vector | Exact value | Expected outcome (machine-observed) |
|---|---|---|
| rogue anchor (self-consistent) | `attestation.instance_pubkey` = `mYXcNBZAm+daCAVHyBdi1xOsIly5udePrUygHWsxNm8=`, `attestation.sig` = `kvEIFGYn2ssJcCgdE+TcuuKzqkTkQY7t9YWcijCjjW03xWr+FYf89krNSplT0etQBkZBIo74PgiVOUjHMLEqCw==` (a third instance key signs the UNCHANGED attestation string and the anchor field names that key; the rest of the document is the genuine one) | REJECTED at step 2 — the anchor is the PINNED key; naive self-anchored verification WOULD accept this document (machine-demonstrated) — the MITM this spec exists to stop |
| attested-but-wrong-instance_id | `instance_id` = `6ae2e755-806c-4908-a953-f6316210c562` with the attestation + proof re-signed over it | REJECTED at step 4 — anchor + signatures valid; only the pinned-id comparison catches it |
| wrong proto | `proto` = `mg-satellite-2` (stale v0.2 proto) | REJECTED at step 1 |
| wrong role | `role` = `server` | REJECTED at step 1 |
| malformed timestamp | `attestation.issued_at` = `2026-12-28 00:00:00Z` (space, not T) | REJECTED at step 1 |
| malformed port | `proof.port` = `07401` (leading zero) | REJECTED at step 1 |
| ext, unknown NON-critical key | `attestation.ext` = `proof.ext` = `{"future_field":"v1"}` (in the document JSON-escaped: `"ext": "{\"future_field\":\"v1\"}"`); re-signed | ACCEPTED + ignored (recognized) — unknown keys carry no weight; the ext_hash still binds the transcript |
| ext, unknown CRITICAL key | `attestation.ext` = `proof.ext` = `{"critical":["future_field"],"future_field":"v1"}`; re-signed | REJECTED at step 1 — critical key the verifier does not understand |
| wrong nonce | `proof.sig` = `EPX3W/Q4pbaq7m9SFD2M+/osJXTgvodV0QlJD725K0PenZSB3y3N1ukN7sj6HieIZehFHHhx3De6wxIZEnruDg==` (signed over `nonce_b_hex`; the echo stays `nonce_b`) | REJECTED at step 5 — the client's nonce governs; the echo is never trusted |
| tampered field | document identical except `instance_id` = `8b573825-1fae-4e28-9031-96171ab90731` | REJECTED at step 3 — grammar-valid, but the attestation no longer covers it |
| tampered signature | `attestation.sig` = `Yra+SfatkTzl4DL33UtBahYYPnslZgHJrKvhQik4EIGT+6cgGZdTVuLque+ckL4Mj6hUL+QUR+np1oIs3IvEBA==` (last byte ^ 0x01) | REJECTED at step 3 — strict verification rejects under any rule set |
| wrong key | `proof.sig` = `WmY7VsZgUXFcNF1tW+yLu0eH637TDABFTl2hgG5MN4tAsGeNDjW2MDBg94gDnGGTF14B8aA2z6JHbbf567ayDw==` (impostor key `qoGMDthgiqHsfjZsHRvBy4nxN45uDdP5y8mfYFzgaqU=`) | REJECTED at step 5 — proof-of-possession failure against the attested app pubkey |
| missing proof | document identical except the `proof` object removed | REJECTED at step 1 — the nonce-less mode is deleted; recognition requires a live proof |
| lenient base64 | `app_pubkey` = `QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAV=` (lenient decode = same 32 bytes; re-encode differs) | REJECTED at step 1 — strict decode → re-encode → compare |
| relay port | `proof.port` = `9999` with a proof re-signed over it (a GENUINE satellite on another socket); dialled port = 7401 | REJECTED at step 4 — signatures valid; the dialled-port comparison closes the relay |
| uppercase nonce | `nonce` param = `D782F50DBA7795488D1C646BCD906C9016A28B0BD7B2A88D` | wire gate: HTTP 400 at the nonce gate — uppercase hex REJECTED, no normalization |
| wrong key_id | `key_id` param = `001115f622565cc8` (well-formed 16-hex, but not the instance key_id) | wire gate: HTTP 404 at the key_id gate — indistinguishable from an unknown path |
| gate order | `nonce` param = `D782F50DBA7795488D1C646BCD906C9016A28B0BD7B2A88D` AND `key_id` param = `001115f622565cc8` | wire gate: HTTP 404 at the key_id gate — the nonce 400 never precedes it (O8) |
| wrong Host | `Host` = `attacker.example:7401` | wire gate: 404 at the host gate — first in the order (DNS-rebinding closure) |
| wrong Origin | `Origin` = `https://attacker.example` | wire gate: 404 at the origin gate — server-side, before the key_id gate |
| mint by wrong key | `mint_sig_b64` = `5MHSgxAX24DDMDviynL79emIGxK+FdDKmx2l6qeRaacxxvSPhZqLMi9mDhXR6Zpx80usT5Yj8nzriP8I0TFGCA==` (impostor key signs the mint v2 string) | rejected at registration — verify-before-sign fails closed |
| CSR, wrong key | impostor CSR SPKI hash = `f03ecaca980842e26490fe63e223b58d4df2d56c789d400650c30a168b16f6b7` ≠ the mint string's `tls_spki_hash` `7759729213f4924bfb46a69e414e45633c13ec8a951e6761a6885591d3d1def4` (well-formed CSR, wrong key) | rejected at registration — the mint string does not vouch for that TLS key (O2) |
| CSR, broken self-sig | `tbs_certrequest_bytes` with one byte flipped inside the signed region | rejected at registration — the core-side self-signature check fails (O14) |
| small-order pubkey at mint | pubkey encoding = `0100000000000000000000000000000000000000000000000000000000000000` (32 bytes: the neutral element; `[8]P == identity`) | REJECTED AT MINT — core-side hygiene, normative (O13) |
| capability, wrong scope | `scopes` = `read` (capability string `mg-satellite-capability-v1:c80a7982-8a94-479d-ae7f-4d11c188a898:billy:read:2026-12-28T00:00:00Z:2027-03-28T00:00:00Z:44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a` — signature valid) | REJECTED at capability step 4 — the outbox route is not granted (O1 scope check) |
| capability, wrong key | `capability.sig` = `Yb9S36eNusABSo4TweykMyC8FQUPXxGEoEwzuOXdgK/Mz/TnwxaX0UqsTdi72QicouuY+lMMG+jxAshw8xPPCw==` (impostor key `qoGMDthgiqHsfjZsHRvBy4nxN45uDdP5y8mfYFzgaqU=`) | REJECTED at capability step 3 — fails under the held instance pubkey |

### Documents (§7's and §5's shapes, filled with these exact vector values)

```
=== identity document (v0.3 shape; exactly what the endpoint serves on 200) ===
```

```json
{"proto": "mg-satellite-3",
 "instance_id": "c80a7982-8a94-479d-ae7f-4d11c188a898",
 "role": "satellite",
 "app_pubkey": "QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAU=",
 "key_id": "001115f622565cc8",
 "attestation": {"instance_pubkey": "tURmL1sGbqGQN9LBC9Iq8q45q4lrKTSchSt1AfGrT34=",
                 "sig": "Yra+SfatkTzl4DL33UtBahYYPnslZgHJrKvhQik4EIGT+6cgGZdTVuLque+ckL4Mj6hUL+QUR+np1oIs3IvEBQ==",
                 "issued_at": "2026-12-28T00:00:00Z", "expires_at": "2027-03-28T00:00:00Z",
                 "ext": "{}"},
 "proof": {"port": "7401", "nonce": "d782f50dba7795488d1c646bcd906c9016a28b0bd7b2a88d",
           "sig": "kq18C+VlAyPHlW87WKIj6HV4Kc/H0+wporHmkEaEZaiu13xkOP9/44nAJdAvG3x8IWw1GdJSteAfy3yuw/TQAA==",
           "ext": "{}"}}
```

```
=== capability document (v0.3 shape; exactly what the Authorization header carries) ===
```

```json
{"proto": "mg-satellite-capability-1",
 "instance_id": "c80a7982-8a94-479d-ae7f-4d11c188a898",
 "participant": "billy",
 "scopes": "read,outbox",
 "issued_at": "2026-12-28T00:00:00Z", "expires_at": "2027-03-28T00:00:00Z",
 "ext": "{}",
 "instance_pubkey": "tURmL1sGbqGQN9LBC9Iq8q45q4lrKTSchSt1AfGrT34=",
 "sig": "eVXFu8Rla/+OFLNUmD3qq7/SHOBmilyVo70cVj1ZOaOopBBhfQ8hqIKupsQT/a4QPcgoz+K9UoAke83XVIQDCQ=="}
```

## 13. Platform risks (non-normative)

Recorded per the round-2 review's platform-risk section — facts and
watch items, not normative requirements:

- **Android 17 loopback**: Vivo's developer notes from the beta period
  say both apps must declare `USE_LOOPBACK_INTERFACE`; Google's current
  page blocks only cross-profile traffic — unresolved for targetSdk 37.
  TEST before raising targetSdk (a Phase-0 / handoff item).
- **Android 17 LAN**: targeting SDK 37 adds a runtime permission for
  LAN drain.
- **Singapore sideload developer verification** (began 2025-09-30:
  participating stores; free hobbyist tier ≈20 devices; ADB installs
  remain) — watch item for the sideload-only platform (RFC-018 §12).
- **The Phase-0 phone test gates RATIFICATION** (not drafting — this
  spec is final-for-ratification pending it): a one-day test on a real
  phone covering (a) Chrome accepting the user-CA leaf on
  `127.0.0.1`, (b) KeyStore-backed TLS serving, (c) a service-worker
  fetch after a foreground grant, (d) frozen vs killed listener
  behavior — "those four decide whether the A2 ruling survives."
  The §4 nameConstraint-enforcement check (Chrome on Android honoring
  the CA's nameConstraints) rides the same phone session. → handoff
  Phase 0. **EXECUTED 2026-12-28** (results:
  `notes/offline-first-review/phase2/phase0-spike/results.md`): (a),
  (b), (c), (d) PASS — the A2 ruling survives; the nameConstraints
  check RESOLVED NEGATIVE (Chrome on Android does not enforce user-CA
  name constraints; §4 reworded, NC demoted to non-browser
  defense-in-depth).

## 14. Open questions

1. **Rotation certificate** — the old instance key signs the new one,
   carried by the satellite, so offline PWAs could follow an
   instance-key rotation without the verified core lane; §7's re-pin
   rule currently leaves a rotated-while-offline satellite
   unrecognized until BOTH re-pin and re-attest complete. Design-pass
   question (raised by the round-1 review's re-pin finding; carried
   forward).
2. **Per-app scoping** — whether attestations ever need per-app
   scoping (v1: one satellite per device, role only; the `ext` slot
   leaves room without a format bump; the capability (§5) already
   carries per-app access).
3. **Android key attestation as optional hardening at registration**
   (recorded as a considered option, round-1 review B3): hardware key
   attestation works sideloaded (no Play dependency — it is a pure
   platform/KeyMint feature), verifies OFFLINE against pinned Google
   roots plus a cacheable revocation list, and binds the package name
   + signing-cert digest. NOT required in v1 — the attestation chain
   to the pinned instance key is the trust anchor. If adopted: gate
   enrollment on `attestationSecurityLevel ∈ {TrustedEnvironment,
   StrongBox}` (StrongBox = P-256 only, §3) and `attestationApplicationId`
   matching.
4. `provisional(2026-12-28):` default port 7401 + the
   port-persistence/discovery rules (§6) — and, new (review O18):
   whether the satellite may AUTO-FALLBACK within 7401–7409 when 7401
   is taken (v1 pins one port + EADDRINUSE surfacing; auto-fallback
   trades determinism for resilience and is undecided).
5. **Clock-skew policy for the degraded indicator's display** — expiry
   no longer gates recognition (A8), so skew now affects only when
   DEGRADED starts showing.
6. `provisional(2026-12-28):` attestation lifetime default (90 d) +
   re-attestation cadence (≤30 d remaining) — hygiene tuning now that
   expiry is a hint. Plus, new (review O4/O17): the client timeout
   default (5 s) — tune against the Phase-0 frozen-listener data.
7. **Desktop satellites** (Electron shell serving the same protocol) —
   future; the recognition rule is universal but nothing
   desktop-specific is designed here.
8. **Native-client profile (review O6)** — v1 excludes native apps
   (non-goals, §1); whether a native client class is ever designed
   (Origin story, CA trust via `network-security-config`, capability
   custody outside a browser) is a future design pass.
9. `provisional(2026-12-28):` capability lifetime default (7 d, §5) +
   the DEGRADED-STALE display threshold — hygiene tuning; whether
   re-mint-on-core-contact suffices for long-offline PWAs (the
   lapsed-accepted semantics say yes; observe in practice).
10. **Operator approval — the no-expiry satellite API-key profile**
    (review O9): §4 mints satellite API keys with no expiry (the
    RFC-018 registration profile); this is an RFC-018 amendment point
    requiring operator sign-off, and the question of whether the
    no-expiry profile extends beyond satellites belongs to RFC-001's
    lifecycle, not this spec.

## Change log

Two rounds. Round-1 rows carry forward VERBATIM from v0.2's change log
(they dispositioned `notes/satellite-handshake-review-fable-2026-12-28.md`).
Round-2 rows are keyed to the Opus review
(`notes/satellite-handshake-review-opus-2026-12-28.md`, verbatim) with
dispositions per the v0.3 authoring brief
(`notes/offline-first-review/phase2/satellite-spec-v03-authoring-brief.md`).

**Renumbering note (v0.3):** the capability section inserts at §5 —
Discovery 5→6, handshake 6→7, freshness 7→8, threat model 8→9,
relationship 9→10, implementation notes 10→11, test vectors 11→12,
open questions 12→14; Platform risks is NEW at §13.

### Change log from v0.1 (round-1 review triage; carried forward verbatim)

One row per review finding
(`notes/satellite-handshake-review-fable-2026-12-28.md`; dispositions
per the operator AUQ rulings + triage of 2026-12-28).

| # | Review finding | Disposition | Landed in |
|---|---|---|---|
| A1 | §7/§8 contradiction — §8 claims defence against the hostile port-binder while §7 dismisses relay as out-of-model device compromise (the same adversary) | ACCEPTED — the hostile-app relay and the squatter ARE in-model; resolved by the A2 channel binding + the port-in-proof; threat model re-scoped | §7, §8 |
| A2 | Bind the data channel to the handshake (reviewer options: session AEAD / HPKE / loopback TLS / port-in-proof) | OPERATOR RULING — loopback TLS via the internal CA: EC P-256 TLS key in AndroidKeyStore, leaf with IP SAN 127.0.0.1 issued at registration, browser enforces the channel end-to-end (a relay = blind ciphertext pipe; a squatter = TLS failure); port-in-proof lands REGARDLESS as belt; session-key and HPKE options declined for v1; tradeoff recorded honestly — tunnel-only devices without the internal CA get NO satellite (local posture, never a dead end); also disposes the review's "define connection or delete the claim" item (recognition points replace the per-connection claim) | §3, §4, §6, §7, §8 |
| A5 | Authenticate the client — the CORS allowlist is not access control | DEFERRED BY RULING — consent at enrollment (RFC-018) is the v1 access story; user-created/customised apps accepted "wild west"; handshake stays ONE-WAY; the honest Origin/CORS note kept; no client-auth transcript slot beyond the generic signed ext hash; client auth to be designed later with the identity layer (RFC-018 §13) | §1, §8, §10 |
| A7 | Gate who may mint a role=satellite attestation (CSR-style possession proof + operator-consented scope + core-side audit) | OPERATOR RULING — REUSE REGISTRATION, no new verb: manifest `type: satellite` (RFC-004 §12.2 / RFC-018 amendment); payload carries pubkey + Ed25519 self-sig over the mint string (single-shot possession proof); core verifies the self-sig BEFORE signing; the RFC-018 R1 review flow is the consent gate; approval mints BOTH the attestation AND the TLS leaf; audit = the provider row (attestation ID + device label); re-attestation rides the provider-update path; rotation = new registration | §4, §9 |
| A8 | Drop hard expiry for same-device recognition | OPERATOR RULING — expiry DEMOTED to hygiene hint: `expires_at` stays in the attestation string (compat + hygiene signal), a lapsed attestation = DEGRADED indicator, recognition NEVER fails on expiry alone; recognition survives indefinite offline (v0.1's long-offline trap gone); real revocation = the core refusing the outbox drain (API-key revocation); clock-skew question narrowed to the degraded indicator's display | §4, §6, §12 |
| B1 | PNA guidance stale — Chrome shipped Local Network Access | ACCEPTED — PNA guidance deleted (dead; Chrome's guidance says DO NOT rely on the preflight headers); LNA `loopback-network` permission mechanics encoded; "grant first, drain later" normative (foreground-document-only prompt; SW drains need a prior grant; denial = new failure state with remediation UI); LAN→loopback unenforced today but coded against the grant | §6, §10 |
| B2 | AndroidKeyStore claims stale (API levels, StrongBox, Curve25519 backing) | ACCEPTED — Ed25519 framework support = API 35+ (Android 15); TEE-mandated only on KeyMint 2.0+ hardware, verify via attestation never assume; NEVER StrongBox for Curve25519 (KeyMint spec prohibition — StrongBox = P-256 only); v0.1's "StrongBox/TEE where available" corrected; TLS key = EC P-256 in a separate non-exportable keystore entry; device requirement stated honestly (target = Android 15; older = future work, out of scope v1) | §3 |
| B3 | Hardware key attestation ≠ Play Integrity (works sideloaded) | ACCEPTED — recorded as a considered option: works sideloaded (no Play dependency), verifies offline against pinned Google roots + cacheable revocation list, binds package name + signing-cert digest; optional hardening at registration, not required v1 | §12 |
| C1 | Nonce-less mode contradicts the wire rules; no consumer | ACCEPTED — nonce-less serving mode DELETED; missing/malformed nonce → 400 | §6 |
| C2 | Fingerprinting surface (durable identifier to unauthenticated callers) | ACCEPTED — the request MUST carry the pinned instance `key_id`; mismatch/malformed → 404, indistinguishable from absence; only enrolled callers can elicit the document | §6, §8 |
| C3 | Sign a transcript, not just the nonce; bound the nonce grammar; reject uppercase | ACCEPTED — proof v2 covers nonce + instance_id + port + attestation hash + ext hash; nonce = 32–128 lowercase hex, uppercase REJECTED (no normalization); canonical strings regenerated (mint stays v1, attestation/proof bump to v2, document `proto` → `mg-satellite-2`); signing-oracle bound stated | §3, §6, §11 |
| C4 | Remove requirements a PWA cannot implement | ACCEPTED — duplicate-key-failure dropped (JSON.parse keeps the last; rebuild-from-fields makes duplicates harmless); strict base64 = decode → re-encode → compare | §6 |
| C5 | Pin field grammars BEFORE rebuild rules | ACCEPTED — canonical lowercase UUID 8-4-4-4-12; timestamps exactly `YYYY-MM-DDTHH:MM:SSZ`; base64 = standard alphabet with padding (44-char pubkeys, 88-char sigs); port = decimal string; grammars are wire rules checked before any rebuild | §3, §6 |
| C6 | Make signed content extensible (unknown fields are unsigned) | ACCEPTED — `ext` object (per signed object) + `ext_hash` inside every signed string; `{}` in v1 documents; unknown unsigned fields carry no weight; future fields no longer force a format bump | §3, §6 |
| C7 | Specify Ed25519 verification strictness | ACCEPTED — RFC 8032 strict normative (canonical S, reject non-canonical/small-order points); ZIP-215 divergence noted; implementations MUST state their rule; the vectors pin the accepted set | §6, §11 |
| C8 | Make the Host check and server-side Origin rejection normative | ACCEPTED — Host MUST be `127.0.0.1:<port>` else reject; server-side Origin rejection normative (CORS only withholds responses — simple requests still execute); data-API writes MUST require a non-simple content type or custom header (blind simple-request writes die in preflight) | §6, §10 |
| C9 | Never let satellite-side evidence prompt a re-pin (phishing lever) | ACCEPTED — anchor mismatch surfaces ONLY as "satellite unrecognized"; re-pin flows start ONLY from the verified core lane; rotation certificate = §12 open question | §6, §12 |
| C10 | Give failures a taxonomy | ACCEPTED — closed port / not-a-satellite / wrong instance / degraded / bad signature / changed key at a known port; ALARM only for bad-signature-under-the-right-instance and changed-key-at-a-known-port; everything else = absent/degraded status, no alarm | §6 |
| C11 | Tighten discovery; per-origin pins; persistent storage | ACCEPTED — closed-port distinguished from failed-verification; handoff port travels in the URL FRAGMENT (never the query — no server, history, or Referer reach); EADDRINUSE surfaced in the satellite app's UI; tunnel/LAN = separate origins, each with its own pin; PWAs request persistent storage | §5, §10 |
| D1 | Publish the throwaway seeds (Ed25519 is deterministic) | DONE — seeds published in §11; the signing side is reproducible | §11 |
| D2 | Add negative vectors | DONE — wrong nonce / tampered field / tampered sig / wrong key / missing proof / lenient base64 / uppercase nonce (+ relay-port, wire-gate 400/404, degraded flow), machine-verified at the expected step | §11 |
| D3 | Replace the live dev instance_id with a synthetic one | DONE — synthetic UUID4 `c80a7982-8a94-479d-ae7f-4d11c188a898`; the live dev id appears nowhere in this document | §11 |
| D4 | Fix the dangling "Cache-Control: no-store above" reference | FIXED — the response-header requirement stated explicitly in the wire rules (`Cache-Control: no-store` on every 200) | §6 |

Kept as-is (reviewer-endorsed): the key chain (pin → core-signed
attestation → proof of possession), rebuild-not-split
canonicalisation, never trusting `proof.nonce` (echo only), versioned
domain-separation prefixes with NO negotiation, `key_id` decorative in
the DOCUMENT (the REQUEST key_id gate is new — C2), and "absence is
never a dead end".

Round-1 row notes on v0.3 wording: the A2/A5/A7/A8 rows describe
rulings as made in v0.2 and stay verbatim; where v0.3 later TOUCHES a
ruled area, the round-2 row below records the delta (A5 → O1; A8 → O9
scoping; C10's taxonomy → O3/O12). The landed-in columns reference
v0.2's numbering; v0.3's mapping is in the renumbering note above.

### Change log from v0.2 (round-2 review triage — Opus)

One row per round-2 review finding
(`notes/satellite-handshake-review-opus-2026-12-28.md`, verbatim
numbering O1–O22 + platform risks; dispositions per the v0.3 authoring
brief). **Flags for operator lookover are marked inline** — one
disposition (O1) EXTENDS an operator ruling.

| # | Review finding (Opus) | Disposition | Landed in |
|---|---|---|---|
| O1 | The A5 deferral rests on a gap: enrollment controls who can BE a satellite, not who can CALL one; loopback is open to anything holding the INTERNET permission; native apps forge Origin; writes drain under the satellite's API key, permanently recording the wrong actor in append-only Soil | ACCEPTED — **EXTENDS THE A5 RULING; flagged for operator lookover.** A5 deferred client-auth-with-identity-layer and made enrollment consent the v1 access story; it did not weigh the DATA-API write direction, and the Soil auditability argument lands with MemoGarden's own values. v0.3 adds the satellite capability (§5): core-signed per-app capability minted at pin acquisition, verified OFFLINE at the satellite, participant stamped into outbox entries (Core records the TRUE actor — the audit fix). NOT the deferred identity-layer client authentication (that stays deferred; §9 rewritten with the ruling attribution kept); the capability IS the preflight-forcing header | §5, §9 |
| O2 | Registration payload omits the TLS key — send a CSR, put the TLS key's SPKI hash in the mint string, core sets SANs itself | ACCEPTED — mint string v2 carries `tls_spki_hash` (the identity key vouches for the TLS key); registration payload gains the P-256 KeyStore-signed CSR; core verifies mint self-sig + CSR self-sig + SPKI binding before signing; core sets SANs ITSELF (IP SAN 127.0.0.1 ONLY — CSR-requested SANs ignored, never honored); mint string regenerated v1→v2 | §3, §4, §12 |
| O3 | A browser can't implement the failure taxonomy — refused / TLS fail / missing CORS / LNA denial all surface as one opaque fetch error; §5's "MUST NOT conflate" untestable; a port squatter looks like absence | ACCEPTED — ONE pre-response state: UNREACHABLE (= absent, local posture, no alarm), normative client timeout folds hangs in; LNA denial separated via the permissions query where available (a client-side signal, not a fetch outcome); distinct outcomes ONLY once an HTTP response arrives; the squatter-presents-as-absence consequence stated honestly | §6, §7 |
| O4 | Satellite process lifecycle unspecified — without a foreground service ≈10 s after cached the freezer stops it; a suspended listener accepts TCP then hangs the read; dataSync has a 6 h/day budget | ACCEPTED — new lifecycle subsection: foreground service type `specialUse` (dataSync REJECTED — 6 h/day budget); freezer reality recorded (~10 s; frozen listener accepts TCP then hangs — demonstrated in the review); covered by the NORMATIVE client timeout (the client-side guard — the satellite cannot signal its own frozen state); persistent notification per foreground-service rules | §7, §11 |
| O5 | ext doesn't deliver forward compatibility — step 1 requires ext = {} so any future field fails every v1 verifier; "canonical ext JSON" never defined; the mint string lacks ext_hash despite §3's every-signed-string rule | ACCEPTED — ext REDESIGNED: an EXACT STRING (byte-exact JSON object serialization; `{}` in v1 documents); ext_hash = sha256 of the string VALUE bytes (not the JSON-escaped transport form); verifier policy: unknown keys IGNORED unless critical-listed, an unknown critical key → REJECT (the hash still protects against stripping/downgrade); ALL signed strings carry ext_hash — the mint bump to v2 fixes the §3 contradiction; document proto → `mg-satellite-3` (ext field type changed object→string); both ext policies vectorized | §3, §7, §12 |
| O6 | Native apps in scope but unspecified — no Origin by default; API 24+ ignore user-installed CAs unless they opt in | ACCEPTED as EXCLUSION — v1 client class = the device's platform PWAs ONLY; Origin REQUIRED + allowlisted server-side (browsers always send it on cross-origin fetches; native callers without one fail the Origin gate); API 24+ apps fail TLS anyway unless `network-security-config` opts in; a native-client profile = open question (§14) | §1, §7, §9, §14 |
| O7 | "404 indistinguishable from absence" doesn't hold — by then TLS completed and the leaf is visible (a stable identifier to any caller) | ACCEPTED — claim scoped: "indistinguishable from an unknown path on an unknown-but-CA-certified server"; CA policy keeps cert subject/issuer NON-IDENTIFYING (opaque serial, no device name in subject); §9 privacy reworded | §4, §7, §9 |
| O8 | Gate order: a nonce 400 checked first reveals the satellite (a 400 without the key_id check) | ACCEPTED — normative gate order Host → Origin → key_id → nonce; a 400 from nonce validation must NEVER precede the key_id 404; machine-checked (uppercase nonce + wrong key_id → 404) | §7, §12 |
| O9 | "Recognition survives indefinite offline" doesn't hold as written — the TLS leaf hard-expires, a wrong device clock breaks TLS, RFC-001 v4/v5's 30-day API-key expiry default would kill drain at day 30 | ACCEPTED — claim SCOPED to the attestation (A8 stands, attribution kept); the other long-offline horizons recorded honestly (leaf re-issue on core contact, ≈5 y precedent; device clock; the drain path); the RFC-018 registration profile for satellites MINTS THE API KEY WITH NO EXPIRY (R3 permits — "enrolled keys can carry expiry like any key", i.e. deliberately none); revocation remains the compromise story; RFC-018 amendment point + operator-approval detail | §4, §10, §14 |
| O10 | "The same certificate holder keeps answering" overclaims — the browser accepts any leaf from the CA with that SAN; make it CA policy that only satellites get 127.0.0.1, and name-constrain the CA | ACCEPTED (with O21) — CA policy: IP SAN 127.0.0.1 leaves issued ONLY to registered satellites (the CA software refuses such requests outside satellite registration); the CA carries nameConstraints (MemoGarden names + loopback IP) so a stolen CA key cannot vouch for arbitrary sites; §8's channel statement reworded to the registered-satellite class; live-test dependency: confirm Chrome on Android enforces the constraint (Phase-0, §13) | §4, §8, §13 |
| O11 | "Real revocation = refusing the drain" leaves PWAs writing into a retired satellite's outbox silently — those writes never reach Core | ACCEPTED — revocation story completed: drain refusal bounds fresh data AND the satellite exposes DRAIN STATE (last successful drain, pending count, error state) on a capability-gated data-API endpoint (drain-state reads ride `read`); PWAs surface a stale/degraded indicator — new DEGRADED-STALE status in the taxonomy — making silent write-divergence VISIBLE | §5, §7 |
| O12 | Changed key = ALARM makes routine reinstalls alarm-worthy — a reinstall creates a new key; if the new key passes steps 1–5, show a notice | ACCEPTED — changed-key-at-a-known-port with a FULLY VALID chain (steps 1–5 pass under a NEW attested key) = NOTICE ("satellite key changed — reinstall or rotation?"), not ALARM: a valid new key means the core attested it — operator consent is the anchor, so this is routine (reinstall) not attack; the PWA updates its persisted record; ALARM remains only for bad signature under the right instance | §7 |
| O13 | Strict Ed25519 doesn't hold PWA-side — Python `cryptography` and Node 22's WebCrypto both accepted a small-order key with a forged signature; have Core reject such keys at mint, drop the PWA requirement | ACCEPTED — the closure moves to the MINT: core-side mint/pin validation rejects small-order/non-canonical pubkeys (NORMATIVE there; every pubkey a PWA ever verifies against passed through Core — the attack surface closes at mint + transcript binding); PWA-side keeps "state your rule" + reject non-canonical SIGNATURES, drops the normative MUST-strict point validation (unenforceable across WebCrypto engines); vector note updated: the tampered-sig negative still fails under any rule set; the small-order vector is a MINT-side rejection (identity-element encoding, real group arithmetic) | §4, §7, §12 |
| O14 | The vectors miss the central attack — a verifier checking the attestation against the DOCUMENT's instance_pubkey accepts a rogue instance outright (the MITM this spec exists to stop); 9 of 15 mutated verifiers passed the round-1 suite | ACCEPTED — suite extended (all from the PUBLISHED seeds, deterministic): rogue-anchor self-consistent document (MUST fail at step 2; the naive self-anchored acceptance is machine-demonstrated), attested-but-wrong-instance_id (step 4), wrong proto, wrong role, malformed timestamp, malformed port, non-empty ext (both policies), CSR self-sig negative (+ SPKI-binding negative), small-order pubkey mint negative, capability vectors (valid / lapsed-accepted / wrong-scope / wrong-key), plus the gate-order/host/origin wire gates | §12 |
| O15 | Storage: IndexedDB everywhere — service workers can't read the browser's localStorage, so a background drain couldn't reach the pin | ACCEPTED — IndexedDB everywhere (pins, capabilities, outbox), NORMATIVE; every localStorage-based wording removed from the document; eviction/persistence notes updated | §2, §11 |
| O16 | 400 and 404 need CORS headers or the PWA can't read them; specify OPTIONS handling and Vary: Origin | ACCEPTED — normative: error responses to allowlisted origins carry the same CORS headers (ACAO + Vary: Origin); OPTIONS preflight answered with ACAO + ACAM + ACAH including `Authorization`; non-allowlisted origins get no ACAO (rejected server-side already) | §7 |
| O17 | Pin fetch options — credentials: "omit", redirect: "error", cache: "no-store"; cookies on 127.0.0.1 are shared across ports | ACCEPTED — normative client fetch profile: `credentials: "omit"`, `redirect: "error"`, `cache: "no-store"`, + the client timeout; reasons recorded (cookies NOT port-scoped; redirects must never forward handshake queries outward; identity docs never cached) | §7 |
| O18 | Ports: state the range 1–65535, whether the satellite may fall back within 7401–7409, and where the fragment port ranks; dev and prod satellites on one phone will collide | ACCEPTED — port grammar = 1–65535 decimal (wire rule §3); candidate order PINNED: fresh fragment → persisted port → default 7401; v1 = ONE satellite per device (dev/prod collide by design — EADDRINUSE surfaces it); 7401–7409 auto-fallback = open question (§14) | §3, §6, §14 |
| O19 | "Session start" undefined for service workers, which restart constantly | ACCEPTED — recognition points redefined per EXECUTION CONTEXT: each service-worker start that begins satellite operations, each page (re)foregrounding, persisted-port validation, degraded recovery; "session start" is gone | §8 |
| O20 | CSP: the PWA's connect-src must allow https://127.0.0.1:* | ACCEPTED — recorded as a client-platform amendment point | §11 |
| O21 | CA scope: a user-installed CA can vouch for any site — name-constrain it; check that Chrome on Android enforces the constraint | ACCEPTED — folded into O10's CA policy (nameConstraints: MemoGarden names + loopback IP); the Chrome-enforcement check rides the Phase-0 phone session | §4, §13 |
| O22 | LNA: §10's "currently unenforced" looks stale — Chrome's guidance now puts LAN→loopback behind the loopback-network prompt | ACCEPTED — wording de-staled: "the permission covers local → loopback; enforcement state varies by Chrome version — code against the grant" (no snapshot-prone enforcement claim) | §11 |
| R2-PR | Platform risks: Android 17 loopback (USE_LOOPBACK_INTERFACE per Vivo beta notes vs Google's cross-profile-only page, unresolved for targetSdk 37); Android 17 LAN runtime permission at SDK 37; Singapore sideload developer verification (began 2025-09-30; hobbyist tier ≈20 devices; ADB remains); the one-day real-phone test before ratifying | RECORDED — new §Platform risks (non-normative, §13); **the Phase-0 phone test gates RATIFICATION**: (a) Chrome accepts the user-CA leaf on 127.0.0.1, (b) KeyStore-backed TLS serving, (c) SW fetch after a foreground grant, (d) frozen vs killed listener behavior — "those four decide whether the A2 ruling survives" → handoff Phase 0 | §13 |
| R2-V | Vectors regenerated with the round-2 additions | DONE — script v2 `/tmp/sat-vectors-v03/generate_vectors.py` (library `cryptography` 51.0.1), deterministic from the PUBLISHED seeds (two NEW seeds published: P-256 TLS + rogue instance); the attestation/proof strings + signatures byte-match v0.2 (asserted in-script, printed in §12); mint v2 + capability v1 signed material added; 36 machine-checked flows (11 positive incl. the A8 degraded flow and the capability flows, 25 negatives at their expected steps), ALL PASS | §12 |

Kept as-is (round-2 reviewer-endorsed): the recognition core — the key
chain, rebuild-not-split, port-in-proof, and the never-re-pin-from-
satellite-evidence rule all held under the round-2 review, and the
published v0.2 signatures reproduced from the seeds.

### Change log from v0.3 (Phase-0 phone spike, 2026-12-28)

One row per Phase-0 test (protocol + results:
`notes/offline-first-review/phase2/phase0-spike/`; realme X11 5G,
Android 15, Chrome 159 — a single-device datum, recorded as such). No
numbered review: these are the §13 gate outcomes.

| # | Phase-0 test | Outcome | Landed in |
|---|---|---|---|
| P-a | Chrome accepts the user-CA leaf on `https://127.0.0.1` (negative control + positive) | PASS — the A2 browser leg holds | §13 |
| P-nc | Chrome on Android enforces the CA's nameConstraints (§4 live-test dependency) | **FAIL as specified — RESOLVED NEGATIVE**: Chrome does not enforce user-CA name constraints AT ALL (a hostname-matching leaf with SAN `IP:127.0.0.1, IP:10.9.9.9` was ACCEPTED while `openssl verify` rejected it, "permitted subtree violation"); host OpenSSL 4.1.1 is likewise lenient when a name type has no permitted subtree. §4 REWORDED: nameConstraints demoted to defense-in-depth for non-browser verifiers + issuance hygiene; the ISSUANCE-SIDE refusal is the CA's real boundary; the stolen-CA-key claim narrowed — the PWA's working boundary vs a stolen CA key is the instance pin + handshake (§7), not the CA constraint | §4, §13 |
| P-b | KeyStore-backed TLS serving (P-256, `setKeyEntry` cert replacement, specialUse FGS listener) | PASS — the full §4 mint lane works on-device: non-exportable key live-confirmed, empty-subject keystore-signed CSR (run-as lane), `CN=Fake` placeholder replaced by the CA leaf (chain readback OK), specialUse FGS bound 127.0.0.1:7401, Chrome green, curl TLSv1.3 with issuer = the CA | §4, §11 |
| P-c | Service-worker fetch to loopback after a foreground LNA grant | PASS — grant-first-drain-later proven end-to-end: SW fetch pre-grant fails fast (`TypeError`), the granular `loopback-network` permission name works, the foreground grant carries over to the SW (post-grant 200), permission state prompt→granted, preflight lane green | §11 |
| P-d | Frozen-vs-killed listener matrix (specialUse FGS) | PASS — P1–P5 ALL LIVE incl. a 5-minute screen-off soak; the freezer never bit (`curProcState=2` holds the FGS app out of the cached class the freezer targets); P6 force-stop = DEAD reference. NO hang observed → the §7 5 s client timeout stands as a defensive default rather than a tuned response | §7, §11, §13, §14 |

Ratification consequence: the four §13 gate tests PASS and the A2
ruling SURVIVES; the (nc) check folds into §4 as the wording
correction above. The spike CA is THROWAWAY — its private key is
committed on this branch as lane evidence and must NEVER be installed
on any device (with Chrome ignoring name constraints, an installed
copy could vouch for arbitrary hostnames).
