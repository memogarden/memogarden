# Satellite Handshake Specification

**Version:** 0.2
**Status:** DRAFT — review-driven REDESIGN, prepared 2026-12-28 from the
external review's triage (`notes/satellite-handshake-review-fable-2026-12-28.md`,
verbatim) + the operator AUQ rulings of 2026-12-28 (rulings A2/A5/A7/A8)
and the two verified platform-facts reports of the same date. NOT ratified
— open questions §12. Machine-verified vectors §11 (canonical strings v2).
**Supersedes:** `satellite_handshake_specification_v0_1.md` — the reviewed
v0.1 draft, retained untouched as the record of what was reviewed; its §3,
§6, §7, §8, §10 are superseded here. §"Change log from v0.1 (review
triage)" at the end carries one row per review finding.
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
same-device PWAs on loopback. This spec defines the handshake by which a
PWA recognizes a satellite — and ONLY a satellite minted by its own
instance. It is the answer to the direction note's elevated first design
question: what a satellite PROVES, given that the instance identity key
lives on the server and cannot sign on the device's behalf.

v0.2 is a review-driven redesign. The external review's structural
finding — v0.1 authenticated an endpoint and then left the data path
unbound — is answered by RULING (A2, 2026-12-28): the satellite serves
**HTTPS on loopback**, its TLS certificate issued by the platform's
internal CA with IP SAN `127.0.0.1`, and the browser enforces the data
channel end-to-end. The handshake still runs and is still the
recognition act: TLS binds the CHANNEL; the Ed25519 handshake binds the
IDENTITY — a random CA-signed listener is not a satellite. The proof
string was regenerated as a transcript-bound v2 (§3); minting is gated
at registration with a possession proof (A7, §4); hard expiry is
demoted to a hygiene hint (A8, §4); client authentication is deferred
by ruling (A5, §8). One row per review finding in the change log.

**Actors:**

- **Core** — the MemoGarden instance (the server). It holds the
  instance identity keypair per parent spec §3 (Ed25519, minted at
  install; custody on the server, never on devices); its public key is
  what every client pins. It also runs the platform's internal CA and
  signs satellite attestations + TLS leaves at registration (§4).
- **Satellite** — the enrolled MG Android app running the on-device
  store. It holds TWO non-exportable AndroidKeyStore keys: its app
  identity keypair (Ed25519) plus a core-signed attestation of that key
  (§4), and its TLS server key (EC P-256) with the CA-issued loopback
  leaf certificate (§3).
- **PWA** — a platform webapp (progressive web app) running in the
  device's browser. It holds a pinned instance pubkey acquired once
  over a verified core lane (§2), PER ORIGIN, in its local storage.

**Non-goals (v1):**

- **Authorization** — what the PWA may do rides the app/store layer,
  not this handshake.
- **Client authentication** — DEFERRED BY RULING (A5, 2026-12-28): the
  handshake stays ONE-WAY (satellite → PWA). App access is gated on
  user consent for installation, hence operator enrollment (RFC-018) —
  that is the v1 access story; there is no app-store-equivalent gate,
  and user-created and customised apps are accepted "wild west"
  territory for now. Client authentication (to the server) will be
  designed LATER, together with the identity layer (the IdP
  convergence, RFC-018 §13). §8 records honestly what that leaves open;
  the transcript keeps only the generic signed extensions hash (adding
  a client-auth field later will not force a format bump — §3's `ext`).
- **Any non-loopback transport** — loopback only; the satellite never
  binds a non-loopback interface (the standing invariant, §9). HTTPS on
  loopback does not change this.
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
  desktop clients only) and persisted in the PWA's local storage **per
  origin** (§10: the tunnel origin and the LAN origin are different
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
  spec prohibits Curve25519 in StrongBox (StrongBox = P-256 only), so
  v0.1's "StrongBox/TEE where available" was wrong and is corrected
  here. Device requirement, stated honestly: the platform's target
  device is Android 15; older devices are future work, out of scope
  v1. The app key is independent of the RFC-018 API key (which stays
  the core-traffic credential — the app authenticates to the CORE with
  the API key, and to PWAs with this keypair).
- **TLS server key**: a SEPARATE EC P-256 key, also NON-EXPORTABLE in
  AndroidKeyStore (baseline since API 23), in its own keystore entry —
  different algorithm, different role: the identity key never touches
  TLS, the TLS key never signs identity material. Conscrypt (the
  platform TLS stack) serves TLS from the keystore entry via the
  standard JCA path (`SSLContext` ← `KeyManagerFactory` ←
  `AndroidKeyStore`); the entry's certificate is replaceable — the
  auto-generated self-signed placeholder is swapped for the CA-issued
  leaf via `KeyStore.setKeyEntry` (§10 cert lifecycle). Empirical
  validation on the target device is cheap and advisable (documented
  practice, not a dedicated API).
- **Encodings** (pubkey, key_id per parent spec §3; the rest pinned
  here — grammars are WIRE rules, checked BEFORE any canonical-string
  rebuild, review C5):
  - `pubkey` = standard base64 (with padding) of the raw 32-byte
    Ed25519 public key — exactly 44 chars.
  - `sig` = standard base64 (with padding) of the 64-byte Ed25519
    signature — exactly 88 chars.
  - `key_id` = first 16 hex chars of `sha256(raw pubkey bytes)`,
    lowercase.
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
    of digits (no leading zero), taken from the satellite's OWN bound
    socket, never the Host header.
  - strict base64 = **decode → re-encode → compare** (atob and
    b64decode are lenient: they accept whitespace and non-canonical
    trailing bits that re-encode differently — review C4).
- **Canonical strings** are exact ASCII with `:` separators —
  byte-for-byte (§11's vectors lock them). Each signed object carries
  its own `ext` object — a JSON object of future extensions, `{}` in v1
  documents — whose hash is INSIDE every signed string, so future
  fields (per-app scoping, attestation ID, algorithm) do not force a
  format bump (review C6):
  - Mint (unchanged from the A7 shape; v1):
    `mg-satellite-mint-v1:<instance_id>:<app_pubkey_b64>`
  - Attestation:
    `mg-satellite-attestation-v2:<instance_id>:satellite:<app_pubkey_b64>:<issued_at>:<expires_at>:<ext_hash>`
  - Proof (transcript-bound, review C3):
    `mg-satellite-proof-v2:<nonce_hex>:<instance_id>:<port>:<attestation_hash>:<ext_hash>`

  where `ext_hash` = lowercase hex sha256 of the canonical ext JSON
  (ext = `{}` → hash of the 2-byte string `{}`), and
  `attestation_hash` = lowercase hex sha256 of the exact attestation
  canonical string.

  Verifiers MUST check field grammars first and MUST REBUILD canonical
  strings from the document's fields exactly as constructed above —
  never by splitting a string on colons (RFC 3339 timestamps contain
  colons; split-parsing is the classic malleability mistake). Rebuild
  uses the parsed STRING values exactly (never re-serialized dates or
  numbers).

## 4. Attestation and TLS issuance at registration

- **Mint is gated at registration (A7 ruling — reuse registration, no
  new verb).** The app declares its TYPE in the provider manifest:
  `type: satellite` (a new manifest field — the RFC-004 §12.2 /
  RFC-018 amendment; `type: server | satellite | app`). The enrollment
  registration payload (RFC-018 §6 step 1) carries the app pubkey plus
  an Ed25519 self-signature over the mint string — a CSR-style
  possession proof: single-shot, no challenge round trip; the
  `instance_id` binding prevents cross-instance replay. The core
  verifies the self-signature BEFORE signing anything (the vectors
  machine-check this: a third key's self-sig is rejected, §11). The
  operator-approved registration (RFC-018 R1 review flow) is the
  consent gate — no third-party key can mint unattended. Approval
  mints BOTH the attestation (the instance key signs the attestation
  string) AND the satellite's TLS leaf certificate (internal CA, IP
  SAN `127.0.0.1`, §3). Audit = the provider row itself: the
  attestation ID and the device label are recorded on the row.
- **Custody + re-attestation (hygiene only, post-A8).** The satellite
  stores the attestation (public material) alongside its store.
  Re-attestation rides the existing provider-update path: re-present
  the SAME pubkey with a fresh self-signature over the mint string,
  receive a fresh attestation. `provisional(2026-12-28):` the satellite
  re-attests opportunistically once 30 days or fewer remain, against a
  90-day default validity window (open question §12). Key rotation =
  new key = a NEW satellite registration; the operator retires the old
  row (RFC-018 §18's one-tap-replace recommendation applies). The mint
  lane itself is pin-grade authenticated (the app's RFC-018 API key
  over TLS with CA-chain validation — plain HTTP is NOT pin-grade).
- **Expiry is a hygiene hint, not a recognition gate (A8 ruling,
  2026-12-28).** `expires_at` stays in the attestation string
  (compatibility + a hygiene signal), but a lapsed attestation surfaces
  as a DEGRADED indicator, not a recognition failure: recognition
  NEVER fails on expiry alone. Recognition survives indefinite offline
  — v0.1's long-offline availability trap (a device offline past
  `expires_at` losing its satellite purely by the passage of time, in
  the exact scenario this platform exists for) is GONE by ruling. Real
  revocation = the core refusing that device's outbox drain (API-key
  revocation, existing machinery). The clock-skew policy question
  narrows accordingly: it now concerns only how the degraded indicator
  is displayed (§12).
- **What the attestation does NOT assert**: device identity, app-binary
  integrity (AndroidKeyStore key attestation is a RECORDED OPTION for
  hardening at registration — it works sideloaded with no Play
  dependency and verifies offline against pinned Google roots; §12 —
  and it is NOT Play Integrity, which is inapplicable on this
  sideload-only platform), or per-app scoping (one satellite serves
  the device's MG PWAs; whether per-app attestations are ever needed =
  open question §12).

## 5. Discovery (finding the satellite)

- The satellite serves HTTPS on loopback only — it never binds a
  non-loopback interface (the standing invariant). Default port
  **7401** (`provisional(2026-12-28):` port allocation is a proposal;
  RFC-019 §10.5 — the platform's port-allocation ruling — accepted
  ports 7400–7409 for memogarden use after an IANA check (:7400 serves
  the core); the satellite takes :7401). The PWA tries its **persisted
  port first** (remembered from the last successful handshake, per
  origin); on failure it tries the default port once; if that also
  fails, the satellite is absent.
- **Closed port vs failed verification are distinct outcomes (review
  C-item).** A connection refusal (nothing listening) = CLOSED PORT =
  the satellite is absent — status, no alarm. A listener that ANSWERS
  but fails the handshake = FAILED VERIFICATION — the failure taxonomy
  (§6) decides what it is (not-a-satellite / wrong instance / degraded
  / alarm). The PWA MUST NOT conflate the two: absence is the normal
  offline posture; a failed verification is information.
- **App-assisted handoff travels in the URL FRAGMENT, never the query**
  (review C-item): when the MG app launches the browser it MAY pass the
  port once as a fragment (`...#sat-port=7401`) — a fragment reaches no
  server, no history sync, no Referer header. The PWA records the port
  after a SUCCESSFUL handshake only, and drops the fragment from the
  URL. A failed handshake persists nothing.
- **EADDRINUSE is surfaced by the satellite app** (review C-item): when
  its bind fails, the app says so in its UI — it is the only party that
  can tell a port squatter from absence (the PWA sees the same
  closed/TLS-fails outcome for both).
- A PWA that has never met a satellite simply falls back to its normal
  lanes (server-direct; local IndexedDB posture) — absence of a
  satellite is never a dead end (offline-first).
- Browsers cannot enumerate processes or ports; nothing beyond "try
  persisted/default port" is attempted. The handshake (§6) is what
  turns a candidate port into a RECOGNIZED source — a wrong or hostile
  listener fails verification and is treated per the taxonomy.

## 6. The handshake

Request:

```
GET https://127.0.0.1:<port>/mg-satellite/identity?nonce=<nonce_hex>&key_id=<instance_key_id>
```

Over TLS (§3) — the endpoint is HTTPS, loopback, IP-literal.
Unauthenticated apart from the gates below.

**Wire rules (normative):**

- **Nonce gate**: a missing, malformed, oversized, undersized, or
  UPPERCASE nonce → HTTP 400 with no document. Uppercase is REJECTED,
  never normalized (grammar §3: 32–128 lowercase hex).
- **key_id gate** (review C4): the request MUST carry the pinned
  instance's `key_id` (16 lowercase hex). Missing, malformed, or
  mismatched → HTTP 404, **indistinguishable from absence** — only
  callers already enrolled with this instance can elicit the document;
  this blunts cross-app fingerprinting (the key_id is a bar, not a
  secret — §8 privacy).
- **Host gate**: the satellite MUST reject any Host except
  `127.0.0.1:<port>` (explicit DNS-rebinding closure; the endpoint is
  the IP literal).
- **Success** = HTTP 200 with `Content-Type: application/json`
  (verifiers MAY enforce the content type) and **`Cache-Control:
  no-store`** — a RESPONSE-header requirement on every 200, stated
  here explicitly (v0.1 referenced it danglingly; review D4).
- **Document grammar**: documents with missing required fields, or any
  field failing its grammar (§3), fail verification. Duplicate JSON
  keys are NOT a verification failure (JSON.parse keeps the last
  value; rebuild-from-parsed-fields makes duplicates harmless — the
  custom-parser requirement was dropped as unimplementable, review
  C4). Strict base64 = decode → re-encode → compare. Unknown extra
  fields are IGNORED and carry NO weight — they are unsigned; future
  signed fields arrive inside `ext` (review C6).
- **The nonce-less serving mode of v0.1 is DELETED** (review C3): it
  contradicted v0.1's own wire rules, had no consumer (recognition
  always needs a proof), and handed a stable identifier to any caller.
  A document without a `proof` object is not recognition-grade and
  fails verification (§11's missing-proof vector).

Response document:

```json
{"proto": "mg-satellite-2",
 "instance_id": "<uuid>",
 "role": "satellite",
 "app_pubkey": "<base64 ed25519>",
 "key_id": "<16 hex chars>",
 "attestation": {"instance_pubkey": "<base64 ed25519>",
                 "sig": "<base64 ed25519 signature>",
                 "issued_at": "<YYYY-MM-DDTHH:MM:SSZ>",
                 "expires_at": "<YYYY-MM-DDTHH:MM:SSZ>",
                 "ext": {}},
 "proof": {"port": "<decimal port string>",
           "nonce": "<echo>",
           "sig": "<base64 ed25519 signature>",
           "ext": {}}}
```

**PWA verification, in order — ANY failure at steps 1–5 = the source is
NOT MemoGarden** (treat per the taxonomy below; do not display it, do
not use it — the recognition rule):

1. **Grammar + shape** (BEFORE any rebuild — review C5): `proto` =
   `mg-satellite-2` exactly; `instance_id` a canonical lowercase UUID;
   `role` = `satellite`; both attestation timestamps in the exact
   `YYYY-MM-DDTHH:MM:SSZ` form; strict base64 on all four base64
   fields (44-char pubkeys, 88-char sigs); `ext` = `{}` in BOTH the
   attestation and the proof; `proof.port` a valid decimal port
   string; the `proof.nonce` echo satisfies the nonce grammar (its
   VALUE is never trusted — informational echo).
2. **Anchor match**: `attestation.instance_pubkey` equals the PWA's
   pinned instance pubkey (byte-for-byte after strict decode).
3. **Attestation signature**: strict Ed25519 verify of
   `attestation.sig` over the REBUILT attestation canonical string
   (from the doc's fields: instance_id, role, app_pubkey, issued_at,
   expires_at, ext_hash computed from `attestation.ext`), key = the
   pinned instance pubkey.
4. **Field sanity**: `instance_id` equals the pinned instance's id;
   `proof.port` equals the port the PWA DIALLED (the relay closure —
   §7); `key_id` MAY be checked (it MUST equal
   `sha256(app_pubkey)[:16]` if checked) or ignored — it is
   decorative, the signatures are the anchors.
5. **Live proof**: strict Ed25519 verify of `proof.sig` over the
   REBUILT proof canonical string, built with the CLIENT's nonce
   (NEVER from `proof.nonce`, which is an informational echo; the PWA
   MAY additionally check the echo equals its nonce, but the
   load-bearing check is the signature), the doc's `instance_id`,
   `proof.port`, `attestation_hash` = sha256 of the rebuilt
   attestation string, and `ext_hash` from `proof.ext`; key =
   `app_pubkey` (which step 3 already attested). The client nonce is
   single-use.
6. **Expiry — NOT a failure (A8)**: if `expires_at` has lapsed, the
   satellite is RECOGNIZED and flagged **DEGRADED** (hygiene
   indicator; re-attestation is the satellite's to fix when the core
   is reachable). Recognition never fails on expiry alone.
   `issued_at` carries NO not-before semantics in v1 (informational).

**Ed25519 verifier strictness (normative, review C7):** verification
MUST implement RFC 8032 strict checking: canonical S (reject s ≥ L)
and rejection of non-canonical or small-order group elements. Some
libraries implement ZIP-215-style lenient validation; an implementation
MUST state which rule it uses and MUST reject non-canonical
signatures. §11's vectors pin the well-formed accepted set: the
positive vectors verify under either rule set; the tampered-signature
negative vector MUST fail under both.

Only after steps 1–5 pass is the satellite RECOGNIZED; the PWA
persists (port, app_pubkey, key_id, attestation expiry) **per origin**
for subsequent connects (§10). The full handshake repeats at every
recognition point (§7); the PWA NEVER trusts a cached recognition
result.

**Failure taxonomy (normative, review C-item):**

| Outcome | Meaning | Surface |
|---|---|---|
| Closed port | nothing listening (connection refused) | absent — local posture; no alarm |
| Not-a-satellite | wrong `key_id` → 404; wrong shape; grammar failure | absent (not MemoGarden); no alarm |
| Wrong instance | anchor mismatch (attestation from a different instance) | "satellite unrecognized" ONLY; no alarm |
| Degraded | lapsed attestation under an otherwise-valid chain (A8) | RECOGNIZED + DEGRADED indicator; no alarm |
| Bad signature | signature fails under the right instance (anchor + instance_id match, sig invalid) | ALARM |
| Changed key at a known port | a previously recognized (port, key_id) changes | ALARM |
| LNA denied / ungranted | the browser refuses the loopback fetch (§10) | unreachable — local posture + remediation UI; no alarm |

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
offline PWAs could follow a rotation — is a §12 open question.)

**Instance-key rotation interplay:** if the core rotates its instance
identity key, PWAs re-pin via the parent spec's user-confirmed gesture
FROM THE VERIFIED CORE LANE (never from satellite evidence, per the
rule above); satellites re-attest under the new instance key when they
next reach the core. Satellite recognition recovers only after BOTH;
until then the satellite is unrecognized at the old pin (§6 taxonomy:
wrong instance — status, not alarm).

## 7. Freshness, replay, and relay

- The client nonce (32–128 lowercase hex, single-use) makes the proof
  unforgeable-by-replay: a recorded response fails on the next
  handshake's fresh nonce (the proof rebuilds with the CLIENT's nonce;
  §11's wrong-nonce vector demonstrates the failure).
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
  equals the port it dialled (§6 step 4). The kernel grants one socket
  owner per (127.0.0.1, port): a relay impostor on port A fronting a
  real satellite on port B completes TLS as a blind pipe but FAILS the
  handshake — the proof names B, the PWA dialled A (§11's relay-port
  vector machine-checks this: internally consistent signatures, closed
  by the dialled-port comparison).
- **Recognition points, honestly bounded.** v0.1 claimed "every
  connection begins with a fresh handshake" — fetch() gives the PWA no
  control over TCP connections, so the claim was unverifiable and is
  DELETED (review A-item). v0.2 defines RECOGNITION POINTS instead:
  (a) session start; (b) validation of a persisted port (reconnect
  after absence); (c) recovery from DEGRADED (after re-attestation).
  The handshake runs fresh at each recognition point and the PWA never
  trusts a cached recognition result; between points the TLS channel
  carries the guarantee — the browser enforces that the same
  certificate holder keeps answering. A satellite process death closes
  the channel (network errors → the offline posture); a squatter
  taking the freed port cannot complete TLS (no CA-signed leaf) or the
  handshake (no keys).
- **Cross-device relay** (impostor on device A piping to the satellite
  on device B): same instance_id, valid signatures — but device B's
  satellite must be forwarded off-device, violating the loopback-only
  invariant (§9); it requires BOTH devices compromised. Stated for
  completeness, not because it is reachable in-model — the same
  boundary the parent spec §9 records.

## 8. Threat model (honesty of record)

**Defends against:**

- **Loopback impostors — IN-MODEL since this revision** (review A1;
  v0.1's §7/§8 contradiction is resolved, not argued past): a hostile
  app binding the port fails TLS (it has no CA-signed leaf — those are
  minted only at operator-approved registration); a blind-pipe relay
  of a real satellite fails the dialled-port comparison (§6 step 4).
  Either way the handshake fails and the source is not recognized.
- **Attestation forgery** — Ed25519 under the pinned instance key.
- **Replay** — fresh single-use nonce per handshake.
- **Rogue-source display** — the recognition rule: only handshaken
  sources are shown.
- **Blind simple-request writes** — server-side Origin rejection plus
  the preflight-forcing write rule (§10): a blind POST from a native
  app dies in preflight or at the Origin check, not merely without a
  readable response.

**Does NOT defend against:**

- **Device compromise** — a malicious local process with device-level
  reach can read the PWA's own storage, tamper the browser
  environment, or hold the user's unlocked device; TLS protects the
  channel, not a compromised endpoint.
- **Satellite key extraction** — AndroidKeyStore non-exportability is
  the mitigation (hardware-backed where attested, §3).
- **A compromised CORE** — it signs rogue attestations and issues
  rogue TLS leaves; the same trust root as everything else.
- **A compromised MG origin** — an XSS'd or hijacked app page sits
  inside the origin allowlist and gets whatever the data API grants;
  the handshake authenticates the SATELLITE to the PWA, never the
  reverse.
- **Client authentication absent (A5 — recorded by ruling, honestly):**
  the handshake is ONE-WAY; it authenticates the satellite to the PWA
  and says nothing about the caller. Native apps forge Origin and Host
  freely; the CORS allowlist and the Origin check are BROWSER-enforced
  and are not access control against native apps. v1's access story is
  operator consent at enrollment (RFC-018): only operator-approved
  apps get the API key, the attestation, and the TLS leaf — a third
  party cannot become a recognized satellite unattended. User-created
  and customised apps remain accepted "wild west" territory for now.
  Client authentication will be designed later with the identity layer
  (RFC-018 §13); the ext slot keeps the option open without a format
  bump.
- **Denial of service** — a squatter can occupy the port; the PWA then
  sees a TLS failure / absence (§6 taxonomy).

**Privacy:** the identity document is gated by the `key_id` query
(§6): a caller that does not present the instance's key_id gets a 404
indistinguishable from absence — only enrolled callers can elicit
`instance_id` and the pubkeys. That is a fingerprinting BAR, not a
secret (the key_id travels in URLs a caller already knows). The
document remains the same public-material class as the parent spec's
`/-/identity`, now harder to elicit blindly.

## 9. Relationship to standing docs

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
  ALSO the mint gate and the mint path (§4 — A7). §12's HTTP-only
  ruling HOLDS, stated explicitly (handoff requirement): TLS on the
  satellite is HTTP over TLS — a transport security layer on the SAME
  HTTP contract, not a second transport and not a parallel truth; §12's
  ban on OS-native side channels stands, and the binder-shim precedent
  (transport + consent forwarding to the HTTP API) is unaffected.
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
  re-answered after review.
- **The front-door memo + standing invariant**
  (`notes/offline-first-review/phase2/front-door-design.md` — platform
  law from the offline-first review: no MemoGarden component ever
  binds a non-loopback interface; LAN exposure exists only through the
  front door): the satellite binds loopback only; HTTPS on loopback
  does not widen LAN exposure — the leaf's IP SAN names loopback
  because that is all the satellite serves.
- **Client-platform amendment** — the recognition rule (display only
  successfully-handshaken sources), per-origin pins, and persistent
  storage (§10) land as a client-platform amendment alongside this
  spec.

## 10. Implementation notes (non-normative unless marked)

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
  origin: local → loopback). The permission name is
  **`loopback-network`** (`navigator.permissions.query({name:
  "loopback-network"})` — never query the legacy combined name
  `local-network-access`: in older Chrome versions that query crashes
  the renderer; granular-name-then-legacy-alias in try/catch is the
  documented pattern). LAN→loopback is currently UNENFORCED in
  Chromium but explicitly planned — code against the grant now.
- **The LNA permission fires only from a foreground document — NEVER
  from a service worker** (service-worker-initiated loopback fetches
  fail as network errors unless the origin was granted previously).
  **Normative pattern — grant first, drain later:** the first
  foreground visit explains and triggers the prompt with a real
  loopback fetch (the handshake itself qualifies: an IP-literal HTTPS
  fetch to `127.0.0.1` from a secure context); background outbox
  drains REQUIRE a previously granted origin; the PWA queries the
  `loopback-network` state up front and surfaces remediation UI when
  `denied` (denial is a failure state in §6's inventory, never
  silent); ungranted service-worker drains fail fast and queue for
  retry after a foreground grant. Iframes need
  `allow="loopback-network"` delegation.
- **CORS + Origin**: the satellite sends normal CORS headers allowing
  the instance's app origins (tunnel + LAN names) — that is all a
  cross-origin read needs under LNA (no PNA headers; a server that
  still sends them does no harm, but nothing needs them). **Server-side
  Origin rejection is NORMATIVE** (review C8): CORS only withholds
  responses — simple requests still EXECUTE — so the satellite and its
  data API MUST reject requests whose Origin is not allowlisted,
  server-side, not merely omit CORS headers. **Data-API writes MUST
  require a non-simple content type or a custom header**, so blind
  simple-request writes die in preflight.
- **Host check** — normative in §6 (reject any Host except
  `127.0.0.1:<port>`); implement it cheaply at the listener.
- **EADDRINUSE** — surface it in the satellite app's UI (§5): only the
  app can tell a squatter from absence.
- **Per-origin pins + persistent storage** (review C-item): tunnel and
  LAN names are different origins with separate storage (separate
  IndexedDB, separate local storage) — EACH acquires its own instance
  pin and performs its own first handshake; losing one origin's
  storage does not lose the other's. PWAs request persistent storage
  (`navigator.storage.persist()`): browser storage is evictable, and
  eviction silently discards pins — re-acquisition rides the verified
  core lane, a chore, not a security event.
- **Cert lifecycle**: the TLS leaf is minted at registration approval
  (§4) and lives in the keystore entry: key generation creates an
  auto-generated self-signed placeholder certificate, replaced by the
  CA-issued leaf via `KeyStore.setKeyEntry` — the KEY is generated
  once and long-lived; the CERTIFICATE is replaceable. Leaf re-issue
  (expiry, CA churn) rides the same provider-update lane as
  re-attestation — no new key, no re-enrollment. The leaf's SANs name
  loopback only (IP SAN `127.0.0.1` — no hostname is needed or
  possible, direction-note platform facts); validity follows the
  internal CA's practice (the core's leaf ≈5 y precedent). TLS 1.2/1.3
  only (Android 15 disallows TLS 1.0/1.1 for apps targeting API 35).
- **WebCrypto availability** (PWA side): the handshake needs only
  Ed25519 VERIFY (`importKey` raw + `verify`) — shipped enabled by
  default in Chrome 137 (desktop + Android, May 2025), long stable;
  `crypto.subtle` is secure-context-only (both platform origins are
  https).
- The data API after recognition (what the satellite serves,
  staleness, outbox acceptance) is the satellite design pass's
  remaining scope — this spec deliberately stops at recognition.

## 11. Test vectors (appendix — LOCK the canonical strings)

Generated + machine-verified 2026-12-28 by the throwaway script
`/tmp/sat-vectors/generate_vectors.py` (library: `cryptography`
51.0.1, strict Ed25519 verification). The seeds are PUBLISHED — the
signing side is reproducible from them (review D1); the `instance_id`
is SYNTHETIC (review D3 — no real instance's id appears in this
document); the keys are throwaway and attest nothing. Canonical
strings v2 lock these exact byte sequences: implementations must
reproduce them exactly (verification) and can reproduce the signatures
from the seeds (generation). The script machine-checked, in one run:
the three positive signatures, the full identity document re-verified
end-to-end in §6's ordered steps, the degraded flow (A8), and every
negative vector at its expected step (output embedded below).

### Seeds (published — the signing side is reproducible)

```
=== published seeds (throwaway; the signing side is reproducible from these) ===
instance_seed_hex = 78fb7961d3f702c4707ab0565c4cf34ffa35e509d3879a5df7678dbd02666433
app_seed_hex      = 5ef2c4be3ad2451c1ab5e54fdd88074ec8bc696a2c66044cc492df437f49d0d6
impostor_seed_hex = 52465b4d094d63432989cdfecb420ddec67c202cc122fc3e703ff82d60f47c2e   (negative-vector key only; not a protocol participant)
nonce_a_hex (client, single-use) = d782f50dba7795488d1c646bcd906c9016a28b0bd7b2a88d   (48 hex chars = 24 bytes entropy; grammar 32-128 lowercase hex)
nonce_b_hex (stale/recorded)     = b1d329b3b190c60c7bd517d95d2865cc5e11d5fc99c05bc6   (negative vector only)
```

### Keys and positive vectors

```
=== keys ===
instance_id          = c80a7982-8a94-479d-ae7f-4d11c188a898   (synthetic UUID4, derived from instance_seed_hex; NOT a real instance)
instance_pubkey_b64  = tURmL1sGbqGQN9LBC9Iq8q45q4lrKTSchSt1AfGrT34=   (44 chars, raw 32-byte Ed25519)
instance_key_id      = 7be65783475b3819   (first 16 hex of sha256(raw pubkey))
app_pubkey_b64       = QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAU=
app_key_id           = 001115f622565cc8
impostor_pubkey_b64  = qoGMDthgiqHsfjZsHRvBy4nxN45uDdP5y8mfYFzgaqU=   (negative vector only)

=== scalars ===
port             = 7401   (provisional default; the satellite signs its OWN bound socket's port)
issued_at        = 2026-12-28T00:00:00Z
expires_at       = 2027-03-28T00:00:00Z
ext_hash         = 44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a   (lowercase hex sha256 of the 2-byte string "{}"; attestation.ext = proof.ext = {})
attestation_hash = e7d19de0723bbcf7e880927bd9f0beae9487a8975d49b75a4e98bd2b0d228efe   (lowercase hex sha256 of the attestation canonical string below)

=== canonical strings (exact ASCII; the vectors lock them) ===
mint_string        = mg-satellite-mint-v1:c80a7982-8a94-479d-ae7f-4d11c188a898:QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAU=
attestation_string = mg-satellite-attestation-v2:c80a7982-8a94-479d-ae7f-4d11c188a898:satellite:QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAU=:2026-12-28T00:00:00Z:2027-03-28T00:00:00Z:44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a
proof_string       = mg-satellite-proof-v2:d782f50dba7795488d1c646bcd906c9016a28b0bd7b2a88d:c80a7982-8a94-479d-ae7f-4d11c188a898:7401:e7d19de0723bbcf7e880927bd9f0beae9487a8975d49b75a4e98bd2b0d228efe:44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a

=== signatures (64-byte Ed25519, standard base64 with padding = 88 chars) ===
mint_sig_b64        = p1It3AmP5RHyHmQxtvvXAvvyYmoMCibg1JrU6urUQtWPYEZVSDUTTzZjno0J95vem+Y8yzjNrtxBG9tz4qWLDg==
attestation_sig_b64 = Yra+SfatkTzl4DL33UtBahYYPnslZgHJrKvhQik4EIGT+6cgGZdTVuLque+ckL4Mj6hUL+QUR+np1oIs3IvEBQ==
proof_sig_b64       = kq18C+VlAyPHlW87WKIj6HV4Kc/H0+wporHmkEaEZaiu13xkOP9/44nAJdAvG3x8IWw1GdJSteAfy3yuw/TQAA==

=== request URL (vector-filled) ===
https://127.0.0.1:7401/mg-satellite/identity?nonce=d782f50dba7795488d1c646bcd906c9016a28b0bd7b2a88d&key_id=7be65783475b3819
```

### Machine verification (the script's checks, verbatim)

```
=== verification checks (one PASS/FAIL line per check; PASS = the check's requirement satisfied) ===
PASS  pos/mint-selfsig        mint self-signature verifies under the app pubkey  [A7 verify-before-sign]
PASS  pos/attestation-sig     attestation signature verifies under the pinned instance pubkey (strict)  [step 3 material]
PASS  pos/proof-sig           proof signature verifies under the attested app pubkey (strict)  [step 5 material]
PASS  pos/document-end-to-end  full document re-verifies in v0.2 section 6 order -> recognized (steps 1-5 passed)  [steps 1-5 passed, expiry not lapsed]
PASS  pos/degraded-flow       expired-but-signed attestation -> degraded (steps 1-5 passed)  [A8: recognition never fails on expiry alone]
PASS  neg/mint-wrong-key      mint self-sig by a third key is rejected under the app pubkey  [verify-before-sign must fail closed]
PASS  neg/wrong-nonce         document REJECTED at step 5 (proof signature invalid (wrong nonce / wrong key / tampered transcript))  [proof signed over the stale nonce_b; the client's nonce governs; the echo stays nonce_b and is never trusted]
PASS  neg/tampered-field      document REJECTED at step 3 (attestation signature invalid over the rebuilt string)  [grammar-valid but unsigned instance_id substitution dies at the attestation signature]
PASS  neg/tampered-sig        document REJECTED at step 3 (attestation signature invalid over the rebuilt string)  [byte-flipped attestation.sig rejected by strict verification under any rule set]
PASS  neg/wrong-key           document REJECTED at step 5 (proof signature invalid (wrong nonce / wrong key / tampered transcript))  [proof by an unattested key fails proof-of-possession (step 5 verifies against the attested app pubkey)]
PASS  neg/missing-proof       document REJECTED at step 1 (proof object missing (recognition requires a live proof; the nonce-less mode is deleted))  [a document without a live proof is never recognition-grade (nonce-less mode deleted)]
PASS  neg/lenient-base64      document REJECTED at step 1 (app_pubkey fails the strict base64 check)  [non-canonical trailing bits: lenient decode yields the same 32 bytes, strict decode->re-encode->compare rejects]
PASS  neg/relay-port          document REJECTED at step 4 (proof.port does not equal the dialled port (relay indicator))  [blind-pipe relay of a genuine satellite on another port: signatures valid, but the proof names its OWN socket and the dialled-port comparison closes the relay (port-in-proof)]
PASS  neg/uppercase-nonce     wire gate returned 400 (expected 400)  [uppercase hex REJECTED at the wire gate, never normalized]
PASS  neg/wrong-key-id        wire gate returned 404 (expected 404)  [well-formed 16-hex that is not the instance key_id -> 404, indistinguishable from absence]

OVERALL: ALL CHECKS PASS
```

### Negative vectors (each a must-REJECT case; values exact)

| Vector | Exact value | Expected outcome (machine-observed) |
|---|---|---|
| wrong nonce | `proof.sig` = `EPX3W/Q4pbaq7m9SFD2M+/osJXTgvodV0QlJD725K0PenZSB3y3N1ukN7sj6HieIZehFHHhx3De6wxIZEnruDg==` (signed over `nonce_b_hex`; the echo stays `nonce_b`) | REJECTED at step 5 — the client's nonce governs; the echo is never trusted |
| tampered field | document identical except `instance_id` = `8b573825-1fae-4e28-9031-96171ab90731` | REJECTED at step 3 — grammar-valid, but the attestation no longer covers it |
| tampered signature | `attestation.sig` = `Yra+SfatkTzl4DL33UtBahYYPnslZgHJrKvhQik4EIGT+6cgGZdTVuLque+ckL4Mj6hUL+QUR+np1oIs3IvEBA==` (last byte ^ 0x01) | REJECTED at step 3 — strict verification rejects under any rule set |
| wrong key | `proof.sig` = `WmY7VsZgUXFcNF1tW+yLu0eH637TDABFTl2hgG5MN4tAsGeNDjW2MDBg94gDnGGTF14B8aA2z6JHbbf567ayDw==` (impostor key `qoGMDthgiqHsfjZsHRvBy4nxN45uDdP5y8mfYFzgaqU=`) | REJECTED at step 5 — proof-of-possession failure against the attested app pubkey |
| missing proof | document identical except the `proof` object removed | REJECTED at step 1 — the nonce-less mode is deleted; recognition requires a live proof |
| lenient base64 | `app_pubkey` = `QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAV=` (lenient decode = same 32 bytes; re-encode differs) | REJECTED at step 1 — strict decode → re-encode → compare |
| relay port | `proof.port` = `9999` with a proof re-signed over it (a GENUINE satellite on another socket); dialled port = 7401 | REJECTED at step 4 — signatures valid; the dialled-port comparison closes the relay |
| uppercase nonce | `nonce` param = `D782F50DBA7795488D1C646BCD906C9016A28B0BD7B2A88D` | wire gate: HTTP 400 — uppercase hex REJECTED, no normalization |
| wrong key_id | `key_id` param = `001115f622565cc8` (well-formed 16-hex, but not the instance key_id) | wire gate: HTTP 404 — indistinguishable from absence |

(Plus the mint-flow negative: a mint self-signature by a third key is
rejected under the app pubkey — §4's verify-before-sign, machine-checked
above.)

### Document example (§6's shape, filled with these exact vector values)

```json
{"proto": "mg-satellite-2",
 "instance_id": "c80a7982-8a94-479d-ae7f-4d11c188a898",
 "role": "satellite",
 "app_pubkey": "QmOu/x2yLb/6u5SDs6TUemSBGnaXdVXGz4euOBaEfAU=",
 "key_id": "001115f622565cc8",
 "attestation": {"instance_pubkey": "tURmL1sGbqGQN9LBC9Iq8q45q4lrKTSchSt1AfGrT34=",
                 "sig": "Yra+SfatkTzl4DL33UtBahYYPnslZgHJrKvhQik4EIGT+6cgGZdTVuLque+ckL4Mj6hUL+QUR+np1oIs3IvEBQ==",
                 "issued_at": "2026-12-28T00:00:00Z", "expires_at": "2027-03-28T00:00:00Z",
                 "ext": {}},
 "proof": {"port": "7401", "nonce": "d782f50dba7795488d1c646bcd906c9016a28b0bd7b2a88d",
           "sig": "kq18C+VlAyPHlW87WKIj6HV4Kc/H0+wporHmkEaEZaiu13xkOP9/44nAJdAvG3x8IWw1GdJSteAfy3yuw/TQAA==",
           "ext": {}}}
```

## 12. Open questions

1. **Rotation certificate** — the old instance key signs the new one,
   carried by the satellite, so offline PWAs could follow an
   instance-key rotation without the verified core lane; §6's re-pin
   rule currently leaves a rotated-while-offline satellite
   unrecognized until BOTH re-pin and re-attest complete. Design-pass
   question (raised by the review's re-pin finding).
2. **Per-app scoping** — whether attestations ever need per-app
   scoping (v1: one satellite per device, role only; the `ext` slot
   leaves room without a format bump).
3. **Android key attestation as optional hardening at registration**
   (recorded as a considered option, review B3): hardware key
   attestation works sideloaded (no Play dependency — it is a pure
   platform/KeyMint feature), verifies OFFLINE against pinned Google
   roots plus a cacheable revocation list, and binds the package name
   + signing-cert digest. NOT required in v1 — the attestation chain
   to the pinned instance key is the trust anchor. If adopted: gate
   enrollment on `attestationSecurityLevel ∈ {TrustedEnvironment,
   StrongBox}` (StrongBox = P-256 only, §3) and `attestationApplicationId`
   matching.
4. `provisional(2026-12-28):` default port 7401 + the
   port-persistence/discovery rules (§5).
5. **Clock-skew policy for the degraded indicator's display** — expiry
   no longer gates recognition (A8), so skew now affects only when
   DEGRADED starts showing.
6. `provisional(2026-12-28):` attestation lifetime default (90 d) +
   re-attestation cadence (≤30 d remaining) — hygiene tuning now that
   expiry is a hint.
7. **Desktop satellites** (Electron shell serving the same protocol) —
   future; the recognition rule is universal but nothing
   desktop-specific is designed here.

## Change log from v0.1 (review triage)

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
