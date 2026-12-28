# Client Platform Specification (architecture + implementation proposal) — v0.1 DRAFT

**Status**: DRAFT — direction and blocking decisions ratified by the operator
2026-12-12/13 (session of record: agent memory `memogarden-auth-architecture`,
rounds 1–6); every accepted-provisional default carries an inline
`provisional(2026-12-13):` marker with explicit ratification criteria,
consolidated in §14. This document is an **architecture + implementation
proposal, NOT an RFC** — the RFC-020 number was retired and returned to the
open pool 2026-12-13 (re-issued 2026-12-17 to RFC-020 Provenance Ontology — an
unrelated design); it must never be referenced by that number. No implementation of
this spec has started.

**Related**: RFC-009 (MemoGarden application model — the predecessor whose
standalone mode, manifest, and registration this spec supersedes), RFC-018
(app enrollment protocol — the linking flow this spec extends and amends),
RFC-019 (authn/authz architecture — landed 2026-12-13; §-references wired),
RFC-015 (operator console — the surface this spec re-homes at `/operator`),
RFC-011 (scopes/grants/access — the grant vocabulary), RFC-010 (agent
identity — INV-1/INV-2/INV-7 the enrollment path honors), RFC-005 (API design
— the verb surface, referenced not re-specced), RFC-013 (browser session host
— owner of the existing drain-trigger ruling §7 disambiguates), memogarden-idp
`plan/identity_provider_specification_v0_1.md` (identity plane — device grant,
§9.2 binding), RFC-012 (provider accounts — provider-node enrollment binds
through it, unchanged).

> **Amendment (2026-12-26, offline-first stance).** The ratified
> offline-first stance (`notes/offline-first-stance.md`, operator
> 2026-12-23) layers this spec:
>
> 1. **§9.1** — "future offline-first mitigation out of scope here" is
>    SUPERSEDED: the stance is ratified platform law. This spec's local
>    store + drain + outbox lanes ARE the offline-first posture; the
>    mode vocabulary of record (ruling R2, 2026-12-25) is offline
>    default / online enhancement / degraded = local server unreachable.
> 2. **§11.3 (Host allowlist)** — the allowlist is LAN-blind today
>    (`127.0.0.1`, `localhost`, `*.memogarden.localhost` only; fails
>    closed on LAN-IP hosts — OF-22): the ruled three-tier naming adds
>    the LAN tier (`memogarden.local` via mDNS, `memogarden.internal`
>    as the static fallback, `memogarden.net` remote). Exact allowlist
>    entries = open question for the offline-first planning session.
> 3. **§8.2 / §9 (discovery, advertisement, transport)** — the threads
>    opened 2026-12-26 layer on: mDNS TXT gains identity advertisement
>    (the server-identity handshake thread: apps verify the enrolled
>    instance identity before connecting — §8.1's `instance_id`
>    fail-closed pinning is the anchor), and the naming/TLS thread
>    evolves §9.4 (TOFU vs an enrollment-distributed internal CA;
>    `provisional(2026-12-26):` agent recommendation, planning session
>    to rule). ⚠ LAN-tier service workers require a secure context, so
>    LAN webapps need proxy-terminating TLS or a native/API-only tier —
>    this shapes the proxy.

> **Amendment (2026-12-28, offline-first Phase 2 — Thread C: naming tiering ratified).**
> Rulings of record:
> `notes/offline-first-review/rulings-of-record.md` §"Phase-2 thread
> resolutions (2026-12-28)" (commit `0aa51a8`); empirical backing = the
> phone-verify addendum (`notes/offline-first-review/phase1-close-out.md`,
> 2026-12-27).
>
> 1. **Naming tiers RATIFIED as-is** (names unchanged:
>    `memogarden.localhost` / `memogarden.local` / `memogarden.internal` /
>    `memogarden.net`). Roles of record: `.localhost` = the same-computer
>    tier (RFC 6761); `.local` = the mDNS-capable desktop tier
>    (Linux+avahi, macOS, Windows 10+) AND the DNS-SD
>    identity-advertisement carrier — its "auto-discovery default" role is
>    RETIRED (empirically dead in Android browsers, 12-27 addendum);
>    `.internal` = the static-DNS universal LAN name, resolved by explicit
>    configuration (router DNS entry RECOMMENDED — one config covering
>    every LAN device incl. phones; desktop hosts-file fallback;
>    first-touch bootstrap as the no-config lane); `.net` = the
>    remote/tunnel tier, the online-enhancement plane (R2).
> 2. **§9.2 supersessions.** (a) The advertiser of record = **avahi**
>    (landed Phase-1, operator-gated; the address record `memogarden.local`
>    is live today) — "python-zeroconf embedded in the memogarden process
>    is the ruled default" is SUPERSEDED; zeroconf-in-process stays an
>    allowed alternative for packaged installs. (b) The DNS-SD TXT field
>    list of record supersedes §9.2's: `instance`, `pk` (instance identity
>    pubkey), `name` (instance_name), `ver` (api_version), `idm`
>    (identity_mode), `tls=1`, `port=8443` — the port is the LAN proxy
>    listener, NOT loopback 7400. (c) DNS-SD service advertisement +
>    identity verification are designed in the server-identity handshake
>    spec (`plan/server_identity_handshake_specification_v0_1.md`, landing
>    in this same Phase-2 session): discovery is a handshake concern
>    (lanes: DNS-SD TXT where mDNS works / static names /
>    typed-first-touch), never authentication (§9.1's rule stands).
> 3. **§9.4 supersession.** The LAN TLS default = **own-CA-distributed
>    trust** (the internal CA installed into the device trust store /
>    delivered at enrollment) + instance identity pinning (handshake
>    spec); the TOFU-SPKI-pin mechanism is SUPERSEDED as the LAN DEFAULT
>    and remains the native-app fallback where no CA is installed. Cert
>    approach ratified by execution (ECDSA P-256 CA + leaf minted and live
>    2026-12-26): mint-at-install is the standing model; the leaf re-mints
>    INDEPENDENTLY of the CA, so SAN churn (e.g. LAN IP change) needs only
>    a proxy cert redeploy — never device re-trust.
> 4. **§11.3 (Host allowlist).** Exact-name matching STANDS (suffix
>    matching rejected); the LAN exact entries `memogarden.local` +
>    `memogarden.internal` are live (Phase-1); raw-IP entries stay
>    REJECTED (operator ruling 2026-12-27). PROPOSAL awaiting operator
>    ruling `provisional(2026-12-28):` — an identity-verified host lane: a
>    raw-IP Host accepted ONLY when the connection's TLS cert chains to
>    the instance CA (IP SAN covered) AND the instance identity verifies
>    per the handshake; browser-side TLS hostname validation already kills
>    DNS-rebinding for browser clients (the instance cert carries no
>    attacker-name SAN). Default stays closed until the operator rules.
>    PARKED (2026-12-28, operator direction): the lane stays closed
>    pending the Android-satellite revisit
>    (`notes/android-satellite-design-direction.md`).
> 5. **Phone-on-LAN un-park path** (lifts the 2026-12-27 PARK):
>    RECOMMENDED = one router DNS entry
>    (`memogarden.internal A <box-LAN-IP>`) — zero code; CA + SANs +
>    allowlist entry are all live, so phone Chrome works immediately once
>    the name resolves. Chrome is the LAN browser of record (Firefox
>    ignores Android user CAs; its per-browser "use system certificate
>    store" toggle is an operator-optional fix).

> **Amendment (2026-12-28, offline-first Phase 2 — Thread A: server-identity handshake of record).**
> Rulings of record:
> `notes/offline-first-review/rulings-of-record.md` §"Phase-2 thread
> resolutions (2026-12-28)" (commit `0aa51a8`); protocol spec of record:
> `plan/server_identity_handshake_specification_v0_1.md` (the
> OQ-2/OQ-4/OQ-5 answer — discovery → identity verification → negotiated
> connection).
>
> 1. **§9 (discovery) re-homes to the handshake's discovery lanes.**
>    Lanes of record: **D1** DNS-SD (`_memogarden._tcp.local.` + identity
>    TXT, where mDNS works), **D2** static names (`memogarden.internal`
>    via router DNS, hosts-file fallback), **D3** typed/first-touch
>    entry, and **stored-config reconnect** (no discovery at all — §9.3's
>    no-IdP-round-trip rule stands). §9.1's "mDNS is discovery, never
>    authentication" STANDS and gains the verification layer above it:
>    the handshake verifies the advertised identity against the pinned
>    instance before any session auth (spec §6).
> 2. **§8.1 (shared registry) extension.** Registry entries gain pin
>    fields beside `instance_id`: `pubkey`, `key_id`,
>    `tls_ca_fingerprint`, `tls_leaf_fingerprint` — recorded at
>    enrollment (the RFC-018 amendment's `server_identity` block) or at
>    first-touch capture (TOFU-style pre-pin of the public identity
>    document). The fail-closed rule extends from `instance_id` alone to
>    ANY pin-field change: surface to the user, reconnect only on an
>    explicit user-confirmed re-pin gesture; never auto-re-pin.
>    `discovered_via` values map to lanes D1 (`mdns`) / D2 (`static`) /
>    D3 (`typed` | `manual`).
> 3. **§11.1 (path map).** `/-/identity` joins the reserved-path
>    universe: an unauthenticated identity document, public material
>    only, nonce proof per spec §4 (the RFC-019 §11.1 registry is
>    amended in step).
> 4. **§10.2 cross-reference.** Enrollment completion records
>    `server_identity` pins (the RFC-018 amendment block; spec §7): the
>    enrollment payloads gain the instance's public identity block, and
>    the app records it per item 2.

> **Amendment (2026-12-28, loopback recognition ruling — operator).**
> Ruling of record: `notes/offline-first-review/rulings-of-record.md` §
> "Loopback recognition ruling (2026-12-28)"; loopback transport
> profile: handshake spec §8.
>
> 1. **Recognition rule (normative, all apps):** a source at ANY address
>    form — loopback, LAN name, raw IP, tunnel — is recognized as
>    MemoGarden ONLY after a successful handshake (the server-identity
>    handshake spec's verification). Discovery/scanning UIs MUST display
>    only successfully-handshaken servers.
> 2. **Loopback and on-device names are UNTRUSTED by default:** any
>    local process can serve on `127.0.0.1`, and on desktop systems any
>    local process can claim any hostname (hosts-file). Neither ports,
>    names, nor addresses are on-device trust anchors — keys are.
>    `127.0.0.1` is acceptable as a CANDIDATE source address (e.g. the
>    Android satellite lane), never as trust.
> 3. **Android PWA fallback path of record:** PWA → on-device satellite
>    over loopback, gated by the recognition rule
>    (`notes/android-satellite-design-direction.md`); the satellite's
>    own identity wiring (an app identity the instance attests) is that
>    direction's first design question. The server-side Host allowlist
>    is UNCHANGED by this ruling (`127.0.0.1` already accepted on the
>    loopback listener; the raw-IP lane stays parked).

---

## 1. Purpose, scope, and relationship to ratified RFCs

### 1.1 Purpose

This specification defines the MemoGarden **client platform**: how client
applications (apps) are described (§4), packaged (§12), connected to an
instance (§8–§9), enrolled as authorized principals (§10), served in browser
form (§11), and how they own data locally and deliver it to an instance (§6–
§7). It also defines the platform SDK apps share (§5) and the migration path
from the PWA backends that previously played these roles (§13).

Normative language: MUST / SHOULD / MAY as in RFC 2119. Section numbers are
stable once this document lands — never renumber; amendments append or amend
in place.

### 1.2 Scope

**In scope**: client classes and their credential formats; app manifest
format; platform SDK contract; local JSON store layout; drain protocol;
connection config; discovery and LAN transport posture; enrollment and
identity modes; the `/apps/<slug>/` namespace and reserved paths; the
Electron shell template; migration from the PWA backends.

**Out of scope**: the RFC-011 grant vocabulary itself (referenced); the
semantic verb surface (RFC-005 — referenced); RFC-019's authn/authz
architecture (§-references wired, §1.4); per-app migration scheduling (RFC-019's
phasing governs; this spec fixes only what each surface *becomes*, §13);
supervised-app IPC / agent-runtime app hosting (RFC-009 roadmap, unbuilt —
different artifact, §5); provider-node push transport beyond what RFC-018
already defines; multi-operator instances.

### 1.3 Relationship to ratified RFCs (supersede/extend map)

| RFC | Relationship |
|---|---|
| RFC-009 | **Supersedes**: §Standalone Mode (ports-and-adapters `MemoGardenAPI`/SQLiteBackend model → this spec's local JSON store + one-way drain, §6–§7); §App Manifest (`memogarden-app.yaml` profile/entry/tools/permissions field universe → this spec's `memogarden.app.yaml`, §4); §App Registration (`memogarden app install` → RFC-018 enrollment + this spec's `enroll-app`, §10). **Answers**: Open Question 5 (GUI framework) — Electron; Tauri rejected. **Leaves standing**: Core Principle (GUI/TUI/AUI, same state) and "MemoGarden as Hub" (no inter-app invocation; coordination via shared state) — direction referenced, not amended. Per the RFC-019 F1 ruling (12-13): AUI exploration is future work gated on the MCP + CLI foundations (this spec's lanes); the manifest concept carries into §4 with item-type handles as an open mechanism (RFC-019 §13); supersession rationale = process isolation (apps must survive a MemoGarden crash) and work offline. RFC-009's `/apps` REST compatibility and `/capabilities` discovery remain tracked in RFC-005. RFC-009's supervised-IPC SDK ("memogarden-sdk") stays roadmap — a different artifact from this spec's platform SDK (§5). |
| RFC-018 | **Extends** §5 (linking model): mDNS discovery (§9) adds how the instance URL is learned; outage reconnect = stored key. **Amends** §6 (flow): in IdP-mode the front door is the IdP device flow + one JWT-gated Core `enroll-app`; RFC-018's native pending→review→mint flow survives as the identity=none shape + break-glass (§10). **Amends** §7 (what approval mints): mint shape follows the request class — client-app requests mint an Agent + capability-scoped api key; provider-node requests keep the provider row (§10.5). **Carries forward unchanged**: §8 approval mechanism (console review card primary; the console becomes the `/operator` path), §9 trust invariants (INV-1 carve-out, INV-2 strengthened chain), §10 abuse resistance, §11 break-glass (JWT-gated registration endpoints byte-identical). **Amends** §13 (IdP relationship): still uncoupled for identity=none and for the authorization layer; in IdP-mode the device flow is now the enrollment front door. |
| IdP spec v0.1 (RATIFIED, production live) | **References** §9.2 (client binding — survives; see §3.3), §8.1–8.3 (device grant — becomes the enrollment front door in IdP-mode; §8.3 v1.1 device→Agent binding is the authorization path `enroll-app` implements Core-side). **Dissolves** §9.3's Universal-SSL one-label flat-name constraint for app surfaces (one-origin path routing makes it moot — §11). **Supersedes for OAuth purposes** §11.2/§11.3's per-app OIDC clients and per-app cutover checklist (apps stop being OAuth clients; webapp mode rides the memogarden session cookie). §11.2's *order* survives as sequencing vocabulary — this spec references RFC-019's phasing (RFC-019 §12.3). |
| RFC-015 | **Supersedes** §4 console IA hosting + §6 decision 6 (localStorage-JWT page pattern → `/operator` path under the single memogarden origin + BFF session cookie, §10.6). **Names as pending**: the RFC-015 amendment (password retires as daily path in IdP-mode only; §10.6) — named, not re-specced here. §2.1's "JWT-only" enforcement language re-anchors to "operator-role credential, any format" (RFC-010 G4 retirement). §5 CLI verb tree survives; `memogarden login` swaps to the device flow. |
| RFC-005 | **References**: the `/mg` verb surface, envelope, and error semantics are the platform's data plane — this spec adds no verbs to it. The `/apps/<slug>/` namespace and flat platform paths (§11) must be reconciled into RFC-005's surface inventory when RFC-005 next revises. |
| RFC-019 | **References** (wired post-merge 2026-12-13, §1.4): the two-plane model (RFC-019 §2), the credential-format ⊥ actor-type ruling and G4 retirement (RFC-019 §1.2), the cookie Domain rule (RFC-019 §8), the reserved-names lists (RFC-019 §11), migration phasing and its live-verification gate (RFC-019 §12.3). |

### 1.4 Decisions of record and cross-references

Decisions below are operator rulings from the 2026-12-12/13 design session
(session of record: agent memory `memogarden-auth-architecture`), plus the
drafting rulings of 2026-12-13 that pin this document. Items marked
`provisional(2026-12-13)` are accepted-provisional, **not ratified** — ratify
after implementation plus ~1–2 months of baked use, per the criteria in §14.

| # | Decision | Ratified |
|---|---|---|
| R1 | PWA backends retire. Apps are standalone Electron apps (local-first) plus a memogarden-served webapp mode (remote), one codebase per app. | 2026-12-12 |
| R2 | Local JSON store on the device filesystem, schema identical to memogarden's, internal opaque uuids; global uuids minted only by memogarden at drain. One-way drain; no bidirectional merge; drained = read-only cache. | 2026-12-12 (mechanics provisional — §7, §14) |
| R3 | Client inventory collapses to 3 classes (§3); no confidential clients, no client secrets anywhere. | 2026-12-12 |
| R4 | MCP via code+PKCE accepted (device-code URL fallback headless); DCR (RFC 7591) accepted with controls (§3). | 2026-12-12 |
| R5 | Apps live at paths under one origin (`/apps/<slug>/`); one memogarden port; platform paths flat (§11). | 2026-12-12/13 |
| R6 | Cookie Domain attribute only ≤ the user's own registrable domain; never `Domain=memogarden.net`; host-only on managed subdomains and `*.localhost` (§11). | 2026-12-12 |
| R7 | App enrollment in IdP-mode = shared builtin device client runs the IdP device flow; one operator-credential-gated Core `enroll-app` endpoint mints an Agent (idempotent, agent = the app) + capability-scoped api key; grants = requested ∩ approved; the app discards the JWT and stores the key in the OS keyring (§10). | 2026-12-12 |
| R8 | Ports 7400–7409 accepted for memogarden; ONE port (API + static app assets + MCP `/mcp` + SSE), loopback-bound, tunnel-forwarded; unix-socket workers unchanged. 7400–7402 are IANA-assigned to DDS/ROS 2 RTPS discovery (UDP multicast in practice — no TCP conflict); note the adjacency and prefer 7403+ if a conflict ever appears. | 2026-12-12 |
| R9 | LAN posture: mDNS discovery (`_memogarden._tcp.local.`); plain HTTP on LAN accepted outage posture; TOFU pinning via long-lived self-signed cert; tunnel-first and split-horizon DNS-01 rejected; Tailscale supported if chosen, never required (§9). | 2026-12-12 |
| R10 | Identity modes: instance config `identity = none | accounts.memogarden.net` (future: any OIDC); `none` disables all IdP lanes; authorization NEVER branches on locality (§10). | 2026-12-13 (provisional — §14) |
| R11 | `/apps/<slug>/` namespace with reserved platform paths; slug uniqueness under `/apps` (§11). | 2026-12-13 |
| R12 | Electron packaging: system electron (Arch/Nix) or Flatpak Electron BaseApp elsewhere; updates = package manager only, declared compatible-major pins (provisional — §14); Tauri rejected (blink/V8 required); memory target ~100–150 MB PSS/app (§12, Appendix A). | 2026-12-12/13 |
| R13 | This work is an architecture + implementation proposal, not an RFC; the RFC-020 number was retired (re-issued 2026-12-17 to RFC-020 Provenance Ontology — see the header note). | 2026-12-13 |
| R14 | Ambiguity defaults 1–8 from the 12-12/13 session (BFF session lifetime, MCP scope model, segmented store format, drain mechanics, connection registry, IdP bootstrap, package-manager updates, `/apps/` namespace) are accepted-**provisional**, each with ratification criteria in §14. | 2026-12-13 |

**Cross-references**: RFC-019 landed 2026-12-13. The wiring pass the same
day replaced name-level references with exact §-references throughout this
document, and the overlap was swept with no contradictions found. RFC-019's
text remains authoritative where the two overlap.

---

## 2. Client inventory and credential formats

### 2.1 The three client classes

MemoGarden has exactly three OAuth/OIDC client classes (RFC-019 §4). Nothing
else is an OAuth client: enrolled apps authenticate with api keys (§10), not
OAuth.
There are **no confidential clients and no client secrets anywhere** in the
MemoGarden client surface.

1. **Instance web client** — the memogarden-served webapp surface. One client
   per instance (not per app): every `/apps/<slug>/` webapp session rides the
   instance's BFF session. OAuth class: **public + PKCE** (PKCE works
   server-side without a secret). Owner-bound per IdP §9.2 (§3.3). Registered
   once at instance bootstrap (§10.4); its `redirect_uri` is the instance's
   canonical remote origin + `/auth/callback`.
2. **Builtin CLI/device client** — one shared, first-party device client
   (`client_id` = the builtin device client registered at the IdP). Runs the
   RFC 8628 device grant. Used by the `memogarden` CLI, by the enrollment
   front door (§10.2), and by any headless local actor needing an
   operator-role session. No redirect URIs — the verification URI is the
   standardized artifact.
3. **DCR'd harness clients** — third-party MCP harnesses (ChatGPT, Claude
   Code, …) that self-register via RFC 7591 Dynamic Client Registration at
   the IdP, then authenticate with code+PKCE (they open the browser
   themselves) or the device-code URL fallback (headless). Controls
   (provisional — §14): redirect-URI allowlist pinned to known harness
   callback patterns; first-party scope cap; per-user ownership (the
   registering user is the owner, inheriting §9.2 owner-binding); rate
   limiting + audit; a `dynamically_registered` flag on the IdP clients
   table (RFC-019 §9.2). This is a registration path IdP §9.2 does not yet
   cover (it covers
   registered clients only) — extending it is owed jointly by RFC-019 and
   this spec's implementation.

Enrolled client apps (Electron) are **not** an OAuth client class. They
authenticate as their bound Agent via capability-scoped api keys (§10).

### 2.2 Credential formats per class

| Class | Credential on the wire | Credential at rest | Minted by |
|---|---|---|---|
| Instance web client | BFF session cookie (`mg_app_session`, §11.4) + short-lived IdP access tokens at the auth boundary | Cookie jar (browser) | Core BFF at login (password or IdP callback) |
| Builtin CLI/device client | IdP access token (15 min) + rotating refresh family (90 d absolute) | OS keyring on human devices; HACM on agent hosts (operator ruling: agents ALWAYS HACM — keyring unlock prompts are unacceptable; humans = OS keyring) | IdP device grant |
| DCR'd harness client | IdP access tokens (code+PKCE or device-code fallback) | Harness-owned storage (outside MemoGarden's control) | IdP after DCR |
| Enrolled client app (Electron) | `X-API-Key` (capability-scoped, bound to the app's Agent) | OS keyring | Core `enroll-app` (§10.2) |
| Provider nodes (Android app, Terrarium) | `X-API-Key` (RFC-018 pairing flow) | Platform keystore (AndroidKeyStore AES-GCM) | RFC-018 enrollment mint (§10.5) |

Normative: client apps MUST store their api key in the OS keyring (via the
platform SDK's credential adapter, §5); storing keys in plaintext config
files is forbidden. Keys MAY carry expiry like any key (RFC-018 R3); a
default TTL is an open question (§15).

---

## 3. Client platform overview

One app, two runtimes, one codebase:

- **Electron standalone (local-first)** — the default runtime. The shell
  renders locally from packaged assets (§12); app data lives in the local
  JSON store (§6); the app drains the store to its instance when reachable
  (§7) and reads drained data live from Core when connected. No instance
  reachable? The app still works, entirely offline.
- **Webapp mode (remote)** — memogarden serves the app's static assets at
  `/apps/<slug>/` (§11) and the browser talks to the same origin. Data lives
  in Core; the browser keeps an IndexedDB cache + outbox (§5.2). No
  filesystem access, no local store; writes replay to Core through the
  session-drain lane (§7.3) — Core era (§7.2).

Diagram in words:

```
[Electron app on the user's device]                [Browser (any device)]
  UI (packaged assets)                                webapp mode
  platform SDK (@memogarden/appkit)                   rides memogarden session
   ├─ store adapter  ──▶ local JSON store              cookie (§11.4)
   │                      ~/.local/share/memogarden/<slug>/
   ├─ drain client ─────────────┐                      │
   ├─ auth/credential adapters  │ https (tunnel) or    │
   │   OS keyring / HACM        │ https+TOFU (LAN)     │
   └─ discovery adapter         │                      │
        │ mDNS / typed IP       ▼                      ▼
        └────────────▶ [ memogarden instance :7400 (loopback-bound,
                         tunnel-forwarded) ]
                          ├─ /apps/<slug>/   static webapp assets
                          ├─ /mg             semantic verbs (RFC-005) + SSE
                          │     + /mg/drain  drain protocol (§7)
                          ├─ /mcp            MCP surface
                          ├─ /operator       operator console
                          ├─ /auth           BFF authn
                          └─ /-/health       identity + instance facts
                               │                       │
                               ▼                       ▼
                         [Core: entities, Agents,   [IdP accounts.memogarden.net]
                          api_keys, grants]          IdP-mode only: login redirect,
                                                     device flow, DCR — never in
                                                     the loopback path
```

### 3.1 Phase 1 implementation minimum

Phase 1 MUST deliver, and needs nothing more, to be useful:

1. The unified `:7400` surface: static `/apps/<slug>/` hosting + BFF auth
   issuing Core-issued session cookies + the `identity=` config flag + the
   reserved-path router (§11). Local-mode first — **no IdP dependency**.
2. One app served in webapp mode against a real instance (read paths only is
   acceptable for the first app).
3. The manifest loader and slug validation (§4), as serving requires it.

Everything else — drain, mDNS, TOFU, enrollment endpoints, DCR, device flow,
Electron packaging — lands in later phases. Phase 1 MUST NOT gate on IdP
Phase 2 devices (not yet built — RFC-019 §12.3 phase 7 prerequisite).

### 3.2 What each identity mode changes

Summarized here; normative detail in §10. `identity = none` disables every
IdP lane (no OIDC/code+PKCE/DCR at all; MCP = api-key lane); local-only
principals; `users.idp_sub` stays NULL. `identity = accounts.memogarden.net`
adds the IdP lanes: remote webapp/console = IdP redirect; LAN = local
identity lane (box-console pairing); devices/CLI/apps = device flow. In both
modes the Core `users` row is THE principal; `idp_sub` nullable is the only
local-vs-anchored mark; **authorization NEVER branches on locality** (RFC-011
unchanged).

---

## 4. App manifest

### 4.1 File and fields

Every app ships a manifest at its package root: `memogarden.app.yaml`.
(This supersedes RFC-009's `memogarden-app.yaml` — different field universe;
see §1.3. The profile/bundle vocabulary does not carry over.)

```yaml
slug: readly                    # required; rules in §4.2
name: Readly                    # human display name
version: 1.0.0                  # app semver, independent of store schema_version
description: RSS reader — the first MemoGarden app
modes: [electron, webapp]       # which runtimes the app supports
electron_major: ">=37 <39"      # required iff modes includes electron (§12)
grants:
  request:                      # what enroll-app submits as requested_grants (§10.2)
    grants: []                  # RFC-011 grant set (read-visibility axis)
    capabilities: [mg_api, sse] # restricted-key capability axis (endpoint surface)
store: true                     # app uses the local JSON store + drain (§6–§7);
                                # false = pure webapp client (IndexedDB cache only)
entry:
  webapp: dist/                 # static asset dir served at /apps/<slug>/ (§11)
  electron: dist-electron/main.js   # electron main entry (required iff electron mode)
```

Normative:

- `slug`, `name`, `version`, `modes` are REQUIRED. `grants.request` is
  REQUIRED (may be empty only for `store: false` apps that make no Core
  calls — otherwise it MUST cover every capability the app will use; the
  enroll-app intersection (§10.2) makes over-asking visible, not dangerous,
  per RFC-018 §14).
- `grants.request` vocabulary = RFC-011 grant profiles (read-visibility
  axis) + restricted-key capabilities (endpoint-surface axis) — the same
  vocabulary the rest of the system uses (RFC-018 §6 step 1). Concrete
  capability names land in the implementing repo's handover; the shape above
  is the contract (the client-app capability vocabulary is defined in §10.2).
- `electron_major` MUST be a compatible-major range expression, validated by
  the platform SDK against the running Electron major at launch; on mismatch
  the shell MUST refuse to start and direct the user to the package manager
  (§12).
- App `version` and store `schema_version` (§6.4) are independent counters;
  the manifest MUST NOT conflate them.

> **Provisional field sketch (2026-12-28, offline-first Phase 2 — Thread
> B).** An optional `server:` block for user-created NON-platform backends
> is DESIGNED-but-PARKED `provisional(2026-12-28):` — not ratified, no
> live use case: `listen: 127.0.0.1:<port>` (loopback-only — the standing
> invariant that no MemoGarden component binds a non-loopback interface)
> + `path_prefix: /apps/<slug>/srv/` (fronted by the platform, never by
> proxy config). Absent block = statics + BFF only (the norm). Full
> semantics, the per-app-hostname rejection, and the landing trigger:
> `notes/offline-first-review/phase2/front-door-design.md` §4 (rulings
> B-1..B-4, rulings-of-record.md §"Phase-2 thread resolutions").

### 4.2 Slug rules

- Pattern: lowercase ASCII letters, digits, hyphens; MUST start with a
  letter; 1–31 characters; no leading/trailing/consecutive hyphens
  (`^[a-z][a-z0-9]*(-[a-z0-9]+)*$`).
- Uniqueness: enforced Core-side under `/apps` — two installed apps MUST NOT
  share a slug on one instance.
- Reserved: a slug MUST NOT equal any platform path name (`mg`, `auth`,
  `mcp`, `operator`, `assets`, `apps`, `api`, `console`, `admin`, `health`,
  `static`, `login`, `logout`, `settings`) and MUST NOT be in RFC-019's
  reserved-names lists (paths/subdomains/usernames), incorporated here by
  name. RFC-019 §11 is the owning authority for those lists; this spec defers to
  it and adds only the platform-path block above.

---

## 5. Platform SDK (`@memogarden/appkit`)

### 5.1 Name and scope

The client platform SDK is named **`@memogarden/appkit`** (npm package;
browser bundle served at `/_assets/appkit/` for webapp apps). This is
deliberately NOT RFC-009's "memogarden-sdk" — that artifact (abstract API +
supervised-IPC adapters for the agent-runtime future) stays roadmap and is a
different, unrelated library; the name collision is resolved by this choice.
The name itself is an open question (§15) — flagged because it is cheap to
change now and annoying later.

The SDK is a TypeScript package. Apps MUST use it for everything in its
surface (store, auth, credentials, discovery, connection, drain); apps MAY
choose any UI framework and MAY bypass the SDK for pure-UI concerns. One
app one SDK instance; the SDK MUST NOT spawn daemons, background processes,
or listeners beyond the app's own process tree (service minimalism).

### 5.2 Adapters

| Adapter | Contract (normative core) |
|---|---|
| `store` | Opens/validates the local JSON store (§6): schema-version check, ordered migrations, journal appends, atomic writes. All mutations go through it — no direct file writes by apps. |
| `auth` | Mode-aware identity handling per §3.2: in `identity=none`, no-op for local use; drives RFC-018 native enrollment. In IdP-mode, drives the device flow (§10.2) and webapp session re-auth. |
| `credential` | OS keyring on human devices; HACM on agent hosts. MUST be the only path by which key material reaches persistent storage. |
| `discovery` | mDNS browse for `_memogarden._tcp.local.` (Electron only — §9.2) with typed-IP fallback; emits candidate instances (§8). |
| `connection` | Reads/writes the shared instance registry with per-app overrides (§8); resolves the effective instance for the running app. |
| `drain` | Batch assembly, dependency ordering, remap persistence, resume (§7). |
| `session` (webapp) | Cookie-aware fetch wrapper against the same origin; IndexedDB replica cache + outbox management (§3, §11); the replica/outbox/write-lane contract (normative below, `provisional(2026-12-14)`). |

The `session` adapter's replica/outbox/write-lane contract —
`provisional(2026-12-14)`, rulings 2026-12-14 (operator; webapp write-lane
design memo, `notes/webapp-write-lane-design.md` §3). App-agnostic — shared
by the tada and billy webapps through `@memogarden/appkit`:

- **Replica (`CoreReplicaClient`)**: hydrates from `/mg` queries (entities
  for the app's types; facts for the event/note journal), keyed on global
  uuids from birth — the webapp never sees internal uuids or the desktop's
  remap. Liveness is refresh-on-focus/visibility in v1 (no entity-change
  SSE event exists — the `/mg/events` vocabulary is a closed frozenset);
  adding one is a small platform follow-up.
- **Outbox**: offline writes queue as TRANSLATED EFFECTS — an entity create
  carrying the client ref `refs.<slug>` (client-minted internal uuid), an
  edit on a global-uuid record, an Event/Note fact pair (e.g. a completed
  occurrence) — replayed through the session-drain lane (§7.3);
  client-minted internal uuids are the idempotency keys (idempotent
  replay). Domain engines (recurrence expansion, rollover, FX derivation —
  the apps' own computed views) stay client-side over the replica; Core
  holds state, never engines.
- Conflict posture: Core truth + set-merge edits = field-level
  last-write-wins — acceptable v1 for a single-operator instance (no
  deletes: cancel is a status edit; soft-delete is a field edit).

### 5.3 Per-mode behavior table

| Concern | `identity=none` · Electron | `accounts.memogarden.net` · Electron | Webapp (either mode) |
|---|---|---|---|
| Identity at runtime | none for local use; operator reviews enrollment via console | local identity lane on LAN; IdP remotely | memogarden BFF session cookie |
| Enrollment | RFC-018 native flow directly against Core (provisional — §10.3, §14) | device flow → operator-role JWT → `enroll-app`; JWT discarded (§10.2) | n/a — rides the instance session |
| Credential at rest | api key in OS keyring | api key in OS keyring | cookie jar |
| Store | local JSON store + drain (§6–§7) | local JSON store + drain (§6–§7) | IndexedDB cache + outbox (§5.2); no filesystem |
| Drain | yes | yes | session-drain lane only — outbox replay (§7.3, Core era per §7.2); no §6 store |
| Discovery | mDNS + typed IP (§9) | mDNS + typed IP (§9) | typed URL/IP only |
| Transport | loopback/LAN; https+TOFU preferred, plain HTTP accepted (§9.4) | https+TOFU on LAN; real TLS via tunnel remotely | real TLS via tunnel; token bootstrap on localhost (§11.4) |

**Ruling 2026-12-14 (operator, webapp write-lane design memo)**: the webapp
write lane (§5.2, §7.2, §7.3) replaces the cache-only-viewer wording above;
the viewer state is the transient drain era (§13.1's cutover ordering).

---

## 6. Local JSON store

`provisional(2026-12-14)` — disposition annotation, rulings 2026-12-14
(operator; webapp write-lane design memo, §8 ruling 3 + §9 desktop ruling).
The store doubles as the **migration vehicle** (§13.2) and, once linked, an
**optional desktop cache**: its write-role is NOT normative post-flip — at
the Core-era flip (§7.2) it becomes a cache + outbox (optimistic local
apply, Core as truth, queued redrain via the drain `amend` op, §7.3, cache
refreshed from Core reads). Pre-linkage, the store remains the standalone
authority (full offline writer — §7.2's standalone mode untouched); the
demotion to cache is a one-way gate at enroll+flip (§13.1).

### 6.1 Layout

`provisional(2026-12-13)` — the root path and layout below are accepted-
provisional; ratification criteria in §14.

```
~/.local/share/memogarden/<slug>/
  store.json          # header: {schema_version, app_slug, instance_id (bound or null),
                      #          uuid_seed, created_at}
  entities/<type>/<uuid>.json   # segmented per-entity files (one file per record)
  journal.ndjson      # append-only operation journal (op, uuid, payload hash, ts)
  remap.json          # persisted local→global uuid remap (§7.4), incl. relation targets
  drain_log.ndjson    # sent-batch log for resume (§7.5)
  blobs/              # optional attachment payloads, content-hash-addressed
  tmp/                # staging directory for atomic writes
```

Normative:

- Apps MUST keep all store state under this root, MUST NOT write outside it,
  and MUST use the platform SDK's store adapter for every mutation.
- Segmented per-entity files + journal is the format (not one rewritten JSON
  document): a record write = write `tmp/<uuid>.json` → fsync → rename over
  `entities/<type>/<uuid>.json`, then append to the journal. This mirrors the
  tada backend precedent (`items/<uid>.json` atomic writes).
- The journal is the crash-recovery truth: on open, the store adapter replays
  journal entries whose target files are missing or stale (hash mismatch),
  then truncates the replayed prefix. The journal rotates at a
  size threshold (implementation detail; land with the owning repo).

### 6.2 UUID model

- Internal uuids are minted client-side, plain UUIDv4-format strings, opaque:
  Core never interprets them — they exist as idempotency keys and local
  relation references. No `core_` prefix semantics (that boundary convention
  belongs to Core's API surface, RFC-005).
- Global uuids are minted **only by memogarden**, at drain time (§7.3). The
  store MUST NOT mint global-format ids, and the app MUST NOT assume any
  relationship between an internal uuid and its future global uuid beyond
  the persisted remap.
- Schema identity: record payloads use **the same schema as memogarden's**
  (R2) so drain is a field-level mapping, not a translation. Where an app
  needs app-local fields, it MUST namespace them under a single `app_local`
  object, which Core ignores at drain.

### 6.3 Relations

Relations between not-yet-drained records reference internal uuids; after a
target drains, the source's stored reference MAY be rewritten to the global
uuid (with a journal entry) or left internal and translated at drain time
via the remap. Either is conformant; the store adapter picks one and MUST be
consistent.

### 6.4 Schema versioning and migrations

- `store.json.schema_version` is an integer, incremented per store-format
  change. The SDK ships ordered migrations; on open it MUST apply all
  pending migrations before first use.
- Migrations MUST be deterministic, MUST NOT require network access, and
  MUST be idempotent (safe to re-run after a crash mid-migration — gate on a
  `migrations` ledger file inside `tmp/` until commit).
- An app that cannot migrate (corrupt store, unknown future version) MUST
  fail closed: refuse to run rather than guess. Data loss requires an
  explicit operator-visible reset gesture, never a silent one.

---

## 7. Drain protocol

### 7.1 Term and vocabulary ruling

This protocol is called **drain**: the one-way transfer of an app's local
JSON store into Core, after which the store's drained records are a
read-only cache.

**Collision, stated explicitly** (predecessor gap E6): "drain" is already
used by the tada/billy PWA backends and RFC-013 (decision D-2) for their
*push triggers* — `DEFAULT_DRAIN_URL=http://127.0.0.1:8600` pokes memogarden's
`tada`/`billy` provider importers (`providers/tada-importer`,
`providers/billy-importer`) to pull an app's command queue into Core. The two
usages coexist **disjointly** during the transition window: the provider
drain trigger is an importer-lane mechanism owned by RFC-013 and the PWA
backends; the platform drain is this §7 protocol owned by client apps. They
share a word, not a mechanism, and no code path touches both. At migration
(§13) the tada/billy PWA backends and their provider importers retire — and
with them the old usage — leaving the platform drain the sole meaning of the
term. Whether to additionally rename the legacy triggers during the
transition (or accelerate their retirement for vocabulary hygiene alone) is
an open question, owner: operator (§15).

### 7.2 Direction and triggers

- **One-way**: local JSON store → Core. There is no bidirectional merge, no
  sync-back into the JSON store, ever, in v1. Once a record drains, the app
  MUST treat its local copy as a read-only cache: the app MUST NOT mutate a
  drained record locally, and MUST NOT re-pull drained data into the JSON
  store — drained records render from live Core reads when connected and
  from the local cache when offline. Editing drained data happens through
  Core (live verbs, RFC-005) when connected; offline edits of drained
  records are a v1 non-goal (§15 tracks the future lane).
- Records the app creates **after** enrollment (offline-created) go to the
  JSON store as usual and drain on the next trigger — the store doubles as
  the outbox.
- Triggers: on-launch (app start), periodic (configurable interval, default
  implementation's choice), and manual ("sync now" gesture). All three MUST
  be supported; the app SHOULD NOT drain on a faster cadence than its
  periodic setting without user action.
- **The Core-era flip** — `provisional(2026-12-14)`, rulings 2026-12-14
  (operator; webapp write-lane design memo,
  `notes/webapp-write-lane-design.md` §2, §8 ruling 1, §9). Per app, after
  a **verified full drain** — pending == 0, deferred == 0, snapshot facts
  complete (the **flip gate**) — Core becomes the write truth and the
  drained-record read-only rule above converts; the v1 offline-edit
  non-goal dissolves with it. The drain era this migration passes through
  (backend retired, §6 store write-truth, webapp viewer) is transient — it
  exists to run the migration, not as a daily state. Post-flip:
  - **§6 desktop cache** — "local write + queued redrain": writes apply
    optimistically to the local copy and queue a drain `amend` op on the
    already-drained record (§7.3); Core is the truth and the cache
    converges.
  - **Webapp** — "outbox replay": translated effects replay to Core
    through the session-drain lane (§7.3; adapter contract §5.2).
  - **One-way client→Core STANDS** — nothing is pulled from store to
    store. What changes relative to the no-re-pull text above is stated
    explicitly: the **post-flip cache-refresh re-pull** is AUTHORIZED at
    the flip — Core reads refresh local cached copies on launch/periodic
    cadence. The cache refreshes from reads; the write path never
    reverses.
  - Pre-flip semantics are unchanged — the bullets above govern until the
    flip. The flip is per-app, operator-gated, one-way (no dual-write step
    exists to undo it; reversal means re-running a backend era, §15), and
    lands as ONE cutover moment with backend retirement (§13.1).

### 7.3 Endpoint shape

```
POST /mg/drain                 # api-key gated (X-API-Key); capability: app_drain
{
  "app_id": "readly",
  "device_label": "framework-laptop",
  "batch_id": "<uuid>",                       # idempotency key
  "records": [
    {
      "internal_uuid": "3f9c…",
      "type": "Entry",                         # memogarden schema type
      "op": "create" | "amend",
      "payload": { …schema-identical fields…,
                   "relations": [{"relation_type": "…", "target": "<internal or global uuid>"}] },
      "client_created_at": "2026-12-13T09:00:00Z",
      "client_updated_at": "2026-12-13T09:14:00Z"
    }
  ]
}

→ 200
{
  "batch_id": "<uuid>",
  "results": [
    {"internal_uuid": "3f9c…", "status": "mapped",   "global_uuid": "core_…"},
    {"internal_uuid": "a1b2…", "status": "duplicate"},              # already drained (idempotent replay)
    {"internal_uuid": "c3d4…", "status": "deferred", "reason": "relation target not yet drained"},
    {"internal_uuid": "e5f6…", "status": "rejected", "reason": "schema validation: …"}
  ]
}
```

Normative:

- **Idempotent batches keyed on internal uuid**: replaying an acknowledged
  batch (same `batch_id` or same `internal_uuid`s) MUST return the same
  mapping results without minting duplicates. `duplicate` is a success
  status, not an error.
- **Per-record atomicity**: each record applies or fails independently; the
  batch result is a report, not a transaction. A batch MUST NOT partially
  apply a single record.
- **Global uuids minted at drain**: on first sight of an internal uuid, Core
  mints the global uuid (`core_`-prefixed at the API boundary per Core's
  convention), records the mapping, and returns it once; the app persists it
  (§7.4).
- **Relations remap too**: a record whose relation target already has a
  global uuid MUST reference the global uuid (the SDK rewrites refs via the
  remap before sending). A record referencing a not-yet-drained target gets
  `deferred`; the SDK retries it in a later batch. The SDK MUST drain in
  dependency order (referenced before referencing) to keep deferral rare;
  Core-side deferral handling beyond the `deferred` status is a non-goal.
- **provisional(2026-12-13)** — the drain mechanics (batches, remap, resume,
  read-only rule) are accepted-provisional; ratification criteria in §14.

Landed implementation (phase 3, 2026-12-13 — api `semantic.drain`, system
`EntityOperations.find_by_ref`), the v0.1 semantics of record:

- **Path**: the drafted `/api/v1/apps/*` spelling is adjusted per P11 like
  §10.3's (the defensive `/api` reservation wins); the endpoint serves at
  `POST /mg/drain` — the `/mg` path family hosts all three client-app
  data-plane capabilities (`mg_api` → POST /mg, `sse` → GET /mg/events,
  `app_drain` → POST /mg/drain), all on the X-API-Key lane. Additive on
  BOTH surfaces (:7400 and legacy :8600) — the key is the discriminator,
  not the port.
- **App-key-only**: the handler rejects JWT/cookie sessions (they skip the
  capability gate by operator sovereignty) and keys whose
  `agent_entity_id` binding is missing or not a client-app Agent;
  `app_id` must match the bound Agent's `data.app_id`. (Amended
  2026-12-14 on the platform surface only — the session-drain lane below;
  this bullet governs the app-key lane and stands unchanged there.)
- **Mapping of record**: the internal uuid persists as
  `data.refs.<app_id>` on the minted entity — the `refs.<system>` pattern
  (`idx_entity_refs_billy` is the in-repo precedent; check-then-insert, no
  new index, expression index when scale demands). Lookups ride the new
  type-agnostic `EntityOperations.find_by_ref` (None on absent, loud
  ValueError on ambiguity = double-mint contract violation, superseded
  excluded) — type-agnostic because relation-target resolution does not
  know the target's type. "Core records the mapping" (above) = this
  refs key; no separate table.
- **Provenance**: a `data.drain` block (device label, client_created_at,
  client_updated_at) rides the entity; payload collisions with the
  drain-owned namespaces (`drain` key, `refs.<app_id>` key) are per-record
  rejected. Entity row timestamps stay server-side (hash-chain discipline);
  client timestamps live in the block. No per-batch soil Action facts in
  v1 — attribution = entity provenance + hash chain + the app's own
  drain_log.
- **Amend** = Core edit semantics: payload keys are set-merged onto the
  current data (absent keys survive; explicit empty `relations` clears);
  type mismatch vs the minted entity is a protective reject;
  amend-before-create is a reject (a correct SDK drains in dependency
  order, so it cannot arise).
- **Relations** ride in data, remapped (global targets pass through with
  an existence check; internal targets resolve in-batch-overlay-then-
  persisted; unresolvable internal target ⇒ the whole record defers and
  is NOT applied). v1 mints NO `user_relation`/`system_relation` edges —
  edge minting rides the item-type-handler mechanism (§15 open question /
  RFC-019 §13) when it lands.
- **Batch bounds**: ≤1000 records per request (SDK chunks); a non-object
  record is a wire-shape 400 (per-record statuses cover field/semantic
  problems); `batch_id` is echoed, not persisted — idempotency keys on
  internal uuids alone.

Session-drain lane on the platform surface — `provisional(2026-12-14)`.
**Ruling 2026-12-14 (operator, webapp write-lane design memo
`notes/webapp-write-lane-design.md` §3, §8 ruling 2)**: this amends the
app-key-only reading above FOR THE PLATFORM SURFACE ONLY.

- A cookie+CSRF session-authenticated caller (the BFF session, §11.4;
  actor = operator — operator sovereignty) MAY drain. `app_id` is bound to
  the requesting `/apps/<slug>/` origin (slug = `app_id` — the origin IS
  the binding; zero new credentials in JS, ever). The `app_drain`
  capability check does not apply (the session rides operator identity,
  not a key) — origin binding + the authenticated operator ARE the
  authority.
- The app-key lane (X-API-Key, `app_drain` capability, `app_id` matched
  against the bound Agent) remains byte-identical and untouched.
- Everything the drain handler does is identical across lanes: the
  drain-owned namespaces (`data.drain`, `refs.<app_id>`), internal-uuid
  idempotency (the `refs.<app_id>` mapping), cross-lane adopt (an internal
  uuid already drained via either lane adopts instead of double-minting —
  the 5.1b slice's semantics), relation remap, provenance block, batch
  cap. Only the authn lane differs.

### 7.4 Remap persistence

The app MUST persist the local→global mapping in `remap.json` (§6.1) at
acknowledgment time — before acting on it further. Relations are covered by
the same table (target internal uuid → global uuid). Loss of `remap.json`
without `drain_log.ndjson` reconciliation MUST fail closed: the app re-derives
the table from `drain_log` + a Core-side lookup; if that fails, it refuses to
drain rather than risk double-minting.

### 7.5 Crash resume

- The SDK appends each sent batch to `drain_log.ndjson` (batch_id, record
  internal uuids, ack state) and marks acks as results arrive.
- On restart after a crash mid-drain, the SDK MUST replay unacked batches
  (safe: idempotent), process their results, and then continue from the
  journal cursor. A `kill -9` at any point MUST lose no acknowledged work
  and MUST NOT produce duplicates on recovery.
- **provisional(2026-12-13)** — ratification criterion: one app survives
  `kill -9` mid-drain with zero duplicates and zero losses in live use (§14).

---

## 8. Connection config

### 8.1 Shared registry

`provisional(2026-12-13)` — path and fields provisional (§14). One shared
registry, per-app override, resolved by the SDK's connection adapter:

```
~/.config/memogarden/instances.json
{
  "default": {
    "instance_url": "https://memogarden.example.net",   # or http://<box-ip>:7400
    "instance_id": "<uuid>",             # pinned instance identity (§9.4 TOFU anchor)
    "identity_mode": "accounts.memogarden.net",   # as advertised by /-/health
    "tls": {"mode": "tofu" | "none" | "system", "pin_sha256": "…"},
    "discovered_via": "mdns" | "typed" | "manual",
    "last_seen": "2026-12-13T09:00:00Z"
  },
  "overrides": {
    "readly": {"instance_url": "http://127.0.0.1:7400"}
  }
}
```

Normative:

- Resolution order: app-specific override > default entry. Apps MUST
  resolve their instance through the SDK — no app-private URL config.
- `instance_id` is the stable identity the app pins against (learned from
  mDNS TXT or `GET /-/health`); a change in `instance_id` at a known URL
  MUST be surfaced to the user (possible re-point or spoof) before the app
  reconnects — fail closed for drain until confirmed.
- The registry is shared by all apps on the device; writes go through the
  SDK's connection adapter (last-writer-wins with a lock file is acceptable
  at this scale; no daemon).

### 8.2 Instance advertisement

`GET /-/health` (unauthenticated, loopback and LAN) MUST return at minimum:

```
{"status": "ok", "instance_id": "<uuid>",
 "identity_mode": "none" | "accounts.memogarden.net",
 "api_version": "0.11", "instance_name": "…"}
```

Clients MUST learn `identity_mode` from here (or mDNS TXT, §9.2) rather than
assuming — authn routing depends on it (§3.2, §10).

---

## 9. Discovery and LAN posture

### 9.1 Ruled posture

Tunnel-first and split-horizon DNS-01 are **rejected** — both need public
infrastructure, and the point of LAN discovery is fallback when the internet
is interrupted. Tailscale is supported if the user chooses it, never
required. mDNS is discovery, never authentication. Plain HTTP on the LAN is
the accepted outage posture, carried by scoped api keys. CF outage ⇒
localhost-only access is accepted (R9/R10; RFC-019 §1.3; future offline-first
mitigation out of scope here).

### 9.2 mDNS advertisement

- The instance advertises `_memogarden._tcp.local.` with TXT records:
  `instance=<uuid>`, `user=<username>`, `version=<api_version>`,
  `identity=<mode>`, `tls=1|0`, `port=7400`; the box is additionally
  reachable as `<box>.local` (RFC-019 §10.1). Implementation:
  python-zeroconf embedded in the memogarden process is the ruled default;
  an implementation may propose Avahi instead (not ruled). No new daemon is
  created for this; if no advertiser exists, advertisement is skipped and
  discovery degrades to typed IP.
- Discovery is a **native-shell feature**: Electron apps browse via
  bonjour-service/dnssd. There is no JS mDNS API and Android browsers cannot
  resolve `.local` — webapp mode and Android surfaces use **typed IP/URL**
  entry (the user types `http://<box-ip>:7400/` once; §8 stores it).
- Multicast is same-L2 only — document this in app onboarding text; it is
  not a bug.

### 9.3 First pairing vs reconnect

- First pairing/enrollment happens **online** in IdP-mode (the device flow
  needs the IdP); in `identity=none` mode enrollment runs directly against
  the LAN instance (provisional — §10.3, §14).
- Reconnect after first enrollment is offline-capable: stored api key
  against the LAN URL (or typed IP). The app MUST NOT require any IdP
  round-trip to reconnect to a known instance.

### 9.4 Transport and TOFU

- The instance listener SHOULD present TLS with a long-lived self-signed
  certificate generated at instance setup. LAN clients SHOULD connect via
  https and **TOFU-pin** the certificate: on first contact the SDK records
  the SPKI sha256 in the registry (§8.1 `tls.pin_sha256`); later connections
  MUST fail closed on mismatch, with an explicit user-confirmed re-pin
  gesture. This is cheap MITM insurance, not a web-PKI substitute.
- Plain HTTP fallback is accepted (outage posture): the scoped api key is
  the only secret on the wire; no full-authority keys on plaintext LAN
  (standing rule from the 12-12 LAN ruling).
- Webapp mode over the tunnel uses real Cloudflare TLS; localhost webapp use
  uses the token-bootstrap cookie (§11.4). Core-issued BFF sessions are
  IdP-independent once minted — existing browser sessions survive outages on
  LAN URLs.

---

## 10. Enrollment and identity modes

### 10.1 Identity modes

Instance-level config: `identity = none | accounts.memogarden.net` (future:
any OIDC issuer). Two modes, ONE codebase.

- **`none` (localhost mode)**: no OIDC, no code+PKCE, no DCR at all; MCP is
  the api-key lane; local-only principals managed by the operator alone;
  global uniqueness not guaranteed (instances are sovereign). Operator
  password is the daily login (RFC-015 amendment scope: password retention
  here is permanent for this mode).
- **`accounts.memogarden.net`**: LAN = local identity lane (offline
  box-console pairing); remote webapp/console = IdP redirect; devices and
  apps = device flow.

Both modes: Core `users` row = THE local principal; `idp_sub` nullable is
the only local-vs-anchored mark; the config flag routes **authn only**
(login form vs IdP redirect); **authorization NEVER branches on locality**
(RFC-011 unchanged). Upgrade path: a localhost instance may later bind
`idp_sub` (B6-style projection) without re-enrollment.

### 10.2 Enrollment in IdP-mode: device flow + `enroll-app`

The flow (extends RFC-018 §6; amends it per §1.3):

```
app (Electron)                    instance (Core)                 operator
│ 1. IdP device flow        │                                     │
│   POST /device/authorize ─────────────▶ IdP (accounts.memogarden.net)
│   ◀── device_code, user_code, verification_uri, expires_in 600, interval 5
│                           │                                     │
│                           │      2. operator signs in at /link (+ step-up),
│                           │         approves the device          │
│   poll POST /token ──────────────▶ IdP                           │
│   ◀── access_token (operator-role JWT, 15 min) + refresh          │
│                           │                                     │
│ 3. enroll-app ───────────────────▶ Core  (JWT-gated)             │
│   ◀── agent_id + api_key (single-show) + approved grants         │
│ 4. discard JWT; api key → OS keyring; JWT never persisted        │
│ LIVE: X-API-Key as the app's Agent                                │
```

Device-flow facts (IdP §8.1–8.3): `client_id` = the **builtin device client**
(§2.1 class 2 — one shared client; NO per-app OAuth clients, no redirect
URIs); `user_code` 8-char Crockford `XXXX-XXXX` case-insensitive;
verification_uri `https://accounts.memogarden.net/link`; approval requires
sign-in + step-up re-auth; mints a `devices` row (90 d absolute expiry).
The IdP never mints Core entities (RFC-010 INV-1). IdP Phase 2 devices are
NOT yet built — a prerequisite noted for sequencing (§13).

The Core endpoint:

```
POST /api/v1/apps/enroll        # operator-role credential required (any format —
                                # RFC-010 G4 retired; "JWT-gated" re-anchored, §1.3)
{
  "app_id": "readly",
  "app_version": "1.0.0",
  "device_label": "framework-laptop",
  "requested_grants": {"grants": [], "capabilities": ["mg_api", "sse", "app_drain"]}
}
→ 201
{
  "agent_id": "<global uuid>",          # minted idempotently — agent = the app
  "api_key": "<single-show; capability-scoped>",
  "grants": {"grants": […], "capabilities": […]},   # requested ∩ approved
  "device_key_id": "…"
}
```

Normative:

- **Agent minting is idempotent per `app_id`**: one Agent per app per
  instance; per-device keys all bind to that one Agent (RFC-010 INV-7). The
  mint is atomic: Agent (if new) + key + binding in one transaction, one
  audit story (RFC-018 INV-2 chain: device-flow approval → enroll call →
  credential).
- **Grant intersection**: returned grants = `requested_grants` ∩ the
  operator-maintained grant ceiling for `app_id` (RFC-011 profiles;
  fail-closed default otherwise). The ceiling is seeded on first enrollment
  from `requested_grants` — in IdP-mode the device-flow approval IS the
  operator consent gesture (the friction RFC-018 R6 feared is dissolved; the
  direct call is the protocol interface there — RFC-019 §6.0). `provisional(2026-12-13)` — the ceiling-seeding rule is
  provisional; criteria in §14. If `requested_grants` ever exceed the
  declared manifest grants, the operator surface MUST show an explicit
  confirmation card before the ceiling grows (over-asking is visible, not
  dangerous — RFC-018 §14 posture).
- **Client-app capability vocabulary**: the capability axis for the
  `client_app` class is introduced by this spec — `mg_api` (access to the
  `/mg` verb surface, bounded by granted grants — RFC-005), `sse` (event
  stream), and `app_drain` (the drain endpoint, §7.3). These names are not
  part of the landed restricted-key capability set, which is provider-side
  only (`provider_run`, `provider_push`, `artifact_write`, see
  `api/middleware/capabilities.py`); the implementation MUST extend
  `KNOWN_CAPABILITIES` with the three client-app names above rather than
  reusing provider capabilities for client apps.
- **Re-enrollment**: same `{app_id, device_label}` re-enrolling (reinstall,
  key rotation) MUST mint a new key and SHOULD revoke the prior key for that
  device label at mint time; the Agent and grants persist.
- The app MUST discard the JWT after `enroll-app` returns (never persisted)
  and MUST store the api key in the OS keyring (§2.2).
- Enrollment is **online-time**; outage reconnect = stored key against the
  LAN URL (§9.3).

### 10.3 Enrollment in `identity=none` mode

`provisional(2026-12-13)` — criteria in §14 (localhost-mode instance enrolls
an app end-to-end offline-first, zero IdP dependencies).

- The app enrolls **directly against Core** using RFC-018's native flow
  (§6 of that RFC): unauthenticated request → pending (inert, TTL-bounded,
  rate-limited, depth-bounded) → operator review on the console (operator
  credential in this mode = password-derived JWT or BFF session) → approval
  mints → single-show completion. This is the identity=none shape AND the
  break-glass shape for IdP-mode instances; RFC-018 §11's byte-identical
  break-glass guarantee holds. The verbs are served at `/auth/enrollments`
  on the platform surface (RFC-019 §11.1's served `/auth` lane; §7.3/§10.2's
  drafted `/api/v1/apps/*` spellings adjusted per P11 — the defensive
  reservation of `/api` wins), with the legacy `/api/v1/enrollments`
  blueprint as the byte-identical break-glass twin.
- Which RFC-018 §6 steps survive per mode: IdP-mode client apps skip the
  pending queue entirely (nothing unauthenticated reaches a mint —
  `enroll-app` is operator-credential-gated); the review moment is the
  device-flow approval plus the grant ceiling (§10.2). `identity=none` uses
  the full pending→review→mint flow. Single-show completion applies in both.

### 10.4 Instance bootstrap (IdP-mode setup)

Fresh-box wizard (IdP-mode only): "connect to accounts.memogarden.net" —
box performs device-flow pairing; the IdP-side step registers the **instance
web client** per IdP §9.2 (bound to the user's anchor; `redirect_uri` =
instance canonical remote origin + `/auth/callback`); Core stores the
resulting `client_id` — nothing secret — versus "local-only" (set operator
password). In `identity=none` the wizard is just the password step. The
instance web client is public + PKCE; per §9.2 its `redirect_uri` MUST use
https, host equal to the verified domain, matched byte-for-byte. The
bootstrap wizard is tentatively accepted — try-it-to-know (RFC-019 §9.4).

### 10.5 RFC-018 §7 amendment: what approval mints, by request class

RFC-018 §7 minted a provider row ("enrolled apps are provider nodes by
default") and that code is LANDED: `memogarden-api/api/enrollments.py`
(intake at `/api/v1/enrollments`) + the review card
(`api/templates/console_enrollments.html`, `api/middleware/console.py`). This
spec amends RFC-018 §7 as follows:

- **Mint shape follows the request class.** The enrollment intake payload
  gains a discriminator, `target_class: "client_app" | "provider_node"`:
  - `provider_node` — unchanged RFC-018 behavior: provider row
    (push-transport shape) + api key with the approved set. The Android
    provider app stays here (RFC-018 pairing + provider row); its
    discovery/enrollment alignment is typed-IP entry only (§13).
  - `client_app` — this spec's shape: Agent (idempotent, agent = the app) +
    capability-scoped api key bound to it (§10.2/§10.3). Apps are clients,
    not provider nodes.
- **Fate of the landed provider-row mint path**: it STAYS, scoped to
  `provider_node` requests. The review card gains the class discriminator
  and renders accordingly. The `console.py` docstring comment ("apps BECOME
  providers (push transport)") is corrected at implementation time — it
  becomes "provider-node enrollments BECOME providers; client-app
  enrollments become Agents".
- All other RFC-018 machinery is untouched: single-show completion, TTL
  expiry of unclaimed approvals, rejection throttling, queue bounds, INV-1
  carve-out, INV-2 attribution chain, fail-closed defaults (an approved app
  starts with exactly its approved grants — never more than a
  hand-registered principal would carry).

### 10.6 Operator surface and the RFC-015 amendment

- The console moves to the `/operator` path under the single memogarden
  origin (§11); RFC-015's §4 IA and no-dashboard decision carry (UX, not
  protocol). The localStorage-JWT page pattern (RFC-015 §4/§6.6) is
  superseded by the BFF session cookie: Core-issued, HttpOnly, SameSite=Lax,
  Secure on TLS surfaces, host-only by default (§11.4).
  `provisional(2026-12-13)`: lifetime 30 d rolling / 90 d absolute, with
  same-origin + token CSRF defense; criteria in §14.
- **RFC-015 amendment (pending, named not re-specced)**: the password
  retires as a *daily* path in `accounts.memogarden.net`-mode ONLY; it is
  retained as offline pairing (fresh LAN device gated by the operator's
  local credential), break-glass, and the `identity=none` daily login —
  otherwise IdP-mode instances would have no offline bootstrap. This
  revises RFC-015's "password retires last" sequencing and IdP §11.2 2d's
  phrasing; the amendment lands in RFC-015's own document.
- Related re-anchoring (already ruled; RFC-019 carries it): RFC-010 G4
  retires; INV-1/INV-2 "JWT-gated" language means "operator-role credential,
  any format". RFC-015 §2.1's JWT-only enforcement columns read accordingly.
- The offline password-reset path is the offline CLI
  (`memogarden auth reset-password`, optional PAM `unix_chkpwd` verification
  as ceremony-not-security) — no web endpoint. Referenced here because
  enrollment's break-glass in identity=none depends on the operator being
  able to regain local access; RFC-019 owns the design (RFC-019 §6.5).

---

## 11. The `/apps/<slug>/` namespace and reserved paths

### 11.1 Path map

ONE memogarden origin (port 7400 class; R8) serves everything. Platform
paths are flat and reserved; app surfaces live under one reserved prefix.

| Path | Purpose |
|---|---|
| `/mg` | Semantic verb surface (RFC-005) + SSE event stream + `POST /mg/drain` (drain protocol, §7.3 — landed phase 3; RFC-005 verb semantics untouched). |
| `/auth` | BFF authn: login (password lane in identity=none), IdP callback, logout, `bootstrap` (§11.4) + `/auth/enrollments` (client-app enrollment: RFC-018 native flow + operator review — §10.3). |
| `/mcp` | MCP surface (streamable HTTP). OAuth resource server in IdP-mode; api-key lane in identity=none. |
| `/operator` | Operator console (RFC-015 surface, re-homed; §10.6). |
| `/-/health` | Instance advertisement (§8.2). |
| `/_assets` | Shared platform assets (appkit browser bundle, shared UI). |
| `/apps/<slug>/` | App webapp surfaces. Slug rules per §4.2; uniqueness Core-enforced. |

Normative:

- **Canonical registry**: RFC-019 §11.1 owns the reserved-path registry. Its
  served set is `/mg /auth /mcp /operator /apps /docs /events /_assets /-`
  plus `/.well-known/`, `/favicon.ico`, `/robots.txt` (`/-` is the
  platform-plumbing prefix, e.g. `/-/health`); defensively reserved but
  unserved: `/api /admin /settings /account /help`. Any unreserved top-level
  path MUST 404. The table above annotates the platform-relevant subset with
  purposes; the registry's authority is RFC-019 §11.1.
  **Ruling 2026-12-14 (operator, artilab webapp-mode decision memo)**: the
  `/api` reservation protects the API's OWN surface — it is not a wall
  against first-party apps. The platform surface MAY serve session-gated
  `/api/v1` subsets (BFF cookie lane, CSRF on unsafe methods) where `/mg`
  has no equivalent verb — landed first for artilab's artifact/document/
  chain reads + flag. Long-term direction: `/mg` verb extensions absorb
  these families (tracked in memogarden-api#110); the transitional REST
  lane retires when the verbs land.
- Platform path names MUST NOT be registrable as slugs (§4.2). The reserved
  prefix is self-documenting and leaves room for future user-created apps.
- Reconciliation with RFC-005: this is a **namespace addition**, not a verb
  change — `/mg` semantics are untouched. RFC-005's `/apps` REST
  compatibility and `/capabilities` discovery items remain tracked in
  RFC-005; the path map above must be folded into RFC-005's surface
  inventory at its next revision.
- Legacy redirects: `/console/*` MUST 302 to `/operator/*` during migration
  (matching the RFC-015 §8 addendum's redirect discipline).

### 11.2 Serving and service workers

- `/apps/<slug>/` serves the app manifest's `entry.webapp` directory (§4.1),
  versioned asset dirs for cache busting.
- App service workers are **path-scoped**: registered at
  `/apps/<slug>/sw.js` with `scope: /apps/<slug>/`; memogarden MUST send
  `Service-Worker-Allowed: /apps/<slug>/` on that file. Apps MUST NOT
  register workers above their prefix.
- The one-origin model is one blast radius: a compromised app surface can
  read the origin's cookies. This is accepted (R5) — the compensating
  controls are the cookie Domain rule (§11.4) and slug isolation in storage
  (per-app store roots, per-app api keys). The PWA-backend alternative
  (per-app origins) was weighed and rejected: one cookie, one sign-out, zero
  CORS won.
- The legacy per-app CF Access session-recovery probes in existing service
  workers retire with CF Access teardown (§13); the new offline posture is
  plain cache + re-auth on reconnect.

### 11.3 Host allowlist

The memogarden listener binds `127.0.0.1` (tunnel-forwarded for remote). It
MUST enforce a Host allowlist: `127.0.0.1[:7400]`, `localhost[:7400]`,
`*.memogarden.localhost[:7400]` — killing DNS-rebinding and cross-app origin
confusion. Any other Host header MUST fail closed. (Webapp mode over the
tunnel additionally accepts the instance's public hostname(s).)

### 11.4 Cookies

- **Domain rule (R6, binding; RFC-019 §8)**: a cookie's `Domain` attribute may only be
  the user's own registrable domain (custom-domain instances MAY share one
  cookie across apps via `Domain=<their-domain>`); `Domain=memogarden.net`
  is FORBIDDEN (cross-user leak via the shared zone); managed subdomains and
  `*.localhost` surfaces use **host-only** cookies.
- BFF session cookie: name `mg_app_session`; HttpOnly; SameSite=Lax; Secure
  on TLS surfaces; host-only unless the custom-domain sharing above applies.
- **Jupyter-style token bootstrap** (localhost, login-free): first launch
  opens `<origin>/auth/bootstrap?token=<one-time>` (token generated by the
  app shell / launcher, single-use, short TTL); the server validates it,
  sets the session cookie, and 302s to the app with the token stripped from
  the URL. Subsequent use is cookie-carried. This is the localhost-mode
  daily convenience lane; it does not exist on TLS surfaces (real login
  there).
- CSRF: same-origin enforcement + token (BFF pattern), per the
  `provisional(2026-12-13)` BFF decision (§10.6, §14).

---

## 12. Electron shell template

### 12.1 Packaging

- **System electron** where the distro packages it (Arch ships it
  major-versioned; Nix too) — code pages share via the page cache only when
  every app runs the same binary/inode, which the system package provides.
- **Flatpak Electron BaseApp** (`org.electronjs.Electron2.BaseApp`)
  everywhere else — Debian/Fedora will not package Electron; no libelectron
  exists, the runtime package IS the sharing mechanism.
- Each app declares `electron_major` (§4.1); the shell validates the running
  major against it at launch and refuses on mismatch.
- Disk is shared, not RAM: every app pays its own V8 + Blink trees. The lean
  fallback — a shared-profile `chromium --app` launcher (one process tree
  for all app windows, OPFS for files, saves ~50–100 MB per extra app) — is
  documented as a fallback if RAM dominates, not the template.
- **Tauri is rejected** (operator requires blink/V8; WebKitGTK's
  service-worker story is variance to avoid).

### 12.2 Origin and updates

- Local origin: `*.memogarden.localhost` labels (per-app:
  `<slug>.memogarden.localhost`, host-allowlisted per §11.3) — works in
  Electron's embedded Chromium, secure-context, no DNS ceremony.
  `app://<slug>` custom standard schemes are an allowed alternative local
  origin (secure + SW-capable) where origin juggling favors them; an app
  MUST pick one and declare it.
- **Updates = package manager only**; no self-updater.
  `provisional(2026-12-13)` — criteria: two Electron major versions land
  without manual shell surgery (§14).

### 12.3 Shell template contents

The template ships as a repo scaffold (per-app copy, not a shared runtime
dependency): contextIsolation on, nodeIntegration off, a thin preload bridge
exposing only the appkit API; `destroy()`-don't-hide window lifecycle;
minimal menu. All memory levers (Appendix A) are wired in the template by
default. The template MUST NOT embed secrets — an Electron app's authority
is its api key in the keyring, nothing else.

---

## 13. Migration from the PWA backends

### 13.1 Surface inventory and disposition

Baseline: the seven live surfaces (notes §B; tada/billy live at
`/home/kureshii/ngjunsiang/`).

| Surface | Today (port) | Becomes | Notes |
|---|---|---|---|
| tada | own backend :7427 (`serve` + unauth `POST /cmd` behind CF Access; drain trigger → `providers/tada-importer`) | Electron app + webapp mode; local JSON store (migrates from `~/.local/share/tada/`) + drain; `POST /cmd` bridge and its importer retire | SW + web-push reminders rework — amended 2026-12-14: Electron notifications remain the desktop disposition; phone reminders are gated on a live replacement lane before `tada.service` retires (§15); the webapp gains the write lane (§7.3), not cache-only |
| billy | own backend :7430 (Tada-mirror; drain trigger → `providers/billy-importer`) | same as tada | live at `billy.ngjunsiang.me` since 2026-12-03 |
| readly | thin backend :7428 (`POST /mg` → Core with loopback `X-API-Key`; read state app-local) | webapp mode first (thin consumer — no local store needed v1: `store: false`), Electron optional | IdP §11.2a pilot vocabulary; read state rides Core once drained |
| artilab | dumb-pipe proxy :7429 (operator JWT localStorage) | webapp mode (`store: false`); proxy + console-style login retire | rides the memogarden session cookie |
| console (operator) | inside memogarden-api :8600 (localStorage JWT pages) | `/operator` path + BFF cookie (§10.6); legacy pages already 302 | enrollments review card carries (§10.5) |
| missy | dumb-pipe proxy :7431 (console-style login; read-only viewer) | minimal-change lane: already read-only; re-point at the memogarden origin when convenient (open question §15) | no protocol change required |
| android provider app | no backend; RFC-018 pairing + api key; push-provider node | unchanged lane (provider node — §10.5); alignment only: typed-IP discovery entry, manifest not required | not a client-platform app |

Normative:

- Four PWA backends retire: tada, billy, readly, artilab. Ports 7427–7431
  retire as their apps migrate. The provider importers
  (`providers/tada-importer`, `providers/billy-importer`) retire with their
  apps (§7.1 vocabulary ruling).
- Loopback providers and local agents (gmail, mbox, rss, gcal, sessions,
  whatsapp, docling-extractor, … on `X-API-Key`) are **unaffected** — zero
  migration changes (IdP §11.4 holds).
- **Sequencing = RFC-019's phasing (RFC-019 §12.3).** Per-app order is out of
  scope here. The migration gate stated in RFC-019 §12.3 is honored: never
  remove an app's CF Access policy before its replacement is live-verified.
  CF Access teardown
  (per-app policies on the Access team; KEEP the tunnel `ed2e1782`) follows
  IdP §11.2 step 3.
- **Write-capable companion gate + cutover ordering** —
  `provisional(2026-12-14)` (rulings 2026-12-14; webapp write-lane design
  memo, §8 rulings 1+4 + §9). The live-verification gate above extends to
  writer apps: a **write-capable companion** (the webapp with its write
  lane live, §7.2/§7.3) MUST be **live-verified before backend
  retirement** (the readly/artilab precedent extended to writer apps).
  Per-app cutover order is thereby fixed: reminder lane live (tada only —
  below) → new PWA installed on devices → **the flip** (Core becomes write
  truth; webapp write lane ON; §6 store demoted to desktop cache; old
  backend store FROZEN; the provider importer retires; the old PWA goes
  read-from-frozen) → backend + Access + tunnel retirement. **The flip and
  backend retirement are ONE cutover moment** — flipping while the old
  backend still lives would leave three write-truths (§7.2).
  `tada.service` retirement additionally gates on a live phone-reminder
  replacement — `provisional(2026-12-15)` amended wording (design memo
  `notes/unified-notifications-design-memo.md` §12.2): "reminders live
  through the unified notification layer (memogarden-control + a phone
  trellis)"; retirement sequencing otherwise unchanged. Until it lands,
  `tada.service` and the old PWA stay live (writer era continues; no gate
  is violated, the migration waits). billy has no reminders and is
  unaffected by that gate.
- The unauthenticated `POST /cmd` surfaces on tada/billy are load-bearing
  behind CF Access today; their replacement MUST gate them (or retire them)
  before Access leaves either app — the IdP §11.2 2c hard pre-gate carries.
- Landed-code touchpoints this spec amends: `api/enrollments.py` (mint
  branches on `target_class`, §10.5), `api/middleware/console.py`
  (enrollments docstring; console routes gain `/operator` aliases),
  `api/templates/console_enrollments.html` (class-aware review card);
  phase 3 adds `api/handlers/drain.py` + `api/semantic.py` (POST /mg/drain,
  §7.3), `api/schemas/drain.py`, `api/middleware/capabilities.py`
  (`app_drain` route set), and system `EntityOperations.find_by_ref`
  (type-agnostic external-ref lookup, §7.3 mapping of record).

> **Status note (2026-12-28, ground truth of record).** The migration
> gates above have been satisfied and executed: all seven surfaces have
> migrated (readly 12-13, artilab 12-14, billy 12-16, missy 12-17, tada
> backend 12-16/17 — the reminder gate closed on the phone 12-15 via the
> unified notification layer, shelf arc field-verified); ports
> 7427–7431 are retired. The body's still-live wording (e.g. "the old
> PWA stays live", "tada.service … gates") predates the migrations and
> is retained per the additive-only amendment rule. Recorded as ground
> truth by the offline-first Phase-2 review (ruling B-1,
> rulings-of-record.md §"Phase-2 thread resolutions";
> `notes/offline-first-review/phase2/front-door-design.md` §2).

### 13.2 What migrates vs what retires, per data class

- App-local state that is already memogarden-schema-shaped (tada items,
  billy expenses) migrates into the new store root (§6) by a one-time
  importer in each app's first Electron release; drain then delivers it to
  Core under the normal idempotency rules. Old backend stores stay on disk
  untouched until the operator confirms success.
- State that was always Core-side (artilab artifacts, readly subscriptions)
  does not migrate — webapp mode reads live from Core; the old thin backends
  simply stop being the path.
- Read state / app-local preferences without a Core schema home stay
  app-local (store or IndexedDB as per runtime) until a schema home exists.

---

## 14. Ratification register

Every accepted-provisional default in one table. Ratify after implementation
plus ~1–2 months of baked use, per criteria. Owner: operator. Cross-cutting
defaults (BFF lifetime, MCP scopes, bootstrap wizard, console relocation,
enrollment shape, break-glass reset, LAN outage posture) are registered in
RFC-019 §13 — that register owns them; §14 covers client-platform-specific
mechanics, cross-referenced where they overlap.

| # | Provisional default | Ref | Ratification criterion |
|---|---|---|---|
| P1 | Local store root `~/.local/share/memogarden/<app>/` + segmented/journal layout | §6.1 | 2+ apps shipped on it ≥6 weeks with no unplanned store resets |
| P2 | Drain mechanics: batches, remap, resume, read-only-cache rule | §7 | One app survives `kill -9` mid-drain with zero duplicates/losses in live use |
| P3 | `identity=none` direct-Core enrollment (RFC-018 native flow as the none-mode shape) | §10.3 | A localhost-mode instance enrolls an app end-to-end offline-first with zero IdP dependencies |
| P4 | Electron updates = package manager only; declared major pins | §12.2 | Two Electron majors land without manual shell surgery |
| P5 | BFF session: 30 d rolling / 90 d absolute; same-origin + token CSRF | §10.6, §11.4 | ~1–2 months baked use with no session-annoyance or CSRF findings; operator lookover of the `/operator` cookie flow |
| P6 | Store schema-version + client-side migration discipline (deterministic, offline, idempotent) | §6.4 | One real migration executed in live use without data loss |
| P7 | Connection registry path/fields `~/.config/memogarden/instances.json` | §8.1 | 2+ apps share one registry for ≥6 weeks with no override conflicts |
| P8 | Enrollment grant-ceiling seeding from `requested_grants` at first enrollment | §10.2 | First-party enrollments in live use; no ceiling-escalation incidents; operator confirms the consent gesture feels sufficient |
| P9 | MCP harness defaults (read-only default; write tools scope-consented; tool families → RFC-011 grant profiles) + DCR controls (redirect-URI allowlist, first-party scope cap, per-user ownership, rate limit + audit) | §2.1 | First real harness (ChatGPT or Claude Code) connected with the controls on; operator reviews the audit trail |
| P10 | Identity modes config (`identity = none | accounts.memogarden.net`) semantics as specced | §10.1 | Both modes exercised in live use; no authorization path found branching on locality |
| P11 | Drain endpoint shape (`/api/v1/apps/drain`) and enroll shape (`/api/v1/apps/enroll`) as drafted | §7.3, §10.2 | Implementation review confirms fit with the existing `/api/v1` conventions; adjust freely at implementation before first bake |
| P12 | Core-era flip: per-app verified-drain flip gate; §6 → desktop cache + outbox (optimistic apply, queued redrain, post-flip cache-refresh re-pull); webapp outbox replay; flip + backend retirement = one cutover moment | §7.2, §6, §13.1 | First writer app (tada) runs the full sequence in live use — verified drain → flip → post-flip writes converge via redrain/outbox with zero divergence over a bake window; operator confirms the cutover-day runbook |
| P13 | Session-drain lane on the platform surface (cookie+CSRF BFF session; `app_id` bound to the `/apps/<slug>/` origin; app-key lane untouched) | §7.3 | A webapp replays outbox effects through the session lane in live use; no cross-app drain in the audit trail (origin binding holds); operator attribution visible |
| P14 | `session`-adapter replica/outbox contract (`CoreReplicaClient`, refresh-on-focus v1, translated-effect outbox) | §5.2 | Two webapps (tada, billy) share the appkit module in live use; replay idempotent (no double-mints); refresh-on-focus liveness accepted in operator use |
| P15 | §6 store disposition: migration vehicle + optional desktop cache; write-role not normative post-flip | §6 | Covered by P12's cutover runbook on the desktop build: optimistic apply + redrain converge; re-pull refresh observed in live use |

Non-provisional rulings (R1–R13, §1.4) are ratified and carry the session of
record noted there. P12–P15 (`provisional(2026-12-14)`) carry the 2026-12-14
webapp write-lane rulings (design memo of record:
`notes/webapp-write-lane-design.md` §8–§9) — the rulings are ratified as
direction; the mechanics above are not.

---

## 15. Open questions

Owner: operator. Each carries a recommendation.

1. **Drain vocabulary final disposition** — the platform drain keeps the
   name; the tada/billy trigger usage retires with their backends (§7.1).
   Option: additionally rename the legacy triggers ("push trigger") during
   the transition window. Recommendation: no rename — the collision is
   transitional and disjoint; spend the effort on the migration instead.
2. **SDK name** — `@memogarden/appkit` vs alternatives
   (`memogarden-client-sdk`, `mg-appkit`). RFC-009's `memogarden-sdk` stays
   roadmap regardless. Recommendation: keep `@memogarden/appkit`; it is
   short, scopes cleanly, and does not collide.
3. **First-enrollment consent depth in IdP-mode** — is the device-flow
   approval sufficient consent for seeding the grant ceiling (§10.2), or
   must first enrollment ALSO show a console card? Recommendation:
   gesture-only for apps whose `requested_grants` match their published
   manifest; console card only when a request exceeds it (keeps the
   operator's involvement at one gesture, per RFC-018's spirit).
4. **Default TTL for enrolled app keys** — inherits RFC-018 §18 Q1 (open
   there). Recommendation: none in v1 (expiry machinery exists; a rotation
   flow deserves its own design once device churn is real).
5. **Offline edits of drained records** — v1 makes drained records read-only
   locally (§7.2); an offline-edit lane would need Core-side amend batching.
   Recommendation: keep the non-goal until a real offline-editing use case
   appears in live use. (Amended 2026-12-14: the Core-era flip dissolves
   this for flipped apps — the outbox/redrain lane IS offline editing,
   §7.2; the non-goal survives pre-flip only.)
6. **Webapp-mode offline writes** — v1 webapp IndexedDB is a read cache;
   writes require connectivity. Recommendation: keep read-cache-only in v1;
   revisit only if webapp users hit offline-write friction that Electron
   mode does not already cover. (Amended 2026-12-14: superseded for
   flipped apps — webapp IndexedDB becomes cache + outbox with outbox
   replay, §5.2/§7.2; open only pre-flip.)
7. **Missy re-point timing** — keep the dumb-pipe proxy until the `/operator`
   cookie lane has baked (P5), or re-point immediately after Phase 1.
   Recommendation: after P5 ratifies; missy is read-only and urgent for
   nobody.
8. **Shared-profile `chromium --app` fallback trigger** — document-only
   today (§12.1). Recommendation: revisit only if the ~100–150 MB PSS/app
   target is missed in practice on the operator's hardware.
9. **Item-type handler mechanism for launch-from-MG** — a MemoGarden item
   opening in its appropriate app: default item-type handler config (DE
   filetype-handler pattern) / manifest-declared handles / registry.
   `provisional(2026-12-13):` Owned here; resolved when one launch flow
   works end-to-end.
10. **Core-era flip execution** — the flip itself is RULED (per-app,
   operator-gated, one-way; no dual-write step; reversible only by
   re-running a backend era — §7.2, §13.1). Open: the flip-day tooling and
   runbook — gate verification (pending == 0, deferred == 0, snapshot
   facts complete), old-store freeze, importer retirement, post-flip
   verification. Recommendation: build it with the owning app's flip slice
   (tada 5.1c) rather than platform-generic tooling first.
11. **Reminder lane for phone reminders post-retirement** — **SUPERSEDED
   `provisional(2026-12-15)`** by the unified notification layer design
   memo (`notes/unified-notifications-design-memo.md`; rulings §11): the
   VAPID/timer machinery of the 2026-12-14 direction below become
   mechanisms INSIDE the layer, and the "subscription entities" phrasing
   is superseded by ruling 5 (subscriptions are out-of-band with the
   server, never memogarden entities or Core schemas). The gate this item
   carries is unchanged and now lives on the layer: reminders live
   through memogarden-control + a phone trellis gates `tada.service`
   retirement ONLY, not the write lane (§13.1). Original direction kept
   for history: web-push dies with the app backend and the platform has
   no reminder sweep — platform VAPID web-push + subscription entities +
   a systemd-user-timer sweep over Core due items (ruling 2026-12-14).
12. **Shared settings home** — parked with a default (2026-12-14): shared
   settings (e.g. billy's baseCurrency) stay per-device `app_local` v1
   (§6.2); no Core home yet. Recommendation: revisit when a second device
   actually diverges on a setting that matters.

---

## Appendix A — Electron memory levers

Target: ~100–150 MB PSS per app (default 250–400 MB). **Measure PSS (smem),
not RSS** — RSS double-counts shared code pages and hides the real picture.

- V8 baseline (per isolate): startup snapshot incl. ICU, bytecode + JIT
  tiers, hidden classes/maps, IC + feedback vectors, GC bookkeeping — heap
  growth scales with system RAM. Levers: `--js-flags="--max-old-space-size=192
  --max-semi-space-size=4"` heap caps.
- Blink doc state: DOM + wrappers, CSSOM, style engine, layout/paint trees,
  font caches, **decoded image cache — the biggest single item (4 B/px
  RGBA)**. Levers: thumbnails + virtualized lists everywhere; never decode
  full-size images for list rendering.
- Disable features that shells never need: `disable-features=BFCache,Translate,
  Autofill,MediaRouter` + `setSpellCheckerEnabled(false)`. Back-forward cache
  is pure waste in single-window shells.
- `app.disableHardwareAcceleration()` saves ~50–100 MB — verify scroll feel
  per app before keeping it.
- Window lifecycle: `destroy()` on close, never hide-and-keep-alive.
- Slim bundles: metadata scales with code surface — keep the template lean.
- Sharing reality: OS mechanisms share file-backed code pages only (page
  cache, same binary/inode — the system/Flatpak electron packages pay here);
  V8 heaps and Blink doc state are never shared across apps.
- Fallback if RAM dominates: shared-profile `chromium --app` launcher (one
  process tree for all app windows, OPFS for files) — saves ~50–100 MB per
  extra app at the cost of OS integration (§12.1).

---

## References

- RFC-005 `plan/rfc_005_memogarden_api_design_v8.md` — verb surface,
  envelope, error semantics; `/apps` REST compatibility + `/capabilities`
  tracked there.
- RFC-009 `plan/rfc_009_memogarden_apps_v1.md` — predecessor application
  model; standalone mode / manifest / registration superseded (§1.3);
  supervised-IPC SDK stays roadmap.
- RFC-010 (agent identity) — INV-1 carve-out, INV-2 chain, INV-7 per-device
  keys → one agent; G4 retirement re-anchoring.
- RFC-011 `plan/rfc_011_scopes_grants_access_v1.md` — grants vocabulary; the
  word "scope" is never used here for authorization.
- RFC-013 `plan/rfc_013_browser_session_host_v1.md` — decision D-2, the
  legacy drain-trigger ruling §7.1 disambiguates.
- RFC-015 `plan/rfc_015_operator_console_v1.md` — console IA; password
  amendment pending; CLI verb tree.
- RFC-018 `plan/rfc_018_app_enrollment_v1.md` — enrollment protocol; §5–§7,
  §13 amended here; §8–§11 carried forward.
- RFC-019 — authn/authz architecture — landed 2026-12-13 (`65b138f` +
  amendment `49215c2`): §1–§3 rulings, §4 client inventory, §6 enrollment,
  §7 BFF, §8 cookies, §9 MCP+DCR, §10 LAN, §11 reserved names, §12 app
  anatomy & phasing, §13 ratification register.
- IdP `plan/identity_provider_specification_v0_1.md` — device grant §8.1–8.3,
  client binding §9.2, managed subdomains §9.3, rollout §11.
- Agent memory `memogarden-auth-architecture` — session of record for the
  2026-12-12/13 rulings (rounds 1–6).
- Agent memory `memogarden-idp-plan` — IdP live state, flip B1–B5 complete,
  Phase 2 devices pending.

## Revision history

- v0.1 DRAFT — 2026-12-13. Initial draft from the 2026-12-12/13 client-
  platform rulings (agent memory `memogarden-auth-architecture` rounds 1–6)
  and the pinned drafting spec. RFC-020 numbering retired per operator
  naming ruling (R13); accepted-provisional defaults carried as
  `provisional(2026-12-13)` with criteria (§14); RFC-019 referenced by name
  pending its merge (§1.4).
- v0.1 DRAFT, phase-3 landed deltas — 2026-12-13. Drain endpoint landed:
  §7.3 path adjusted per P11 (POST /mg/drain; the /mg path family hosts
  the api-key data-plane trio), landed-implementation semantics of record
  (refs.<app_id> mapping via find_by_ref, amend = set-merge, relations in
  data remapped — no edge minting v1, batch bounds ≤1000, app-key-only
  binding checks); §11.1 /mg row + §13 touchpoints annotated.
- v0.1.1 DRAFT — 2026-12-13. RFC-019 landed; §-references wired (§1.4),
  reserved-path registry reconciled with RFC-019 §11.1, ratification
  registers cross-linked (§14), mDNS advertiser aligned to RFC-019 §10.1.
- v0.1.2 DRAFT — 2026-12-14. Webapp write lane + Core-era flip amendments
  (rulings 2026-12-14; design memo of record
  `notes/webapp-write-lane-design.md`): §3/§5.3 webapp mode gains the IDB
  cache + outbox write lane (cache-only-viewer wording retired); §7.2
  appends the Core-era flip (verified-drain flip gate, desktop
  local-write + queued redrain, webapp outbox replay, post-flip
  cache-refresh re-pull authorized); §7.3 gains the platform-surface
  session-drain lane (cookie+CSRF, origin-bound `app_id`; app-key lane
  untouched); §5.2 session adapter gains the replica/outbox contract;
  §6 annotated as migration vehicle + optional desktop cache; §13.1 gains
  the write-capable-companion gate + one-cutover-moment ordering (tada
  reminder gate); §14 P12–P15; §15 flip/reminder-lane/shared-settings
  entries. All new mechanics `provisional(2026-12-14)`.
