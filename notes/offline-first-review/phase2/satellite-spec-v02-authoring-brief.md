# Spec v0.2 authoring brief — satellite handshake (post-Fable-review redesign)

**Status:** authoring brief for the v0.2 rewrite, assembled 2026-12-28 from
the Fable-review triage + operator AUQ rulings of the follow-up session.
Everything here is committed on
`agent/offline-first-phase2/design-threads`: this file is the
self-contained input for the authoring subagent. Deliverable:
`plan/satellite_handshake_specification_v0_2.md`.

## Inputs (all on the branch, read these)

1. `plan/satellite_handshake_specification_v0_1.md` — the spec under
   redesign (structure/voice to inherit; §10/§3 stale, §6/§7/§8 re-scoped
   below).
2. `notes/satellite-handshake-review-fable-2026-12-28.md` — the external
   review (A/B/C/D findings; all triaged below).
3. `notes/android-satellite-design-direction.md` — governing rulings
   (loopback recognition, PWA fallback, attestation direction).
4. `plan/server_identity_handshake_specification_v0_1.md` — parent spec
   (§3 encodings, §4 nonce-proof pattern, §7 pinning, §8 profiles).
5. `notes/offline-first-review/phase2/platform-facts-chrome-lna-webcrypto-2026-12-28.md`
   — VERIFIED LNA + WebCrypto facts (replaces v0.1's PNA guidance).
6. `notes/offline-first-review/phase2/platform-facts-android-keystore-2026-12-28.md`
   — VERIFIED KeyStore facts (replaces v0.1 §3's algorithm claims).
7. `plan/rfc_018_app_enrollment_v1.md` — enrollment/grant flow (§12
   HTTP-only, §6/§7 mint, R1 operator consent).

## Operator rulings (AUQ 2026-12-28 — binding for v0.2)

- **A2 data-channel binding = LOOPBACK TLS VIA THE INTERNAL CA.** The
  satellite serves `https://127.0.0.1:<port>`; its TLS certificate is
  issued by the platform's internal CA with IP SAN `127.0.0.1`; the TLS
  server key is an **EC P-256** key held non-exportably in
  AndroidKeyStore (Conscrypt serves TLS from it; the cert is replaceable
  via `KeyStore.setKeyEntry` — see facts report §6). The browser
  enforces the channel end-to-end: a relay impostor is a blind
  ciphertext pipe; a port squatter without a CA-signed cert fails TLS;
  the "connection" definition problem dissolves (no session state to
  bind). The handshake STILL runs and is still the recognition act (TLS
  binds the channel; the Ed25519 handshake binds the identity — a
  random CA-signed listener is not a satellite). Port-in-proof lands
  REGARDLESS as belt. Tradeoff recorded honestly: devices without the
  internal CA installed (tunnel-only devices) cannot validate the
  satellite's TLS and get NO satellite — they fall back to their local
  posture (never a dead end); CA distribution stays the existing
  client-platform story (browsers = installed user CA, parent spec §7).
- **A5 client authentication = DEFERRED (operator ruling, verbatim
  sense):** app access is gated on user consent for installation, hence
  operator enrollment (RFC-018) — that is the v1 access story. There is
  no app-store-equivalent gate; user-created and customised apps are
  accepted "wild west" territory for now. Client authentication (to the
  server) will be designed LATER together with the identity layer (the
  IdP convergence, RFC-018 §13). v0.2 keeps the handshake one-way
  (satellite→PWA), keeps the honest §8 note that Origin/CORS are not
  access control against native apps, and records this ruling as the
  reason. No client-auth transcript slot beyond the generic signed
  extensions hash.
- **A7 mint gating = REUSE REGISTRATION, NO NEW VERB (operator
  direction):** the app declares its TYPE in the provider manifest —
  `type: server | satellite | app` (new manifest field, RFC-004 §12.2 /
  RFC-018 amendment). A `type: satellite` registration carries a
  CSR-style possession proof: the payload includes the app pubkey plus
  an Ed25519 self-signature over the canonical mint string
  `mg-satellite-mint-v1:<instance_id>:<app_pubkey_b64>` (single-shot,
  no challenge round trip; the instance_id binding prevents cross-
  instance replay). The core verifies the self-sig BEFORE signing; the
  operator-approved registration (RFC-018 R1 review flow) is the
  consent gate — no third-party key can mint unattended. Approval
  mints BOTH the attestation (instance key signs the attestation
  string) AND the satellite's TLS leaf cert (internal CA, IP SAN
  127.0.0.1). Audit = the provider row itself (attestation ID + device
  label recorded on the row). Re-attestation (hygiene only, post-A8)
  rides the existing provider-update path (re-present same pubkey +
  fresh self-sig → fresh attestation). Key rotation = new key = new
  satellite registration (operator retires the old row), per v0.1 §4.
- **A8 expiry = DEMOTED to hygiene hint.** `expires_at` stays in the
  attestation string (compat + hygiene signal) but a lapsed attestation
  surfaces as a DEGRADED indicator, not a recognition failure.
  Recognition never fails on expiry alone. Real revocation = the core
  refusing that device's outbox drain (API-key revocation, existing
  machinery). The long-offline availability trap is gone: recognition
  survives indefinite offline. Clock-skew policy question narrows to
  the degraded indicator's display only.

## Triage outcomes (all findings — encode in v0.2 + the change log)

Accepted (each becomes normative text or an explicit model statement):
1. **A1** — §7/§8 contradiction resolved by A2: the hostile-app relay
   and squatter ARE in-model; v0.2's §8 re-scopes: TLS makes the relay
   a blind pipe and the squatter a TLS failure; the handshake re-binds
   identity at recognition points.
2. **Transcript-bound proof v2** — proof covers nonce + instance_id +
   port + attestation hash + extensions hash. Canonical strings v2
   (below). Domain-sep prefixes carry the version; NO negotiation (keep
   v0.1's stance). Nonce grammar: 32–128 lowercase hex chars (16–64
   bytes entropy), REJECT uppercase (no normalization).
3. **Canonical strings v2** (regenerate vectors):
   - Mint: `mg-satellite-mint-v1:<instance_id>:<app_pubkey_b64>`
   - Attestation:
     `mg-satellite-attestation-v2:<instance_id>:satellite:<app_pubkey_b64>:<issued_at>:<expires_at>:<ext_hash>`
     (ext_hash = lowercase hex sha256 of the canonical ext JSON; ext =
     `{}` → hash of the 2-byte string `{}`)
   - Proof:
     `mg-satellite-proof-v2:<nonce_hex>:<instance_id>:<port>:<attestation_hash>:<ext_hash>`
     (port = decimal listening port as served from the satellite's OWN
     bound socket, never the Host header; attestation_hash = lowercase
     hex sha256 of the exact attestation canonical string)
   - ext is a JSON object of future extensions, `{}` in v1 documents;
     its hash is inside every signed string so future fields don't
     force a format bump.
4. **Pin field grammars BEFORE rebuild rules** — canonical UUID
   (lowercase, 8-4-4-4-12), timestamps exactly `YYYY-MM-DDTHH:MM:SSZ`
   (RFC 3339 subset — not arbitrary offsets), base64 = exactly 44 chars
   standard alphabet with padding. Grammars are wire rules; rebuild
   from parsed fields only after grammar checks pass.
5. **Drop unimplementable verification** — no duplicate-key-fail
   requirement (JSON.parse takes the last key; rebuild-from-fields
   makes duplicates harmless); strict base64 = decode → re-encode →
   compare (atob is lenient).
6. **Ed25519 verifier strictness normative** — RFC 8032 strict
   (canonical S, reject non-canonical/small-order points); note ZIP-215
   divergence exists in some libs; implementations MUST state their
   rule; the vectors pin the accepted set.
7. **Host check + server-side Origin rejection normative** — satellite
   MUST reject any Host except `127.0.0.1:<port>`; MUST reject
   mismatched Origin server-side (CORS only withholds responses —
   simple requests still execute); data-API writes MUST require a
   non-simple content type or custom header so blind simple-request
   writes die in preflight.
8. **Re-pin rule** — satellite-side evidence NEVER prompts a re-pin:
   anchor mismatch surfaces only as "satellite unrecognized"; re-pin
   flows start ONLY from the verified core lane. (Rotation certificate
   idea = §12 open question for the design pass.)
9. **Failure taxonomy** — closed port / not-a-satellite (wrong key_id
   → 404; wrong shape) / wrong instance (anchor mismatch) / degraded
   (lapsed attestation, post-A8) / bad signature. Alarm ONLY: bad
   signature under the right instance, and a changed key at a known
   port (previously recognized (port, key_id) changes). Everything
   else = absent/degraded status, no alarm.
10. **C3** — nonce-less mode DELETED; missing/malformed nonce → 400.
    v0.1 §6's wire rules and its nonce-less paragraph contradicted
    each other; the mode had no consumer (recognition always needs a
    proof) and handed a stable identifier to any caller.
11. **C4** — the request MUST carry the pinned instance `key_id`;
    mismatch → 404 (indistinguishable from absence — blunts cross-app
    fingerprinting; only enrolled callers can elicit the document).
12. **Discovery tightening** — §5 distinguishes closed-port (absent)
    from failed-verification; handoff port travels in the URL FRAGMENT,
    never the query (no server, history, or Referer reach); the
    satellite app surfaces EADDRINUSE in its UI (only it can tell a
    squatter from absence).
13. **Per-origin pins + persistent storage** — tunnel and LAN names are
    different origins with separate storage; each acquires its own pin;
    PWAs request persistent storage (eviction guard).
14. **Vectors** — REGENERATE (strings changed): published Ed25519
    seeds (deterministic signing side), SYNTHETIC instance_id (v0.1's
    live dev id `740d1e18-…` must NOT appear), positive vectors for
    all three v2 strings + the full identity document, NEGATIVE
    vectors (wrong nonce / tampered field / wrong key / missing proof
    / lenient base64 / uppercase nonce — each a must-REJECT case),
    machine-verified. Fix v0.1 §6's dangling "Cache-Control: no-store
    above" reference — state the response-header requirement
    explicitly in the wire rules.
15. **§3 rewrite per KeyStore facts** — Ed25519 app identity key:
    AndroidKeyStore framework support = API 35+ (Android 15); TEE-
    mandated only on KeyMint 2.0+ hardware (verify via attestation,
    never assume); NEVER StrongBox (KeyMint spec prohibits Curve25519
    in StrongBox — "StrongBox/TEE where available" was wrong; StrongBox
    = P-256 only). TLS key = EC P-256 in AndroidKeyStore (also
    non-exportable), separate from the identity key (different
    algorithms, different roles). State the device requirement
    honestly (the platform's target device is Android 15; older
    devices are future work / out of scope v1).
16. **§10 rewrite per LNA facts** — PNA guidance DELETED (dead since
    Chrome 142 shipped the Local Network Access permission, 2025-10-28
    — do not rely on PNA preflight headers). Replace with: the
    `loopback-network` permission (public-origin PWAs are prompt-gated
    for 127.0.0.1 fetches; LAN-origin → loopback is currently unenforced
    in Chromium but planned — code against the grant); the permission
    fires only from a foreground document (NEVER from a service
    worker — SW-initiated loopback fetches fail as network errors
    without a prior grant) → normative "grant first, drain later"
    pattern: the first foreground visit triggers the prompt with a real
    loopback fetch, background outbox drains require a previously
    granted origin, denial = a new failure state in the inventory (with
    remediation UI), ungranted SW drains fail fast and queue.
17. **Key attestation (Android) recorded as a considered option** —
    hardware key attestation works sideloaded (no Play dependency),
    verifies offline against pinned Google roots + a cacheable
    revocation list, and binds package name + signing-cert digest. NOT
    required in v1 (the attestation chain to the pinned instance key
    is the trust anchor); recorded in §12 as optional hardening at
    registration.
18. **RFC-018 §12 note (required by the handoff)** — state explicitly:
    TLS on the satellite is HTTP over TLS (a transport security layer
    on the SAME HTTP contract), not a second transport and not a
    parallel truth; §12 bans OS-native side channels, and the binder-
    shim precedent (transport + consent forwarding to the HTTP API)
    is unaffected.
19. **Parent-spec alignment note** — the satellite proof string changes
    independently of the parent's `/-/identity` proof (different key,
    different actor); the parent's §8 loopback profile (plain HTTP +
    nonce proof for the CORE's own loopback surface) is unchanged; the
    satellite profile TIGHTENS the loopback posture for the satellite
    class (TLS required) — record as a deliberate per-class profile.

Kept as-is (reviewer endorsed): the key chain, rebuild-not-split
canonicalisation, never trusting `proof.nonce` (echo only), versioned
domain-separation prefixes, `key_id` decorative in the DOCUMENT (the
REQUEST key_id gate is new, #11), "absence is never a dead end".

## Structure + voice

- New file `plan/satellite_handshake_specification_v0_2.md`; header
  marks v0.2 DRAFT, supersedes v0.1 (review-driven redesign), NOT
  ratified, date 2026-12-28. Leave the v0.1 file untouched.
- Inherit v0.1's section skeleton and voice (honesty-of-record,
  normative MUST/REJECTED, `provisional(2026-12-28):` markers where a
  value stays provisional — e.g. port 7401) with the re-scoped
  sections: §3 (two keys: identity + TLS), §4 (attestation + TLS cert
  issuance at registration, A8 demotion), §5 (discovery: fragment
  handoff, closed vs failed distinction), §6 (handshake over TLS +
  wire rules + verification order + taxonomy + surfacing + re-pin),
  §7 (freshness/relay: TLS channel + handshake cadence — recognition
  points: session start, persisted-port validation, degraded recovery;
  no per-request handshake claim), §8 (threat model per A1/A2/A5
  rulings), §9 (relationships: + RFC-004/018 register + manifest type),
  §10 (implementation: LNA, CORS, Host/Origin, writes, EADDRINUSE,
  persistent storage, cert lifecycle), §11 (vectors v2), §12 (open
  questions: rotation certificate, per-app scoping, Android key
  attestation as optional hardening, port allocation, clock-skew for
  the degraded indicator, desktop satellites).
- The handshake endpoint becomes `https://127.0.0.1:<port>/mg-satellite/identity?nonce=<nonce_hex>&key_id=<instance_key_id>`.
- Change log: a short §"Change log from v0.1 (review triage)" table at
  the end — one row per review finding (A1–A2, A5, A7, A8, B1–B3,
  C-items, D-items) with disposition + where it landed.

## Vector generation (machine-verified — REQUIRED)

- Write a throwaway python script under `/tmp/sat-vectors/` (NOT in the
  repo; absolute paths; do NOT delete the directory at the end — the
  parent re-runs it). Use `pynacl` or `cryptography` (check which is
  importable; if neither, `python -m venv` + pip install pynacl).
- Generate: a synthetic instance UUID4 (must differ from
  `740d1e18-555b-4401-acdf-86622ee44af6` and look realistic), a new
  Ed25519 instance keypair + a new satellite app keypair FROM PUBLISHED
  SEEDS (print the hex seeds; derive keys deterministically), compute
  key_ids, mint attestation + proof signatures over the exact v2
  canonical strings, and emit: all seeds, pubkeys, key_ids, a synthetic
  nonce, timestamps, the three canonical strings, both signatures, the
  filled identity document JSON, and the ext hash of `{}`.
- Machine-verify in the same script: both signatures verify (strict),
  the document re-verifies end-to-end per v0.2's ordered steps, and
  each negative vector FAILS for the stated reason.
- Print every vector value; the spec's §11 embeds the script's output
  verbatim. Report the script path + the tool/library versions in the
  subagent's final message so the parent can re-run it.

## Constraints (binding)

- Write ONLY: the new spec file + the vector script under /tmp. Do not
  modify any other file. Do not delete anything. No git commands —
  the parent commits.
- All six input docs are committed on the branch; read them from the
  worktree at `/home/kureshii/.wt/offline-first-phase2/`.
- The governing rulings section above is the authority where it
  conflicts with v0.1's text (v0.1 is superseded).
- Offline-capable verification, TOFU rejected, loopback-only
  invariant, the loopback recognition ruling — all inherited
  unchanged.
