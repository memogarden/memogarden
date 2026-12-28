# Spec v0.3 authoring brief — satellite handshake (final draft for ratification)

**Status:** authoring brief for the v0.3 rewrite, assembled 2026-12-28
from the round-2 review (Opus) triage against full MemoGarden context.
Supersedes the v0.2 brief. Deliverable:
`plan/satellite_handshake_specification_v0_3.md`. The v0.2 draft stays
untouched on disk (history); v0.3 supersedes it in its header.

## Inputs (all committed on the branch)

1. `plan/satellite_handshake_specification_v0_2.md` — the BASE TEXT:
   v0.3 is a revision of this document (keep its voice, structure, and
   everything not changed below; renumber sections as needed and say so
   in the change log).
2. `notes/satellite-handshake-review-opus-2026-12-28.md` — round-2
   review verbatim (the triage below keys to its numbering).
3. `notes/satellite-handshake-review-fable-2026-12-28.md` — round-1
   review (already dispositioned in v0.2's change log; carry those rows
   forward unchanged).
4. `notes/offline-first-review/phase2/platform-facts-chrome-lna-webcrypto-2026-12-28.md`
   and `.../platform-facts-android-keystore-2026-12-28.md` — verified
   facts (still authoritative; the LNA enforcement-state wording below
   replaces one stale-prone sentence).
5. `plan/rfc_018_app_enrollment_v1.md` (R3: enrolled keys "can carry
   expiry like any key" — i.e. may deliberately carry NONE),
   `plan/rfc_001_security_operations_v5.md` (API-key auto-rotation 30d
   DEFAULT), `plan/rfc_004*` (provider manifest, §12.2 register verb),
   parent spec, direction note — as cited.

## Review-round-2 triage (dispositions — binding for v0.3)

Round-1 items are all already dispositioned in v0.2; the rows carry
forward. Round-2 (Opus) dispositions, triaged WITH MemoGarden context
Opus lacked:

### Settle-before-coding items — ALL ACCEPTED, two with memo

- **O1 (A5 gap; capability) — ACCEPTED, extends the A5 ruling.** The
  operator's A5 defer ruling addressed who may BE a satellite
  (enrollment) and deferred client-auth-with-identity-layer; it did not
  weigh the DATA-API write direction. Opus's Soil argument lands with
  MemoGarden's own values (Soil append-only; writes draining to Core
  under the satellite's API key would record the WRONG ACTOR
  permanently — breaking the auditability commitment and Core-as-
  write-truth). v0.3 adds the **satellite capability** (design below)
  as the data-API access gate. This is NOT the deferred identity-layer
  client authentication (that remains deferred, §13/§8 wording kept):
  it is a core-signed per-app capability minted at pin acquisition —
  no new identity infrastructure, offline-verifiable, and it IS the
  preflight-forcing header. Flagged in the change log as an A5
  refinement awaiting operator lookover.
- **O2 (CSR + SPKI in mint) — ACCEPTED.** Registration payload gains
  the P-256 TLS key's CSR (KeyStore-signed); the mint string becomes
  v2 carrying the TLS SPKI hash so the identity key vouches for the
  TLS key; core sets SANs itself (IP SAN 127.0.0.1 ONLY — CSR-requested
  SANs ignored, never honored).
- **O3 (taxonomy implementability) — ACCEPTED.** Pre-response failures
  (refused / TLS fail / missing CORS / LNA denial / hang) are ONE
  in-browser outcome: fetch() gives no distinguishing signal. v0.3's
  model: UNREACHABLE (single pre-response state; normative client
  timeout folds hangs in; LNA-denied separated via the permissions
  query where available); distinct outcomes exist ONLY once an HTTP
  response arrives. A port squatter presents as absence — stated as
  the honest consequence, not papered over.
- **O4 (lifecycle) — ACCEPTED.** New lifecycle subsection: foreground
  service with `specialUse` type (dataSync REJECTED — 6h/day budget);
  freezer reality (~10s after cached → frozen; a frozen listener can
  accept TCP then hang read) covered by the normative client timeout;
  persistent notification per foreground-service rules.
- **O5 (ext broken) — ACCEPTED, redesign.** ext becomes an EXACT
  STRING (byte-exact JSON object serialization; `{}` in v1 documents);
  ext_hash = sha256 of the string VALUE bytes (the decoded string, not
  its JSON-escaped transport form). Verifier policy: unknown ext keys
  IGNORED unless marked critical — an ext key listed under
  `"critical": [...]` that the verifier does not understand → REJECT;
  unknown non-critical keys → accept and ignore (hash still protects
  against stripping/downgrade: any ext change breaks the signature).
  ALL signed strings carry ext_hash — the mint string becomes v2
  (fixes the §3 contradiction). Document `proto` → `mg-satellite-3`
  (the ext field type changed from object to string).
- **O6 (native clients) — ACCEPTED as EXCLUSION.** v1 client class =
  the device's platform PWAs ONLY. Native apps: no Origin by default
  (v0.3 makes Origin REQUIRED + allowlisted server-side — browsers
  always send it on cross-origin fetches) and API 24+ apps ignore
  user-installed CAs unless network-security-config opts in. A native
  client profile = open question (future).

### Claims that don't hold — ALL ACCEPTED

- **O7:** the 404 claim becomes "indistinguishable from an unknown
  path on an unknown-but-CA-certified server" (TLS completes first,
  the leaf is visible); cert subject/issuer kept NON-IDENTIFYING
  (opaque serial, no device name in subject) — CA policy line.
- **O8:** normative gate order Host → Origin → key_id → nonce (a 400
  from nonce validation must never precede the key_id 404 — else the
  400 itself reveals a satellite lives there).
- **O9:** "recognition survives indefinite offline" SCOPED: the
  ATTESTATION no longer gates recognition (A8 stands), but other
  long-offline horizons are recorded honestly: TLS leaf validity
  (re-issued on core contact; ≈5y precedent), device clock (TLS
  validation), and the drain path — RFC-001 v5's 30d auto-rotation
  DEFAULT would kill drain at day 30; therefore the RFC-018
  registration profile for satellites MINTS THE API KEY WITH NO
  EXPIRY (R3 permits: "can carry expiry like any key"; revocation
  remains the compromise story). Record as an RFC-018 amendment
  point + operator-approval detail.
- **O10:** CA policy: the internal CA issues IP SAN 127.0.0.1 leaves
  ONLY to registered satellites (CA software refuses such requests
  outside satellite registration) AND carries nameConstraints
  (MemoGarden names + loopback IP) so a stolen CA key cannot vouch
  for arbitrary sites. Note the live-test dependency: confirm Chrome
  on Android enforces the constraint (Phase-0 test, handoff).
- **O11:** revocation story completed: drain refusal bounds fresh
  data, AND the satellite exposes DRAIN STATE (last successful drain,
  pending count, error state) on a capability-gated data-API endpoint;
  PWAs surface a stale/degraded indicator when the satellite has not
  drained — silent write-divergence into a retired satellite's outbox
  is made VISIBLE. New DEGRADED-STALE surface in the status model.
- **O12:** changed-key-at-known-port with a FULLY VALID chain (steps
  1–5 pass under a NEW attested key) = NOTICE ("satellite key changed
  — reinstall or rotation?"), not ALARM: a valid new key means the
  core attested it — operator consent is the anchor, so this is
  routine (reinstall) not attack. ALARM remains only for bad
  signature under the right instance.
- **O13 (strict Ed25519) — ACCEPTED with reasoning recorded.** Opus
  tested: mainstream verifiers accept small-order keys with forged
  sigs (zip215-adjacent leniency in practice). The attack surface
  closes at the MINT: every pubkey a PWA ever verifies against (app
  key via attestation; instance key via the pin) passed through Core —
  Core-side mint/pin validation rejects small-order/non-canonical
  pubkeys (normative there). PWA-side: keep "state your rule" +
  best-effort note; DROP the normative PWA MUST-strict (unenforceable
  across WebCrypto engines, and made redundant by mint-time hygiene +
  transcript binding). Vector note updated: the tampered-sig negative
  still fails under any rule set; a small-order-key vector becomes a
  MINT-side negative (core rejects at mint).
- **O14 (vector gaps) — ACCEPTED, critical.** The suite missed
  verifier-side mutations — the serious one: verifying the attestation
  against the DOCUMENT's instance_pubkey instead of the PINNED key
  (accepts a rogue instance outright = the MITM this spec exists to
  stop). v0.3's suite adds: rogue-anchor self-consistent document
  (third instance key signs everything; document's anchor field
  matches its own sig — MUST fail at step 2), attested-but-wrong-
  instance_id (step 4), wrong proto, wrong role, malformed timestamp,
  malformed port, non-empty ext (both policies: unknown non-critical
  → accept+ignore; unknown critical → reject), CSR self-sig negative,
  small-order pubkey mint negative, plus the capability-vector set.
  All derived from the PUBLISHED seeds (deterministic).

### Smaller clarifications — ALL ACCEPTED

- **O15:** storage = IndexedDB everywhere (pins, capabilities, outbox)
  — service workers cannot read localStorage.
- **O16:** 400/404/error responses carry the SAME CORS headers
  (`Access-Control-Allow-Origin` + `Vary: Origin`) or the PWA cannot
  read them; OPTIONS preflight answered normatively (ACAO + ACAM +
  ACAH including `Authorization`).
- **O17:** normative client fetch profile: `credentials: "omit"`,
  `redirect: "error"`, `cache: "no-store"`, plus the timeout —
  cookies on 127.0.0.1 are NOT port-scoped, redirects must never
  forward handshake queries outward, no caching of identity docs.
- **O18:** port grammar = 1–65535 decimal; v1 = ONE satellite per
  device (dev/prod satellites on one phone collide by design —
  EADDRINUSE surfaces it); candidate order pinned: fresh fragment →
  persisted port → default 7401; 7401–7409 auto-fallback = open
  question.
- **O19:** recognition points redefined per EXECUTION CONTEXT: each
  service-worker start that begins satellite operations, each page
  (re)foregrounding, persisted-port validation, degraded recovery —
  "session start" (SW restart constantly) is gone.
- **O20:** CSP note: platform PWAs' `connect-src` must include
  `https://127.0.0.1:*` (client-platform amendment point).
- **O21:** CA nameConstraints (folded into O10 above).
- **O22:** LNA wording de-staled: "the permission covers local →
  loopback; enforcement state varies by Chrome version — code against
  the grant" (no snapshot-prone 'currently unenforced' claim).

### Platform risks — RECORDED (new §Platform risks, non-normative)

- Android 17 loopback: Vivo beta notes say both apps must declare
  `USE_LOOPBACK_INTERFACE`; Google's current page blocks only
  cross-profile traffic — unresolved for targetSdk 37; TEST before
  raising targetSdk (Phase-0/handoff item).
- Android 17 LAN: targeting SDK 37 adds a runtime permission for LAN
  drain.
- Singapore sideload developer verification (began 2025-09-30:
  participating stores; free hobbyist tier ≈20 devices; ADB installs
  remain) — watch item for the sideload-only platform (RFC-018 §12).
- The one-day real-phone test gates RATIFICATION (not drafting): (a)
  Chrome accepts the user-CA leaf on 127.0.0.1, (b) KeyStore-backed
  TLS serving, (c) SW fetch after a foreground grant, (d) frozen vs
  killed listener behavior. "Those four decide whether the A2 ruling
  survives." → handoff Phase 0.

## New design: the satellite capability (O1)

- **What:** a core-signed per-app access capability. Canonical string
  `mg-satellite-capability-v1:<instance_id>:<participant>:<scopes>:<issued_at>:<expires_at>:<ext_hash>`
  signed by the INSTANCE identity key. `participant` = the platform
  app slug (billy/tada/readly/artilab/…); `scopes` = comma-separated
  ordered vocabulary `read,outbox` in v1 (read = cached reads;
  outbox = enqueue writes; drain-state reads ride `read`).
- **Mint:** at PIN acquisition per origin — the PWA completes the core
  handshake + authentication over the verified core lane (BFF session
  identifies the app → participant), the core returns the capability
  in the same response flow. Re-minted on every core contact (the PWA
  talks to core anyway when reachable); per-origin (each origin's
  verified lane mints its own).
- **Semantics (A8-consistent):** expires_at is a HYGIENE hint — a
  lapsed capability surfaces DEGRADED, never a lockout: the satellite
  accepts lapsed-but-valid-signature capabilities (same-device,
  offline-first: expiry bounds little, availability matters — the
  long-offline trap must not return through the capability door).
  Short default (7d `provisional`) keeps staleness visible via the
  DEGRADED indicator. Revocation: core contact refreshes; drain
  refusal + drain-state exposure bound a retired satellite (O11).
- **Transport:** every data-API request carries
  `Authorization: MG-Satellite <capability-doc-json>`; Authorization
  is a custom header → ALL writes are non-simple → preflight → the
  satellite's OPTIONS/Origin rules bind (O17/O16 compose). The
  satellite verifies offline (holds the instance pubkey), checks
  scopes per route, and STAMPS the participant into outbox entries so
  Core records the TRUE actor at drain (the audit fix).
- **Handshake unchanged:** the identity endpoint stays
  capability-free (recognition only; key_id gate stands).
- **Data-API note:** the data API surface itself remains the satellite
  design pass's scope (v0.2's boundary kept) — this spec defines the
  ACCESS GATE (who may call, how verified), not the verbs.
- §8 (threat model) rewrite: "client authentication absent" becomes
  the capability story — the data API is capability-gated (a hostile
  app without a capability is rejected; stealing one requires reading
  Chrome's per-origin IndexedDB = device compromise, out of model);
  the deferred identity-layer authentication stays deferred (the
  capability is access control, not identity federation); wild-west
  framing narrowed accordingly, ruling attribution kept.

## Canonical strings v0.3 (regenerate affected vectors)

- Mint (bumped): `mg-satellite-mint-v2:<instance_id>:<app_pubkey_b64>:<tls_spki_hash_hex>:<ext_hash>`
  (tls_spki_hash = lowercase hex sha256 of the DER SubjectPublicKeyInfo
  of the P-256 TLS key; ext_hash of `{}`).
- Attestation: `mg-satellite-attestation-v2:…` — STRING UNCHANGED from
  v0.2 (it already carried ext_hash; the ext-semantics refinement
  changes verifier POLICY, not the string).
- Proof: `mg-satellite-proof-v2:…` — UNCHANGED.
- Capability (new): as above, v1.
- Document `proto` = `mg-satellite-3`; attestation.ext and proof.ext
  become STRING fields (`"ext": "{}"`); capability documents carry ext
  the same way.

## Vector plan (machine-verified; all from the PUBLISHED seeds)

Script v2 at `/tmp/sat-vectors-v03/generate_vectors.py` (create dir;
absolute paths; delete nothing; do not modify /tmp/sat-vectors/ —
leave round-1 artifacts in place). Library: `cryptography` (worked
bare last time). Derive the SAME Ed25519 keys from the published
seeds (instance 78fb…, app 5ef2…, impostor 5246…; same nonces a/b);
derive the P-256 TLS keypair deterministically from a NEW published
seed (print it; document the derivation: scalar = SHA-256(seed) mod n
rejection-free reduction is acceptable — state exactly what was done);
derive a FOURTH Ed25519 keypair (rogue instance, for the
rogue-anchor vector) from its own new published seed. Generate + sign:
mint v2, attestation (unchanged string — re-sign with instance key,
same sig as v0.2 expected), proof (same), capability v1, CSR self-sig
coverage (the mint self-sig by the app key covers mint v2). Machine-
verify end-to-end per v0.3's ordered steps, the A8 degraded flow, the
capability flows (valid, lapsed-accepted, wrong-scope-rejected), and
every negative at its expected step (the full O14 list + O13's mint-
side small-order rejection + uppercase nonce 400 + wrong key_id 404
wire gates). Embed verbatim output in §"Test vectors". Sanity: no
live-dev instance id anywhere; every §"Test vectors" value byte-
matches the script output; prose templates substitute exactly.

## Structure + voice

- New file `plan/satellite_handshake_specification_v0_3.md`; header:
  v0.3 DRAFT — FINAL FOR RATIFICATION pending the Phase-0 phone test;
  supersedes v0.2 (round-2 review). Keep v0.2's skeleton + voice;
  renumber freely (v0.3 inserts: the capability section after
  attestation/registration; the lifecycle subsection in
  implementation notes; §Platform risks (non-normative) near the
  end). Change log at the end carries BOTH rounds: round-1 rows
  carried forward verbatim from v0.2, round-2 rows keyed to the Opus
  numbering (O1–O22 + platform risks) with the dispositions above —
  note explicitly where a disposition EXTENDS an operator ruling
  (O1's capability note) so the lookover sees it.
- The A5/defer ruling, loopback-recognition ruling, TOFU rejection,
  loopback-only invariant, offline-capable verification — all
  inherited unchanged except where the triage above rewrites their
  wording (O9 scoping keeps the A8 ruling; §8's rewrite keeps the
  ruling attribution).

## Constraints (binding)

- Write ONLY the new spec file + the vector script under
  /tmp/sat-vectors-v03/. Do not modify any other file. Do not delete
  anything. No git commands — the parent commits.
- All inputs are committed on the branch at
  `/home/kureshii/.wt/offline-first-phase2/`.
- This brief is the authority where it conflicts with v0.2's text.
- Re-read the finished spec once and confirm: (a) both rounds' change
  log complete, (b) gate order / fetch profile / timeout appear
  normatively, (c) no "local storage" wording, (d) the §3 ext
  definition matches the vectors byte-for-byte, (e) §Platform risks
  present with the Phase-0 gate named. Fix mismatches before
  reporting done. Final message: script path, library version, what
  landed where, any deviations + why.
