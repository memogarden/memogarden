# OF-09 — offline-stance delta sweep (PL-1, redirected)

**Date:** 2026-12-26 · **Worktree:** `~/.wt/memogarden/stance-sweep` ·
**Branch:** `docs/offline-stance-rfc-sweep` · **Spec of record:**
`notes/offline-first-review/phase0/C-sweep-spec.md`

**PL-1 redirection (operator, 2026-12-26):** no new RFC — "This stance
doesn't seem suitable as an RFC; it simply imposes constraints on the
solution, for reasons that are already well understood. Since
implementation details don't belong in an RFC, consider which existing
RFCs need updating to reflect this stance."

**Stance of record:** `notes/offline-first-stance.md` (ratified operator
stance, 2026-12-23; recorded 12-24) + AGENTS.md principle #6 (already
landed — outside this sweep's universe). **Feeding rulings**
(`rulings-of-record.md`): R1 + the five OQ outcomes (structural split:
core loopback-only + wildcard LAN proxy + home-subnet firewall gate;
three-tier naming `memogarden.localhost` / `.local`+`.internal` /
`.net`; identity handshake thread; multi-backend front door), R2 (mode
vocabulary: offline default / online enhancement / degraded = local
server unreachable), R3 (console = live-query, not online-only).

**Amendment style:** RFC-019 delta-review style
(`plan/rfc_019_delta_review_2026_12_13.md`): short dated note-style
blocks near the top of each affected doc (or at the affected section),
bodies preserved, no section renumbering, no rewrite of intent — the
stance adds a constraint LAYER, it does not rewrite design.
`provisional(2026-12-26):` markers only where content is unratified.

**Universe (27 docs):** `plan/rfc_00X_*.md` (all), `plan/identity_provider_specification_v0_1.md`,
`plan/client_platform_specification_v0_1.md`, `plan/memogarden_prd_v0_11_0.md`.

**Verdict criteria** (from the spec): a doc needs an amendment when it
(a) assumes connectivity (discovery/enrollment cadences, tunnel-only
reachability, online-only flows), (b) now has a ruled offline-first
constraint layered on (server posture, LAN tier, naming, certs,
handshake direction), or (c) explicitly contradicts the stance
(dead ends, must-be-online flows without a degraded path).

---

## 1. Summary table (doc → verdict)

| Doc | Verdict | One-line reason |
|---|---|---|
| `memogarden_prd_v0_11_0.md` | **UPDATED (applied)** | Mandated principle block near Core Principles + R2 mode vocabulary ("Local-first" extends from privacy default to availability constraint). |
| `client_platform_specification_v0_1.md` | **UPDATED (applied)** | §9.1's "offline-first mitigation out of scope here" superseded by the ratified stance; §11.3 Host allowlist is LAN-blind (OF-22) vs the ruled naming tiers; §8.2/§9 gain the handshake + naming/TLS thread pointers. |
| `rfc_019_authn_authz_v0_1.md` | **UPDATED (applied)** | §1.3's "offline-first mitigation is future work, not a v1 requirement" contradicts the ratified stance; §10 gains the three ruled threads; §10.5/§12.2 loopback-bind gains the R1 proxy split. |
| `rfc_018_app_enrollment_v1.md` | **UPDATED (applied)** | R4/§5 instance addressing gains the ruled three-tier naming; §5/§6 gain the identity-pinning (handshake) anchor — enrollment is where instance identity pins. |
| `rfc_015_operator_console_v1.md` | **UPDATED (applied)** | R3 ruling recorded: console is live-query by design, not online-only; truthful server-unreachable notice; LAN reachability = OF-22. |
| `rfc_001_security_operations_v5.md` | **UPDATED (applied)** | §7 bind postures (§7.2 `0.0.0.0`, §7.3 LAN-configurable) superseded for the core process by the R1 structural split (core loopback-only; proxy owns wildcard binds). |
| `rfc_004_package_deployment_v2.md` | **UPDATED (applied)** | §6 units' `network-online.target` + §5.1/container `BIND_ADDRESS=0.0.0.0` carry the OF-01 online-assumption; server directive (loopback drop / opportunistic catch-up / stable-connection return) layers on. |
| `rfc_007_runtime_operations_v2.md` | **UPDATED (applied)** | §3.1 same unit rule as RFC-004 §6; §3.2 health gains the R2 connectivity-mode axis (online/offline/degraded) beside the data-health axis. |
| `identity_provider_specification_v0_1.md` | **UPDATED (applied)** | Framing note: the IdP is the online-enhancement plane under the R2 vocabulary (its unreachability does not degrade localhost/LAN); thread-3 naming feeds §9.3's wildcard direction. |
| `rfc_009_memogarden_apps_v1.md` | no update | Already carries the canonical offline rationale (F1 amendment: "apps must survive a MemoGarden crash and keep working offline"); remainder is superseded or connectivity-neutral. |
| `rfc_019_delta_review_2026_12_13.md` | no update | Historical sweep record (the style exemplar this sweep follows). |
| `rfc_005_memogarden_api_design_v8.md` | no update | Verb surface is transport-neutral local-first data plane; "discovery" there = capability discovery (roadmap), not network discovery. |
| `rfc_006_error_handling_diagnostics_v1.md` | no update | Local error/diagnostics framework; no connectivity content. |
| `rfc_002_relation_time_horizon_v5.md` | no update | "Degraded" there = fidelity (fossilization), not connectivity. |
| `rfc_003_context_mechanism_v5.md` | no update | §7.3 multi-device sync is TBD future work that already lists offline operation as a requirement — aligned; INV-2 "synchronized append" is in-process, not network. |
| `rfc_008_transaction_semantics_v1_2.md` | no update | "Degraded" = SAFE MODE (data consistency); `synchronous=FULL` is a SQLite pragma. |
| `rfc_010_agent_identity_v1.md` | no update | Identity/attribution model is local; already amended by RFC-019. |
| `rfc_011_scopes_grants_access_v1.md` | no update | "Degraded context coherence" is prose, not a connectivity assumption. |
| `rfc_011_implementation.md` | no update | Dated status tracker (historical). |
| `rfc_011_visibility_addendum.md` | no update | Read predicates; connectivity-neutral. |
| `rfc_012_provider_accounts_v1.md` | no update | Sync-state design is already catch-up-shaped (historyId, done-sets, first-post-deploy enumeration); upstream-online is the provider's function (exception class). Network-absence runtime behavior is covered by the RFC-004 runtime note (§12.2 provider runtime is RFC-004's). |
| `rfc_013_browser_session_host_v1.md` | no update | Already outage-tolerant (staging cache, never-evict, drain watermark); live-web capture is inherently online — the acknowledged exception shape. |
| `rfc_013_ingestion_decision_register.md` | no update | D-3 already rules outage tolerance ("cache may grow during outages", never evict). |
| `rfc_014_gcal_provider_v1.md` | no update | Provider for an upstream online service (exception class); runtime posture covered by the RFC-004 note. |
| `rfc_016_whatsapp_provider_v1.md` | no update | Failure-semantics table already handles phone-offline (silent skip); staging decoupling. |
| `rfc_017_origin_first_classification_v0_1.md` | no update | Local classification model; connectivity-neutral. |
| `rfc_020_provenance_ontology_v0_1.md` | no update | Relations ontology; connectivity-neutral. |

**Counts: 9 docs updated (amendments applied) · 18 no-update ·
0 listed-only amendments (all judgment-heavy material is parked as
planning-session questions, §3) — see §4 for counts in question form.**

---

## 2. Amendments applied (9 docs)

All are note-style blocks dated 2026-12-26; body text preserved; no
section renumbering. Full text lives in the amended docs; this section
records placement + intent.

| # | Doc | Placement | What the note does |
|---|-----|-----------|--------------------|
| A1 | PRD | Blockquote after Core Principles (§Overview) | Principle block (mandated by the spec): offline-first is a platform constraint; pointer to AGENTS.md #6 + stance memo; R2 mode vocabulary; extends "Local-first architecture". |
| A2 | RFC-019 | Top amendment block (before §0) | Supersedes §1.3/§0#3's "future work" wording (stance ratified; mitigation = OF worklist, P0 OF-01); §10 gains the three threads (handshake / front door / naming+TLS, cert recommendation `provisional(2026-12-26):`); §10.5/§12.2 gains the R1 proxy split. |
| A3 | client-platform spec | Top amendment block (before §1) | §9.1 "out of scope here" superseded; §11.3 LAN-blind allowlist named (OF-22) vs ruled naming tiers (exact entries = open question); §8.2/§9 identity-advertisement + naming/TLS pointers; ⚠ SW-secure-context constraint flagged. |
| A4 | RFC-018 | Second amendment block (after the 2026-12-13 one) | §5/§6 identity-pinning anchor (handshake thread); R4 addressing re-anchored to the three-tier naming; enrollment may stay online-time; reconnect MUST stay offline-capable. |
| A5 | RFC-015 | Second amendment block (after the 2026-12-13 one) | R3: live-query by design, not online-only; truthful server-unreachable notice; LAN = OF-22; hosting superseded by `/operator` (client-platform §10.6). |
| A6 | RFC-001 | Blockquote under §7 heading | R1 structural split supersedes direct core binds (§7.2 `0.0.0.0`, §7.3 LAN-configurable) for the core process; §1.6 satellite profile noted as already aligned. |
| A7 | RFC-004 | Top amendment block (before Abstract) | §6 units: `network-online.target` = boot ordering only; service MUST serve loopback with no network (OF-01 class); §5.1/container `BIND_ADDRESS=0.0.0.0` superseded for the core by the proxy split; opportunistic catch-up stated. |
| A8 | RFC-007 | Top amendment block (before Abstract) | §3.1 unit rule (same as RFC-004 §6); §3.2 health gains the R2 connectivity-mode axis; §7 operating modes stay the data-health vocabulary (collision resolved by axis, not redefinition); field shape = worklist W4. |
| A9 | IdP spec | Third amendment block (after the 2026-12-13 one) | IdP = the online-enhancement plane (its unreachability never degrades localhost/LAN); thread-3 `memogarden.net` tier unifies with §9.3 wildcard direction. |

---

## 3. Parked for the offline-first planning session (listed-only)

Judgment-heavy material deliberately NOT edited into any doc:

- **Q1 — LAN-tier TLS / secure contexts (thread 3; shapes the proxy).**
  Service workers require a secure context: `http://memogarden.local` /
  `.internal` are not secure contexts, so LAN webapps need the proxy
  terminating TLS with an enrollment-distributed internal CA, or the
  LAN webapp tier stays native/API-only. The cert approach of record is
  an **agent recommendation, not a ruling** (mint-at-install ECDSA P-256
  CA, name-constrained, CA key in HACM, per-site leaves; mkcert =
  quick-start fallback; step-ca rejected; LE-DNS-01 = viable pocket
  option but changes the ruled naming) — `provisional(2026-12-26):`.
  Operator must rule; the outcome amends client-platform §9.4 + RFC-019
  §10.2/§15.3 (TOFU posture) for real.
  **RESOLVED (2026-12-28, Thread C/C-4):** the minted CA+leaf are LIVE
  (ratified by execution); mint-at-install is the standing model; leaf
  re-mints independently of the CA (SAN churn ≠ device re-trust);
  TOFU-SPKI superseded as the LAN default by CA-distributed trust +
  instance pinning (stays the native-app fallback). §9.4/§10.2/§15.3
  amended.
- **Q2 — Server-identity handshake protocol (thread 1; OQ-2 + OQ-4 +
  OQ-5 converge).** LAN discovery → identity verification → negotiated
  connection. Working shape: mDNS TXT advertises `instance_id` + instance
  public key; apps pin instance identity at enrollment (RFC-018/019
  already mint identity; `/-/health` exposes `instance_id`; client-platform
  §8.1 already fails closed on `instance_id` change). Prior art surveyed
  (rulings-of-record.md): DNS-SD TXT, HomeKit/Matter commissioning,
  Tailscale, Matrix `.well-known`; anti-pattern SSDP/UPnP. Open: where
  the protocol spec lives (client-platform §9 extension vs RFC-019 §10
  extension vs its own memo), and the pin-at-enrollment wire detail.
  **RESOLVED (2026-12-28, Thread A):** spec of record =
  `plan/server_identity_handshake_specification_v0_1.md` (own process
  spec, house rule — RFC-021 not minted); design: separate Ed25519
  instance identity keypair + `/-/identity` surface (nonce proof) +
  enrollment `server_identity` block (the wire detail) + discovery
  lanes D1 DNS-SD TXT / D2 static names / D3 typed-first-touch; v0 of
  the ladder (TLS CA-chain + `/-/health` instance_id) is LIVE today.
  Pointer amendments land in RFC-019 §10/§11.1, client-platform
  §8/§9/§11.1, RFC-018 §5/§6.
- **Q3 — Multi-backend LAN front door (thread 2).** The proxy
  generalizes beyond the core to user-created apps: negotiation handled
  on the app's behalf; apps know standard hostnames, verify identity,
  authenticate. Touches the client-platform app model (§3/§11/§13) and
  concentrates firewall exposure into one gated place. Open: which
  surfaces move behind it, and what `memogarden.app.yaml` must declare.
  **RESOLVED (2026-12-28, Thread B):** the front door of record is the
  live topology itself (one gated proxy :8443 + tunnel → loopback
  platform); all seven surfaces already ride it — nothing moves; the
  standing invariant is platform law (no non-loopback binds; LAN
  exposure only through the front door); `memogarden.app.yaml` gains a
  DESIGNED-but-PARKED `server:` block for user-created non-platform
  backends (loopback-listen declaration, `/apps/<slug>/srv/` prefix —
  lands with the first real use case). Design memo:
  `notes/offline-first-review/phase2/front-door-design.md`.
- **Q4 — Host allowlist LAN entries (OF-22 implementation).** Concrete
  allowlist universe for the LAN tier: `memogarden.local` (mDNS),
  `memogarden.internal` (static fallback), raw LAN-IP hosts — and
  whether the allowlist matches by suffix, exact host, or resolved
  identity. Client-platform §11.3 amendment waits for this ruling.
  **RESOLVED (2026-12-28, Thread C/C-3):** the LAN entries landed as
  EXACT names in Phase 1 and exact matching STANDS (suffix matching
  rejected — exactness is the rebinding defense). Raw-IP entries stay
  REJECTED (operator ruling 12-27). One proposal awaits operator
  ruling at spec review: the identity-verified host lane (raw-IP Host
  accepted only behind a CA-chained TLS cert + verified instance
  identity — browser-side hostname validation already kills rebinding
  for browser clients). **DISPOSITIONED (2026-12-28, operator
  direction): the lane is PARKED — stays closed** pending the
  Android-satellite revisit (`notes/android-satellite-design-direction.md`);
  the router DNS entry stands as the near-term action item (static DNS
  confirmed available on the home router).
- **Q5 — Provider-runtime network-absence mechanics.** The constraint
  is recorded (RFC-004 note: queue locally, catch up opportunistically,
  online binds return only on stability). Open mechanics: backoff
  cadence for provider runs failing on no-internet vs upstream error,
  and where run-history records the distinction (RFC-004 §12.2 slice;
  RFC-012 sync-state untouched).
- **Q6 — R2 interpretation flag (carried from rulings-of-record.md).**
  "Absence of either can then be considered degraded" is read as
  "absence of the LOCAL (LAN/localhost) server" — losing the internet
  alone is offline (the default, fully functional), not degraded. If
  the operator meant "absence of internet alone is degraded", the mode
  vocabulary in the PRD block, RFC-007 note, and client-platform note
  needs a one-word correction.

---

## 4. Sweep statistics

- Universe: 27 docs (24 `rfc_00X_*.md` incl. the delta-review record,
  + IdP spec, + client-platform spec, + PRD).
- Amendments applied: **9 docs / 9 note blocks** (A1–A9).
- Listed-only amendments: **0 blocks** — judgment-heavy material is
  parked as **6 planning-session questions** (Q1–Q6).
- No-update verdicts: 18 docs (per doc reasons in §1).
- Deletions: none. Body-text rewrites: none (all amendments are
  additive blockquote notes; the PRD block also adds no body text
  beyond its own block).

---

## 5. Reading order for the planning session

1. `rulings-of-record.md` (stance + rulings + threads) — the material
   this sweep translated.
2. This doc §1 (verdicts) → §3 (parked questions Q1–Q6 are the
   session's decision list).
3. The nine amended docs' 2026-12-26 blocks — each is the
   constraint-layer statement those designs now carry.
