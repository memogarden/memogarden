# RFC-020 drafting spec (pinned)

Mission: draft `plan/rfc_020_client_platform_v0_1.md` — MemoGarden client platform
spec: app manifest, shared platform SDK, local store, drain protocol, discovery,
Electron shell. Write to that path in the worktree.

## Ground truth (read fully, in order)

1. `plan/rfc_020_draft_spec.md` — this file (pin decisions + structure)
2. `plan/rfc_020_predecessor_notes.md` — predecessor distillation (supersession
   map, surface inventory, format skeleton, enrollment/IdP pointers)
3. `/home/kureshii/.zcode/cli/memories/projects/memogarden-f40cb8d6f24299e1/memory/memogarden-auth-architecture.md`
   — decision trail rounds 1–6, authoritative for every ruled decision
4. `/home/kureshii/.zcode/cli/memories/projects/memogarden-f40cb8d6f24299e1/memory/memogarden-idp-plan.md`
   — IdP live state, device flow, §9.2 binding, §11 app order
5. RFC-018 / RFC-009 / IdP spec / RFC-015 — as mapped in the notes

## Pin decisions

- Status header: v0.1, status DRAFT (2026-12-13). All undecided or
  accepted-provisional defaults carry inline `provisional(2026-12-13):` markers
  each with explicit ratification criteria; ratify after ~1–2 months of baked
  use. Reference RFC-019 decisions BY NAME (it is still in review — no §-numbers
  into RFC-019; add a short "Cross-references" note saying RFC-019 §-refs get
  wired post-merge). RFC-015 amendment (password retires as daily path in
  IdP-mode only) = named as pending, not re-specced here.
- Client inventory = 3 classes ONLY: instance web client (public + PKCE), builtin
  CLI/device client (device flow), DCR'd harness clients (MCP). No confidential
  clients, no client secrets anywhere.
- Apps = Electron standalone (PWA backends retire). Webapp mode (remote) =
  memogarden-served + IndexedDB cache. One-way DRAIN, no bidirectional merge;
  drained = read-only cache; no re-pull into JSON store.
- Local JSON store: segmented per-entity files + journal, internal opaque uuid
  (globals minted by memogarden at drain), schema version + client-side
  migrations, `~/.local/share/memogarden/<app>/` provisional(2026-12-13) —
  criteria: 2+ apps shipped on it ≥6 weeks with no unplanned store resets.
- Drain: triggers on-launch/periodic/manual; idempotent batches keyed on
  internal uuid; per-record atomic; resume after crash; persisted local→global
  remap table (relations remapped too). provisional(2026-12-13): criteria = one app
  survives kill -9 mid-drain with zero dupes/losses in live use.
- Discovery: mDNS `_memogarden._tcp.local.` (TXT: instance/user/version);
  first pairing/enrollment ONLINE; reconnect offline = stored api key; Android
  browsers + webapp mode = typed IP (no JS mDNS); plain HTTP on LAN accepted
  outage posture + TOFU pinning via long-lived self-signed cert.
- Enrollment: shared builtin device client does IdP device flow (IdP-mode);
  ONE JWT-gated Core `enroll-app` endpoint `{app_id, device_label,
  requested_grants}` → mint Agent (idempotent, agent = the app) + capability-
  scoped api key, bind, grants = requested ∩ approved (RFC-011 profiles); app
  discards JWT, stores key in OS keyring. Enrollment is ONLINE-time; outage
  reconnect = stored key vs LAN URL. `identity=none` mode: enrollment directly
  against Core (no IdP lane) provisional(2026-12-13) — criteria: localhost-mode
  instance enrolls an app end-to-end offline-first setup, zero IdP deps.
- Localhost naming: `*.memogarden.localhost` + per-app labels + Host allowlist
  (binds 127.0.0.1) + Jupyter-style token-bootstrap cookie. Ports 7400–7409
  accepted (7400–7402 = DDS/ROS2 RTPS adjacency — UDP-only in practice; note it).
  ONE memogarden port (API + static app assets + MCP /mcp + SSE), loopback-bound,
  tunnel-forwarded. Cookie Domain attribute only ≤ user's own registrable
  domain; NEVER `Domain=memogarden.net`; host-only on managed subdomains and
  `*.localhost`.
- Electron: system electron / Flatpak Electron BaseApp; updates = package
  manager only (no self-updater) provisional(2026-12-13): criteria = 2 majors
  land without manual shell surgery; compatible-major pins declared per app
  manifest. Tauri rejected (blink/V8 required). `app://<slug>` custom schemes as
  an allowed local origin option. Memory levers (heap caps, disable-features,
  BFCache off, destroy()-don't-hide, ~100–150 MB PSS/app target) as an appendix
  level section. Measure PSS not RSS.
- Identity modes: instance config `identity = none | accounts.memogarden.net`
  (future: any OIDC). `none` = local-only principals, idp_sub nullable, no IdP
  lanes at all (MCP = api-key lane). IdP-mode: LAN = local identity lane
  (box-console pairing), remote webapp/console = IdP redirect, Android/device =
  device flow. Authorization NEVER branches on locality. `/apps/<slug>/`
  namespace; platform paths flat: `/mg /auth /mcp /operator /-/health /_assets`
  + `/apps/<slug>/` reserved; slug uniqueness under /apps.
- Migration: 4 PWA backends retire (tada, billy, readly, artilab); sequencing =
  RFC-019 phasing (by name), per-app order out of scope here. Console →
  `/operator` path; RFC-015 password retires per pending amendment (named, not
  re-specced). Missy = already read-only viewer, minimal-change lane. Android
  provider app: already on RFC-018 pairing + api key; RFC-020 covers its
  discovery/enrollment alignment only.
- Constraints that bind this spec: no new daemons (one memogarden port, unix-
  socket workers unchanged); localhost/LAN = plain HTTP + scoped key + TOFU;
  CF outage = localhost-only accepted; service minimalism throughout.
- §-numbering: stable, cross-referenceable; never renumber after landing.
- NO memory writes. NO git commits — write the RFC file only, then report.

## Structure (major sections; adapt sub-structure as content demands)

1. Purpose & scope + relationship to ratified RFCs (supersede/extend map from
   the notes)
2. Client inventory (3 classes) + credential formats per class
3. Client platform overview (local Electron app vs webapp mode diagram-in-words)
4. App manifest (fields, slug rules, declared major-pin, grants request shape)
5. Platform SDK (store/auth/credential/discovery adapters; per-mode behavior
   table)
6. Local JSON store (layout, journal, uuid model, migrations)
7. Drain protocol (batches, remap, resume, read-only-cache rule)
8. Connection config (shared registry + per-app override)
9. Discovery & LAN posture (mDNS advertisement, pairing, TOFU)
10. Enrollment & identity modes (enroll-app endpoint, device flow, bootstrap)
11. `/apps/<slug>/` namespace & reserved paths
12. Electron shell template (packaging, schemes, updates, memory levers)
13. Migration from PWA backends (surface inventory table from notes)
14. Ratification register (all provisional defaults in one table + criteria)
15. Open questions (list, each with owner = operator)

# Extra instructions for the drafter

- Every section carries normative content (MUST/SHOULD/MAY), not restatements
  of the trail. Real content beats padding; no filler prose.
- Where the notes flag predecessor conflicts (E), RFC-020 resolves each
  explicitly with the 12-12/13 ruling.
- Keep RFC-018's header/status-line conventions (see notes §C).
- Report back: one-paragraph summary + any questions. If the spec and notes
  conflict, the spec's pinned decisions win — flag the conflict in the report.
