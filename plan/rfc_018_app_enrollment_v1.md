# RFC-018: App Enrollment Protocol (provider nodes and apps link to an instance) — v1 DRAFT

**Status**: DRAFT — direction and blocking decisions ratified by the
operator 2026-12-10 (direct conversation; session of record in agent
memory `memogarden-android-exploration`). No implementation started.
**Related**: RFC-010 (agent identity & attribution — the invariant this
amends), RFC-015 (operator console — the approval surface; §2.1 #6 the
trust-boundary framing this extends), RFC-011 (scopes/grants — the
review vocabulary), RFC-012 (provider accounts), memogarden-idp
(accounts.memogarden.net — future convergence, §13).

---

> **Amendment (2026-12-13, RFC-019).** `provisional(2026-12-13):` The
> consent surface is split by identity mode. In IdP mode
> (`identity = accounts.memogarden.net`), RFC-019 §6 makes the JWT-gated
> enrollment call the protocol's interface there: the operator's consent
> gesture IS the IdP device-flow approval (step-up protected), the app
> never ferries manual credentials, and the manual-credential friction
> R6's break-glass framing guarded against is dissolved in that mode.
> This RFC's console-registration-approval flow (§6 review card) remains
> the enrollment surface for localhost mode (`identity = none`). The
> principles carry forward unchanged: R1 (consent required), R3
> (approval mints the key, grants-scoped), R4 (URL-addressed instance);
> R6's break-glass role is recast accordingly. See
> `plan/rfc_019_authn_authz_v0_1.md` §6.0 and §14. Body text below is
> preserved as drafted (§11's break-glass framing reads as the
> localhost-mode path under this amendment).

> **Amendment (2026-12-26, offline-first stance).** Two ruled layers
> (`notes/offline-first-stance.md`; rulings of record 2026-12-26):
>
> 1. **Identity pinning (§5/§6)** — the server-identity handshake
>    thread: apps verify MemoGarden server identity before attempting
>    connection. Enrollment is where instance identity anchors — the
>    minted Agent + key already pin the instance, `/-/health` advertises
>    `instance_id`, and the client-platform spec's connection registry
>    fails closed on `instance_id` change. Protocol design lands in the
>    offline-first planning session.
> 2. **§5 / R4 (instance addressing)** — the ruled three-tier naming
>    (`memogarden.localhost` / `memogarden.local` + `.internal` /
>    `memogarden.net`) supersedes "managed per-user hostname" as the
>    remote-tier shape; LAN instances are addressed by the LAN tier.
>    Enrollment itself may stay online-time (RFC-019 §6.4); reconnect
>    is offline-capable and MUST stay so.

> **Amendment (2026-12-28, offline-first Phase 2 — Thread A: enrollment identity pinning).**
> Rulings of record:
> `notes/offline-first-review/rulings-of-record.md` §"Phase-2 thread
> resolutions (2026-12-28)" (commit `0aa51a8`); protocol spec of record:
> `plan/server_identity_handshake_specification_v0_1.md` (its §7 is this
> amendment's wire detail).
>
> 1. **§6 step 5 (Complete)** — the single-show completion payload gains
>    a `server_identity` block: {`instance_id`, `pubkey`, `key_id`,
>    `tls_ca_fingerprint`, `tls_leaf_fingerprint`}. This is the
>    instance's PUBLIC metadata, served by the instance — NOT an
>    operator-minted grant (§7's mint list is unchanged). The app records
>    it as pins.
> 2. **§5 (linking model)** — the app's one prior fact (knows only the
>    instance URL) is unchanged. First contact MAY capture the public
>    identity document as a TOFU-style pre-pin; the completion payload's
>    `server_identity` MUST match the captured pin — mismatch = abort +
>    operator surface. Enrollment completes only over a pin-grade channel
>    (spec §8: TLS with CA-chain validation).
> 3. **§9 (trust invariants)** — the pin set (instance_id + pubkey + CA
>    fingerprint) is fail-closed: any change at a known URL surfaces to
>    the user and requires an explicit user-confirmed re-pin gesture
>    (extends the client-platform spec's §8.1 fail-closed rule to the
>    full pin set; never auto-re-pin). Re-enrollment remains the recovery
>    path for legitimate server replacement (§5).
> 4. **§12 (HTTP-only) stands** — the handshake rides the same transport;
>    no second transport. Over loopback or TLS-terminated surfaces the
>    completion payload is pin-grade; a plain-HTTP hop (none exists in
>    the landed topology: the LAN proxy is TLS-only, the core
>    loopback-only) would reduce it to discovery-grade (spec §8's
>    verification profiles).

> **Amendment (2026-12-28, offline-first Phase 2 — satellite
> registration profile). FLAGGED FOR OPERATOR LOOKOVER.** Protocol
> spec of record: `plan/satellite_handshake_specification_v0_3.md`
> (its §4 mint lane + CA policy and §5 capability are this amendment's
> wire detail). Item 3's no-expiry key profile is that spec's §14.10
> operator-approval detail; §5's capability carries the same lookover
> flag in the spec itself.
>
> 1. **§6 step 1 (Request) — satellite payload.** A registration whose
>    manifest declares `type: satellite` (the RFC-004 §12.2 amendment)
>    additionally carries: the app pubkey, an Ed25519 self-signature
>    over the mint string v2 (`mg-satellite-mint-v2` — binds
>    instance_id + pubkey + TLS SPKI hash; the instance_id binding is
>    the anti-replay anchor), and the TLS key's P-256 PKCS#10 CSR.
>    **Verify before sign**: the core verifies the mint self-sig, the
>    CSR self-sig, and the CSR-SPKI ↔ mint-string SPKI binding BEFORE
>    storing anything as mintable — any failure rejects closed. The
>    claimed pubkey passes a small-order / canonical-encoding check at
>    mint (spec §12 pins the identity encoding as must-REJECT,
>    `neg/mint-small-order`).
> 2. **§6 step 4 (Mint) — what satellite approval mints.** The
>    **attestation**: an instance-key-signed
>    `mg-satellite-attestation-v2` document, 90 d default validity
>    (`provisional(2026-12-28)`, spec §4/§14.6). The **TLS leaf**:
>    issued by the internal CA with IP SAN `127.0.0.1` ONLY — SANs
>    requested inside the CSR are ignored, never honored — with a
>    non-identifying subject (opaque serial, no device name), per the
>    host leaf precedent (1825 d). The CA's real boundary is
>    ISSUANCE-SIDE refusal: loopback leaves are issued only inside
>    satellite registration. NameConstraints stay as non-browser
>    defense-in-depth — Chrome does not enforce them on user-store CAs
>    (Phase-0 P-nc, resolved negative; probe trail in
>    `notes/offline-first-review/phase2/phase0-spike/results.md`).
> 3. **The satellite API key carries NO EXPIRY** — this resolves §18
>    OQ#1 for the satellite class. R3 permits enrolled keys that carry
>    none ("can carry expiry like any key"); RFC-001's 30-day
>    auto-rotation default is NOT applied (day-30 rotation would sever
>    the drain path of a long-offline satellite — the long-offline trap
>    returning through the key door, spec §4). Revocation remains the
>    compromise story (existing key machinery).
> 4. **Re-attestation and rotation.** Re-attestation rides the existing
>    provider-update path (same pubkey, fresh mint-string self-sig);
>    key rotation = a NEW satellite registration, the operator retiring
>    the old row (§18 OQ#4's one-tap-replace recommendation applies).

## 1. Summary

Linking an app to a MemoGarden instance becomes an **operator-consented
grant flow**, shaped like an OAuth authorization grant. The app
initiates: pointed at the instance's URL, it submits a **registration
request** describing itself and the access it wants. The request lands
pending on the server — visible on the operator console — and the
operator reviews the requested scopes and approves (or shrinks, or
rejects) through the admin surface. Approval **implicitly mints** the
app's credential: a provider row and an API key carrying exactly the
approved access. The app completes the flow and learns its key once.

The existing JWT-gated registration endpoints remain exactly as they are
today, recast as the protocol's **break-glass fallback**: an operator or
agent may still drive them by hand, with the deliberate friction of
manual credential handling. Normal linking is app-driven; the operator's
involvement collapses to one review-and-approve gesture.

## 2. Ratified decisions (operator, 2026-12-10)

| # | Decision |
|---|----------|
| R1 | **Operator consent is required** for linking an app — modeled on OAuth app grants: the user links the app to their instance, receives a registration request, reviews allowed scopes, approves through their admin surface. |
| R2 | The admin surface (operator console) is the approval surface; **approval can require JWT** (operator sovereignty on the review act). |
| R3 | Approval **implicitly mints the app's API key**; the existing key machinery (expiry, revocation, restriction) applies unchanged — enrolled keys can carry expiry like any key. |
| R4 | The instance is addressed by **URL** (a managed per-user hostname under the MemoGarden domains, or the operator's own custom domain). |
| R5 | The protocol is **HTTP-only for now** — local apps use network calls like every other MemoGarden consumer (rationale and future seam: §12). |
| R6 | The registration endpoints become **the protocol's interface**, not an operator handle; direct operator/agent use is break-glass with intentional friction. |
| R7 | A **new RFC** records the mechanism (this document); the approval-mechanism choice (button, pairing code, …) was delegated to this RFC's recommendation (§8). |

## 3. Motivation

Today, linking an app means an operator minting keys and registering
provider rows by hand through JWT-gated endpoints — four manual steps
per device, each a curl-shaped dance with a 30-day JWT. That is correct
as a trust boundary and wrong as a routine flow: every phone, every
reinstall, every device swap pays the full cost.

MemoGarden's founding premise is that **humans and agents (and now
apps) are first-class users of the same APIs**. The manual path treats
app onboarding as an operator *task*; the grant-flow shape treats it as
an operator *decision*. The task (typing payloads, ferrying keys) moves
to the app — which is the party that knows its own identity and needs —
while the decision (what this app may do) stays exactly where the trust
boundary says it belongs.

## 4. Core principle

> **Enrollment is a grant flow, not a form.** The app proposes; the
> instance holds the proposal as inert pending state; the operator
> disposes. Nothing becomes real — no provider row, no credential, no
> grant — except as the direct, attributed consequence of an operator
> approval.

Two properties distinguish this from self-service registration:

1. **The pending request stores no usable authority.** An
   unauthenticated app can only add rows to a review queue (bounded,
   expiring); it cannot mint, grant, or escalate. Compromise of the
   app pre-approval leaks nothing.
2. **The credential is an implicit consequence, not a separate act.**
   The operator never handles key material in the normal flow: approval
   atomically creates the provider row and the key with exactly the
   approved access, and the app collects the key through the flow's
   completion step.

## 5. The linking model

An app knows exactly one thing before enrollment: the **instance URL**
(R4) — a managed per-user hostname or the operator's custom domain.
Everything else is learned through the protocol:

- The app presents the operator with a **link gesture** on first run:
  "approve this app on your instance." The operator's part is
  recognition — the review shows them a request they can tie to a device
  they are holding.
- One app links to one instance per enrollment. Re-linking to a
  different instance is a fresh enrollment (the old instance keeps its
  provider row until the operator revokes it).
- Instance addressing is expected to converge with the IdP's
  managed-subdomains ruling (memogarden-idp spec §9.3: per-user
  hostnames auto-claimed, custom domains opt-in) — this RFC depends on
  the *shape* (a stable HTTPS origin per operator) only, not on the IdP
  being deployed (§13).

## 6. The enrollment flow

Lifecycle of an enrollment, as states:

```
app                    instance                      operator
│  submit request       │                             │
│ (identity, wants) ──▶ │ PENDING (inert, TTL-bounded)│
│                       │ ── visible on console ────▶ │
│                       │                  review (JWT)│
│                       │ ◀── approve / shrink / reject│
│                       │ APPROVED: row + key minted   │
│  complete flow ─────▶ │ (pending claim, single-show) │
│ ◀── key, once ─────── │ LIVE                         │
```

1. **Request.** The app submits its proposed identity (human-meaningful
   name, device fingerprint) and its **wants**: the lanes/capabilities
   and RFC-011 scope set it needs, expressed in the same vocabulary the
   rest of the system uses. The request is unauthenticated — the app has
   no credential yet; that is the flow's premise.
2. **Pending.** The request sits inert: bounded queue depth, rate-limited
   intake, TTL expiry (§10). It renders on the operator console as a
   review card (§8). Nothing else changes.
3. **Review.** The operator sees the request in human-readable form:
   who is asking, for what, under which name. They **approve**,
   **approve with a reduced grant set**, or **reject**. Review is an
   operator act (R2: JWT-gated).
4. **Mint.** Approval atomically creates (R3): the provider row
   (push-transport shape — the enrolled app is a provider node by
   default) and the API key restricted to the approved grant set. The
   decision is attributed to the operator as actor; the chain
   request → decision → credential is one audit story.
5. **Complete.** The app finishes the flow and receives the minted key
   **exactly once** — the same single-show discipline as key creation
   everywhere in the system. An approved-but-unclaimed decision has its
   own TTL; unclaimed approvals expire and are re-reviewable rather
   than sitting as live keys nobody picked up.
6. **Live.** The app authenticates as itself: its key, its provider
   row, its grants — indistinguishable in authority and auditability
   from an operator-registered provider, because the approval flow that
   minted it *is* operator registration.

Rejected requests simply expire out of the queue; a re-requesting app
is a new review, throttled by the intake limits.

## 7. What approval mints

- **A provider row** in the push-transport shape (no server-side code;
  ingest over the push lane). Enrolled apps are provider nodes by
  default — MG Android and Terrarium Android are the first two, but the
  flow is not Android-specific.
- **An API key** carrying exactly the approved access, expressible in
  the two axes the system already has: RFC-011 scope grants (read
  visibility) and restricted-key capabilities (endpoint surface),
  plus the provider's declared lane capabilities where applicable.
  Expiry applies unchanged (R3) — a default TTL for enrolled keys is an
  open question (§18).
- **No scope policy by default beyond the ratified fail-closed default**
  (catch-all → triage). The operator refines labeling per provider via
  the existing boundary-config surface, as with any provider.

The operator retains naming authority: the review can adjust the
requested name before approving (device-scoped namespacing is an
operator convention, not a schema constraint).

## 8. Approval mechanism (recommendation)

The operator delegated the mechanism choice (R7). Recommendation:

- **Primary: the console review card with a button press.** The
  operator sees pending requests alongside the providers they already
  govern; approval is one tap behind the console's existing operator
  session (JWT, R2). No code transcription, no second device dance —
  the request names the device, the operator is holding it.
- **Optional later: pairing code as the no-console fallback.** A
  short-lived, single-use, operator-read code (the Tailscale/Syncthing
  gesture) completes the same flow from contexts where the console is
  not to hand. It rides the same mint path — a code is merely a
  capability to place *or claim* a request — so it can be added without
  redesign. Not needed for v1: the operator is the only reviewer and
  the console is already where they govern.

## 9. Trust invariants — amendments and reconciliations

- **RFC-010 INV-1 (no request creates identity) — amended by carve-out:**
  *no request creates an identity except through an operator approval.*
  Enrollment requests create pending state only; credentials exist solely
  as the attributed consequence of a JWT-gated approval. The invariant's
  purpose — issuance never happens silently — is preserved; the
  mechanism (operator-typed payloads) is what changes.
- **RFC-010 INV-2 (issuance is attributed) — strengthened:** approval
  yields a three-link chain (request from the device, decision by the
  operator, credential bound to both) recorded as the system's Action
  facts, so an enrolled key's provenance is *more* complete than a
  hand-minted one.
- **RFC-015 §2.1 #6 (registration is a trust act) — holds:** the trust
  act is the approval. The console is where boundary-shaping decisions
  already live; enrollment adds one card to it. Break-glass remains the
  literal operator-gated endpoints (R6).
- **Fail-closed defaults hold.** An approved app starts with exactly its
  approved grants and the triage default for labeling — never more than
  a hand-registered provider would carry.

## 10. Abuse resistance (design posture)

The unauthenticated intake is the new surface; its posture is queue
hygiene, since only approval creates anything real:

- **Intake is rate-limited and the pending queue is depth-bounded**
  per instance: garbage requests cannot crowd out real ones, and
  overflow fails closed.
- **Pending requests expire** (short TTL): a request that outlives the
  linking moment is noise.
- **Rejected identities are throttled**: a rejected app re-requesting
  repeatedly gets slower, not louder.
- The completion step is single-show and claim-bound: a minted key
  unclaimed within its TTL expires as a decision record, not as a live
  credential.

Concrete numbers (TTLs, depths, rates) are implementation mechanics —
they land in the owning repo's handover when built, not here.

## 11. Break-glass

The JWT-gated registration and key endpoints keep their current
behavior byte-identically (R6). Their role changes in name only: from
"the way apps are onboarded" to "the way the operator or an agent
onboards something by hand when the flow is unavailable" — an emulator
being configured before its first push, debugging, disaster recovery.
The friction is retained deliberately: the manual path bypasses the
review card, so it should stay awkward enough that nobody drifts into
using it routinely.

## 12. Transport: HTTP-only (ratified)

The protocol rides plain HTTP(S) — the same transport as every
MemoGarden consumer (R5). Local apps use network calls; there is no
OS-native side channel.

- **No capability is lost**: on Android every app can speak HTTP;
  reach is already solved by the instance's topology (LAN at home,
  tunnel + access edge remotely).
- **One contract definition**: a second transport forks the protocol
  into two definitions that drift. House precedent already declined
  this for on-device consumers (the binder shim is transport + consent,
  forwarding to the HTTP API — never a parallel truth).
- **The seam stays open**: the flow is defined at the verb/envelope
  level; if a future OS-native transport (e.g. an on-device bound
  service exposing the same verbs) ever earns its keep, it forwards to
  the identical contract.
- **The Play-gated OS mechanisms are dead ends here** anyway — the
  platform is sideload-only.

## 13. Relationship to the IdP

The IdP (accounts.memogarden.net) is MemoGarden's OIDC issuer; its
phase 2 is the OAuth **Device Authorization Grant** — the standards
encoding of this RFC's UX shape. The two must stay **uncoupled for
now**: enrollment is a MemoGarden-native mechanism serving provider
nodes, which authenticate with API keys, not OIDC tokens; it must work
before and regardless of IdP deployment. The convergence to expect
later: if/when apps want *human-identity* federation (acting as the
operator against OIDC-relying surfaces), the IdP device grant becomes
the identity layer and this enrollment remains the *authorization
provisioning* layer (provider row, lane grants). The RFCs should
cross-reference at that point; nothing in this design blocks it.

## 14. Failure modes and edge cases

- **App never completes**: approved decision TTLs out; the operator
  sees it as an expired enrollment, not a live key. Re-approve is one
  tap.
- **Two consoles (or tabs) review simultaneously**: approval is a
  single transaction on the pending row — the second approval finds it
  decided and no-ops with a clear message.
- **Instance URL wrong/typo'd**: enrollment fails closed — the app
  cannot reach the instance, nothing is created anywhere.
- **App requests absurd scope**: the review shrinks it; the mint honors
  the *approved* set, not the requested one. Over-asking is visible,
  not dangerous.
- **Key compromise post-approval**: revocation and expiry are the
  existing key machinery, unchanged (R3). Re-linking is a fresh
  enrollment; the old provider row is retired by the operator (or by a
  rotation flow — §18).
- **Device swap / reinstall**: same device fingerprint, new enrollment;
  the operator retires the old row at review time (the card shows
  existing providers for the same fingerprint, when available).
- **Queue flooding**: bounded intake (§10) keeps the review card
  readable; the operator never sees garbage as actionable state.

## 15. Cost analysis

Design + implementation land in the small-RFC class: one enrollment
verb + pending store + completion exchange on the API, one review card
on the console, minting reusing the existing provider/key machinery.
Estimated against the agent-time norms (the sysinfo sharing doc), not
human engineering norms: **~1 agent-session**
for the API half with tests, **~1 short session** for the console card
(UI: operator lookover gating applies), plus the RFC-010 amendment
note. Nothing in the design forces schema growth beyond a pending-
enrollment store (thinnest-viable: it can live as ephemeral state with
the same discipline as the provider_runs table — implementation's
call, not a design constraint).

## 16. Testing strategy

- **Lifecycle**: request → pending → approve → complete → live, with
  every intermediate rejected path (reject, shrink, TTL expiry,
  unclaimed approval expiry).
- **Authority**: approval without operator sovereignty fails; the
  minted key carries exactly the approved grant set (shrink honored,
  never the request); enrolled authority is indistinguishable from
  hand-registered authority in enforcement.
- **Attribution**: the request → decision → credential chain is
  recorded and queryable.
- **Abuse**: intake limits, queue bounds, rejection throttling.
- **Break-glass parity**: the manual endpoints behave byte-identically
  before/after the feature exists.

## 17. Non-goals

- **OIDC/OAuth protocol encoding** — the flow is grant-*shaped*, not
  grant-*speaking*; envelopes are MemoGarden-native (§13).
- **OS-native transports** (§12).
- **Fine-grained runtime scope negotiation** — the request is a set the
  operator edits, not an interactive consent screen with per-scope
  toggles (the review card may offer preset reductions; that is UI).
- **Human-identity federation for apps** (acting *as* the operator) —
  that is the IdP device grant's future, not enrollment's job.
- **Multi-operator instances** — one operator, one console; the flow
  does not add reviewer roles.

## 18. Open questions

1. **Default expiry for enrolled keys** — none (parity with today's
   keys) or a TTL with a rotation story? Recommendation: no default TTL
   in v1 (the expiry machinery exists; a rotation flow deserves its own
   design once device churn is real).

   *Annotation (2026-12-28, satellite registration profile — amendment
   above, item 3):* resolved FOR THE SATELLITE CLASS — that profile
   mints the API key with NO expiry
   (`plan/satellite_handshake_specification_v0_3.md` §4). This question
   stands unchanged for every other key class.
2. **Provider-name namespacing** — free-form operator naming at review,
   or a device-slug convention enforced at mint? Recommendation:
   convention, not enforcement.
3. **Scope-shrink UX** — preset reductions ("lanes only", "upload
   only") vs free editing of the requested set on the review card.
   Recommendation: presets first; free editing can follow.
4. **Rotation/re-link semantics** — does re-enrollment of a known
   fingerprint auto-suggest retiring the old provider row (one-tap
   replace)? Recommendation: yes, at review time, operator-tapped.
5. **Pending-store placement** — ephemeral in-process state vs a table
   (durable across restarts). Recommendation: durable, so a restart
   does not orphan an app mid-link; mechanics belong to the
   implementation handover.

## References

- RFC-010 (agent identity) — INV-1 amendment; attribution chain.
- RFC-011 (scopes/grants) — the review vocabulary.
- RFC-012 (provider accounts) — accounts of enrolled providers bind
  through the existing RFC-012 surface, unchanged.
- RFC-015 (operator console) — the approval surface; §2.1 #6.
- memogarden-idp `plan/identity_provider_specification_v0_1.md` — §9.3
  managed subdomains (instance naming); phase 2 device grant (§13).
- Agent memory `memogarden-android-exploration` — the two-app vision
  this serves; session of record for R1–R7.

## Revision history

- v1 DRAFT — 2026-12-10. Initial draft from the operator's enrollment
  ruling (R1–R7); recommendation sections marked where delegated.
