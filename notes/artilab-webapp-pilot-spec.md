# Artilab webapp-mode pilot — pinned implementation spec (2026-12-14)

Companion to `notes/artilab-webapp-survey.md` (read that FIRST — repo layout,
client API-surface census, flows, gotchas). This file pins what the survey
left open plus the slice plan. Work happens in the awt-registered worktree
`/home/kureshii/memogarden/.wt/artilab-webapp` (branch `feat/webapp-mode`,
based on artilab master `b95db9e`; local-only repo — commits stay local).
Precedent to copy-adapt: `~/memogarden/memogarden-readly` main `18511a0`
(feat/webapp-mode `941cae6`) — readly's files are readable in place; do not
blind-port read-state machinery artilab doesn't have.

## Fences (binding, every slice)

- Work ONLY in the worktree. NEVER build in the primary checkout
  `~/memogarden/memogarden-artilab` — its gitignored `packages/web/dist` +
  `packages/server/dist` ARE the live :7429 prod build (per-request reads,
  no unit restart). Survey gotcha 1.
- NEVER bind, build against, or send requests to ports 7428/8600/7400/7429.
  Scratch platform instances: 17400/18600 only. `artilab.service` stays LIVE
  and untouched; this session delivers a cutover checklist, it does NOT
  execute the cutover.
- Repos: modify `memogarden-artilab` only (via the worktree). memogarden-api
  / memogarden-system: DO NOT MODIFY (reading is fine).
- artilab has NO remote: commits stay local; do not push.
- Vitest cwd rule: run vitest ONLY from `packages/web` (jsdom config); from
  the worktree ROOT run `npm run typecheck -w <pkg>` with the root
  node_modules/.bin in PATH. Memory gotcha (memogarden-artilab-app).
- The api contract for tests: `/mg` POST always `{ok:true, result:…}`
  (mg() unwraps `result`) — a 200 with a wrong envelope must NOT silently
  pass as success (ISSUES.md #2 wart); mocks must use the real envelope.

## Resolved platform facts (api main `7574540`, read 2026-12-14)

These settle the survey's "Open questions" section:

1. **`query` on facts** (`api/handlers/soil.py:396-496`, routed by
   `api/semantic.py:147-153`): `POST /mg {op:'query', target_type:'fact',
   type:'Document', filters:{…}, start_index, count}`. Filters = data-field
   equality via `json_extract(data,'$.<path>')`; dotted `metadata.<field>`
   prefix addresses the metadata column. **`superseded_by IS NULL` is
   hard-coded (`soil.py:451`) — facts are LIVE-ONLY; there is no live/all
   mode on /mg.** ORDER BY realized_at DESC. Visibility filter runs AFTER
   LIMIT — pages can shorten (`soil.py:475-486`). Response rows
   (`_row_to_fact_response`, `soil.py:93-136`): `{uuid (soil_-prefixed),
   type, data (parsed), metadata (parsed), integrity_hash, fidelity,
   realized_at, canonical_at, superseded_by, superseded_at}` — envelope
   `{results, total, start_index, count}`.
2. **Document fact fields** (`api/v1/documents.py:74-100`): label / format /
   content_type / pages / size / sha256 in `data`; engine / engine_version /
   derived_from / scopes in `metadata` (raw stored uuids are PLAIN — the
   api adds `soil_` only on output). So the documents listing needs:
   `filters:{'metadata.engine': X}` and/or
   `filters:{'metadata.derived_from': <plain file uuid>}` — both expressible.
3. **Entity query** (`api/handlers/core.py:543-609`): `type` + data-field
   equality filters only, WHERE-level before pagination, superseded
   excluded, rows core_-prefixed, **full `data` per row — no field
   projection: every Artifact row carries the whole `content`** (statements
   run 100k+ chars) → pages MUST shrink vs the REST list.
4. **Search** (`api/handlers/core.py:1587+`): `POST /mg {op:'search',
   query, target_type:'entity', coverage:'content', limit, strategy}`.
   **Entities are searched ONLY on the first call** (`fact_offset == 0`,
   `core.py:1671`) via `core.entity.search` — limit-only, NO offset; a
   continuation token serves FACT results alone. `strategy_used` echoes
   honest degrade (semantic/hybrid → fuzzy/lexical when a plane is down).
   No doc_class data-filter (scope only). No `total` for the entity plane.
5. **`get` accepts plain or prefixed uuids** (`core.py:257-287` docstring;
   `edit` strips prefixes at `core.py:313`) — the client's mixed
   plain/core_-prefixed usage is safe as-is.
6. **CSRF/session contract** (verified in the readly survey, unchanged on
   `7574540`): POST `/auth/session {username,password}` → 200
   `{message,user,csrf_token}` + HttpOnly `mg_app_session` + JS-readable
   `mg_app_csrf` cookies; GET `/auth/session` introspects
   (`{user, csrf_token}`; 401 codes missing_auth/session_expired/
   invalid_session); POST `/mg` requires `X-MG-CSRF` == cookie (else 403
   `csrf_failed`) + same-origin Origin check.

## The decision gate (binding scope rule)

The SEVEN gated route families (NO /mg equivalent; api-side workarounds are
OUT of scope for this session — operator decision pending):

1. spans — `GET /api/v1/artifacts/<uuid>/spans`
2. artifact file lane — `GET /api/v1/artifacts/<uuid>/file` (Open PDF)
3. document payload — `GET /api/v1/documents/<uuid>/payload` (tables view)
4. document file lane — `GET /api/v1/documents/<uuid>/file` (source file)
5. detail projections — `GET /api/v1/artifacts/<uuid>` + `GET
   /api/v1/documents/<uuid>` (source_fact/document block/remediation[]/chain[])
6. chains — `GET /api/v1/chains/<uuid>` (scope-cascade blast radius)
7. flag — `POST /api/v1/artifacts/<uuid>/flag` (manual-review escalation;
   its button also depends on the detail projection's remediation[])

Client-side handling (decision-independent): call sites keep calling the
REST paths; every one carries a `// GATED(<family>): …` comment naming the
family + "decision memo pending"; the UI degrades gracefully —
non-OK responses never crash a view, sections fed only by gated data render
their empty/degraded state, and affordances that would silently mislead
(hide them rather than fake them): the live-filter control on the documents
list (the platform is live-only by construction, fact 1), the flag control
when remediation status is unavailable, "apply to whole chain" falls back
to a single-artifact scope edit with a visible notice when the chain fetch
fails. The 200-with-wrong-envelope rule (fences) applies.

Decision-independent re-platforming (IN scope):

- artifacts list → `mg query` type 'Artifact' (+ `filters:{doc_class}` when
  filtered) with SHRUNK pages (limit 20; the REST default was larger) —
  offset paging via `start_index` keeps the real-pager UI.
- artifact search → `mg search` target_type 'entity', coverage 'content';
  client-side doc_class post-filter; entities page on the first call ONLY
  (fact 4) → keep the Next-driven UI for the first page but when the
  entity plane returns exactly `limit` rows, show a truthful
  "results may be limited — refine the query" notice instead of a Next
  button that would silently serve facts; offline IDB substring search
  stays as the complement. Map the REST `mode` param onto `strategy`,
  echo `strategy_used` in the UI chip.
- documents list (live-only) → `mg query` target_type 'fact' type
  'Document' + metadata filters (fact 2); row shape composed client-side
  from `data` + `metadata`.
- `/auth/login` → `/auth/session` BFF (Slice B1).
- Existing /mg ops (get/edit/create/query-Scope/amend) unchanged except
  the CSRF header + session model (Slice B1).

## Slices

Order: A → (B1 ∥ C) → B2 → D. Each slice: fresh-context subagent, one
commit (or src→tests split when needed for compilability), report persisted
to `notes/artilab-webapp-pilot-slice-<name>.md` and committed on arrival.
Typecheck + full web+server test suites green at each slice's HEAD before
the next slice starts (exception noted per slice: Slice A deletes
`test/access-login-sync.test.ts` whose subject — the sw.js↔session.ts
byte-sync — is retired by design; session.ts itself is rewritten in B1).

### Slice A — build base + SW v4 (auth untouched)

Files: `packages/web/src/lib/base.ts` (NEW: APP_BASE `/apps/artilab/`,
SW_URL, SW_SCOPE — copy readly `packages/web/src/lib/base.ts` shape);
`vite.config.ts` (`base: APP_BASE` import; dev proxy → ARTILAB_DEV_API-
conditional `/mg` + `/auth` (drop the dead `/api`/`/health`→7429 proxies;
no proxy when unset); precache-plugin.ts takes `resolved.base`; index.html
(APP_BASE-anchored manifest link + apple-touch icon — index.html cannot
import TS, hardcode + guard in tests); `public/manifest.webmanifest`
(start_url/scope/id → `/apps/artilab/`, icons, shortcut `/search` →
`/apps/artilab/search`, share_target `/capture` → `/apps/artilab/capture`
with title/text params kept); `public/sw.js` → **v4**: BASE + VERSION='v4',
SHELL_URL=`${BASE}`, PASS exact {`${BASE}precache-manifest.json`},
PASS_PREFIX `['/mg','/auth']` (drop /api, /health, /cdn-cgi — dead or
reserved surfaces), cacheFirst prefixes re-anchored under BASE, FALLBACK
shell = `${BASE}` family; **retire ALL Access-recovery artifacts**
(hardcoded kid `1dd97ff0…`, synthetic 302 redirect, login-poison guard,
NAV race's login check — keep NAV_RACE_MS=300 itself), keep the durable
invariants header (adapted: same family as readly's), single guarded
`cachePut` choke point (GET + ok + basic + unredirected), `activate`
deletes ONLY `artilab-*` caches (incl. the legacy v3 pair — never sibling
apps' caches); `src/lib/sw-register.ts` (NEW — copy readly's
scriptURL-gated eviction: legacy `<origin>/sw.js` or under-app-prefix
scripts only, never a foreign platform worker); `src/lib/update.ts` poll
`fetch(APP_BASE)` not '/'; `src/main.tsx` registration via sw-register +
`'/capture'` → `${APP_BASE}capture` (line 18).
Tests: rewrite `test/sw.test.ts` v4 assertions (base-drift guard, Access
artifacts absent file-wide, PASS lists, artilab-prefix-only deletion, no
unscoped caches.match, build-stamp marker); NEW
`test/build-anchors.test.ts` (readly F13: index.html + manifest anchors);
DELETE `test/access-login-sync.test.ts` (subject retired; note in the
slice report). `src/lib/paths.ts` + `test/paths.test.ts` ARE Slice A:
all six pushState routes' hrefFor/navigate/href builders re-anchor to
APP_BASE (the platform has NO SPA fallback — deep links like
`/apps/artilab/a/<uuid>` must be first-class routes the browser can open
directly, since manifest shortcut + share_target land there too).

### Slice B1 — BFF session + /mg transport (JWT retirement)

Rewrite `src/lib/session.ts` to the readly BFF leaf (readly
`packages/web/src/lib/session.ts` is the pattern): CSRF_COOKIE
'mg_app_csrf', csrf parse/cache, `/auth/session` probe (401 ⇒ dead;
TypeError ⇒ outage, no verdict), shared in-flight probe, session-dead
state + watchForAuthDeath; EVERY Access surface gone (ACCESS_LOGIN_URL,
assertNotAccessRedirect, isAccessExpiredError, /health 3-state probe).
Rewrite `src/lib/api.ts` transport: drop localStorage access_token/user_info
(boot path deletes the stale keys — survey gotcha 8), drop the Bearer
attach + `/auth/login` + clearAuth; `mg()` = POST `/mg` same-origin
no-store + `X-MG-CSRF`; three-shape error parser; isSessionDeadError /
isCsrfError; csrf refresh-and-retry-once on 403 csrf_failed; login() POST
`/auth/session` (401 = bad creds, no raise) + introspect(). KEEP
`api()` (plain REST GET/POST helper, NO auth header) — the gated families
still call it until the operator decision. `src/components/Login.tsx` →
readly-style `LoginPanel` hosted by the session banner (SyncChip/sync-
status.ts host it non-blocking — offline reading stays usable); 401 ⇒
"Invalid username or password.", network ⇒ "Couldn't reach MemoGarden, try
again."; success → resume-after-login (drain + refetch).
`src/lib/outbox.ts`: `jwt-expired` pause status → `session_expired` (401
responses; queue kept verbatim; drain resumes after login — the Web Lock +
head-drain discipline is preserved). `main.tsx` queryCache onError: 401
session-dead ⇒ session-dead state (banner + panel), never clearAuth;
`session-recovery.test.ts` rewritten for the new semantics.
Tests: session.test.ts, api.test.ts (CSRF retry, parser, login 401
not-raise), login-panel tests, outbox session_expired, main handler,
NEW `webapp-mode.guard.test.ts` (banned strings across src: access_token,
Authorization Bearer, /auth/login, cdn-cgi, the Access kid — file-wide).

### Slice B2 — /mg data plane + gated degradation

`src/lib/artifacts.ts`: list → `mg query` (shrink pages to 20; keep
offset/start_index paging; client-side row projection from full rows);
search → `mg search` entity plane per the decision-gate rules; detail's
mg get stays; `createArtifact`/`editArtifact` unchanged (already /mg).
`src/lib/documents.ts`: list → `mg query` facts (live-only; hide the live
filter control with a GATED comment; metadata filters per fact 2).
`src/lib/scopes.ts`: chain fetch fails (404 platform / any non-OK) ⇒
single-artifact scope apply + visible notice (GATED(chains) comment);
the amend path for File/Document facts still rides /mg when a chain IS
resolvable. `src/lib/offline-artifacts.ts`: wrappers call the new
fetchers; write-through/merge/cached:true semantics preserved; offline
substring search preserved; session-dead (401) joins TypeError in
shouldServeCache. Components: ProvenanceStrip flag control hides when
remediation status unavailable (GATED(flag)); ArtifactDetail/DocumentDetail
gated sections render degraded states; Open PDF / tables view / source
file keep call sites with non-intrusive failure states (GATED comments).
Tests: envelope-correct /mg mocks for list/search/documents; degradation
paths (404 ⇒ graceful, no crash); scopes fallback; offline wrappers on the
new shapes.

### Slice C — packaging (can run parallel to B1; no file overlap)

`memogarden.app.yaml` at repo ROOT (copy readly's, slug artilab, modes
[webapp], caps [mg_api], store:false, entry.webapp dist/); 
`scripts/package-app.mjs` (readly's copied + slug-guarded to artilab;
refuses root-anchored dist / slug mismatch / wrong dir); root package.json
`package:app` script. Verify by building IN THE WORKTREE and checking the
staged layout `<out>/artilab/{memogarden.app.yaml, dist/}` (all dist URLs
under /apps/artilab/ — requires Slice A merged first).

### Slice D — scratch harness + browser E2E + README

`scripts/e2e-scratch/{boot.sh,api_scratch.py,seed.py}` (readly's copied +
adapted: ports 17400/18600 only, busy-port refusal, scrubbed env,
`/legacy-sw.js` rehearsal route, data under a scratch root). Seed =
synthetic Artifact ENTITIES via /mg (admin key on 18600): ~10 artifacts
across ≥2 doc_classes with tags/scopes/content incl. a markdown TABLE
(Extracted rows render needs `data.tables[]` only on real data — seed
plain content; the tables E2E is optional); + 2-3 Document FACTS if the
readly seed machinery extends naturally (else cover documents-list empty +
degradation). `scripts/e2e-webapp.mjs`: adapt readly's 26-step Playwright
orchestrator — hosting headers, no-session auth banner + login panel,
bad/good login, artifact list from /mg (count matches seed, doc_class
filter), artifact detail (content renders; gated sections degrade w/o
crash), capture a note (outbox create; offline → pending; restart →
replay), relabel (doc_class/tags), scope edit on a captured note (no
chain → direct), offline shell reload from SW, offline capture survives
reload, SW scope asserted, legacy-worker eviction rehearsal, CSRF negative
(page-evaluate POST /mg sans X-MG-CSRF ⇒ 403 csrf_failed), session
rotation ⇒ login panel. TWO consecutive full green runs. README rewrite
(webapp-mode architecture, gated-route inventory + decision pending,
develop, 4-line deploy outline, known limits).

## Verification bar (all slices)

- `npm run typecheck` + full web (vitest from packages/web) + server test
  suites green at every slice HEAD; count reported in each slice note.
- Scratch instance via the harness; browser E2E ×2 green (Slice D).
- Evidence notes committed as they land: `-slice-a.md`, `-slice-b1.md`,
  `-slice-b2.md`, `-slice-c.md`, `-slice-d-e2e.md`, `-e2e-evidence.md`,
  then spec-alignment + code-quality review notes, then merge.
