# RFC-019: Authentication & Authorization Architecture

**Version:** 0.1
**Status:** DRAFT — decisions provisionally ruled 2026-12-12/13; ratification deferred until implementation + ~1–2 months of baked use (see §13).
**Author:** JS
**Date:** 2026-12-13
**Related:** RFC-010 (Agent Identity & Attribution), RFC-011 (Scopes, Grants & Access), RFC-015 (Operator Console & CLI), RFC-018 (App Enrollment — amended: consent surface split by mode; R6 break-glass recast; principles preserved, §6.0/§14), IdP spec (`plan/identity_provider_specification_v0_1.md`), Client-platform architecture + implementation proposal (successor work; not an RFC — referenced from §12)

> **Amendment (2026-12-26, offline-first stance).** The ratified
> offline-first stance (`notes/offline-first-stance.md`, operator
> 2026-12-23) is platform law and layers this RFC:
>
> 1. **§0 decision 3 / §1.3 (outage posture)** — "offline-first
>    mitigation is future work, not a v1 requirement" is SUPERSEDED:
>    the stance is ratified and the mitigation is the OF worklist
>    (`notes/offline-first-review/00-synthesis.md`; P0 = OF-01 bind
>    crash-loop class, ruled 2026-12-26 as the structural split: the
>    core binds loopback only, permanently; a separate LAN proxy binds
>    the wildcard; foreign-LAN gate = static home-subnet firewall
>    rule). §1.3's JWT-for-remote rule stands — remote access remains
>    the online-enhancement plane; offline (the default stance) is
>    loopback/LAN.
> 2. **§10 (LAN/offline)** — three design threads opened 2026-12-26
>    (rulings of record) evolve this section: the server-identity
>    handshake (mDNS TXT identity advertisement + enrollment-pinned
>    instance identity — the client-platform spec's §8.1/§8.2
>    `instance_id` pinning is the anchor), the multi-backend LAN front
>    door (the proxy generalizes beyond the core), and the three-tier
>    naming + TLS scheme (`memogarden.localhost` / `memogarden.local`
>    + `.internal` / `memogarden.net`; LAN-tier TLS via an
>    enrollment-distributed internal CA — `provisional(2026-12-26):`
>    agent recommendation, planning session to rule). §10.2's TOFU
>    posture reads subject to that thread.
> 3. **§10.5 / §12.2 (loopback-bound)** — the bind topology gains the
>    ruled proxy split (item 1): the core process stays loopback-only;
>    wildcard binds belong to the separate LAN proxy.

> **Amendment (2026-12-28, offline-first Phase 2 — Thread C: naming + TLS ratified).**
> Rulings of record:
> `notes/offline-first-review/rulings-of-record.md` §"Phase-2 thread
> resolutions (2026-12-28)" (commit `0aa51a8`).
>
> 1. **§10.1 (Discovery)** — the advertiser of record = **avahi** (landed
>    Phase-1, operator-gated; the "advertisement via python-zeroconf"
>    ruling is SUPERSEDED; zeroconf-in-process stays an allowed
>    packaged-install alternative). The `.local` tier's role per the
>    ratified naming: mDNS-capable desktop tier (Linux+avahi, macOS,
>    Windows 10+) + DNS-SD identity-advertisement carrier — NOT a
>    universal auto-discovery name (empirically unresolvable in Android
>    browsers, 12-27 addendum); `.internal` is the static-DNS universal
>    LAN tier (router DNS entry RECOMMENDED). DNS-SD TXT identity
>    advertisement + the verification handshake are designed in
>    `plan/server_identity_handshake_specification_v0_1.md` (landing in
>    this same Phase-2 session).
> 2. **§10.2 / §15.3 (Transport / TOFU rationale)** — the TOFU posture
>    ("long-lived self-signed certificate; first use pins it") is
>    SUPERSEDED as the LAN DEFAULT by the landed reality: an owned
>    internal CA (ECDSA P-256, name-constrained to the memogarden names +
>    loopback + private IP ranges; CA ≈2036, leaf ≈2031, minted
>    2026-12-26) with CA-distributed trust (device trust store /
>    enrollment lane) + instance identity pinning per the handshake spec.
>    TOFU-SPKI remains the native-app fallback where no CA is installed.
>    The leaf re-mints independently of the CA: SAN churn (e.g. LAN IP
>    change) = proxy cert redeploy only, never device re-trust.
> 3. **§10.4 (Outage authn)** stands unchanged for the plain-HTTP fallback
>    (scoped keys only); identity VERIFICATION (as opposed to discovery)
>    requires the TLS+CA layer — over plain HTTP the handshake degrades to
>    discovery only (the handshake spec's verification profiles).

> **Amendment (2026-12-28, offline-first Phase 2 — Thread A: server-identity handshake of record).**
> Rulings of record:
> `notes/offline-first-review/rulings-of-record.md` §"Phase-2 thread
> resolutions (2026-12-28)" (commit `0aa51a8`); protocol spec of record:
> `plan/server_identity_handshake_specification_v0_1.md`.
>
> 1. **§10.1 (Discovery)** — the mDNS advertisement evolves into a DNS-SD
>    service advertisement with identity TXT keys of record: `instance`
>    (uuid), `pk` (instance identity pubkey), `name` (instance_name),
>    `ver` (api_version), `idm` (identity_mode), `tls` (1|0), `port=8443`
>    (the LAN proxy listener — NOT loopback 7400). Discovery re-homes to
>    the handshake's lanes (D1 DNS-SD where mDNS works / D2 static names
>    / D3 typed-first-touch, + stored-config reconnect; spec §5).
> 2. **§10.2 (Transport)** — TOFU is subsumed by the handshake's pinning:
>    first-touch capture of the public identity document + the
>    enrollment-delivered `server_identity` pins (spec §7). Verification
>    profiles per lane (spec §8): LAN = internal-CA chain + name/IP-SAN +
>    instance pin (+nonce proof); tunnel = web PKI (CF edge cert) +
>    instance pin — the pin is the LOAD-BEARING identity check where CF
>    terminates TLS; plain HTTP = DISCOVERY ONLY, never verification.
> 3. **§11.1 (Reserved paths)** — `/-/identity` joins the reserved and
>    served set: unauthenticated, public material only (instance_id,
>    instance_name, pubkey, key_id, CA/leaf fingerprints; nonce proof per
>    spec §4).
> 4. **§6 (App enrollment)** — the enrollment completion payload gains
>    `server_identity` {instance_id, pubkey, key_id,
>    tls_ca_fingerprint, tls_leaf_fingerprint} (the RFC-018 amendment
>    block; spec §7) — §6.0's "everything else is learned through the
>    protocol" now explicitly includes the instance's pin material.

---

## 0. Summary decision table

This RFC fixes MemoGarden's authentication and authorization architecture for
humans, agents, and harnesses across localhost, LAN, and internet access.
Every decision below was ruled in design rounds 2026-12-12/13. Status values:

- **Ruled** — firm operator ruling: structural acceptances, rejections,
  revocations, and security invariants.
- **provisional(2026-12-13):** — accepted-provisional per the 12-13 status
  correction ("accepted" in rounds 4–5 = accepted-provisional, NOT ratified);
  ratification criteria per row in §13.

**Normative vs. suggestive:** decision and invariant statements are
normative. Mechanism shapes marked *suggested* are illustrative —
successor specifications (notably the client-platform proposal) and
implementation work fix details.

| # | Area | Decision | Status |
|---|------|----------|--------|
| 1 | Two-plane model | `memogarden.net` = issuer at the network boundary (human authn + OAuth AS + §9.3 trust anchor); never authorizer, attribution ledger, or loopback participant (§2). | Ruled |
| 2 | Credential/actor split | Operator-via-JWT-only / agent-via-api-key-only split REVOKED — credential format ⊥ actor type; attribution follows the binding (§2). | Ruled (revocation) |
| 3 | Outage posture | JWT required for ALL remote access; Cloudflare outage = localhost-only operation, accepted. | Ruled |
| 4 | Authn lanes | Five use cases map to fixed lanes (§5). | provisional(2026-12-13): |
| 5 | Identity modes | Instance config `identity = none` or `accounts.memogarden.net`; two modes, one codebase (§3). | provisional(2026-12-13): |
| 6 | Local identity | Core `users` row = the principal in both modes; password = the auth layer for connecting apps incl. local; BFF cookie = local standing credential (§3). | provisional(2026-12-13): |
| 7 | Client inventory | Three classes, zero client secrets (§4). | provisional(2026-12-13): |
| 8 | App enrollment | Shared builtin device client + JWT-gated `enroll-app` → Agent=app + capability-scoped api key (§6). | provisional(2026-12-13): |
| 9 | Break-glass | Offline CLI `memogarden auth reset-password`, optional PAM verification as ceremony, no web endpoint (§6.5). | provisional(2026-12-13): |
| 10 | Webapp session | Core-issued BFF cookie; IdP only at login/refresh; Core sessions IdP-independent once minted (§7). | provisional(2026-12-13): |
| 11 | Cookie Domain rule | Domain attribute only within the user's own registrable domain; never `Domain=memogarden.net` (§8). | Ruled (invariant) |
| 12 | MCP + DCR | Core = OAuth resource server; DCR RFC 7591 at the IdP with abuse controls (§9). | provisional(2026-12-13): |
| 13 | LAN posture | mDNS discovery + TOFU TLS; tunnel-first and DNS-01 REJECTED; Tailscale optional-never-required (§10). | Ruled (rejections); posture provisional(2026-12-13): |
| 14 | Reserved names | Path, subdomain, and username policy (§11). | provisional(2026-12-13): |
| 15 | App platform | Static bundle + manifest + shared platform SDK + one Electron shell template; phasing §12, total ≈ 10–12 agent sessions. | provisional(2026-12-13): |

---

## 1. Motivation

### 1.1 Use cases

Five use cases define the entire authentication surface. Anything not on
this list is out of scope until it appears in practice.

1. **Local operator CLI.** The operator's CLI on the box authenticates for
   management and daily use. IdP mode: RFC 8628 device flow → operator JWT.
   Localhost mode: local password login against Core.
2. **Local agents.** Loopback agents (ingestion providers, RFC-010 agents,
   session tooling) authenticate with capability-scoped api keys minted at
   enrollment (§6), stored in HACM.
3. **Remote MCP harnesses.** Harnesses obtain tokens via authorization code
   + PKCE on DCR-registered clients (§9); device-code URL fallback when no
   browser is attachable.
4. **Remote operator.** Browser access to the webapp and console via IdP
   authorization code + PKCE; Core mints the BFF session (§7).
5. **Remote agent.** An agent on a remote host bootstraps via the IdP device
   flow and concludes with an enrolled, capability-scoped api key (§6).

### 1.2 The revoked split

The operator REVOKED the earlier split "operators authenticate via JWT only,
agents via API keys only." Credential format is orthogonal (⊥) to actor
type. Attribution is a property of what the credential is BOUND to, not of
its wire format (§2). RFC-010's core survives — the §2 issuance principle
and INV-2 through INV-7 — but:

- **G4 retires** ("agents authenticate exactly as today; no new credential
  formats").
- INV-1/INV-2 "JWT-gated" gate language re-anchors to "operator-role
  credential, any format" (§14).

### 1.3 Outage posture

JWT for all remote access is required. A Cloudflare outage therefore means
localhost-only operation, and that is accepted; offline-first mitigation is
future work, not a v1 requirement. The LAN lane (§10) softens this for
Electron apps and standing credentials.

---

## 2. Two-plane model

**memogarden.net (`accounts.memogarden.net`) is the issuer at the network
boundary.** It is exactly three things:

1. The human-plane authentication authority (accounts, sessions, MFA).
2. The OAuth authorization server / token mint (authorization code + PKCE
   browser-capable; device code headless).
3. The §9.3 trust anchor (managed subdomains, IdP spec).

It is NOT:

- the authorizer — Core resolves RFC-011 grants;
- the attribution ledger — Core Agent entities own attribution (RFC-010);
- in the loopback path — local providers and agents never traverse it.

**Core resolution path** — every request, regardless of lane:

```
verify credential → resolve binding → resolve grants → attribute
```

**Authorization attaches to the BINDING, never the credential format.** A
JWT bound to an operator and an api key bound to the same operator carry the
same authority; the format of the presented credential never appears in any
authorization decision. This is the load-bearing consequence of the revoked
split (§1.2).

---

## 3. Identity modes

### 3.1 Instance configuration

Instance-level config: `identity = none | accounts.memogarden.net` (future:
any OIDC issuer). Two modes, ONE codebase. Mode `none` disables every IdP
lane — no OIDC, no code+PKCE, no DCR; MCP runs on the api-key lane.

### 3.2 Localhost mode (`none`)

- No OIDC at all.
- Local-only principals, managed by the operator alone.
- Global uniqueness of principal names is NOT guaranteed — fine, because
  instances are sovereign.

### 3.3 memogarden.net mode

- LAN clients: the local identity lane (offline box-console pairing, §3.4).
- Remote webapp/console: IdP redirect.
- Android apps: IdP device flow.

### 3.4 Local identity

Local identity management (round-6 #1, ACCEPTED):

- The Core `users` row is THE local principal in BOTH modes.
- `users.idp_sub` (nullable) is the only local-vs-anchored mark.
- Local credential inventory, all Core-minted and offline-capable:
  - operator password — the auth layer for connecting apps, including
    local;
  - BFF session cookie per browser device = the local standing credential
    (minted by password login OR IdP callback — no new machinery, §7);
  - api keys via enrollment (§6).
- Fresh LAN device offline: box-console pairing gated by the operator's
  LOCAL credential.
- Shadowing (a local principal name colliding with an IdP username) is a
  non-problem: instances are sovereign.
- Upgrade path: bind `idp_sub` later (B6-style linkage) to anchor an
  existing local principal.

### 3.5 Local vs remote: minimal distinction

Distinguishing local from remote users is kept deliberately minimal:

- the instance config flag routes authentication (login form vs IdP
  redirect) — an authn-routing concern only;
- nullable `users.idp_sub` marks anchored principals.

Authorization NEVER branches on locality; RFC-011 grant resolution is
untouched.

---

## 4. Client inventory

Three client classes; **zero client secrets anywhere.** The PWA-backend
retirement (§12.2) removes the last confidential clients.

| # | Client class | Flow | Notes |
|---|--------------|------|-------|
| 1 | memogarden-instance web client | Authorization code + PKCE, public | PKCE works server-side without a secret; client bound to the user's anchor per IdP spec §9.2 |
| 2 | Builtin CLI/device client | RFC 8628 device flow | Shared by CLI, enrollment (§6), and Android; no redirect URIs exist in device flow |
| 3 | DCR'd harness clients | Authorization code + PKCE; device-code URL fallback | Self-registered per §9; controls there |

No per-app OAuth clients: enrollment rides the shared builtin device client
(§6). No redirect URIs in device flow — the class-2 lane has none to abuse.

---

## 5. Authn lanes

The five use cases map to fixed lanes. "Attributes to" is the binding the
credential resolves to at Core (§2).

| # | Use case | Flow | Presented credential at Core | Attributes to |
|---|----------|------|------------------------------|---------------|
| 1 | Local operator CLI | Localhost mode: Core password login. IdP mode: RFC 8628 device flow (builtin client) | Core-issued operator-role credential (session JWT / cookie) | Operator user |
| 2 | Local agents | Enrollment (§6) | `X-API-Key` (capability-scoped, HACM-held) | Agent entity = the app |
| 3 | Remote MCP harnesses | Authorization code + PKCE on a DCR'd client; device-code URL fallback | IdP access token; Core verifies as resource server (§9) | Operator user by default; a pre-minted Agent via opt-in binding (the IdP spec §8.3 shape) |
| 4 | Remote operator | Authorization code + PKCE via IdP (browser) | IdP-minted JWT → Core BFF session cookie | Operator user |
| 5 | Remote agent | RFC 8628 device flow bootstrap → `enroll-app` (§6) | Enrolled `X-API-Key` | Agent entity = the app |

The table is exhaustive: there is no sixth lane, and no lane accepts a
credential outside its row.

---

## 6. App enrollment → drain credential

### 6.0 Relationship to RFC-018

RFC-018 made direct JWT-gated enrollment the break-glass path (its R6).
This RFC makes the JWT-gated call the PRIMARY IdP-mode path, and the two
resolve by mode rather than by contradiction:

- In IdP mode the operator's consent gesture IS the IdP device-flow
  approval (step-up protected, IdP spec §6.2) — the app never ferries
  manual credentials, so the friction R6 guarded against is dissolved.
  The JWT-gated enrollment call (§6.1) is the protocol interface in
  that mode.
- RFC-018's console-registration-approval flow (its §6 review card)
  remains the localhost-mode (`identity = none`) enrollment surface.
- RFC-018's principles carry forward unchanged: R1 (consent required),
  R3 (approval mints the key, grants-scoped), R4 (URL-addressed
  instance).

### 6.1 Flow

No per-app OAuth client. One shared builtin device client performs the IdP
device flow; the resulting operator JWT is spent immediately at Core and
discarded by the app.

1. App (or its installer) runs the IdP device flow on the shared builtin
   client → operator JWT.
2. App calls the JWT-gated Core enrollment endpoint. The normative
   contract is the atomic three-part mint of step 3 (Agent entity,
   capability-scoped key, binding); the endpoint path and field names
   below are one workable shape (*suggested*):

   ```
   POST /enroll-app
   {"app_id": "...", "device_label": "...", "requested_grants": [...]}
   ```

3. Core atomically:
   - mints the app's Agent entity (idempotent — one agent per app, reused
     on re-enrollment);
   - mints a capability-scoped api key;
   - binds key → agent (RFC-010 binding).
4. The app discards the JWT and stores only the api key.

### 6.2 Grants

Grants = `requested ∩ approved`, where the approved sets come from RFC-011
grant profiles. Requesting beyond an approved profile yields the
intersection — not an error, not an escalation.

### 6.3 Key custody

- Interactive apps: OS keyring.
- Agents: HACM, ALWAYS — OS keyring unlock prompts are unacceptable for
  headless use.

### 6.4 Lifetime and outage

- Per-device keys → one agent (RFC-010 INV-7 survives: rotation and
  re-enrollment never fork the agent's history).
- Enrollment is ONLINE-time only. Outage reconnect = stored key against the
  LAN URL (§10); no re-enrollment is possible or needed while offline.
- Loopback RFC 8252 redirect polish is later UX work; device flow makes
  redirect URIs irrelevant for enrollment.

### 6.5 Break-glass password reset (round-6 #2)

`provisional(2026-12-13):` Design as ruled:

- Offline CLI command `memogarden auth reset-password`.
- On Linux, optionally PAM-verified: PAM `unix_chkpwd` validates the current
  user's own password unprivileged (the screenlocker mechanism), so the CLI
  can confirm the human at the keyboard before accepting a reset.
- This is ceremony-not-security for a local box (§15.4) — the PAM check is
  a confirmation ritual, not a control boundary.
- NO web endpoint. A web reset path would add an unauthenticated attack
  surface the CLI lane avoids entirely.

---

## 7. BFF webapp session

- Core issues the webapp session cookie (BFF pattern); the IdP participates
  only at login and refresh.
- CSRF protection is required; same-origin enforcement plus a token is
  one sufficient shape (*suggested*).
- `provisional(2026-12-13):` Lifetime 30d rolling / 90d absolute (matches
  the IdP's ratified app refresh-token ceiling).
- Core sessions are IdP-independent once minted: an existing browser
  session survives IdP and Cloudflare outages on LAN URLs (§10). This
  property is what makes the outage posture acceptable.

---

## 8. Cookies & anchors

Security invariant for every cookie the platform or an app sets:

- The `Domain` attribute may reach only up to the user's OWN registrable
  domain (custom domains may share one cookie across that user's apps).
- **NEVER `Domain=memogarden.net`.** The zone is multi-user; an apex cookie
  leaks across every user's managed subdomain.
- Host-only cookies on managed subdomains (`<user>.memogarden.net`) and on
  `*.localhost` / `*.memogarden.localhost`.

| Surface | Cookie posture |
|---------|----------------|
| Custom domains (user-owned registrable domain) | `Domain` up to the user's registrable domain allowed |
| `memogarden.net` and any shared suffix | NEVER a `Domain` attribute — cross-user leak |
| Managed subdomains (`<user>.memogarden.net`) | Host-only |
| `*.localhost`, `*.memogarden.localhost` | Host-only |

This rule pins into the IdP spec §9.2 (§14).

---

## 9. MCP + DCR

### 9.1 Core as OAuth resource server

Core accepts IdP-minted access tokens on the MCP lane:

- RFC 9728 protected-resource discovery published at Core;
- verification against the IdP's cached JWKS (no per-request IdP call).

### 9.2 DCR (RFC 7591) at the IdP

Harnesses self-register. Accepted controls:

- redirect-URI allowlist;
- first-party scope cap;
- per-user ownership of registered clients;
- rate limit + audit on registration.

Expected implementation surface is small (*suggested*): one registration
endpoint and a client-provenance mark (e.g. a `dynamically_registered`
flag); storage details belong to the IdP spec.

### 9.3 MCP authorization shape

- MCP tokens default READ-ONLY.
- Write tools require consented scopes.
- Harness attribution: operator user by default; a pre-minted Agent via
  opt-in binding (§5 lane 3, the IdP spec §8.3 shape).
- Tool families map onto RFC-011 grant profiles.
- Harness authentication: authorization code + PKCE (harnesses can open a
  browser themselves); device-code URL fallback when headless. TOTP
  rejected — it is a factor, not a credential.

`provisional(2026-12-13):` MCP serves third-party harnesses; MemoGarden's
own agents ride the `/mg` CLI surface — context-compact tool formats
preferred, MCP is the boundary protocol for third-party platforms only.
The AUI concept (RFC-009 §Core Principle) remains future work, gated on
the MCP + CLI foundations.

### 9.4 Bootstrap wizard (round-6 #3, tentatively accepted)

`provisional(2026-12-13):` Try it to know. The wizard is an IdP-mode setup
step only and offers two paths:

- "Connect to accounts.memogarden.net": box device-flow pairing → registers
  the instance web client per IdP spec §9.2 → stores `client_id` (nothing
  secret).
- "Local-only": set the operator password (localhost mode).

---

## 10. LAN / offline

### 10.1 Discovery

- The box advertises mDNS service `_memogarden._tcp` and is reachable as
  `<box>.local`; advertisement via python-zeroconf; TXT records carry
  instance/user/version.
- Discovery is an **Electron-only** feature: Android browsers cannot
  resolve `.local` and no JS mDNS API exists anywhere; webapp/Android users
  type the IP.
- Multicast is same-L2 only — mDNS is discovery, never an authn boundary.

### 10.2 Transport

- TOFU: the box presents a long-lived self-signed certificate; first use
  pins it. Cheap MITM insurance under the accepted outage posture (§15.3).

### 10.3 Ruled rejections

- **Tunnel-first REJECTED** and **DNS-01 split-horizon REJECTED** — both
  depend on public infrastructure, and the LAN lane exists precisely for
  when the internet is interrupted.
- **Tailscale: optional, never required** — supported if the user chooses
  it, never a dependency.

### 10.4 Outage authn

- Standing api keys carry outage authentication (enrollment is online-only;
  the stored key reconnects, §6.4).
- Core-issued web sessions are IdP-independent once minted (§7).
- mDNS provides zero authentication; the accepted outage posture is plain
  HTTP + scoped keys on the LAN, with TOFU pinning where TLS terminates.
  `provisional(2026-12-13):`

### 10.5 Ports

Ports **7400–7409 accepted** (checked against IANA): 7400–7402 are
rtps-discovery / rtps-dd-ut / rtps-dd-mt (DDS/ROS 2 — mostly UDP multicast,
TCP effectively free); 7403–7409 unassigned. ONE memogarden port (`:7400`)
serves API + static app assets + MCP `/mcp` + SSE, loopback-bound and
tunnel-forwarded; unix-socket workers are unchanged. DDS/ROS 2 adjacency is
noted, not feared.

---

## 11. Reserved names

### 11.1 Reserved paths

Apps live under one reserved namespace, `/apps/<slug>/` (self-documenting;
room for future user-created apps; slug uniqueness enforced under `/apps/`;
`/a/` rejected as cryptic). Platform paths are flat.

Reserved and served:

```
/mg  /auth  /mcp  /operator  /apps  /docs  /events  /_assets  /-
/.well-known/  /favicon.ico  /robots.txt
```

(`/-` is the platform-plumbing prefix, e.g. `/-/health`.)

Defensively reserved (unserved):

```
/api  /admin  /settings  /account  /help
```

Any unreserved top-level path → 404.

### 11.2 Reserved subdomains

Blocked at registration AND claim. IdP spec §9.3 list:

```
www root admin accounts api mail mx smtp imap pop3 ns1 ns2 cdn status blog
docs help support app apps auth id sso login staging dev vpn git test
autodiscover autoconfig schemas
```

RFC-019 additions:

```
wpad webmail ftp sftp ssh ntp time oauth oidc token static assets cache db
sql ci build gw gateway home lan cloud remote monitor ns rss feed
```

Shadow rule: any name matching an explicit DNS record on the zone shadows
the wildcard and is therefore unavailable as a user subdomain.

### 11.3 Username policy

| Rule | Value |
|------|-------|
| Charset/shape | RFC 1035 label regex `[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?` |
| Length | 3–63 characters |
| Case | lowercase |
| Reserved list | blocked (§11.2) |
| Issuance | invite-gated; operator mints invites — anti-namesquatting by construction |
| Mutability | immutable in v1 |
| Alphabet | ASCII-only — no homoglyphs by construction |

---

## 12. Shared app architecture & phasing

### 12.1 App anatomy

Every memogarden app is the same four pieces:

1. **Static bundle** — any UI framework; served by the platform under
   `/apps/<slug>/`.
2. **App manifest** — slug, name, grant profile, schema version;
   item-type handles (launch-from-MG: a MemoGarden item opening in its
   appropriate app) are a candidate field, mechanism explicitly open —
   §13.
3. **Shared platform SDK** — the SDK is expected to expose roughly these
   seams (*suggested*; naming and packaging are the client-platform
   proposal's):
   - store adapters: fs-journal (Electron local store) vs IndexedDB
     (webapp mode);
   - drain client (client-platform proposal);
   - auth adapter: BFF cookie (webapp) vs enrolled api key (Electron);
   - credential adapter: keyring (interactive) / HACM (agents);
   - discovery: connection registry + mDNS.
4. **One Electron shell template** — shared packaging, Host allowlist,
   naming, and token bootstrap.

### 12.2 Deployment pivot

- PWA backends RETIRE. Apps are standalone Electron apps locally; webapp
  mode (remote only) = memogarden serves everything under `/apps/<slug>/`.
- Electron apps render locally and keep a local JSON store on the device
  filesystem: schema identical to memogarden's, internal opaque uuids
  (global uuids are minted by memogarden at drain).
- One-way DRAIN to memogarden when available: the app owns local records
  until drained; drained records become a read-only cache; NO
  bidirectional merge. The drain protocol is the client-platform
  proposal's subject — referenced, not drafted here.
- Local naming (accepted, dropping `<username>.` locally):
  `*.memogarden.localhost` + per-app labels + Host allowlist (binds
  127.0.0.1; kills rebinding and cross-app confusion) + token-bootstrap
  cookie for login-free local use. `*.localhost` resolves inside Electron's
  embedded Chromium.

### 12.3 Phases

| Phase | Scope | Estimate |
|-------|-------|----------|
| 1 | Platform core `:7400` + BFF + `/apps/` hosting (local-mode first) | ~1–1.5 sessions |
| 2 | `enroll-app` local-mode | ~1 session |
| 3 | Client-platform proposal (architecture + implementation) + readly pilot (webapp + Electron, service-worker rework, first Access removal) | ~1.5–2 sessions |
| 4 | artilab | ~1 session |
| 5 | billy + tada, incl. `/cmd` pre-gate | ~2–3 sessions |
| 6 | Operator console → `/operator` + missy + studio | ~1–2 sessions |
| 7 | IdP Phase-2 devices → IdP-mode enrollment + Android device flow | ~1 session |
| 8 | MCP / DCR | ~1 session |
| 9 | LAN hardening: mDNS + TOFU + port retirement (7427–7431) + final Access teardown + B7 export (folded with reconciliation) | ~1 session |

Total ≈ 10–12 agent sessions.

**Gate:** never remove an app's Access policy before its replacement is
live-verified.

---

## 13. Open questions & ratification criteria

Every provisional default above is listed here with the evidence that
ratifies it. Nothing in this document is ratified until its row says so.

| # | Item | Provisional default | Ratified when (evidence) |
|---|------|---------------------|--------------------------|
| 1 | BFF session lifetime | 30d rolling / 90d absolute (§7) — `provisional(2026-12-13):` | 1–2 months of daily use without session-lifetime friction or incident |
| 2 | MCP scope model | Read-only default; write = consented scopes; tool families → RFC-011 grant profiles (§9.3) — `provisional(2026-12-13):` | First real harness operates without scope-granularity failures |
| 3 | Local JSON store format | Segmented per-entity files + journal (not one rewritten JSON) under `~/.local/share/memogarden/<app>/`; schema version + client-side migrations — `provisional(2026-12-13):` | Readly pilot survives real offline use plus one schema migration |
| 4 | Drain mechanics | Client-platform proposal: on-launch / periodic / manual triggers; idempotent batches keyed on internal uuid; per-record atomicity; crash resume; persisted local→global uuid remap (relations remap too); drained = read-only cache; no re-pull into the JSON store — `provisional(2026-12-13):` | Client-platform proposal implemented; first successful drain cycle on real data |
| 5 | Instance connection config | Shared registry, per-app override — `provisional(2026-12-13):` | Two or more apps configured without per-app divergence |
| 6 | IdP client bootstrap wizard | IdP-mode setup step: device-flow pairing registers the instance web client; or local-only password (§9.4) — `provisional(2026-12-13):` (round-6 #3: try it to know) | A fresh box completes bootstrap end-to-end via the wizard |
| 7 | Electron updates | Package manager only; declared major pins; no self-updater — `provisional(2026-12-13):` | An update ships through the OS package manager without breakage |
| 8 | Operator console relocation | Console → `/operator` under the platform origin; RFC-015 password retires per §14 sequencing — `provisional(2026-12-13):` | Console live at `/operator` behind the new authn |
| 9 | Enrollment shape | Agent=app (idempotent), capability-scoped key, grants = requested ∩ approved (§6) — `provisional(2026-12-13):` | First app enrolls and operates correctly under intersection grants |
| 10 | Break-glass reset | Offline CLI + optional PAM ceremony, no web endpoint (§6.5) — `provisional(2026-12-13):` | First real password reset performed via the CLI path |
| 11 | LAN outage posture | mDNS + TOFU; plain HTTP + scoped key while the internet is interrupted (§10.4) — `provisional(2026-12-13):` | Phase 9 live-verifies a full offline reconnect |
| 12 | Whole document | All of the above — `provisional(2026-12-13):` | Implementation lands + ~1–2 months of baked use (status line) |
| 13 | Item-type handler mechanism | Open (operator 2026-12-13): launching the appropriate app from a MemoGarden item — default item-type handler config (DE filetype-handler pattern) vs manifest-declared handles vs registry; owned by the client-platform proposal. — `provisional(2026-12-13):` | Ruled when: a handler mechanism is chosen and one launch flow works end-to-end. |

---

## 14. Doc impact

| Document | Change |
|----------|--------|
| RFC-010 | G4 retires ("agents authenticate exactly as today"). The §2 issuance principle and INV-2–7 survive unchanged. INV-1/INV-2 gate language re-anchors from "JWT-gated" to "operator-role credential, any format". |
| RFC-015 | Amendment: the password is the DAILY path in localhost mode only; in IdP mode it is the offline-pairing + break-glass path only. This revises the "retires last" sequencing — otherwise IdP-mode instances would have no offline bootstrap. |
| IdP spec §8.3 | Folds in: Core Agent binding on device approval becomes the enrollment path (§6). |
| IdP spec §9.2 | The cookie Domain rule (§8) pins there. |
| RFC-018 | Amended: consent surface split by mode (§6.0) — IdP mode consents through the step-up-protected device-flow approval and the JWT-gated call is the protocol interface there; RFC-018's console-approval flow remains the localhost-mode surface. R6 break-glass recast; principles R1/R3/R4 preserved. |
| RFC-009 | F1 amendment (2026-12-13): supervised-IPC mechanism superseded by §12 + the client-platform proposal (rationale: process isolation — apps must survive MemoGarden); AUI preserved as future work gated on MCP + CLI foundations; manifest carried (item-type handles open, §13). |
| Client-platform work | Proceeds as an architecture + implementation proposal (not an RFC); RFC-019 §12 defines the shape it must fit. |

---

## 15. Security considerations

### 15.1 Public-client threat model

With zero client secrets, the stealable secrets are tokens and keys, never
clients. Compensating controls (inherited from IdP spec rulings):

- 15-minute access tokens;
- refresh-token rotation with reuse detection (family revocation);
- 90-day absolute device cap;
- revocation UI (`/devices`).

### 15.2 DCR abuse controls

Self-registration is gated four ways (§9.2): redirect-URI allowlist,
first-party scope cap, per-user ownership, rate limit + audit. A hostile
harness can only ever register a client it owns and use scopes it was
consented.

### 15.3 TOFU rationale

mDNS is discovery with zero authentication, and the LAN lane exists for
internet-outage fallback. First-use pinning of a long-lived self-signed
certificate converts an anonymous LAN into a pinned one at the cost of one
trust-on-first-use event. Under the accepted outage posture (plain HTTP +
scoped keys when TLS does not terminate), the scoped key bounds the blast
radius; TOFU is cheap MITM insurance where TLS does.

### 15.4 PAM break-glass analysis

PAM `unix_chkpwd` validates the current user's own password without
privilege (the mechanism screenlockers use), so `memogarden auth
reset-password` can optionally demand the operator's existing OS password
on Linux. This is ceremony-not-security: on a local box, OS-user shell
access already implies data access, so the check adds a human confirmation
ritual, not a control boundary. The load-bearing rule is the absence of a
web endpoint — the CLI lane keeps the reset surface off the network.

### 15.5 Zero-secrets posture

- No confidential clients, no client secrets anywhere (§4).
- Servers hold zero app credentials (artilab precedent: static host +
  transparent proxy; JWT-only routes).
- Agent credentials live in HACM; human credentials in the OS keyring
  (§6.3).
- The IdP and Core each hold only the credential stores they own; the
  two-plane split (§2) keeps the loopback path credential-store-free.

---

## References

- RFC-010 v1.3 — Agent Identity & Attribution; binding/attribution model this RFC generalizes; INV-1/2 re-anchoring (§14)
- RFC-011 — Scopes, Grants & Access; grant profiles consumed by enrollment (§6.2) and MCP scopes (§9.3)
- RFC-015 — Operator Console & CLI; amended per §14
- RFC-018 — App Enrollment; amended (§6.0): consent surface split by mode; R6 break-glass recast; principles R1/R3/R4 preserved
- IdP spec `plan/identity_provider_specification_v0_1.md` — §8.3 (folded in), §9.2 (cookie rule pinned), §9.3 (reserved subdomains, trust anchors)
- PRD `plan/memogarden_prd_v0_11_0.md` — agent-first platform context
- Client-platform architecture + implementation proposal — client platform / drain protocol (successor work; not an RFC; not drafted here)

## Revision History

| Version | Date | Changes |
|---------|------|---------|
| 0.1 | 2026-12-13 | Initial draft from design rounds 2026-12-12/13. Two-plane model; credential format ⊥ actor; identity modes; 3-class client inventory; enrollment → drain credential; BFF sessions; cookie Domain invariant; MCP + DCR; LAN posture (mDNS + TOFU, ports 7400–7409); reserved names; shared app architecture + 9-phase plan (≈10–12 sessions). All acceptances carry `provisional(2026-12-13):`; ratification criteria in §13. |
