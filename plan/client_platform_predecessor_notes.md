# Client platform spec — predecessor notes (distilled 2026-12-13)

> **Naming ruling 2026-12-13 (operator):** this work is an **architecture +
> implementation proposal, NOT an RFC** — RFC-020 numbering retired. The doc
> under draft is `plan/client_platform_specification_v0_1.md`. These notes
> predate the ruling: wherever they say "RFC-020", read "the platform spec".

Sources read: RFC-009 v1.1 (`plan/rfc_009_memogarden_apps_v1.md`), RFC-018 v1 DRAFT
(`plan/rfc_018_app_enrollment_v1.md`), IdP spec v0.1 (`plan/identity_provider_specification_v0_1.md`
§1.2, §2, §4.3, §8, §9.1–9.3, §10, §11), RFC-015 v1 (`plan/rfc_015_operator_console_v1.md`),
worktree `AGENTS.md` (repo/port list), app repos' entry docs (first ~60 lines each),
`plan/client_platform_drafting_spec.md` (pinned decisions), memories `memogarden-auth-architecture`
(12-12/13 rulings, authoritative) and `memogarden-idp-plan` (IdP live state).

## A. Supersession map

**RFC-009 (MemoGarden Application Model v1.1, Draft–roadmap 2026-11-21)**
- Whole RFC is roadmap: supervised-app model (IPC stdin/stdout, process lifecycle, message
  protocol, profiles, registration) is UNBUILT, gated on the app-capable agent runtime
  (MARS set down; successor undesigned). Shipped web apps (studio, readly) are explicitly
  "current-generation HTTP+SSE consumers, not this RFC's target architecture" (status block + rev 1.2).
- § "Standalone Mode" (ports-and-adapters, `MemoGardenAPI` protocol, SQLiteBackend/MemoryBackend,
  capability tiers) — SUPERSEDED by the 12-12 pivot: local JSON store (schema identical to
  memogarden's, internal opaque uuids) + one-way drain; not adapters-over-abstract-API.
- § "App Manifest" (`memogarden-app.yaml`: name/id/version/profile/entry/tools/schemas/permissions)
  — SUPERSEDED in field shape by the platform spec's manifest (slug rules, declared major-pin, grants
  request shape); profile/bundle vocabulary does not carry over.
- § "App Registration" (`memogarden app install`) — SUPERSEDED by RFC-018 enrollment + the
  12-12 `enroll-app` endpoint.
- § "GUI framework guidance" (Open Question 5: Flutter/Electron/Web-only?) — ANSWERED 12-12:
  Electron (system/Flatpak BaseApp); Tauri rejected (blink/V8 required).
- § "MemoGarden as Hub" (no inter-app invocation; all coordination via shared state) and
  Core Principle (GUI/TUI/AUI, same state) — REMAIN direction; the spec references, does not amend.
- `/apps` REST compatibility + `/capabilities` discovery are tracked in RFC-005 (v9) — the
  `/apps/<slug>/` namespace + flat platform paths (`/mg /auth /mcp /operator /-/health /_assets`)
  must be reconciled with RFC-005's verb surface (reference, don't re-spec).
- RFC-009's "SDK" (memogarden-sdk: abstract API + supervised adapters) stays roadmap for the
  agent-runtime future — DIFFERENT artifact from the platform spec's client platform SDK;
  avoid name collision.

**RFC-018 (App Enrollment Protocol v1 DRAFT; decisions R1–R7 ratified 2026-12-10)**
- §5 linking model (instance URL, link gesture, one app ↔ one instance) — EXTENDED by the
  platform spec (discovery/mDNS adds how the URL is learned; outage reconnect = stored key).
- §6 flow (request → pending → review → mint → complete/single-show → live) — AMENDED in IdP-mode:
  the front door becomes the IdP device flow (§8) + ONE JWT-gated Core `enroll-app`; RFC-018's
  native pending-request flow survives as identity=none shape + break-glass.
- §7 "What approval mints" (provider row in push-transport shape — "enrolled apps are provider
  nodes by default") — CONFLICT with 12-12 ruling (mint Agent (idempotent, agent = the app) +
  capability-scoped api key; apps are clients, not provider nodes). Must be amended/Scoped.
- §8 approval mechanism (console review card primary; pairing code optional) — carries forward;
  console becomes the `/operator` path.
- §9 trust invariants (RFC-010 INV-1 carve-out, INV-2 strengthened chain) — carries forward;
  note RFC-010 "JWT-gated" language re-anchors to "operator-role credential, any format" (G4 retires).
- §10 abuse resistance, §11 break-glass (JWT-gated registration endpoints byte-identical) — carries forward.
- §13 "Relationship to the IdP — uncoupled for now" — AMENDED in IdP-mode (device flow IS the
  identity lane; enrollment stays the authorization-provisioning layer); identity=none keeps it true.
- Landed code: console_enrollments review surface exists (`memogarden-api`
  `api/templates/console_enrollments.html`; `api/middleware/console.py` ~L128 comment "apps BECOME
  providers (push transport), so their governance lives…") — the provider-row mint is REAL today;
  the migration section must account for it.

**IdP spec v0.1 (RATIFIED 2026-12-09; production LIVE 12-11)**
- §9.2 client binding — the spec references it for binding the instance web client to the user's
  anchor (§9.2 rules survive; see E2 terminology reconciliation).
- §9.3 managed subdomains + Universal-SSL one-label constraint (flat names like
  `alice-readly.memogarden.net`) — DISSOLVED by 12-12 one-origin path routing (`/apps/<slug>/`);
  the spec notes the constraint is moot for path-hosted surfaces.
- §11.2 phased per-app rollout + §11.3 per-app cutover checklist (per-app private OIDC clients,
  per-app callback registration, per-app SW probe rework) — SUPERSEDED for OAuth purposes by the
  3-client inventory (apps stop being OIDC clients; webapp mode rides the memogarden session
  cookie). §11.2's ORDER survives as sequencing vocabulary — the spec references RFC-019 phasing
  BY NAME (RFC-019 in review; wire §-refs post-merge).
- §8.1–8.3 device grant — becomes the enrollment front door in IdP-mode (see D); §8.3 v1.1
  device→Agent binding is the authorization path enroll-app implements Core-side.

**RFC-015 (Operator Console & Operator CLI v1, APPROVED 2026-11-18/19)**
- §4 console IA (7 screens after §8 addendum) + §6 decision 6 (localStorage-JWT page pattern,
  no server sessions) — SUPERSEDED by 12-13 `/operator` path under the single memogarden origin +
  BFF session cookie (provisional 30d rolling / 90d absolute). The no-dashboard decision (#1)
  and IA shape are UX, not protocol — carry unless the pivot touches them.
- §3.1 `POST /auth/change-password`, §5.1 `memogarden login` password flow — pending RFC-015
  AMENDMENT (name it, don't re-spec): password retires as DAILY path in memogarden.net-mode ONLY;
  retained as offline pairing + break-glass + localhost-mode (identity=none) daily login.
- §2.1 operator-only taxonomy ("JWT-only" enforcement column) — language re-anchors to
  operator-role credential, any format (RFC-010 G4 retirement; INV-1/2 re-anchoring).
- §5 CLI verb tree — survives; `memogarden login` swaps to device flow (IdP §8.3 v1 behavior).

## B. Current-surface inventory (migration baseline)

| Surface | Repo path | Port | Backend model | Auth lane | SW status | Served-by |
|---|---|---|---|---|---|---|
| tada | `/home/kureshii/ngjunsiang/tada` (workspaces `@tada/core\|adapters\|web`) | 7427 (`tada serve`: node:http static + `POST /cmd` bridge) | Own backend: local-first JSON store `~/.local/share/tada/` (`items/<uid>.json`, `series/`, `snapshots/`, atomic writes); one command dispatcher; drain trigger pokes memogarden's `tada` provider (`DEFAULT_DRAIN_URL=http://127.0.0.1:8600`, RFC-013 D-2; `providers/tada-importer`) | None server-side: unauthenticated read-write `POST /cmd` behind CF Access (IdP §11.2c HARD PRE-GATE); edge = Access SSO (168h) | Yes: `public/sw.js`; installed PWA (phone+desktop) with web-push reminders; `mock-access-edge.mjs` SW regression rig | cloudflared tunnel `tada` (`ed2e1782`, `cloudflared-tada.service`) → loopback; Access team `super-mud-1079` |
| billy | `/home/kureshii/ngjunsiang/billy` (`@billy/core\|adapters\|web`) | 7430 | Own backend: local-first expense tracker, Tada-mirror architecture, node:sqlite; drain trigger → memogarden `billy` provider (`providers/billy-importer`) | None server-side: unauthenticated `/cmd` behind CF Access (pre-gate); edge Access SSO | Yes (SW registration in `web/src/main.tsx`, `lib/update.ts`) | Same tunnel → loopback; live at `billy.ngjunsiang.me` since 2026-12-03 |
| readly | `/home/kureshii/memogarden/memogarden-readly` | 7428 | Thin own backend: node:http static host + JSON API + in-memory Entry/Subscription cache; `POST /mg` → `127.0.0.1:8600` with `X-API-Key` (`MEMOGARDEN_API_KEY`, loopback only); read state app-local `~/.local/share/readly/state.json` | Edge CF Access; server holds zero browser-facing creds (loopback API key) | Yes: 3-state CF Access session-recovery probe (per IdP §11.3.4 rework item) | Tunnel → loopback; `readly.ngjunsiang.me`; IdP §11.2a PILOT (ratified 2026-12-08) |
| artilab | `/home/kureshii/memogarden/memogarden-artilab` | 7429 | Dumb-pipe proxy: node:http static + transparent reverse proxy (`/api/*`, `/mg`, `/auth/*` → 8600); zero creds server-side | Browser operator JWT: `POST /auth/login` → 30-day JWT → localStorage `access_token` (console-style); artifact routes JWT-only (API keys rejected); edge CF Access | Yes: hand-written `sw.js` (versioned precache, network-first navs, dead-Access-session synthetic redirect), ported readly/tada | Tunnel → loopback; `artilab.ngjunsiang.me` (deployed 2026-11-28) |
| console (operator) | NO separate repo — `memogarden-api` (`api/middleware/console.py` `console_bp` + `templates/console_*.html`), served by Core API itself | 8600 (gunicorn `127.0.0.1:8600`, `memogarden.service`) | Core API (no separate backend); pages are auth-less HTML shells, data via fetch to JWT-gated `/api/v1` endpoints; screens: triage, scopes, identity, providers, occurrences, audit, settings, items, reconciliation, **enrollments** (RFC-018 approval card, landed) | localStorage JWT client-side (RFC-015 §4/§6.6 pattern); `/login` + `/admin/register` (localhost first-run bootstrap) stay | None (plain server-rendered shells) | Tunnel → `operator:8600`; RFC-015 §8 addendum: legacy `/api-keys`, `/agents/`, `/settings` pages deleted, 302s |
| missy | `/home/kureshii/memogarden/memogarden-missy` | 7431 | Dumb-pipe proxy: node:http static + reverse proxy (`/api`, `/mg`, `/auth` → 8600); zero creds; operator JWT rides from browser | Console-style login → localStorage operator JWT; edge CF Access | Yes: SW v3 family (precache manifest + `// build:` stamp, `isLoginPageOrRedirect` guard on cache puts) | Loopback only; deployed 2026-12-09 (URL live the same night — the "pending lookover" wording was stale); **MIGRATED 2026-12-17** onto the platform at `mg.ngjunsiang.me/apps/missy/` (BFF session; `missy.service` :7431 retired; old host 301s via the consolidation worker) |
| android provider app | `/home/kureshii/memogarden/memogarden-android` (remote `github.com/memogarden/memogarden-android`, private; sideload via Obtainium later) | n/a (client) | No backend — push-provider node: ingests phone media as File facts over the push lane; single node key ruling 2026-12-11 (`mg-android`, capabilities `provider_push` + `artifact_write`, NO scope grants → fail-closed triage default); uploads ≤ 25 MiB, batches ≤ 500; local `uploaded(uri,last_modified,size)` ledger; key custody: AndroidKeyStore AES-GCM wrapping `pairing.bin` | RFC-018 pairing/enrollment → API key (`X-API-Key`); approved via `/console/enrollments`; E2E pairs against `http://10.0.2.2:8600` | n/a | Pairs to instance Core at 8600 (LAN/tunnel); not a browser surface |

Note on "live": RESOLVED 2026-12-13 — "live" in the mining prompt was a typo for readly
(inventoried above); no such surface exists. Migration inventory = the 7 rows above
(tada, billy, readly, artilab, console, missy, android provider app).

Ports ruling context: 7427–7431 retire as apps migrate; ONE memogarden port in 7400–7409
(accepted 12-12; 7400–7402 = DDS/ROS2 RTPS adjacency, UDP-only — note it in the spec).

## C. Format skeleton (from RFC-018 — mirror the mechanics)

- Title: `# RFC-018: App Enrollment Protocol (provider nodes and apps link to an instance) — v1 DRAFT`
  (adapted for this work: a specification/proposal title, NO RFC number)
- Immediately under the title, a bold status paragraph, NOT a table:
  `**Status**: DRAFT — direction and blocking decisions ratified by the operator 2026-12-10
  (mechanism; session of record in agent memory …). No implementation started.` followed by
  `**Related**: RFC-010 (…role), RFC-015 (…role), RFC-011 (…role), …` — inline one-line role per RFC.
- `---`, then numbered `## N. Title` sections: 1 Summary · 2 Ratified decisions (table `# | Decision`,
  R-numbered) · 3 Motivation · 4 Core principle (blockquote) · mechanism sections (lifecycle ASCII
  diagram, per-step prose) · Cost analysis (agent-time norms) · Testing strategy · Non-goals ·
- Open questions: numbered list, EACH with a `Recommendation:` sentence.
- References: bulleted (RFCs + spec files + agent-memory session of record).
- Revision history: dated bullets (`- v1 DRAFT — 2026-12-10. …`).
- RFC-018 has NO separate "Relationship to ratified RFCs" section — relationships live in the
  **Related** status line plus §9 "Trust invariants — amendments and reconciliations" (per-RFC
  amendment prose). The platform spec's relationship/supersede-map section is a deliberate
  addition per the drafting spec (house convention for spec docs); keep RFC-018's Related-line
  style AND add the map section.
- Useful postures to copy: "Concrete numbers … land in the owning repo's handover when built,
  not here" (§10); decisions as R-tables with ratification date + session of record;
  RFC-009's `**END OF RFC**` footer is optional (RFC-018 omits it — and an `END OF RFC` footer
  would be wrong here: this is not an RFC).

## D. Enrollment + IdP pointers

**RFC-018 request shape (§6 step 1 + §7):** unauthenticated request = proposed identity
(human-meaningful name, device fingerprint) + **wants** (lanes/capabilities + RFC-011 scope set,
same vocabulary as the rest of the system). Operator review approves / shrinks / rejects (JWT-gated,
R2); mint = provider row (push-transport shape) + API key restricted to the APPROVED set (R3);
completion is single-show, claim-bound, TTL-expiring (§6.5, §10); rejected identities throttled;
break-glass = existing JWT-gated registration endpoints byte-identical (§11, R6).

**12-12 refined enroll-app shape (auth-architecture memory; pinned in
`client_platform_drafting_spec.md`):**
ONE JWT-gated Core `enroll-app` endpoint `{app_id, device_label, requested_grants}` →
mint Agent (idempotent; agent = the app) + capability-scoped api key + bind; grants =
requested ∩ approved (RFC-011 profiles); per-device keys → one agent (INV-7); app DISCARDS the
JWT, stores key in OS keyring (agents use HACM; humans = OS keyring — 12-12 ruling). Enrollment
is ONLINE-time; outage reconnect = stored key vs LAN URL. No per-app OAuth client; the shared
builtin device client runs the IdP device flow. identity=none mode: enrollment directly against
Core, no IdP lane (provisional 2026-12-13).

**IdP §9.2 client-binding rules:** creating/editing an OIDC client (step-up required) binds it to
one verified `domain_id` owned by the caller. Every `redirect_uri` MUST use `https://`, host equal
to `<domain>` or `<sub>.<domain>`, no wildcards or fragments, matched byte-for-byte on `/authorize`
and `/token`. Private clients only (ratified 2026-12-08): `/authorize` enforces
`session.account_id === client.owner_account_id` — no other account can obtain a code/token for
another user's client; revisit only with cross-user sharing. §9.3: every account auto-claims
`<username>.memogarden.net` (managed anchor, no DNS ceremony, never expires); custom domains = opt-in
TXT + 90d re-verify (fails closed past due). First-user mapping ruled 2026-12-09: `ngjunsiang` →
managed `ngjunsiang.memogarden.net` + custom `ngjunsiang.me`; readly pilot binds
`https://readly.ngjunsiang.me/auth/callback` to the CUSTOM row.

**Device flow facts (IdP §8.1–8.3):** `POST /device/authorize` with `client_id` (builtin/registered
CLI device client) + optional `device_name` → `device_code` (opaque 256-bit, PEPPER-hashed),
`user_code` (8-char Crockford Base32 `XXXX-XXXX`, case-insensitive), `verification_uri`
`https://accounts.memogarden.net/link` (+ `_complete`), `expires_in` 600, `interval` 5. Poll
`POST /token` `grant_type=urn:ietf:params:oauth:grant-type:device_code`; `slow_down` /
`authorization_pending` / `access_denied` / `expired_token`. Approval at `/link` requires sign-in +
step-up re-auth; mints `devices` row (`dev_<uuid>`, 90d absolute expiry, `core_agent_id` nullable
reserved) + rotating refresh family capped 90d absolute. §8.3 v1: device tokens authenticate as the
human operator (`actor_type: "operator"`) — REPLACES RFC-015 `memogarden login` password flow;
v1.1 option (ratified 2026-12-09): approve-time binding of the device to a pre-minted Core Agent
(`core_<uuid>`) so requests carry `actor_type: "agent"`; IdP never mints Core entities (INV-1 kept).
Phase 2 devices NOT yet built (§11.2 2d prerequisite).

**§11 app order (11.2) + B-status:**
- 2a readly pilot (ratified 12-08; lowest blast radius; loopback key; proves OIDC PKCE, SSO,
  session verify, WebAPK public paths, SW probe rework) → 2b artilab (validates Core JWKS verifier +
  `sub <-> users.id`; B6 lands here) → 2c tada (:7427) then billy (:7430) — HARD PRE-GATE: gate the
  unauthenticated `POST /cmd` behind IdP session/Bearer BEFORE dropping CF Access on either →
  2d operator (:8600; console → IdP OIDC PKCE, CLI → RFC 8628; Core `/auth/login` +
  `/auth/change-password` stay break-glass; retire RFC-015 password path LAST) → 3 CF Access
  teardown (delete per-app Allow/Emails 168h policies + WebAPK bypass apps on `super-mud-1079`;
  KEEP tunnel `ed2e1782`; delete any temp CF API token immediately).
- §11.3 checklist (now largely superseded by the pivot, but its live-check list survives): cold
  login, silent SSO hop, offline reload, expired-session recovery, unauthenticated 401/302-never-200.
- §11.4 unaffected: loopback providers (gmail, mbox, tada, rss, gcal, sessions, whatsapp,
  docling-extractor) + local agents on `X-API-Key` — zero migration changes.
- B-status (idp-plan memory): B1–B5 COMPLETE — prod LIVE 12-11 (`accounts.memogarden.net`, D1
  `memogarden-idp-db` apac, 5 secrets, Turnstile widget; staging TORN DOWN 12-12); operator
  onboarded 12-12 via real invite flow (recovery codes saved; role=operator; Core `users.idp_sub`
  = `acc_82127987-c6db-431f-91be-4ad2fe2e310d`); B5 `ngjunsiang.me` TXT verified 2026-12-12
  (re-verify due 2027-03-12; TXT stays published permanently). **B6 (Core linkage: `users.idp_sub
  TEXT UNIQUE` migration + bind operator row; §5.4 JIT) = PENDING, scheduled at 2b** (own session,
  touches live Core DB). **B7 (weekly encrypted D1 export rail) = NOT yet automated**; exports
  contain hashes not peppers → must be encrypted.
- RFC-018 §13 to amend: enrollment ↔ IdP "uncoupled for now" — still true for identity=none and
  for the authorization layer, but in IdP-mode the device flow is now the enrollment front door.

## E. Open gaps — the platform spec must handle each explicitly

1. **PWA-backend retirement vs predecessors.** 12-12: apps become standalone Electron;
   webapp mode (remote) = memogarden-served + IndexedDB cache. Conflicts to resolve: RFC-009
   §Standalone Mode (adapters/SQLiteBackend model → drain-store model); IdP §11.2/§11.3 per-app
   OIDC clients + per-app cutover checklist (apps stop being OAuth clients entirely; checklist
   items 1/3/4 are per-app-client mechanics that retire); §9.3 Universal-SSL one-label flat-name
   constraint (dissolved by one-origin path routing). Migration sequencing = RFC-019 phasing BY
   NAME (RFC-019 still in review — no §-numbers; add cross-reference note).
2. **No client secrets vs IdP §1.2 #3 / §2 / §9.2.** Substance is consistent (IdP §2 already
   excludes confidential `client_secret` clients; §9.2 owner-binding survives — instance web client
   bound to the user's anchor). Terminology clash to resolve explicitly: IdP's "private clients" =
   owner-bound; the 12-12 instance web client = OAuth "public + PKCE" (PKCE server-side without a
   secret). Also the 3rd class — DCR'd harness clients (RFC 7591; redirect-URI allowlist,
   first-party scope cap, per-user ownership, rate limit + audit; one new IdP endpoint +
   `dynamically_registered` flag) — is a registration path §9.2 doesn't yet cover (registered
   clients only); the spec and RFC-019 must extend it.
3. **3-client-class inventory vs RFC-018 §7.** RFC-018 mints a provider row ("enrolled apps are
   provider nodes by default" — and that code is LANDED: `console_enrollments` + `console.py`
   provider-shape mint). 12-12 enroll-app mints an AGENT + capability-scoped api key — apps are
   clients, not provider nodes. The spec must amend/scope RFC-018 §7: provider-node enrollment
   (android app stays RFC-018 pairing + provider row) vs client-app enrollment (enroll-app);
   state what happens to the landed provider-row mint path.
4. **Enrollment layering per identity mode.** IdP-mode: shared builtin device client → IdP device
   flow → operator-role JWT → JWT-gated Core `enroll-app` → JWT discarded, key in OS keyring.
   identity=none: direct Core enrollment (provisional). RFC-018's native pending→review→mint flow
   remains the identity=none shape + break-glass; the spec must define which §6 steps (pending queue,
   review, single-show completion) survive per mode, and honor §9's INV-1 carve-out / INV-2 chain
   in both.
5. **RFC-015 password posture.** IdP §1.2 #5 + §11.2 2d say "Core password path retires LAST";
   pending RFC-015 amendment (12-13) narrows it: password retires as DAILY path in
   memogarden.net-mode ONLY; retained as offline pairing + break-glass + localhost-mode daily login
   (otherwise IdP-mode instances have no offline bootstrap). The spec names the amendment, does not
   re-spec it. Related: RFC-015 §4/§6.6 localStorage-JWT console pattern → `/operator` path + BFF
   session cookie (provisional 30d rolling / 90d absolute); §2.1 "JWT-only" columns re-anchor to
   "operator-role credential, any format" (RFC-010 G4 retires; INV-1/2 re-anchored — RFC-019's).
6. **"Drain" vocabulary collision.** tada/billy already use "drain" for their push triggers into
   memogarden providers (`DEFAULT_DRAIN_URL=127.0.0.1:8600`, RFC-013 D-2; `providers/tada-importer`,
   `providers/billy-importer`). The platform spec's one-way drain (local JSON store → Core, internal
   opaque uuids, remap table, read-only after) must define its term relative to those existing
   triggers — supersede/rename/absorb, stated explicitly.
7. **RFC-009 manifest vs platform-spec manifest.** Different field universes (profile/entry/tools/
   permissions vs slug/major-pin/grants request). The spec declares supersession (or a mapping);
   RFC-009's supervised-IPC SDK stays roadmap — the platform SDK is a different artifact;
   disambiguate the name.
8. ~~"live" surface referent~~ — RESOLVED 2026-12-13: "live" was a prompt typo for readly;
   see the B note. Not an operator question.
