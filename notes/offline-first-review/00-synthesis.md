# 00 — Synthesis: offline-first adequacy review (2026-12-24)

Parent-facing merge of the four review reports into ONE deduplicated,
priority-ordered worklist for the upcoming offline-first planning session.
Written per `synthesis-spec.md` in this directory: read-only merge, every
claim cites a report row or a primary path; no new research.

**Inputs** (same directory): `core-platform.md` (cited `core`), 
`apps-finance-task.md` (`finance`), `apps-other-surfaces.md` (`surfaces`), 
`docs-issues-dedupe.md` (`dedupe`). Stance of record: 
`notes/offline-first-stance.md` (RATIFIED 2026-12-23, root `ae46d61`).
Backbone: the OF-01…OF-20 worklist in `dedupe`; items from the other three
reports map onto OF rows or extend the list as OF-21+.

**Parent-verified joins** (disk-checked 2026-12-24, cited as *parent-verified*):

- **(a) OF-01 is re-armed today.** BOTH the live unit and the sysinfo tracked
  copy carry `MEMOGARDEN_BINDS=127.0.0.1:8600,192.168.1.49:8600,127.0.0.1:7400`
  (`~/.config/systemd/user/memogarden.service:16` and
  `~/sysinfo/systemd/user/memogarden.service:23`). This closes `dedupe`'s
  OF-01 unverified claim ("did not re-read the live unit file").
- **(b) IdP lane is live.** `identity_mode = "accounts.memogarden.net"` in
  `~/.config/memogarden/config.toml:21` — core W2's premise ("the api-side
  docstring still says inert-until-flipped — the disk truth is flipped")
  confirmed; the IdP lane is the enabled auth path.
- **(c) Tada half-armed flip.** `[apps.tada] write_lane = true` live
  (`config.toml:37-40`, comment claims "Core is write-truth for tada") but NO
  `flip.json` exists in `~/.local/share/memogarden/tada/` (parent-verified:
  `app_local/` contains only `electron-userdata/`). Whether tada's flip model
  requires the marker is UNVERIFIED (`finance` lists flip intent among its
  unverified claims) — carried as a **ruling-need under OF-07, not a defect**.

---

## 1. Verdict dashboard

| # | surface | verdict | single most important gap |
|---|---|---|---|
| 1 | server (bind posture) | 🔴 | Static LAN IP × gunicorn all-or-nothing fatal binds (`sys.exit(1)`, `sock.py:160-196`): one wifi change from a full-API outage incl. loopback; directives 1+3 have no mechanism on disk (`core` §1 / `dedupe` OF-01; *parent-verified* re-armed unit state) |
| 2 | billy webapp | 🟢 | Full offline writer (replica + outbox + drain + terminal dead letters, v0.2.0 delta lane); queued writes drain only when a tab is open — no SW background sync (`finance` §1; BIL-1 → OF-30) |
| 3 | tada webapp | 🟢 | Full offline writer (journal + drain, SSE as trigger only, notes durable); entity-plane delta probe is first-type filtered — non-first-type amends can silently strand devices (`dedupe` OF-05; `finance` §2) |
| 4 | tada desktop | 🔴 | Dead MemoGarden client: never enrolled (`instance_id: null`, no enrollment.json), empty §6 store, stale 12-15 build, half-armed flip (config live, flip.json absent — *parent-verified*) → OF-07 (`finance` §3) |
| 5 | readly | 🟡 | Offline reading fully green (full-body content cache); the ONLY write path (read state) is per-device forever — no sync lane offline or online → OF-12 (`finance` §4) |
| 6 | artilab | 🟢 | Reference implementation (3-layer family + offline E2E rail); source PDFs / document bytes NOT cached — offline "Open PDF" fails → OF-36; stale README describes retired deployment → OF-37 (`surfaces` §1) |
| 7 | missy | 🔴 | Shell offline excellent (SW v6 + E2E rail), data offline ABSENT: no IDB, `/mg` pass-through — offline = shell + nothing → OF-06 (`surfaces` §2; `dedupe` OF-06) |
| 8 | project studio | 🔴 | Zero offline machinery (no SW/manifest/IDB), legacy auth lane, 9 months stale, not installed; disposition decision owed before any investment → OF-20 (`surfaces` §3) |
| 9 | operator console | 🟡 | Online-only by construction; chrome renders offline ("offline — the chrome still renders") but every data area fails; ratify online-by-design + truthful notice → OF-38 (`surfaces` §4) |
| 10 | android | 🟡 | Offline-tolerant, not offline-fast: no data loss (WorkManager + sha256 ledger), but no NetworkType constraints + `Result.success()` → reconnect catch-up can lag 15 min+ under OEM; >25 MiB files skipped forever → OF-39/OF-40 (`surfaces` §5) |

No P0 outside the server: `finance` is explicit ("No P0 anywhere in this
set") and `surfaces` has no blocker-class finding — the one stance blocker is
OF-01.

---

## 2. Priority ladder

Full merged worklist, P0→P3, OF-ids as backbone. Effort: XS minutes-scale,
S ≤ half-day, M ≤ a few days, L larger. Ruling? = operator decision gates the
item. Merges that changed a report's priority are listed after the table.

| id | title | layer | what / why | sources | stance | blocked-by | pri | eff | ruling? |
|---|---|---|---|---|---|---|---|---|---|
| **OF-01** | **Bind crash-loop class + automate directives 1+3** | server (unit + api) | One stale LAN IP kills the whole server (gunicorn iterates all binds, retries 5×, `sys.exit(1)`); 12-23 fix was a hand-edit; LAN IP restored 12-23 21:55 and live today (*parent-verified* both unit copies). Decide mechanism: NM dispatch hook vs user-session bind watcher vs structural split (core permanently loopback-only + disposable LAN proxy unit — only option where the class is structurally impossible; must proxy, not re-serve: single-worker SSE constraint) vs generator fix. Candidates tabled in `core` §1. | `dedupe OF-01` · `core W1` + §1 table · sysinfo `incidents/2026-12-23-memogarden-stale-lan-bind-crashloop.md` · `notes/travel-offline-audit/desktop-sessions.md` §3b · memogarden#1 | SRV-1 | ruling on mechanism, then agent-executable | **P0** | M | **yes** |
| OF-02 | Online/degraded mode model: stability-gated return + mode surfacing | server + docs | No formal degraded mode: return-to-online = manual hand-edit; no stability gate; no mode signal in `/-/health` (core W4 = the surfacing half). Record accepted residual: fresh IdP login impossible mid-outage — document "log in before wheels-up". | `dedupe OF-02` · `core W4` · `M/memogarden-offline-robustness-direction.md` | SRV-3 | OF-01 (mode gates the bind mechanism) | **P1** | M | **yes** (mode model) |
| OF-04 | memogarden#34 — sync perf: quiet delta probes ~2.2 s; repeated full walks | server + app | 179-byte fast-path probes at 2.0–2.6 s (was ~ms); billy ~1-min full walk post-deploy. Three ranked hypotheses in the issue (heritage walks / quiet-probe server regression / SSE thread pinning); issue OPEN, zero updates since 12-17. Diagnose first — feeds OF-11 (index shape) and OF-24 (SSE capacity) if server-side. | `dedupe OF-04` · memogarden#34 · `M/memogarden-tada-p4p8-sync.md` §SYNC PERF | APP-S, SRV-2 | none (issue orders the checks) | **P1** | M | no |
| OF-05 | Tada entity-plane delta probe first-type filtered (S–M fix) — file the missing issue | app (appkit) + docs | `replica.ts:654`/`:694` probe `entityTypes[0]` — non-first-type-only amends read quiet, cursor stamps past, device stale until forced full walk. Verified live on tada main 12-24; billy immune (per-TYPE probes v0.2.0). **No GitHub issue exists** (dedupe sweep); tracked only in delta-report addendum + memory. | `dedupe OF-05` · `notes/sync-reliability/tada-p4-delta-report.md` ADDENDUM · disk `~/ngjunsiang/tada/packages/appkit/src/session/replica.ts:654,:694` | APP-S | none | **P1** | S–M | no |
| OF-09 | PRD/RFC formalization of the stance | docs | PRD `plan/memogarden_prd_v0_11_0.md` (12-13) contains zero "offline" (grep-verified); stance lives only in a ratified memo + AGENTS.md ¶. The planning session is the declared vehicle. | `dedupe OF-09` · `notes/offline-first-stance.md` scope | PROC | none | **P1** | S | operator ratifies output |
| OF-21 | IdP-lane offline degradation: stale-cache auth serving | server (api) | `identity_mode` LIVE (*parent-verified*, config.toml:21): after ≤5 min offline, discovery/JWKS fetch failures make K1 logins 503 `idp_unavailable` and device-flow tokens 401 — operator-lane dead-end while everything else stays local. Fix: serve discovery/JWKS from bounded-stale cache (e.g. 24 h, warning-logged); offline-friendly K1 failure surface; document password lane as offline login path. Existing BFF cookies / API keys / local JWTs unaffected (`core` §2). | `core W2` + §2 · `api/middleware/idp.py:120-212,571-618` · `decorators.py:311-315` | SRV-1, APP-DE | none (composes with OF-02) | **P1** | S–M | no |
| OF-22 | LAN-client offline origin (WAN-down, LAN-up is a first-class case) | server (process) | With loopback-only binds, phones/tablets on a healthy home LAN have NO reachable origin (PWAs live on :7400; `mg.ngjunsiang.me` needs the tunnel). Fold into OF-01 shape (c): LAN proxy unit also fronting :7400 + hostname-allowlist decision (LAN-IP Host currently fails closed). | `core W3` + §4 item 3 · `api/middleware/platform.py:202-252` · `~/.cloudflared/config.yml` | SRV-1, APP-DE | OF-01 ruling (shape (c) is the carrier) | **P1** | M | folds into OF-01 |
| OF-06 | Missy offline read replica | app (webapp) | IDB cache of conversation list + viewed threads (write-through on view, cached captions, serve-cache on outage/dead-401 like artilab), optional local substring search. Read-only app → no outbox needed. Cutover substrate ready (BFF, SW v6, 12-17). | `dedupe OF-06` · `surfaces` item 1 · `notes/sync-reliability/progressive-hydration-pattern.md` §3 | APP-DE, APP-S | none | **P2** | M | no |
| OF-07 | Tada desktop: enroll-or-retire + half-armed-flip reconciliation | app (desktop) + process | Dead surface: never enrolled, empty store, stale build. Merged from `finance` DESK-1/2/3/4: (a) ruling on role (phone-first reality — keep as home-base reminders/backup vs retire); (b) if keep: enroll via PlatformPanel (RFC-018), redeploy from main first (deployed dist = 12-15, repo = 12-17), reconcile the half-armed flip (`flip-tada.mjs --verify`/`--flip` — runbook vocabulary doesn't cover config-present/flip-absent; *parent-verified* state); (c) post-enroll: cache-refresh v2 so phone-authored records aren't invisible (runbook §4.6 accepted gap). Whether the flip model requires flip.json is UNVERIFIED → ruling-need, not defect (*parent-verified* (c)). | `dedupe OF-07` · `finance` DESK-1, DESK-2, DESK-3, DESK-4 · `notes/tada-flip-runbook.md` §0/§4/§Rollback · `plan/client_platform_specification_v0_1.md` §8.1, §10.2 | APP-DE | ruling (role + enroll/retire + flip reconciliation) | **P2** | M | **yes** |
| OF-08 | memogarden#33 — Takeout-only lane before 2027-02-01 Addendum | server (providers) + process | First sync pulls full history over REST; Takeout lane lacks attachment binaries + calendar path. Compliance deadline 2027-02-01. (Hourly-ingest vs Google ≤30 s sync question is adjacent, tracked in the compliance roadmap — `core` postscript.) | `dedupe OF-08` · memogarden#33 · `notes/google-api-compliance-roadmap.md` | SRV-2 (adj), PROC | ruling on Takeout scope | **P2** | M | **yes** |
| OF-12 | Readly read state: Core schema home + sync lane | app + server (schema) | The app's ONLY write path is per-device forever ("no remote drain any more", `offline.ts:421`); IDB outbox already exists as the queue shape. Priority upgraded from `dedupe` P3 — see merge note below. | `dedupe OF-12` · `finance` READ-1 · `plan/client_platform_specification_v0_1.md` §13.2 | APP-S | schema-home design (RFC-level) | **P2** | M | small schema decision |
| OF-20 | Coverage closure: studio + android verdicts landed; studio disposition owed | app + docs | `surfaces` landed the missing verdicts (studio 🔴 §3; android 🟡 §5; console → OF-38). Remaining: project-studio disposition decision (revive-into-platform with the offline family vs park; 9-mo stale legacy-auth app, not installed) — no offline investment before the decision. Android gaps split to OF-39/OF-40. | `dedupe OF-20` · `surfaces` items 6,7,8 + §3/§4/§5 | APP-DE (coverage) | ruling (studio disposition) | **P2** | decision (+L if revived) | **yes** |
| OF-23 | Generator hygiene: ≥3 bind slots + preserve operator env | server (process) | `install-user-service.sh:85` emits exactly two `MEMOGARDEN_BINDS` slots and no `MEMOGARDEN_SCOPE_ENFORCEMENT` — a reinstall silently reverts RFC-011 and drops binds (the 12-23 restore had to hand-edit). Move operator overrides to drop-ins so reinstall can't revert them. Shape may be revised by the OF-01 ruling; the env-preservation fix is valuable regardless. | `core W5` · `dedupe OF-01` sources (memogarden#1) | SRV-1 | none (caveat: OF-01 shape) | **P2** | S | no |
| OF-24 | SSE capacity / reconnect resilience | server (api) | Each `/mg/events` stream pins one of 12 gthread threads (`gunicorn.conf.py:60-67`, `events.py:411`); no per-principal connection bound; events during disconnect not buffered (`events.py:360`). A post-outage reconnect storm can starve all request handling. Fix: dedicated executor / thread-free SSE, bound connections, Last-Event-ID replay backlog. Client-side backoff is the apps' half (billy/tada already throttle). | `core W6` + §4 item 4 · `dedupe OF-04` hypothesis 3 | SRV-2, APP-S | none | **P2** | M | no |
| OF-28 | Dead-letter ledger surface (tada + billy) | app (webapps) | Terminal rejects auto-retire with a transient 15 s chip only — no durable reviewable list of what was dropped. Billy's failedOps already persist (`offline-store.ts:1443-1448`), tada needs persistence + both need a review surface. | `finance` TAD-3 + BIL-2 · `session-lane.ts:1101-1131` · `write-lane-webapp.ts:1780-1863` | APP-W, APP-DE | none | **P2** | M | no |
| OF-35 | Standardize the webapp offline family | platform + docs | SW template + precache plugin + cache guard + IDB replica + outbox are duplicated per-app; artilab's Layers 2/3 already EXCEED client-platform spec §11.2 ("plain cache + re-auth"), and the pattern is undocumented as a standard. Bless it (spec §11.2 update / §5 appkit roadmap) so missy (OF-06), studio (OF-20) and future apps converge. | `surfaces` item 2 + proxy/platform nuances · `plan/client_platform_specification_v0_1.md` §11.2 | PROC, APP-DE | none (composes OF-06/OF-09/OF-10) | **P2** | M | no |
| OF-38 | Console: ratify online-only by design + truthful offline notice | server (console) | Most console ops are governance writes that arguably should stay online-only even under offline-first; chrome already renders offline but data areas fail bare. Ruling + small notice work. | `surfaces` item 5 + §4 | APP-DE | ruling | **P2** | S | **yes** |
| OF-39 | Android reconnect-fast | app (android) | Add `NetworkType.CONNECTED` constraints + `Result.retry()`/backoff to MediaSyncWorker + NotificationSyncWorker (keep single-flight), plus a connectivity-regained one-shot flush. Today catch-up waits for the next 15-min tick, longer under OEM battery management. | `surfaces` item 7 + §5 · `NotificationSyncWorker.kt:154` | SRV-2, APP-S | none | **P2** | S | no |
| OF-40 | Android oversized-file completeness (>25 MiB) | app (android) | Files over the server's 25 MiB cap are skipped-and-recorded, never retried. Decide chunked/resumable upload vs an operator-visible skip surface. | `surfaces` item 8 | APP-S | small design call | **P2** | M | small |
| OF-41 | Offline UI gate flips tada webapp read-only on connection disruption | app (webapp) | Operator-hit 12-28 (530 badge, composer gone): `useWriteLaneActive()` (`hooks.ts:158`) reads `state.active` only — the OF-29 marker warms only the data-layer gate (`writeLaneActive()` = `state.active ∥ marker`), so a false reactive flag hides the composer/"+" (`TimelineView.tsx:693`) and `inertMutation` (`hooks.ts:179,199,218`) blocks every write. Worse, `refreshWriteLaneFlag()` SETS `active=false` on any non-ok probe — a CF 530/502 error page is a transport failure delivered as a successful fetch — un-setting a previously-live flag mid-session, violating its own "network failure keeps the previous value" contract. **LANDED + DEPLOYED 12-28** (tada fix `2b8196e` → main `81922fa`, tada#4 closed; bundle `192efb4bd444` live on :7400 + public; web suite 562 green; **operator-confirmed same day — quick-add visible in airplane mode**). | tada#4 · phase0-close-out "hooks.ts UI affordance follow-up" · `write-lane.ts` refreshWriteLaneFlag · `sync-engine.ts:169` | APP-W | none | **P2** | S | no |
| OF-42 | Same probe class in billy: non-ok probe un-sets the write-lane flag → legacy /cmd lane degradation | app (webapp) | Found during OF-41 closure (parent-verified on billy main): `refreshWriteLaneFlag()` (`write-lane-webapp.ts:152-162`) settles `active=false` on any non-ok probe (same CF-530-as-successful-fetch trap), and billy has NO OF-29 marker analog. Both gate sites (`offline-store.ts:1395` flush, `:1622` hydration) then ride the legacy per-entry /cmd lanes — silent degradation, not a stall (capture still queues unconditionally; the platform still serves /cmd). Fix = port the tada OF-41 pattern (non-ok keeps previous verdict + lane-seen-active marker), S. | billy#4 · tada#4/`2b8196e` (the reference fix) · `write-lane-webapp.ts:152` · `offline-store.ts:1395,:1622` | APP-W | none | **P2** | S | no |
| OF-03 | Ingest-timer degradation behavior (formalize SRV-2) | server (process) | Defer/backoff vs fail-log posture; catch-up already converges (verified RESOLVED 12-23). Merged with core W7 (retry-latency + restoral poke) — see merge note. | `dedupe OF-03` · `core W7` · `provider_registry.py:909-911` | SRV-2 | OF-01/OF-02 design slice | **P3** | S | no |
| OF-10 | Client-platform spec §14/§15 reconciliation + offline-edit lanes disposition | docs | P14 ("two webapps share the appkit module") unsatisfiable as written — R2 ruled billy in-place, tada is sole appkit consumer: amend P14 or schedule the deferred shared-appkit refactor. Plus OQ-2 SDK name, OQ-8 `chromium --app` trigger, OQ-9 ↔ memogarden#22, OQ-12 shared settings home. (OQ-1/5/6/7 resolved — `dedupe` D14/D15/D16.) | `dedupe OF-10` · spec §14/§15 · `notes/sync-reliability/progressive-hydration-pattern.md` §6 | PROC | OF-09 | **P3** | S | **yes** (P14 disposition) |
| OF-11 | Entity-plane (type, created_at) index + literal inlining + audit Part-B | server (schema) | Performance underpinning for full walks; feeds OF-04 hypothesis 2. "No pain today" at 0.24 s/page ~19k rows — do it when heat justifies; don't index blind. | `dedupe OF-11` · `notes/sync-reliability/progressive-hydration-pattern.md` §5 | APP-S | OF-04 diagnosis | **P3** | M | no |
| OF-13 | Readly SW hygiene: F9 cache-name folding + F11 background-refresh | app (webapp) | Stale hashed assets accumulate within a VERSION epoch; floating SW refresh promise. Deferred at pilot close; cosmetic scale. | `dedupe OF-13` · `M/memogarden-platform-phase3b-readly.md` | APP-S | none | **P3** | S | no |
| OF-14 | Caddy loopback :80 recipe — ratify or keep parked | server (process) + docs | Bare `memogarden.localhost` needs :80 reverse proxy; recipe staged provisional in sysinfo (SSE-safe, `bind 127.0.0.1`); workaround verified (`:7400` works). Cosmetic nicety; landing needs sysinfo citizenship records. | `dedupe OF-14` · sysinfo `agent-observations/localhost-reverse-proxy-caddy-recipe.md` | SRV-1 (seam) | ruling | **P3** | S | **yes** |
| OF-15 | First-visit bootstrap: no cached shell ⇒ 503 dead-end | app (webapps) + docs | SW-shell constraint (billy `sw.js:205-208`, all five apps): one online visit per device/origin required; serverless AND cacheless needed to hit it (physical reality). Mitigation: load-once ritual + docs; platform "offline-ready" affordance later (finance X-1's addition). | `dedupe OF-15` · `finance` X-1 · `notes/travel-offline-audit/webapps.md` trip risks #1 | APP-DE (edge) | none | **P3** | XS | no |
| OF-16 | api#28 — natural-key entity upsert verb (provider-runtime parity) | server (api) | Drain lane got create-side native-uid adoption (D6, landed `drain.py:120-129`); provider runtime upsert path lacks the same parity. | `dedupe OF-16` · api#28 | SRV-2 (adj) | none | **P3** | S | no |
| OF-17 | system#12 — converge `/mg edit` to transactional update_entity + EntityDelta | server (system) | Edits write NO EntityDelta today; RFC-008 design of record wants the converged flow. No live incident cited. | `dedupe OF-17` · system#12 | APP-S (internal) | none | **P3** | M | no |
| OF-18 | api#55 — SSE auth for non-cookie clients | server (api) | EventSource can't send headers; studio observe mode blocked; ticket-endpoint direction recorded. 60 s interval fallback converges — freshness, not survival. | `dedupe OF-18` · api#55 · `notes/sync-reliability/tada-p6-sse-spec.md` | APP-S (freshness) | none | **P3** | S | no |
| OF-19 | memogarden#26 — multi-stage artifact-processing registry (gated) | process + server | Anti-ball-of-mud guardrails; trigger = analyzer #3 or content-edit live invalidation. Offline relevance: sweep/staleness convergence hygiene. | `dedupe OF-19` · memogarden#26 | PROC | own recorded trigger | **P3** | L | no |
| OF-25 | HF offline pinning for embed/docling daemons | server (workers) | After cache warm, set `HF_HUB_OFFLINE=1` (or verify fallback latency) so offline cold starts don't pay hub-connect timeouts. Latency-only, self-healing. | `core W8` · `embed_daemon.py:67` · sysinfo embed/docling units | SRV-2 | none | **P3** | XS | no |
| OF-26 | Telegram importer design gate | server (providers) | When implemented, its spec must carry the offline stance (MTProto listener buffering/reconnect). Cheapest to pin now. | `core W9` · `providers/telegram-importer/README.md` | PROC | implementation decision | **P3** | S | no |
| OF-27 | devcd degraded-webhook note | server (process) | When the webhook lands on a host, document degraded-arrival behavior (funnel down ⇒ delivery fails, no server impact, client retries). Not deployed here; record-keeping only. | `core W10` | PROC | none | **P3** | XS | no |
| OF-29 | Warm the write-lane flag from durable state (tada) | app (webapp) | `writeLaneActive()` defaults false; failed probe keeps old value → offline cold boot on a used device throws ReadOnlyViewerError. Persist "lane seen active" so a cold context never write-refuses. **Half-landed 12-26** (`9a62d7e`, phase0 D1): marker warms the data-layer gate only — UI residual split to OF-41. | `finance` TAD-4 · `write-lane.ts:14-24` · `sync-engine.ts:161` | APP-W, APP-DE | none | **P3** | S | no |
| OF-30 | Billy SW background sync (wake-only worker) | app (webapp) | Queued writes drain only on an open tab's triggers; closed tab defers drain indefinitely. Register wake-only background sync (no credentials/IDB in worker — tada mining §4 shape). R11 parked it in the billy spec. | `finance` BIL-1 · `packages/web/src/App.tsx:221-233` · pattern note §6 | APP-W | none | **P3** | S | no |
| OF-31 | Fix stale tada SW header prose | app (webapp) | Header still claims "read-only viewer (§5.3)" — contradicted by the deployed bundle (write lane + SSE present). Misleads at exactly the file defining offline behavior. | `finance` TAD-1 · `packages/web/public/webapp/sw.js:20-26` | PROC | none | **P3** | XS | no |
| OF-32 | Retire legacy session.ts fossils (tada) | app (webapp) | Baked Access login URL with kid + legacy `/health` probe ship in legacy/desktop builds; fold per build like billy's webappModuleSwap. Credentials-shaped remnants confusing auth-offline reasoning. | `finance` TAD-2 · `packages/web/src/lib/session.ts:38,166-185,205-207` | PROC | none | **P3** | S | no |
| OF-33 | Rebuild readly repo `packages/web/dist` | app (webapp) | Repo dist is a stale 12-11 build; installed platform dist (12-13 22:48) is HEAD-era. Cosmetic divergence that confuses the next packaged build. | `finance` READ-2 | PROC | none | **P3** | XS | no |
| OF-34 | Session-lifetime vs long-offline posture | server (api) | 30 d rolling / 90 d absolute BFF cap forces re-login after travel-length absences; apps preserve outboxes/caches through it (degraded, not dead-end). Consider longer rolling window or explicit "offline since X — sign in to resume sync" copy; verify IdP-era session lifetime matches the BFF lane as identity modes migrate. | `finance` X-2 · `api/middleware/web_session.py:53-55,96-118` | APP-DE | none | **P3** | S–M | no |
| OF-36 | Artilab PDF/bytes caching | app (webapp) | Source PDFs / document bytes not cached (`openPdf` blob-fetches on demand); LRU covers extracted markdown only; offline detail views degrade partially (spans/document-payload tables live-only). Cache opened PDF bytes in the existing LRU (size-capped, pending-op-exempt). | `surfaces` item 3 + §1 gaps | APP-S, APP-DE | none | **P3** | S–M | no |
| OF-37 | Artilab docs refresh (README/HANDOVER) | docs | README/HANDOVER still describe the retired legacy deployment (`artilab.service` dead; platform cutover done) — operator-facing misinformation. | `surfaces` item 4 + §1 caveat | PROC | none | **P3** | XS | no |

### Priority merges (report → final)

| merge | why |
|---|---|
| `core W1` → OF-01 (P0 = P0) | Same blocker; `core` contributes the mechanism candidates table + the structural-split option. |
| `core W4` → OF-02 (P2 → P1) | Not a conflict: the surfacing half rides the mode-model row it was carved from; the model needs the signal anyway. |
| `core W7` → OF-03 (P2 → P3) | `dedupe` measured catch-up convergence (incident RESOLVED 12-23, D17) — bounds the gap to latency polish; `core`'s point (full-interval staleness) folds in as the fix content. |
| `finance DESK-1` → OF-07 (P1 → P2) | Surface currently unused; webapp-first is the ruled primary surface; the gate is a cheap ruling, not urgent code. *Parent-verified* (c) rules the half-armed flip a ruling-need, not a defect. DESK-2/3 fold as gated sub-items; DESK-4 folds into the ruling. |
| `finance READ-1` → OF-12 (P1 → P2) | Genuine report conflict, flagged: `finance`'s framing (only write path, no sync lane online OR offline) is materially stronger than `dedupe`'s "by-design v1", upgrading P3 → P2; but no data loss and per-device state is usable, so not P1. |
| `finance BIL-2` → OF-28 | One deliverable (dead-letter ledger), two apps. |
| `finance X-1` → OF-15 (P3 = P3) | Same item; X-1 adds the "offline-ready" affordance idea. |
| `surfaces` item 1 → OF-06; item 6 → OF-20 | Verdicts landed; OF-20's remainder is the studio disposition ruling; android items split to OF-39/OF-40. |

### Ladder shape

**P0 = 1** (OF-01) · **P1 = 6** (OF-02, OF-04, OF-05, OF-09, OF-21, OF-22) ·
**P2 = 12** (OF-06, OF-07, OF-08, OF-12, OF-20, OF-23, OF-24, OF-28, OF-35,
OF-38, OF-39, OF-40) · **P3 = 21** (OF-03, OF-10–OF-19, OF-25–OF-27,
OF-29–OF-34, OF-36, OF-37). Total 40 rows.

---

## 3. Blockers (escalated)

**OF-01 / core W1 — bind crash-loop class (the only P0).** `finance` and
`surfaces` add none (`finance`: "No P0 anywhere in this set").

- **What breaks:** any network change that invalidates `192.168.1.49` makes
  gunicorn fail every bind, retry each 5×, then `sys.exit(1)` — the master
  dies before ANY socket serves, so loopback (:8600 API, :7400 platform) dies
  with it: tunnel 502s at the edge, hourly ingest fails, all five PWAs and
  the console unreachable. Observed 12-23: exit 1 every ~11 s, restart
  counter 685 (sysinfo incident).
- **Evidence:** `MEMOGARDEN_BINDS=127.0.0.1:8600,192.168.1.49:8600,127.0.0.1:7400`
  in BOTH the live unit (`~/.config/systemd/user/memogarden.service:16`) and
  the sysinfo tracked copy (`~/sysinfo/systemd/user/memogarden.service:23`) —
  *parent-verified 2026-12-24*; `Restart=on-failure`/`RestartSec=5` (:43-44);
  all-or-nothing confirmed in gunicorn `sock.py:160-196` + `arbiter.py:155`
  (`core` §1); `gunicorn.conf.py:36-42` builds the bind list from the env.
- **Candidate fixes already on disk** (decision menu in `core` §1):
  (a) NetworkManager dispatch hook rewriting a `memogarden.service.d/binds.conf`
  drop-in on lease events (needs debounce for directive 3 + home-subnet pin);
  (b) user-session bind watcher (`memogarden-bind-watch.service`, 30 s poll,
  immediate-drop / stability-window re-add, drop-in + daemon-reload + restart);
  (c) structural split — core service permanently loopback-only, LAN exposure
  via a separate disposable proxy unit (also carries OF-22's LAN :7400
  fronting; must proxy not re-serve: `gunicorn.conf.py:62-64` single-worker
  SSE constraint); (d) generator fix (`scripts/install-user-service.sh` ≥3
  slots + preserve env → OF-23, hygiene only, neither directive).
  `core` recommends ranking (c) alongside (a)/(b) — it composes and is the
  only option where the failure class is structurally impossible.
- **Runbook on disk:** manual recovery in
  `notes/travel-offline-audit/desktop-sessions.md` §3b ("THE TRAP" + recovery).

---

## 4. Operator rulings owed

| # | ruling | options | reviewer recommendation |
|---|---|---|---|
| 1 | **OF-01 mechanism** (bind crash-loop) | NM dispatch hook / bind watcher / structural split (loopback core + LAN proxy) / generator-only | Structural split (c) composed with (a) or (b): core immune by construction; proxy absorbs the failure (`core` §1) |
| 2 | **OF-02 online/degraded mode model** | mode field in `/-/health` + stability gate before LAN binds return + document IdP-login residual ("log in before wheels-up") vs status quo (manual) | Ratify the mode model with stability-gated return; surfacing rides OF-02 |
| 3 | **OF-38 console online-only** | ratify online-by-design + truthful offline notice (chrome already renders) / read-replica (high effort, low value) / PWA-installability later | Ratify online-only by design + the notice; replica not worth it (`surfaces` §4) |
| 4 | **OF-20 project-studio disposition** | revive into platform webapp mode (BFF, app.yaml, path-scoped SW, offline family) / park | Decide before ANY offline investment; 9-mo stale legacy-auth app, not installed (`surfaces` §3) |
| 5 | **OF-07 tada desktop: enroll or retire** (+ role, + half-armed flip reconciliation) | keep as home-base reminders/backup surface (enroll via PlatformPanel, redeploy from main, reconcile config-line-present/flip.json-absent per flip runbook) / retire surface, keep reminders platform-side | Decide role first (phone-first reality); the half-armed flip state needs an explicit disposition either way — whether the flip model requires flip.json is UNVERIFIED (*parent-verified* (c): ruling-need, not defect) |
| 6 | **OF-08 Takeout scope** | Takeout lane with attachment binaries + calendar path / keep REST walk until deadline pressure | Decide scope before the 2027-02-01 Addendum deadline; REST walk works today but is costly |
| 7 | **OF-14 Caddy loopback :80 recipe** | ratify the staged sysinfo recipe (root-level unit + citizenship records) / keep parked with the `:7400` workaround | Cosmetic — ratify only if the bare-domain URL matters; workaround verified |
| 8 | **OF-10 spec §14 offline-edit lanes disposition** | amend P14 (unsatisfiable as written post-R2) / schedule the deferred shared-appkit refactor; plus OQ-2/8/9/12 bookkeeping | Amend P14 to match the R2 reality; schedule the refactor explicitly or drop it (`dedupe` OF-10) |
| 9 | **OF-40 android >25 MiB files** (small) | chunked/resumable upload / operator-visible skip surface | Operator-visible skip surface first (completeness honesty), chunked upload if the files matter |
| 10 | **OF-12 read-state schema home** (small, RFC-level) | Core facts vs entity field for read/unread; pull + drain lane shape | Small RFC alongside OF-09's formalization; the IDB outbox is already the queue shape |

---

## 5. Agent-executable quick wins (no ruling dependency, XS/S)

| id | item | eff |
|---|---|---|
| OF-05 (first half) | File the missing GitHub issue for the tada delta-probe defect (defect verified on disk `replica.ts:654/:694`; fix slice S–M follows) | XS |
| OF-09 | Draft the PRD amendment / RFC skeleton for stance formalization (operator ratifies after) | S |
| OF-15 | First-visit load-once ritual + docs (ritual candidate for sysinfo PROTOCOLS) | XS |
| OF-23 | Generator hygiene: ≥3 bind slots + env preservation via drop-ins (shape caveat: OF-01 ruling may revise) | S |
| OF-25 | `HF_HUB_OFFLINE=1` pinning in embed/docling units after cache warm | XS |
| OF-29 | Persist "lane seen active" so tada cold boots never land in ReadOnlyViewer mode | S |
| OF-30 | Billy SW background sync (wake-only worker) | S |
| OF-31 | Tada SW header prose fix ("read-only viewer" → live write lane + SSE trigger) | XS |
| OF-33 | Rebuild readly repo dist (or drop it from expectations) | XS |
| OF-34 | Long-offline session copy ("offline since X — sign in to resume sync") + IdP-era lifetime verify | S |
| OF-37 | Artilab README/HANDOVER refresh to the platform-webapp reality | XS |
| OF-39 | Android `NetworkType.CONNECTED` constraints + `Result.retry()`/backoff + restoral one-shot flush | S |

Near-term S–M (still no ruling dependency, just above the quick-win bar):
OF-03 (posture formalization), OF-21 (IdP stale-cache serving), OF-36
(artilab PDF caching).

---

## 6. Discrepancies & carry-forwards

### Memory-staleness corrections (trust the disk, not the memory)

1. **Readly sw.js edge-cache gotcha is DEAD** — killed for all five apps by
   the mg-host-consolidation worker (`f720d57e`) sw.js edge-cache bypass,
   applied 12-16/17 (`dedupe` D10). The readly memory still lists the zone
   Cache Rule as parked; trust `notes/cf-host-consolidation-rules.md`
   (STATUS APPLIED).
2. **instance_id churn is FIXED** — persists to sibling `instance_id` file
   (`platform.py:405-427`), landed api `91928ca` (`dedupe` D11). The phase3b
   memory's parked "instance_id churns on restart" item predates the fix.
3. **Tada delta-probe defect has NO GitHub issue** — the only filings are the
   delta-report addendum (root `840f7c9`) + memory; dedupe swept 27 org repos
   + `ngjunsiang/tada` + `ngjunsiang/billy` (`dedupe` OF-05). File one (OF-05
   quick win).
4. **Resolved open questions** — OQ-1 drain-vocabulary collision retired with
   the backends (grep zero, D14); OQ-5/OQ-6 offline-edit questions dissolved
   for flipped writers by the Core-era flip (D15); OQ-7 missy re-point done
   12-17 (D16). Doc-staleness items that ARE still live: TAD-1 (OF-31),
   artilab README (OF-37), phase3b memory paragraphs above.

### Report-vs-report conflicts

1. **OF-03 vs core W7 priority** — `dedupe` P3 vs `core` P2 → final **P3**:
   measured catch-up convergence bounds it to latency polish (see merge
   table).
2. **OF-07 vs finance DESK-1 priority** — `dedupe` P2 vs `finance` P1 → final
   **P2** (surface unused; ruling is the gate; *parent-verified* (c)
   classifies the half-armed flip as ruling-need, not defect).
3. **OF-12 vs finance READ-1 priority** — `dedupe` P3 vs `finance` P1 → final
   **P2** (only-write-path framing upgrades; no data loss caps).
4. **No verdict conflicts**: `finance`'s tada-desktop 🔴 matches `dedupe`
   OF-07's framing; `surfaces`' missy 🔴 matches `dedupe` OF-06; studio and
   android verdicts were absent from `dedupe` by design (OF-20) and landed
   here without contradiction.

### Unverified claims carried forward

**From `core-platform.md` (7):**

1. gthread pins one thread per live SSE stream — inferred from gunicorn
   gthread design + `events.py:411`; not measured under load (feeds OF-24).
2. HF `from_pretrained` falls back to local cache when offline (hub-connect
   attempt first) — believed standard transformers behavior; not tested
   offline on this box (feeds OF-25).
3. NM dispatcher can restart a user-session unit from root context cleanly —
   assumed feasible; not prototyped (feeds the OF-01 ruling).
4. The 12-23 DNS-failing gcal/gmail run did not park any account — inferred
   from the `auth_failure=False` classification; accounts read `active` but
   the specific 15:20 failure row was not correlated.
5. cloudflared 502-when-upstream-dead posture — from the incident report;
   not re-verified live.
6. Boot-time behavior of `After=network-online.target` + `Wants=` with no
   network — standard systemd semantics; not observed on this host.
7. `memogarden-ingest.timer` fires catch-up promptly post-restore — via the
   incident's recorded resolution only, not re-tested.

**From `apps-finance-task.md` (7):**

1. Tada flip state semantics: config `write_lane = true` with `flip.json`
   absent read as "webapp lane armed, desktop flip never executed" — whether
   the operator intended the config line as webapp-only go-live vs the
   runbook's ONE-moment flip is unverified. **Parent note:** observable
   state now parent-verified ((c) above); the intent question remains open
   → OF-07 ruling.
2. Reminder-lane precondition status (flip runbook precondition 1):
   slices A+B landed per `notes/`; whether a phone-reminder replacement is
   LIVE and verified is not verified.
3. Billy v0.2.0 installed == repo HEAD — manifest version equality trusted;
   no hash-compare of installed `dist-webapp` assets vs fresh build.
4. Installed tada sw.js carries the stale header — verified in repo; the
   installed worker is built from the same file but not byte-compared.
5. TAD-4 behavior (offline cold boot ⇒ ReadOnlyViewerError) — code-verified
   only (`sync-engine.ts:161` + `write-lane.ts:14-24`); not live-tested.
6. Desktop launch health — `electron-userdata` touched 12-17 17:28 suggests
   a launch that day; current clean launch not tested (read-only constraint).
7. Readly entry-body completeness — `StoredEntry` includes body per
   `offline-db.ts:5,40`; whether EVERY pulled fact carries a body (vs
   summary-only rows for some feed types) not traced.

**From `apps-other-surfaces.md` (0):** no unverified-claims section — the
report header states it was persisted verbatim by the parent with all facts
verified in-repo by the reviewer.

**From `docs-issues-dedupe.md` (9):**

1. OF-01 exact live unit state — **CLOSED by parent verification** ((a)
   above: both unit copies carry the three-bind line, 2026-12-24).
2. OF-04: all three mg#34 hypotheses untested; "no comment activity since
   filing" inferred from `updatedAt == createdAt`, not a comment listing.
3. OF-05: "no dedicated GitHub issue exists" is negative evidence from the
   sweep; a defect filed outside those trackers would have been missed (the
   defect itself IS verified on disk).
4. OF-08: `notes/google-api-compliance-roadmap.md` located but not re-read;
   row relies on the memogarden#33 issue body.
5. D10: live worker's deployed route set cited from
   `notes/cf-host-consolidation-rules.md`, not re-probed against Cloudflare.
6. D2 (tada side): "retirement COMPLETE" rests on the memory + checklist
   trail, not a fresh `systemctl`/DNS probe.
7. Device-side notification promptness (Android WorkManager/Doze/OEM on the
   realme phone) — code mechanism verified, on-device behavior not.
8. OF-20: project-studio and android verdict absences inferred from the
   sweep — **settled by `surfaces` in this cycle** (verdicts in §1).
9. The billy `notes/sync-reliability/` UNVERIFIED flags in webapps.md were
   not re-checked; the pattern note lives in the ROOT repo (the flag is
   about the app checkouts only).

---

## 7. Planning-session entry paths

Open in this order:

1. **Stance of record** — `notes/offline-first-stance.md` (RATIFIED
   2026-12-23, `ae46d61`); scope line defers formalization to this session
   (OF-09).
2. **The blocker file** — sysinfo
   `incidents/2026-12-23-memogarden-stale-lan-bind-crashloop.md` + `core`
   §1 candidates table = the decision menu for the OF-01 mechanism ruling.
3. **Client-platform spec** — `plan/client_platform_specification_v0_1.md`
   §14 (offline-edit lanes disposition / P14 amendment, OF-10) and §15 (OQ
   bookkeeping); §11.2 is what OF-35's offline-family standardization
   amends.
4. **Webapp-write-lane memo** — `notes/webapp-write-lane-design.md` §8
   rulings (the ruled primary surface = webapp; desktop ruling 3 context for
   OF-07); **tada flip runbook** `notes/tada-flip-runbook.md` for the
   half-armed-flip reconciliation.
5. **Travel-audit reports** — `notes/travel-offline-audit/webapps.md` (the
   five-PWA verdicts, trip risks) + `notes/travel-offline-audit/desktop-sessions.md`
   §3b ("THE TRAP" + manual recovery runbook).
6. **Per-surface regression rails** (lean on these for any change):
   `memogarden-artilab/scripts/e2e-webapp.mjs` (offline reload, capture
   queueing, queue survival), `memogarden-missy/scripts/e2e-offline.mjs`
   (cold deep links, cold offline shell boot), and
   `notes/sync-reliability/progressive-hydration-pattern.md` (pattern note +
   port checklist = the tada/billy offline rail).
7. **Per-item primaries:** `notes/sync-reliability/tada-p4-delta-report.md`
   (OF-04/OF-05/OF-11), memogarden#34 + #33 (OF-04/OF-08),
   `notes/google-api-compliance-roadmap.md` (OF-08 deadline),
   sysinfo `agent-observations/localhost-reverse-proxy-caddy-recipe.md`
   (OF-14), `api/middleware/idp.py` (OF-21), `notes/cf-host-consolidation-rules.md`
   (resolved-lane reference).

---

*Synthesis written 2026-12-24 per `synthesis-spec.md`; read-only merge of
the four reports in this directory; the only write was this file.*
