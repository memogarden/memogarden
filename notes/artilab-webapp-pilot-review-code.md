# Artilab webapp-mode pilot — code-quality review (2026-12-14, read-only subagent)

Verdict: **SHIP AFTER P2 FIX**. No P1 found. One P2 regression against the
survey's preserved flows (offline search lost its paging), a handful of P3s.
Evidence: full-diff study of `b95db9e..f2df263` per-file, whole-file reads of
every load-bearing module, cross-checked against the real memogarden-api
error/envelope/uuid shapes (`api/main.py` errorhandlers, `api/middleware/
web_session.py`, `api/semantic.py`, `api/v1/artifacts.py`, `api/v1/
documents.py`, `api/handlers/core.py`) — read-only. Findings verified against
the actual file contents at HEAD `f2df263`; the disposition column is the
parent's.

## What was verified clean (the things tests don't catch)

- **Transport vs real api shapes** (`api.ts`): the three-shape parser matches
  what the api actually emits — (b) `{error:{type,message,details:{code}}}`
  from `_register_error_handlers` (`api/main.py:197+`; 401 codes
  missing_auth/session_expired/invalid_session from `web_session.py:306-342`),
  (a) `{ok:false,error:{type,message}}` from `api/semantic.py` (which may ride
  a 400 — `parseApiError` + `PERMANENT_HTTP_STATUSES` handle that lane), (c)
  non-JSON/empty. `csrf_failed` retry: refresh → retry ONCE → rethrow on
  second 403 or tokenless refresh — no loop (`mg()` api.ts:207-220; pinned by
  api.test.ts:201-255). Envelope contract: a 200 without `{ok:boolean}`
  throws `contract_violation` — `shouldServeCache` matches neither TypeError
  nor 401, so it can neither fake success nor classify as network-death
  (ISSUES.md #2 closed on the /mg lane). Login-401 vs session-401 correctly
  split (`raiseOn401:false` on login only). `AbortSignal.timeout(60s)` — see
  P3 #4 for the one classification gap.
- **Outbox lifecycle** (`outbox.ts`): pause/resume closes — 401 →
  `session-expired` pause (queue verbatim); surviving `csrf_failed` pauses
  instead of quarantining (B1 decision 4 — data-safety, correct); TypeError →
  shared probe → session-expired vs offline; `resumeAfterLogin` clears the
  pause and joins any in-flight flush via the retrigger loop; head re-read
  before every op; Web Lock held across the drain by design (single-flight +
  cross-tab serialization); an empty pass preserves an existing pause;
  reload re-drains at boot so no op can wedge permanently. Quarantine lanes
  hard-exclude 401/csrf_failed — user data never dropped on a session state.
- **IDB boundary + uuid shapes**: OLD REST rows were ALREADY core_-prefixed
  (`api/v1/artifacts.py:124` `uid.add_core_prefix`) and document rows
  soil_-prefixed (`api/v1/documents.py:85`) — the new /mg shapes match, so
  the same-origin cutover causes NO duplicate/stale-keyed replica rows.
  `data.scopes` stays PLAIN on both paths; `fetchScopeRows` normalizes; the
  components re-strip before lookup. `local-` remap interplay unchanged.
  IDB schema/version untouched (DB_VERSION still 1, same four stores).
- **Preserved flows** (survey §3 end): write-through merge + pending overlays,
  relabel queue, capture remap + BroadcastChannel, outbox drain discipline —
  all byte-preserved except the vocabulary/status rename.
- **Gated degradation truthfulness**: degraded details compose from /mg get
  with provenance blocks UNKNOWN (never "none"); ProvenanceStrip returns null
  on degraded rather than faking rows; the flag control HIDES (not
  disabled-clickable) when `!remediationAvailable`; the documents live-filter
  control is removed with its wording kept in markup; Open PDF / payload /
  source-file failures render non-intrusive visible lines; scopes fallback
  notice is reachable (EditPanel renders it AND passes it through `onSaved`
  to ArtifactDetail after the dialog closes — E2E asserted it); the cascade
  (`cascadeChainScopes` mg edit + amend + docUuidMap) is untouched.
- **sw.js v4 + registration**: PASS never caches /mg, /auth, precache-manifest;
  single guarded `cachePut` (GET + ok + basic + unredirected); activate
  deletes only `artilab-*` (incl. the legacy v3 pair); NAV_RACE_MS 300 kept
  with non-OK-loses; `sw-register` evicts only broader-scoped workers whose
  script is exactly `<origin>/sw.js` or under the app prefix (readly P2 #4
  fix shape — a future platform-level root worker with a different script
  name survives); `update.ts` polls `fetch(APP_BASE)`.
- **Harness + packaging**: boot.sh refuses busy scratch ports with
  colon-anchored patterns (no 17400/18600 self-match), asserts the bind
  string can't contain a prod port, scrubs env via `env -i`; the orchestrator
  signals only a pidfile pid whose /proc cmdline contains
  `api_scratch:application`, probes prod health read-only (GET, 7400/8600,
  never 7429) at start AND end; seed.py refuses unless the resolved soil db
  sits under the scratch root; package-app.mjs refuses wrong repo /
  root-anchored dist / off-base precache URLs / slug mismatch, and only
  replaces an existing artilab package.
- **Guard test**: walks ALL of src/ recursively; the sanctioned exemption is
  exactly `lib/api.ts` × exactly the two retired key names, with a second
  test pinning api.ts bans everything else.
- **Mobile CSS**: styles.css diff is purely additive (login-panel block + a
  560px reflow for it) — the 12-04/12-08 pager/topbar/overflow rules are
  byte-untouched; components reuse existing classes.
- **ISSUES.md #1 rule on new code**: `a.seconds != null` preserved with the
  explanatory comment (ArtifactDetail.tsx:268-272); `r.balance != null`;
  document rows coerce missing keys to `''`/`null`/`[]` and every render site
  guards (`row.pages !== undefined && row.pages !== null`, humanSize).
  One pre-existing exception — P3 #5.

## Findings + suggested fix direction (parent disposes)

- **P2 #1 — Offline search over the cached replica is silently truncated to
  100 with no way to see the rest; regression vs base.** At `b95db9e` the
  search route paged offline: the old `ArtifactList` passed `offset, limit`
  to `searchArtifactsOffline` for BOTH routes and rendered the Pager
  unconditionally, and the old `offlineSearchPage` honored offset with
  `next_offset: offset + limit`. Now `ArtifactList.tsx:96-107` pins the
  search queryKey at offset 0 and drops offset/limit, `:187` renders the
  Pager only for `!searchQ`, and `offline-artifacts.ts:298-299` defaults the
  offline page to `SEARCH_LIMIT` (100) — so a cached replica with >100
  substring matches (realistic: every browsed page is written through and
  MAX_BODIES is 500) shows 100 rows and nothing else while offline. The
  `limited` notice (`offline-artifacts.ts:309`) fires for this client-side
  page cap too, and its text ("Results may be limited — refine the query")
  describes the server's entity-plane ceiling, not the offline case — offline
  the ceiling is the client's own page size and refining may not help.
  The online truncation is spec-sanctioned; the offline lane was supposed to
  be "the complement". FIX direction: keep the Pager for `pageData.cached`
  search results (pass offset/limit through as at base, page the IDB lane),
  and fire `limited` only for the online lane (raw count ≥ SEARCH_LIMIT) so
  the notice never misdescribes a cached page.
- **P3 #2 — Prev steps by PAGE_SIZE while Next advances by actual rows.**
  `ArtifactList.tsx:67` / `DocumentList.tsx:119` Prev does
  `offset - PAGE_SIZE` while Next uses `next_offset ?? offset + rows.length`
  (`:77` / `:129`). After a shortened page (visibility filtering runs after
  LIMIT server-side), Prev overshoots and can land mid-page (overlapping
  rows re-displayed). B2 disclosed this as a known approximation; it also
  makes the "page N of M" caption wrong on actual-rows pages. FIX direction:
  keep a small per-direction offset history (push next_offset on Next, pop
  on Prev) — cheap and exact.
- **P3 #3 — Actual-rows advance duplicates rows on visibility-shortened
  pages.** `pageFromRows` (`artifacts.ts:247-258`) advances
  `next_offset = offset + rows.length`. The server's start_index counts
  PRE-visibility rows: with [A(hidden),B,C] and count 20, page 1 returns
  [B,C], next_offset = 2, and page 2 (start_index 2) returns [C] — C renders
  twice. Advance-by-limit + the existing empty-page end detection would
  neither duplicate nor skip. Only bites under scope-restricted sessions
  (the operator's all-grants session sees no hidden rows); end detection
  itself is correct. FIX direction: advance `offset + limit` and keep the
  empty-page-is-end rule; or de-dup by uuid client-side across pages.
- **P3 #4 — A fetch timeout is classified as a hard error, not an outage.**
  `api.ts:154` arms `AbortSignal.timeout(60_000)`; the rejection is a
  DOMException (TimeoutError), NOT a TypeError, so `shouldServeCache`
  (`offline-artifacts.ts:53-61`) won't serve the cached page and
  `flushPass` (`outbox.ts:386-397`) pauses with status 'error' instead of
  'offline'. A slow-but-alive platform (or a hung tunnel) shows visible
  errors where the outage posture would show cached pages. FIX direction:
  treat the timeout DOMException (name 'TimeoutError'/'AbortError' from a
  timeout signal) like TypeError in `shouldServeCache` + the outbox's
  network-death branch — or at least in the offline wrappers.
- **P3 #5 — One degraded fetch permanently deprovenances the offline view.**
  `idbCacheDetailIfClean` (`offline-db.ts:582-597`) persists
  `degraded: true` on the row while PRESERVING previously-cached
  sourceFact/document blocks; but the offline serving path marks the page
  `degraded` too (`offline-artifacts.ts:208`) and `ProvenanceStrip.tsx:80`
  returns null for degraded — so after the platform cutover (where EVERY
  fresh detail fetch is degraded, /api/v1 being reserved), an artifact whose
  provenance was cached while online renders NO strip offline even though
  the real blocks sit in the row. B2 flagged this as decision 3 ("cached
  blocks plus notice" alternative); recording it so the operator decides
  rather than inheriting it. FIX direction if preferred: render the cached
  blocks with the degraded notice instead of an empty strip when
  `row.sourceFact`/`row.document` exist.
- **P3 #6 — Contract violations silently degrade on the scopes-chip lane.**
  `scopeMapOffline` (`offline-artifacts.ts:238`) returns `{}` for any
  non-cacheable error — including a `contract_violation` 200 — so chips
  fall back to short uuids with no visible signal. The fence says a
  mangled 200 must surface; the underlying list DOES surface it, but the
  scope query is its own request that can fail alone. Cosmetic surface,
  noted for fence consistency. FIX direction: let contract violations
  reach the query's error state (chips already tolerate missing data).
- **P3 #7 — DebugInspector's bare `balance.toFixed(2)` is the ISSUES #1
  crash shape (pre-existing, untouched by this branch).**
  `DebugInspector.tsx:501,533` call `statement.row.balance.toFixed(2)`
  unguarded while `StatementRow.balance` is `number | null`
  (`statement-tables.ts:13`) — a debug-mode hover on a row with null
  balance reproduces the exact unmount-the-tree failure ISSUES.md #1
  fixed in ArtifactDetail (which now correctly guards `!= null`). Not a
  branch regression; worth an ISSUES.md watch-item line and a two-line
  fix next time the file is touched.
- **P3 #8 — Session-dead banner wording says "reading offline" while
  online.** `App.tsx:196-201`: with a dead session and 0 pending, the
  banner reads "— reading offline." even when the network is up (reads do
  serve from cache, so it's half truthful). Cosmetic; a "— showing your
  cached copy" wording would match the list captions.
- **Watch-item (pre-existing, unchanged by the branch) — a create can
  duplicate on the server if the post-success remap fails.**
  `flushPass` (`outbox.ts:339-345`) replays the create, then
  `remapLocalUuid` in a separate IDB transaction; if that remap throws
  (IDB failure), the entry survives and the next drain re-creates — two
  server artifacts, one orphaned. Identical at `b95db9e`; recording it
  because the pilot hardens everything around it (quarantine, pause,
  remap races) but not this window. An idempotency key on mg create or a
  create-side tombstone would close it.
- **Watch-item (self-healing, no action) — flushPass's offline check
  precedes the session-expired check** (`outbox.ts:327-335`), so a drain
  running while both offline and paused flips 'session-expired' →
  'offline'; the next online event re-pauses on the fresh 401. Bounce only,
  readly-faithful.

## Contract-mismatch / security check

None. No new auth surface, no credential handling beyond the csrf cache
(JS-readable cookie only, HttpOnly session untouched), DOMPurify still
wraps every markdown render (`markdown.ts` untouched), no `dangerously
SetInnerHTML` added outside the existing sanitized path, REST helper has no
auth header to leak, and the retired JWT keys exist only as boot-time
removal targets.

## Parent dispositions (2026-12-14, fix round `86a1d55`)

- **P2 #1** → FIXED (F1): distinct truthful notices — offline search states
  its cached-pages cap; online `limited` keeps the server-ceiling wording.
- **P3 #2 + #3** → FIXED together (F2): `start_index` advances by the
  REQUESTED page size (server index is pre-visibility — exact), Prev walks a
  per-page offset history, 0-row page = end.
- **P3 #4** → FIXED (F3): `TimeoutError`/`AbortError` DOMExceptions classify
  by name as outage (cached reads + offline pause, no session probe).
- **P3 #5** → FIXED (F4): `degraded` is per-fetch, in-memory only — never
  persisted; online degraded views render no strip; offline views render
  cached provenance blocks; never-cached provenance rows compute degraded
  in-memory offline so the strip never mislabels them "none".
- **P3 #6** → FIXED (F5): contract_violation rethrown on the scopes lane,
  surfaced visibly across list/detail/edit.
- **P3 #7** → NOT REPRODUCED: `DebugInspector.tsx:500/530` already guard
  `!= null` (reviewer's evidence was stale); null-balance regression test
  added for both tooltip paths. No code change, ISSUES.md untouched.
- **P3 #8** → FIXED (F6): banner copy distinguishes online / offline /
  queued-change states.
- **Watch-items** → noted, no action (pre-existing, self-healing).
- **Spec-review advisories**: A1 → FIXED (F8, sw-register unit tests
  ported); A2 → FIXED (F9, post-install deep-link E2E step + README
  cold-link limitation + workaround); A3 → FIXED (F10, auth-death wrap
  parity).

Post-fix verification: typecheck 0; web 235/235 (22 files); server 16/16;
E2E 34/34 ×2 consecutive green (deep-link step included).
