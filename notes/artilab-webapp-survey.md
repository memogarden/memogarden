# Artilab webapp-mode pilot — pre-implementation survey (2026-12-13)

Facts of record for the pilot, modeled on the completed readly pilot
(`notes/readly-webapp-pilot-survey.md`; readly implementation = readly main
`18511a0`). Line refs verified on api main `7574540` + artilab master
`b95db9e` (clean tree, default branch **`master`**, **no remote** — local-only
repo, commits stay local; per operator authorization 2026-12-13, memory
`memogarden-artilab-app`). Read-only survey: no builds, no restarts, nothing
touched on :7429.

## 1. Repo layout (memogarden-artilab/)

- npm workspaces `packages/*` (`package.json:7-9`), node >=22 (`:11`),
  TypeScript everywhere. Two packages:
  - **`packages/web`** — React 19 (`packages/web/package.json:17-18`), Vite
    `^6.3` (`:37`), vitest `^5.0.4` (`:38`), TanStack Query `^5` (`:15`),
    DOMPurify `^3` (`:16`), unified/remark/rehype markdown stack (`:20-24`).
    19 test files, **137 test declarations** (`grep -cE '^\s*(it|test)\('
    packages/web/test/*` = 137; matches memory's 137/137 at `b95db9e`).
  - **`packages/server`** — plain TS node:http server, zero runtime deps
    (`packages/server/package.json` — devDeps typescript + vitest only). 2
    test files, 16 tests.
- `.gitignore`: `node_modules/`, `dist/`, `*.tsbuildinfo` (`.gitignore:1-3`).
- **THE READLY TRAP — CONFIRMED FOR ARTILAB**: the deployed wrapper
  `~/.local/bin/artilab` execs `node $HOME/memogarden/memogarden-artilab/
  packages/server/dist/bin/artilab.js` — the PRIMARY checkout's built server —
  and `serve.ts:58-60` defaults the web bundle to the sibling
  `packages/web/dist` **in the same checkout**. Both `dist/`s are gitignored
  and both exist built. Consequences:
  - `npm run build` in the primary checkout SHIPS the frontend instantly —
    the server reads `dist` fresh per request with `cache-control: no-cache`
    on everything static (`serve.ts:136,143`), so web-only deploys need no
    unit restart (memory line 84, verified).
  - Any pilot work MUST happen in a registered worktree; never build in the
    primary checkout.
- Repo docs: `HANDOVER.md` (stale on Stage 2 chunking — shipped), `ISSUES.md`
  (2 entries: null-seconds crash fix 2026-11-30; 200-with-wrong-envelope
  silently serving the offline cache — see gotcha 8), `docs/manual-review.md`
  (the 09:00 automation's procedure — §7 below).

## 2. Server (:7429) — packages/server

- Route map (`serve.ts`): `/health` GET → `{ok, artilab:true, version,
  upstream}` (`serve.ts:66-68`); `/api`, `/mg`, `/auth` (exact or `/`-prefixed)
  → reverse proxy (`serve.ts:70-79`; `proxy.ts:39-41`); OPTIONS on proxied
  paths answered 204 directly (`serve.ts:71-76`); GET/HEAD everything else →
  static bundle with **SPA fallback for extension-less paths only**
  (`serve.ts:128-135`) — missing assets stay 404; other methods 405
  (`serve.ts:85`). Binds `127.0.0.1` only (`serve.ts:95`). Port 7429 default
  (`serve.ts:21`), upstream `ARTILAB_UPSTREAM` env ?? `127.0.0.1:8600`
  (`serve.ts:23`). Missing bundle → 503 JSON with build hint
  (`serve.ts:112-115`).
- **Proxy is a DUMB PIPE** (`proxy.ts:1-11`): forwards method, path, and all
  headers except `{host, connection, keep-alive, transfer-encoding, upgrade,
  proxy-authorization}` (`proxy.ts:18`), streams bodies both ways
  (`proxy.ts:83`), 120 s timeout (`proxy.ts:15`), upstream failure → 502
  `bad_gateway` JSON (`proxy.ts:79-81`). Holds zero credentials, injects
  nothing, logs nothing. The browser's operator JWT rides every request as
  `Authorization: Bearer` and passes through untouched.
- Streaming: the proxy pipes responses, so SSE would stream — but the client
  uses **no SSE at all** (no `EventSource` anywhere in `packages/web/src`).
  Category (c) of the readly taxonomy is N/A for artilab.
- Server-side state: NONE. No state dir, no writes anywhere in serve.ts/
  proxy.ts — all app state lives in the browser (IndexedDB + localStorage).

## 3. Client API surface — THE KEY SECTION

Client entry: `packages/web/src/lib/api.ts` — `request()` attaches
`Authorization: Bearer <localStorage access_token>` when authed
(`api.ts:95-100`); `api<T>(path)` for REST (`:139-142`); `mg(payload)` POSTs
`/mg` and unwraps `{ok, result|error}` (`:145-156`). Every call rides the
same-origin proxy today.

### (a) `/api/v1/...` REST — DEFENSIVELY RESERVED → 404 on platform :7400. 11 call sites over 8 route families:

| # | Call (file:line) | What | Closest `/mg` replacement |
|---|------------------|------|---------------------------|
| 1 | `GET /api/v1/artifacts?doc_class&offset&limit` — `artifacts.ts:132-148` | Paged list, content-free row projection (`api/v1/artifacts.py:113` `_artifact_row`, `:307` list_artifacts) | **`mg query`** `type:'Artifact'` + `filters:{doc_class}` + `start_index/count` (`api/handlers/core.py:543-612` — data-field equality, WHERE-level before pagination). ⚠ NO field projection: every row drags the full `data` incl. `content` (readly hit the same on facts — readly `api.ts` header note). List payload weight regresses from KBs to MBs unless pages shrink. |
| 2 | `GET /api/v1/artifacts/search?q&doc_class&offset&limit` — `artifacts.ts:154-176` | Lexical/semantic search w/ `mode` echo + doc_class filter + offset paging (`api/v1/artifacts.py:350`) | **`mg search`** (`core.py:1587+`): strategies fuzzy/lexical/semantic/hybrid, `strategy_used` echo, continuation tokens. ⚠ entities page only on the first call (continuation serves facts alone — `core.py` api#91 note), no doc_class data-filter (scope only) → offset→token translation + client-side post-filter; pagination semantics differ. Escalation-grade caveats. |
| 3 | `GET /api/v1/artifacts/<uuid>` — `artifacts.ts:178-180` | Detail **projection**: artifact + `source_fact` + `document` block (live/superseded_by/engine) + `remediation[]` w/ outcomes (`api/v1/artifacts.py:592`, `_document_block:647`, `_remediation_requests:685`) | `/mg get` returns the entity only (client already reads tags/notes that way — `artifacts.ts:210-213`). Projections composable client-side (get + query_relation/get_relation for triggers/result_of + fact gets) but reimplements server logic — **escalation item**. |
| 4 | `GET /api/v1/artifacts/<uuid>/spans` — `artifacts.ts:23-25` | §15.5 canonical fragment spans (the overlay coordinate system) | **None.** The span resolver is REST-only (`api/artifact_spans.py` bridge + sweep + post-dispatch hook; memory line 92). Escalation: api-side cookie-lane read or new verb. |
| 5 | `GET /api/v1/artifacts/<uuid>/file` — `artifacts.ts:184-199` (`openPdf`, header-auth → blob URL) | Source PDF bytes from the attachment store | **None** — binary streaming has no /mg lane. Escalation. |
| 6 | `POST /api/v1/artifacts/<uuid>/flag` — `artifacts.ts:105-111` (`{reason, engine?}`) | Mints the remediation Message + `triggers` edge server-side (`api/v1/artifacts.py:849`, `_mint_remediation_request:904`) | Composable via `mg create` (Message w/ `protocol:'remediation.request.v1'`, `lane:'triage'` metadata) + `mg link` (triggers) — but must byte-match what the dispatcher's `is_answered()`/mint expect. Risky to port; **escalation item** (api-side preferred). |
| 7 | `GET /api/v1/documents?engine&live&derived_from&offset&limit` — `documents.ts:114-131` | Document-fact listing, live/superseded states, rows carry `metadata.scopes` (api `77dfa1c`) | Candidate: `mg query target_type:'fact' type:'Document'` (readly queries facts this way — readly `api.ts` `queryFacts`) + `filters:{engine}`. ⚠ `live:'false'/'all'` modes need superseded rows — fact-query superseded semantics UNVERIFIED; `derived_from` is a fact/metadata field and data-filters target `data`. **Open question** (read the fact branch of `handle_query` + `api/v1/documents.py:207` before designing). |
| 8 | `GET /api/v1/documents/<uuid>` — `documents.ts:133-135` | Projection: `chain[]` + `derived_artifacts[]` + `requests[]` + `source_file` (`api/v1/documents.py:266`, `_relation_targets:134`) | Composable in principle via relation queries; projection reimplementation — escalation item. |
| 9 | `GET /api/v1/documents/<uuid>/payload` — `documents.ts:139-141` (tables view) + `:144-157` (header-auth download) | DoclingDocument JSON from the store (`api/v1/documents.py:398`, `_serve_store_path:379`) | **None** — large file lane. Escalation. |
| 10 | `GET /api/v1/documents/<uuid>/file` — `documents.ts:163-171` (`openSourceFile`) | The original File-fact bytes | **None.** Escalation. |
| 11 | `GET /api/v1/chains/<uuid>` — `scopes.ts:55-62` (404 → null) | File → Document(s) → Artifact(s) lineage for the scope cascade (`api/v1/chains.py`) | Candidate: `mg explore` (`core.py:944`) — UNVERIFIED whether it can express this. Escalation/verification item. |

### (b) `/mg` semantic verbs — cookie lane already works; add `X-MG-CSRF` on POSTs

- `op:'get'` — `artifacts.ts:211` (`getEntityData`), `EditPanel.tsx:92`,
  `scopes.ts:108` (chain members during cascade).
- `op:'edit'` — `EditPanel.tsx:95` (scopes set), `artifacts.ts:252-254`
  (`editArtifact`: doc_class/tags/notes set/unset — mirrors console relabel,
  `api/handlers/core.py:291` handle_edit), `scopes.ts:118`, `outbox.ts:424-426`
  (drain replay).
- `op:'create'` — `artifacts.ts:260-269` (`createArtifact`:
  `{label, content, content_type:'text/markdown'}`), replayed from the outbox
  `outbox.ts:417-421`.
- `op:'query'` — `artifacts.ts:276-290` (`fetchScopeRows`: Scope entities,
  start_index 0 count 100; core_/soil_ prefix normalization).
- `op:'amend'` — `scopes.ts:121-126` (File/Document fact scope cascade; the
  amended Document uuid feeds `docUuidMap` so artifact source pointers
  migrate).

### (d) `/auth` — `POST /auth/login` (`api.ts:114-132`, `{username,password}` → `{access_token, user}`) — retires for the `/auth/session` BFF.

### (e) Proxy-only paths — none beyond the above (`/health` is server-local, `serve.ts:66`).

### Flows worth preserving

- **Listing/search** go through the offline wrappers
  (`offline-artifacts.ts:136-162`): online fetch → write-through to IDB →
  merge `local-` rows + pending-edit overlays; on TypeError /
  AccessSessionExpired serve cached pages marked `cached:true`; offline
  substring search over cached bodies (`:282-303`).
- **Relabel** = `queueEditArtifact` (`outbox.ts:176-211`, offline-capable) +
  the **scope cascade** (`scopes.ts:91-135`, online-only by governance):
  chain fetch → blast-radius confirm → artifacts `mg edit`, File/Document
  facts `mg amend`, Document pointer migration via `docUuidMap`.
- **Capture** = `queueCreateArtifact` (`outbox.ts:133-167`): atomic
  enqueue + optimistic `local-<uuidv7>` row; drain remaps via
  `remapLocalUuid` + BroadcastChannel `artilab-sync` (`outbox.ts:85-105`).
  Manifest `share_target` lands on `/capture?title&text` (Capture.tsx:14-24).
- **Outbox drain discipline** (`outbox.ts:239-413`): Web Lock
  `artilab-outbox`, head-drain re-read before every op, permanent-4xx/
  mg-type quarantine vs 401/jwt-expired pause vs AccessSessionExpired pause —
  all preserved under the new session model (statuses become
  session_expired-driven; readly offline.ts precedent).

## 4. Auth in the client — what retires

- Storage: `localStorage['access_token']` + `localStorage['user_info']`
  (`api.ts:8-9`; keys deliberately console-named). Attached as
  `Authorization: Bearer` on every authed request (`api.ts:95-100`) including
  the three hand-rolled binary fetches (`artifacts.ts:187-189`,
  `documents.ts:145-147,164-166`, `scopes.ts:56-58`).
- Login view: `components/Login.tsx` — console-style form → `login()` →
  POST `/auth/login` through the proxy → :8600. 30-day JWT
  (Login.tsx:71 copy). Logout = `clearAuth()` only (`api.ts:134-136`).
- Mid-session death: queryCache onError 401 (non-Access) → `clearAuth()` +
  `artilab:unauthorized` → login view; skips `/capture` route
  (`main.tsx:16-19`). Outbox 401 → `jwt-expired` pause, queue kept verbatim
  (`outbox.ts:367-375`). Access-session death is a separate lane
  (`session.ts`): `assertNotAccessRedirect` (`api.ts:69-74`) +
  `/health` 3-state probe (`session.ts:86-100`).
- **Retires with the BFF cookie session**: both localStorage keys, the
  Authorization header attach, `/auth/login`, Login.tsx's contract (replaced
  by the readly-style BFF panel: POST `/auth/session` → cookie + csrf_token),
  the `jwt-expired` outbox status (a 401 becomes `session_expired` → login),
  `main.tsx:16-19` handler. **Kept**: the CF Access recovery lane until §13
  teardown (both lanes coexist today; the Access probes target artilab's OWN
  :7429 `/health`, which dies with the unit at cutover — see gotcha 6).
- The three header-auth binary fetches survive only if their routes gain
  cookie auth (api-side decision — §6) or move behind the BFF; otherwise the
  JWT lane must outlive them. This is part of the §6 escalation.

## 5. Service worker — `packages/web/public/sw.js`

- **VERSION `v3`** (`sw.js:38`), caches `artilab-shell-v3` /
  `artilab-runtime-v3` (`:39-40`), `SHELL_URL='/'` (`:41`), static SHELL list
  (`:42-51`), `PASS_THROUGH = {'/health','/precache-manifest.json'}` (`:52`).
- Pass-through (never cached): `/api`, `/mg`, `/auth`, `/cdn-cgi`
  (`:113-116`) — already matches the platform's reserved set; the paths stay
  correct under webapp mode since the platform keeps `/mg` and `/auth/session`
  at the origin root.
- **Access-recovery artifacts**: `ACCESS_LOGIN` hardcoded
  `https://artilab.ngjunsiang.me/cdn-cgi/access/login/artilab.ngjunsiang.me?kid=1dd97ff0a1e349af2adcdb5a184a55dd2584a2b1d537cf85d8f425879f8ff7c7&redirect_url=%2F`
  (`sw.js:58-59`), byte-synced with `ACCESS_LOGIN_URL` in
  `session.ts:72-73` (guard test `test/access-login-sync.test.ts`). Synthetic
  302 login redirect on the dead-session signature (`:166-170`); nav race
  `NAV_RACE_MS=300` (`:214`); cacheFirst `/assets/ /icons/
  /manifest.webmanifest *.svg` (`:126-131`); login-poisoning guard
  `isLoginPageOrRedirect` (`:151-161`); install precaches
  `/precache-manifest.json` with allSettled (`:66-88`). Header comment
  documents the durable invariants (`:1-37`) — same family as readly's.
- Registration: `main.tsx:38-44` — PROD-only, `register('/sw.js')` → **root
  scope**. Post-cutover this root-scoped worker intercepts `/apps/artilab/*`
  with root-anchored constants — must be unregistered on first load of the
  new build and re-registered at `${APP_BASE}sw.js` scope `${APP_BASE}`
  (readly `lib/base.ts:11-16` + `sw-register.ts` pattern, SW v4).
- `update.ts:33` polls `fetch('/')` to diff `/assets/` refs for deploy-fresh
  detection — must become `fetch(APP_BASE)` or it diffs the wrong document.

## 6. Vite config + PWA manifest + routing

- `vite.config.ts`: **NO `base`** (default `/`); plugins = react +
  `precacheManifestPlugin` (INLINE here, unlike readly's separate
  precache-plugin.ts — emits ROOT-RELATIVE `dist/precache-manifest.json`
  from `STATIC_SHELL_ASSETS` + built chunks, `:8-40`) + `swBuildHashPlugin`
  (stamps `\n// build: <hash12>` onto dist/sw.js from the manifest hash,
  `:53-74`). Dev proxy `/api /mg /auth /health` → `127.0.0.1:7429`
  (`:80-87`). Vitest jsdom (`:88-92`).
- `public/manifest.webmanifest`: `start_url "/"`, `scope "/"`, `id "/"`
  (`:6-8`); six absolute `/icons/*` icons (`:13-18`); **`shortcuts`:
  search → `/search`** (`:20-27`); **`share_target`: GET `/capture` w/
  title/text params** (`:29-33`).
- `index.html`: manifest link `/manifest.webmanifest` (`:22`), apple-touch
  icon `/icons/apple-touch-icon.png` (`:23`), pre-paint theme from
  `localStorage['artilab-theme']` (`:8-21`); dist build hardcodes absolute
  `/assets/*` (vite default base) — needs `base: APP_BASE` exactly like
  readly (`readly/vite.config.ts:19` imports APP_BASE from `src/lib/base.js`).
- **Client routes** (`lib/paths.ts` — hand-rolled, six routes): `/`,
  `/search`, `/documents`, `/capture`, `/a/<uuid>`, `/d/<uuid>`
  (`paths.ts:13-23`), `history.pushState` navigation (`:48-51`),
  `hrefFor` returns root-relative paths (`:26-46`); `main.tsx:18` hardcodes
  `'/capture'`. ALL of these need APP_BASE anchoring — see gotcha 3.

## 7. Deployment + custody

- Unit: `~/sysinfo/systemd/user/artilab.service` (byte-identical to the
  repo mirror `scripts/systemd/artilab.service` and the deployed copy):
  `ExecStart=%h/.local/bin/artilab serve --port 7429`, `Restart=on-failure`,
  **NO EnvironmentFile** — "zero secrets: the proxy is a dumb pipe — the
  operator JWT lives in the browser, never server-side" (unit comment).
  Verified: no EnvironmentFile line, no env custody file anywhere for
  artilab (unlike readly's `agents/readly/env`).
- Wrapper `~/.local/bin/artilab` (read above) — points at the primary
  checkout's server dist.
- Tunnel: `artilab.ngjunsiang.me → http://127.0.0.1:7429`
  (`~/.cloudflared/config.yml:23-24`, live-only file; connector =
  `cloudflared-tada.service`). Access apps on this hostname: main
  `f2940c09-…`, manifest bypass `ebd782a8-…`, icons bypass `578dc820-…`
  (verified live 2026-12-13). The two bypass apps gate OLD-ROOT paths
  (`/manifest.webmanifest`, `/icons/*`) — moot after the re-point.
- sysinfo hygiene gap: `artilab.service` has **no row** in
  `~/sysinfo/systemd/user/README.md`'s manifest table (readly row 49 and
  missy row 50 exist; artilab absent). Add the row (and the retirement note)
  during cutover.
- Prod services: `memogarden.service` :8600/:7400 dual-bind (platform LIVE,
  readly served at `/apps/readly/` from `~/.local/share/memogarden/apps/
  readly/` — verified: `memogarden.app.yaml` + `dist/`), `artilab.service`
  :7429 LIVE — do not disturb (no builds/installs/restarts in the primary
  checkout).

## 8. Special features that must survive

- **Debug inspector (12-08, master `d7495b1` + `b95db9e`)**: Settings
  `<dialog>` w/ persisted Debug mode (`localStorage['artilab-settings']`,
  `lib/settings.ts`); `DebugInspector.tsx` portal — hover/tap on `.frag`
  spans and statement rows (`tr[data-stmt-row-key]`), pinned Copy,
  dismiss-suppression. **Already rides `/mg`**: `Extracted rows` reads
  `data.tables[]` from the `['entity', uuid]` mg-get query (memory line 76 —
  the REST detail omits `tables`, `/mg get` carries it) → survives migration
  untouched.
- **Manual-review stage + the 09:00 automation**: ladder
  `docling → glm-ocr → manual` (`ProvenanceStrip.tsx:15`
  `REMEDIATION_LADDER`; flag button gated on pending + ladder position,
  `ProvenanceStrip.tsx` ~118-158; `engine` param on `flagArtifact`,
  `artifacts.ts:105-111`). The dispatcher parks `engine:"manual"` requests.
  **The 09:00 automation** = ZCode automation `automation-142314f8` "Daily
  artilab manual-review queue (9:00 +08)" (registry memory
  `zcode-automation-registry.md:48`; was archive-paused 12-04→12-09, operator
  re-enabled). It is machine-side: its queue query is read-only sqlite3
  against `~/.local/share/memogarden/soil.db` directly
  (`docs/manual-review.md`) — **does not touch :7429, migration-safe**. BUT
  its procedure step 1 opens `https://artilab.ngjunsiang.me/a/<artifact_uuid>`
  and clicks Open PDF (`docs/manual-review.md`) — **old-root deep link that
  404s post-cutover**; the procedure doc must be updated in the cutover
  checklist (and Open PDF depends on the §6 file-route decision).
- **Markdown capture**: Capture component + share_target (§3 flows);
  offline-first outbox create with remap broadcast.
- **§15 spans touchpoints (client-side)**: `getArtifactSpans`
  (`artifacts.ts:23-25`) + the remark-based span overlay with exact char
  offsets (`lib/markdown.ts` — unified remark→hype→html; source positions
  are the §15 coordinate system, header comment `markdown.ts:1-14`) +
  DebugInspector. Resolution authority stays server-side; the api-side
  bridge (`api/artifact_spans.py`) is untouched by this migration — but the
  spans READ route needs a platform-surface answer (§6 #4).
- **DOMPurify everywhere**: `markdown.ts:16,137` — extraction output derives
  from arbitrary PDFs; every render sanitized. Non-negotiable preserve.
- **Mobile polish** (12-04 + 12-08 rounds, memory lines 64-79; commits
  `fae1285`, `b95db9e`): ≤560px topbar reflow, global overflow containment,
  fixed-layout statement tables, touch hit-testing, DBG badge. Pure
  CSS/markup — survives, but the routes/paths it navigates must stay
  APP_BASE-correct.

## 9. The /api-reserved design question, quantified

Call-site census: **11 REST call sites over 8 route families** vs **5 /mg ops
already in use** (get/edit/create/query/amend across 9 call sites) + login.

| Client call | On platform :7400 today | Required change |
|---|---|---|
| mg get / edit / create / query / amend (9 sites) | ✅ cookie lane works (POST /mg + X-MG-CSRF) | client-only: CSRF header + BFF session |
| artifacts list (REST #1) | ❌ reserved-404 | client → `mg query` (payload-weight caveat) or api-side |
| artifacts search (REST #2) | ❌ reserved-404 | client → `mg search` (paging/filter caveats) or api-side |
| artifact detail projections (REST #3) | ❌ | api-side read (or heavy client composition) |
| spans (REST #4) | ❌ | **api-side — no /mg verb exists** |
| artifact /file (REST #5) | ❌ | **api-side — binary lane** |
| flag (REST #6) | ❌ | api-side preferred (dispatcher-contract risk if client-composed) |
| documents list/detail (REST #7,8) | ❌ | fact-query semantics unverified; api-side likely |
| document /payload + /file (REST #9,10) | ❌ | **api-side — binary/large lane** |
| chains (REST #11) | ❌ | `mg explore` candidate — unverified |
| `/auth/login` | n/a (dies with :7429) | client → `/auth/session` BFF |

**Recommendation (default path)**: follow the readly precedent for
everything /mg carries — re-platform list → `mg query` (smaller pages to
compensate for no field projection), search → `mg search` (accept the paging
differences), scopes/get/edit/create/amend as-is, login → BFF — and put the
**seven REST-only route families** (detail projections, spans, both file
lanes, payload, chains, flag, documents live-filter) to the operator as an
explicit decision BEFORE implementation, with the two api-side options:
(a) extend the cookie lane to the existing JWT-only `/api/v1`
artifact/document/chain reads on the platform surface (small api change;
they already do their own visibility gating — `api/v1/artifacts.py:214-236`),
or (b) new /mg verbs / phase-6 `/operator` dependency. No api-repo changes
without operator sign-off (memory ruling). If the operator defers, the pilot
can land in two stages: metadata/browse/capture on /mg first, documents/PDF/
spans once the read lane decision lands — the offline layer already keeps
reads working from IDB either way. Readly precedent was pure-/mg only
because its whole surface was two verbs; artilab's artifact REST surface is
genuinely bigger and the survey should not pretend otherwise.

## Platform contract (apply verbatim from the readly survey)

All facts in `notes/readly-webapp-pilot-survey.md` §"Platform contract"
hold on api main `7574540` (current HEAD): `/apps/<slug>/` hosting rules
(manifest schema, no SPA fallback, Service-Worker-Allowed, no-cache html+sw),
POST /mg cookie lane + X-MG-CSRF double-submit (`decorators.py:164-247`),
`/auth/session` BFF (401 codes missing_auth/session_expired/invalid_session),
`/api` + `/settings` defensively reserved, Host allowlist, instance
advertisement. Readly implementation patterns to copy: `APP_BASE` constant
(`memogarden-readly/packages/web/src/lib/base.ts:11-16`, imported by
vite.config as `base`), path-scoped SW v4 + unregister migration, BFF client
with csrf stale-token retry (`readly/src/lib/api.ts:80-150`), BFF login
panel, `memogarden.app.yaml` (readly's: slug/name/version/modes/
grants.request/store:false/entry — copy with slug `artilab`),
`scripts/package-app.mjs`, scratch harness `scripts/e2e-scratch/` + tracked
browser E2E `scripts/e2e-webapp.mjs`, cutover checklist pattern
(`~/sysinfo/incidents/2026-12-13-readly-webapp-cutover.md`). Spec anchor:
`plan/client_platform_specification_v0_1.md` §13.1 artilab row (line 1005:
webapp mode `store: false`; proxy + console-style login retire; rides the
memogarden session cookie) + §11.2 (path-scoped SW; Access probes retire with
§13 teardown) + §11.4 (cookie rules, CSRF) + §13.2 (artilab artifacts are
Core-side — nothing migrates).

## 10. Gotchas ranked

1. **Build-in-primary-checkout trap (do this first)**: both `dist/`s are
   gitignored AND live-served from the primary checkout (wrapper →
   `packages/server/dist`; `serve.ts:58-60` → `packages/web/dist`; per-
   request reads, no-cache). An `npm run build` in
   `~/memogarden/memogarden-artilab` ships to prod :7429 instantly, no
   restart. Work in an awt-registered worktree; never build in the primary
   checkout; at cutover, build the package + install to
   `~/.local/share/memogarden/apps/artilab/` (memogarden.app.yaml + dist/),
   then re-point the tunnel hostname → :7400.
2. **/api reserved-404 — the open design question (§9)**: 7 REST-only route
   families have NO /mg equivalent (spans, both file lanes, payload, detail
   projections, chains, flag, documents live-filter). Get the operator
   decision before writing code; do not point the client at :8600 (CORS +
   the whole point of the migration).
3. **SPA routes break on /apps hosting (NEW vs readly)**: six pushState
   routes (`paths.ts:13-23`), manifest shortcut `/search`, share_target
   `/capture`, `main.tsx:18` `'/capture'`, `hrefFor` root-relative paths —
   the platform 404s extension-less deep links (NO SPA fallback). Re-anchor
   every path to APP_BASE (readly had zero client routes — gotcha 7 there
   said "fine for readly"; it is NOT fine for artilab). Consider whether
   `/a/<uuid>` deep links (used by the 09:00 automation procedure!) keep
   working or become `/apps/artilab/a/<uuid>`.
4. **Root-scoped SW migration on same-origin cutover**: current registration
   `register('/sw.js')` scope `/` (`main.tsx:40`) keeps controlling
   `/apps/artilab/*` after the re-point with root-anchored constants
   (SHELL_URL '/', PASS '/health', ACCESS_LOGIN kid). Old worker MUST be
   unregistered on first load of the new build (readly gotcha 5); new worker
   path-scoped at `${APP_BASE}sw.js` with all constants re-anchored (PASS
   becomes `/mg`, `/auth/session`, `/apps/artilab/`-scoped precache).
5. **CSRF + BFF wiring**: every POST needs `X-MG-CSRF` (double-submit from
   the `mg_app_csrf` cookie or GET `/auth/session`) + the 403 csrf_failed
   retry-once dance (readly `api.ts:137-150`); login panel POSTs
   `/auth/session` (401 there = bad credentials, not dead session —
   `raiseOn401:false` pattern). Session-dead probe switches from
   `/health` (dies with :7429) to GET `/auth/session` introspection
   (401 code = dead; network TypeError = outage → keep offline pause) —
   `session.ts:86-100` + `offline-artifacts.ts:51-57` `shouldServeCache`
   must learn the new signature (ApiError 401 `session_expired` vs today's
   `AccessSessionExpired` type at `api.ts:11`).
6. **Two auth lanes during transition**: CF Access recovery artifacts
   (ACCESS_LOGIN kid bake, `/cdn-cgi` pass-through) stay valid until §13
   teardown but their recovery probe target (`/health` on :7429) and the
   hardkid URL belong to the dying surface; the JWT lane survives only as
   long as any JWT-only REST read remains (gotcha 2 decision). Plan the
   retirement order explicitly; never remove Access policies before the
   replacement is live-verified (spec §13.1 gate).
7. **/mg query payload weight**: no field projection — an Artifact page via
   `mg query` carries full `content` per row (statements run 100k+ chars);
   the REST projection was content-free (`api/v1/artifacts.py:113`). Shrink
   pages (e.g. 10-20), lean on the IDB replica, or fold into the gotcha-2
   api decision. Same concern for `mg search` entity results.
8. **Same-origin carry-over + stale keys**: the re-point preserves the
   origin (`artilab.ngjunsiang.me`), so IndexedDB replica/outbox,
   `artilab-theme`, `artilab-settings` survive (good), but the retired
   `access_token`/`user_info` keys linger until first BFF login — retire
   them in the migration boot path. `update.ts:33` must poll APP_BASE, not
   `/`. Known-wart to keep honest: a 200 with a mismatched envelope still
   silently serves the cached offline view (ISSUES.md #2) — the new /mg
   shapes must be mocked correctly in tests (envelope `{ok, result}`), or
   the SyntaxError classification fix from ISSUES.md #2 lands first.
9. **The 09:00 automation**: queue query reads soil.db directly (safe), but
   `docs/manual-review.md` step 1 opens `https://artilab.ngjunsiang.me/
   a/<uuid>` + Open PDF — breaks at cutover. Update the procedure doc's URL
   template as a cutover-checklist item; verify the automation still passes
   after re-point (it runs 09:00 +08 daily; registry `zcode-automation-
   registry.md:48`).
10. **PWA identity + Access bypass apps + sysinfo hygiene**: manifest
    `start_url/scope/id` '/' and icon paths re-anchor; the two Access bypass
    apps (`ebd782a8` manifest, `578dc820` icons) gate old-root paths and go
    dead at the re-point (teardown per the §13.1 gate, after live
    verification); `artilab.service` has no row in the sysinfo
    `systemd/user/README.md` manifest — add it when the unit retires (the
    readly row 49 pattern). Local-only repo: no remote to push; commit
    locally per the working agreements.

### Open questions (unverified — resolve during implementation)

- `/mg query` on FACTS: superseded-row semantics (can `documents` live:'false'/
  'all' modes work?), `derived_from` filterability (metadata vs data field),
  entity/fact count caps (readly saw a hard 100/page on facts) — read the
  fact branch of `handle_query` (`core.py:543+`) + `api/v1/documents.py:207`.
- Whether `mg explore` (`core.py:944`) can express the File→Document→Artifact
  chain resolution or a client-side relation walk is required.
- Whether `mg get` accepts plain vs core_-prefixed uuids uniformly (client
  currently mixes plain entity uuids with prefixed query results —
  `artifacts.ts:287`, `scopes.ts:16-18` normalization).

*Survey ends. Implementation = fresh session, readly main `18511a0` as the
precedent, operator sign-off on §9 before any api-repo change.*
