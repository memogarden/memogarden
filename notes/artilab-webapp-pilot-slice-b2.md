# Artilab webapp-mode pilot — Slice B2 report (/mg data plane + gated degradation)

Subagent report, persisted on arrival 2026-12-14. Branch `feat/webapp-mode`
(worktree `~/memogarden/.wt/artilab-webapp`, HEAD at start `a9f20e6`), one
commit: `d1e44c7` — `feat(web): /mg data plane + gated degradation
(webapp-mode pilot, slice B2)`; 24 files, +1506/−346. Local commit only
(artilab has no remote; not pushed). Inputs: pilot spec "Resolved platform
facts" 1–5 + "The decision gate" + "Slice B2"; survey §3/§8/§10(3,7,8);
B1's `api.ts` (`mg`/`api`/`ApiError`/`isGatedFailure` precedent) and
`session.ts`. Platform contracts re-verified by reading `memogarden-api`
main (`api/schemas/semantic.py` SearchRequest cap `le=100`; QueryRequest
count cap `le=100`; `handlers/core.py` handle_query / handle_search;
`handlers/soil.py` handle_query_facts — `superseded_by IS NULL` hard-coded;
`system/core/entity.py` query_with_filters ORDER BY created_at DESC).
memogarden-api: READ-ONLY throughout. No dev server, no traffic to
7428/8600/7400/7429; unit tests only (scratch E2E = Slice D).

## Per-file changes

### Data plane (decision-independent)

- `packages/web/src/lib/artifacts.ts` — header rewritten for the /mg data
  plane. `listArtifacts` → POST /mg `{op:'query', target_type:'entity',
  type:'Artifact', filters?:{doc_class}, start_index, count}` with
  `LIST_PAGE_SIZE = 20` (full rows carry `data.content`; the REST default
  of 50 would drag megabytes). Rows projected from FULL entity rows via
  `artifactRowFromEntity` (label, doc_class, confidence←classification,
  scopes, pages/seconds/truncated←extraction, content_type, content,
  created_at/updated_at). `ArtifactRow.content?: string` added — the
  offline body cache warms from list/search pages now.
  **Paging by ACTUAL rows** (`pageFromRows`): `next_offset = offset +
  rows.length`, `has_more = rows.length > 0 && (total === undefined ||
  next < total)` — visibility filtering shortens pages server-side while
  `total` stays, so an empty page IS the end and `total` is never trusted
  alone. Outward signature/return shape unchanged (components/offline
  wrappers changed minimally). `searchArtifacts` → POST /mg
  `{op:'search', query, target_type:'entity', coverage:'content', limit:
  SEARCH_LIMIT}` with `SEARCH_LIMIT = 100` **pinned AT the platform cap**
  (semantic.py `le=100`); REST `mode` param → `strategy` (whitelisted to
  the platform Literal fuzzy/auto/lexical/semantic/hybrid, else omitted →
  server default auto); echoed `strategy` returns as `page.mode` for the
  UI chip; **no offset, no total**; client-side doc_class post-filter;
  NEW `ArtifactPage.limited?: boolean` set when the RAW entity result
  count hits the limit. `getEntityData`/`buildEditPayload`/`editArtifact`/
  `createArtifact`/`fetchScopeRows`/`scopeMap`/`shortUuid`/`humanSize`
  unchanged (already /mg; nothing B1 left pending here).
- `packages/web/src/lib/documents.ts` — `listDocuments` → POST /mg
  `{op:'query', target_type:'fact', type:'Document', filters?:{'metadata.
  engine', 'metadata.derived_from'}, start_index, count}`; `DocumentRow`
  composed from `data` (label/format/content_type/pages/size/sha256) +
  `metadata` (engine/engine_version/derived_from/scopes — raw PLAIN
  uuids) with `live: true` always; the `live` request param stays in
  `ListDocumentsParams` as documented plumbing but NOTHING sends it
  (`superseded_by IS NULL` is hard-coded server-side — fact 1). Same
  actual-rows paging + `DOCUMENT_LIST_PAGE_SIZE = 20`.
- GATED families keep their REST call sites (details below).

### Gated degradation

- `packages/web/src/lib/api.ts` — NEW `isGatedFailure(e)`: true for an
  ApiError that is NOT a contract violation and NOT a 401 — the degrade
  filter the gated call sites share (dead sessions and TypeErrors belong
  to the session/offline lanes; a contract-violation 200 must surface,
  never soften into a degraded success — ISSUES.md #2).
- `artifacts.ts` gated sites: `getArtifactSpans` `// GATED(spans)` (kept;
  failure → markdown renders without the overlay — component already
  tolerates an errored spans query, now pinned with a retry:false-free
  path + test); `openPdf` `// GATED(artifact file)` (kept; failure
  message now "Source unavailable (HTTP n)"); `flagArtifact`
  `// GATED(flag)` (kept; failures propagate to the flag dialog's error
  line — tested); `getArtifact` `// GATED(projections)`: try REST
  projection → on gated failure fall back to `mg get` composition
  (`artifactDetailFromEntity` — content, tables via entity data,
  tags/notes, extraction/classification/source blocks) with
  `degraded: true` and the provenance blocks left `undefined` (UNKNOWN,
  not "none").
- `documents.ts` gated sites: `getDocument` `// GATED(projections)` —
  try REST → gated failure → `mg get` fact composition
  (`documentRowFromFact`; `live = !row.superseded_by` so op-get of a
  superseded fact stays truthful) with `chain: [] / derived_artifacts:
  [] / requests: [] / source_file: undefined` + `degraded: true`;
  `getDocumentPayload`/`downloadPayload` `// GATED(document payload)`
  (kept; download failure message "Payload unavailable (HTTP n)");
  `openSourceFile` `// GATED(document file)` (kept; same). `payloadTables`
  unchanged.
- `packages/web/src/lib/scopes.ts` — `fetchChain` `// GATED(chains)`
  rewritten: now uses `api()` + `isGatedFailure` — ANY gated non-OK
  (404 platform-reserved, 403, 5xx) resolves **null** (previously only
  404 → null, others threw); 401 and TypeError propagate (session/offline
  lanes). `cascadeChainScopes` / `chainChangingMembers` /
  normalization UNTOUCHED — when a chain IS resolvable the existing
  cascade (mg get → mg edit artifacts with docUuidMap pointer migration →
  mg amend facts) is preserved byte-exactly.
- `packages/web/src/components/EditPanel.tsx` — chain-unavailable
  fallback: `fetchChain` → null ⇒ `applyArtifactScope` directly + visible
  notice **"Chain unavailable — applied to this artifact only."** (new
  `scopeNotice` state, rendered `role="status"` with
  `data-testid="scope-notice"`; passed up via `onSaved(notice?)` so
  ArtifactDetail can keep it visible after the dialog closes). Resolvable
  chain + changing members ⇒ existing blast-radius confirm dialog + the
  full cascade, unchanged. Scope-WRITE failures still take the red error
  lane (a failing mg edit is an error, not a degrade — tested).
- `packages/web/src/components/ProvenanceStrip.tsx` — GATED(flag):
  `showFlag` now additionally requires `remediationAvailable =
  !props.degraded && Array.isArray(props.remediation)` — the control
  hides when remediation status is unavailable; `REMEDIATION_LADDER`,
  `escalationAvailable`, `nextRemediationStage` stay intact. NEW
  `degraded` prop: when the projection failed, the strip renders NOTHING
  (early return null) rather than fake "none (captured note)" rows —
  ArtifactDetail's degraded notice carries the explanation instead.
  Document link href now `hrefFor({name:'document'})` (APP_BASE-correct;
  same for all list/chain/derived links touched in this slice).

### Components

- `packages/web/src/components/ArtifactList.tsx` — `PAGE_SIZE = 20`;
  Pager Next uses `page.next_offset ?? offset + rows.length`, Prev
  clamps at 0; **the search route no longer pages** (queryFn drops
  offset/limit; the queryKey pins search offset at 0) and the Pager is
  not rendered for `searchQ`; when `pageData.limited` a truthful
  `data-testid="search-limited"` notice ("Results may be limited —
  refine the query.") replaces the old Next-driven path; search caption
  shows the result count + echoed strategy chip. List caption/pager
  markup unchanged (mobile CSS intact — pure class reuse, no style
  edits).
- `packages/web/src/components/DocumentList.tsx` — `PAGE_SIZE =
  DOCUMENT_LIST_PAGE_SIZE` (20); **live-filter control HIDDEN** with the
  `// GATED(documents live-filter)` comment (the `latest` / `⧗
  superseded` chip wording ruling stays in the row markup and in
  ChainRow for the day the platform grows the mode); live state/`LIVE_FILTERS`
  removed from the query key; total caption drops the live-only wording;
  pager on `next_offset`.
- `packages/web/src/components/ArtifactDetail.tsx` — NEW degraded notice
  (`data-testid="detail-degraded"`, role=status) when `query.data.degraded`;
  passes `degraded` into ProvenanceStrip; scope chip lookups normalize
  via `stripScopePrefix` (consistent with the list's chip-bug fix);
  Open PDF failure renders non-intrusively (`data-testid="pdf-unavailable"`,
  role=status, muted) instead of the red alert; EditPanel's notice flows
  through `onSaved(notice)` into a `scope-notice` line; spans query
  carries the `// GATED(spans)` comment.
- `packages/web/src/components/DocumentDetail.tsx` — NEW `fileError`
  state: "Open original file" (GATED document file) and "Download raw
  JSON" (GATED document payload) failures surface as a non-intrusive
  `data-testid="doc-file-unavailable"` line (previously `void`-ed
  unhandled rejections); payload query gets `retry: false` and its error
  renders as `data-testid="doc-payload-unavailable"` muted line (was red
  alert); NEW degraded notice (`data-testid="doc-degraded"`) when the
  projection fell back; chain/derived/requests sections simply stay out
  when the arrays are empty (existing conditional rendering — truthful
  emptiness, never fake data). Links → hrefFor.

### Offline layer

- `packages/web/src/lib/offline-artifacts.ts` — wrappers call the new
  fetchers unchanged in shape; `shouldServeCache` semantics preserved
  (TypeError OR 401 ⇒ cached page `cached:true`; contract violations ⇒
  visible error — now exercised on the LIST lane too, not just
  entity-data). NEW: when online rows carry content (they now do), the
  write-through is followed by a fire-and-forget `evictBodies()` so the
  LRU bounds the newly-warmed body cache. Offline page builders use the
  shared page-size constants (`LIST_PAGE_SIZE` / `SEARCH_LIMIT`),
  `next_offset` = actual rows, and `offlineSearchPage` sets `limited:
  sorted.length > rows.length` (truthful local ceiling). Cached-detail
  fallback passes a cached `degraded` marker through.
- `packages/web/src/lib/offline-db.ts` — `idbWriteThroughRows` now
  stamps `bodyCachedAt`/`bodyBytes` (+ preserves `lastOpenedAt`) when a
  row carries content, so list/search-warmed bodies are LRU-visible
  (schema unchanged — same store, same fields). `idbCacheDetailIfClean`
  is degrade-aware: a `degraded` fresh NEVER overwrites cached
  `sourceFact`/`document`/`remediation` with unknowns, fills missing
  content from the cached row, and records `degraded: true` on the row
  (CachedArtifact gains the optional marker) so offline fallback views
  say degraded truthfully. Merge/pending/atomicity logic untouched.
- `packages/web/src/lib/outbox.ts` — NOT touched (B1 owns its statuses;
  drain call sites ride the unchanged `createArtifact`/`buildEditPayload`/`mg`).

### Other

- `ISSUES.md` #2 status note updated: fixed for the /mg data plane
  (B1+B2); the seven GATED REST reads keep the permissive classification
  until the operator decision.
- `webapp-mode.guard.test.ts` — NOT modified (no banned literals
  introduced; 2/2 green as-is).

## GATED call-site inventory (final state, for the decision memo)

| # | Family | Call site (src) | Handling when unavailable |
|---|--------|-----------------|---------------------------|
| 1 | spans | `artifacts.ts` `getArtifactSpans` (GET /api/v1/artifacts/<uuid>/spans); consumed by `ArtifactDetail.tsx` spansQuery | `spans` stays `[]` → markdown renders without the overlay; no crash (tested) |
| 2 | artifact file | `artifacts.ts` `openPdf` (GET /api/v1/artifacts/<uuid>/file); consumed by `ArtifactDetail.tsx` "Open PDF" | non-intrusive "Source unavailable (HTTP n)" line (`pdf-unavailable`); no crash, no fake success |
| 3 | flag | `artifacts.ts` `flagArtifact` (POST /api/v1/artifacts/<uuid>/flag); consumed by `ProvenanceStrip.tsx` | control HIDDEN when remediation status unavailable (`degraded` or remediation not an array); a failed POST surfaces in the flag dialog's error line |
| 4 | projections (artifact) | `artifacts.ts` `getArtifact` (GET /api/v1/artifacts/<uuid>) | degrade to `/mg get` composition + `degraded:true`; ArtifactDetail shows `detail-degraded` notice; ProvenanceStrip renders nothing |
| 5 | projections (document) | `documents.ts` `getDocument` (GET /api/v1/documents/<uuid>) | degrade to `/mg get` composition; DocumentDetail shows `doc-degraded`; chain/derived/requests sections stay out; Open-original-file button hides |
| 6 | document payload | `documents.ts` `getDocumentPayload` + `downloadPayload` (GET /api/v1/documents/<uuid>/payload); consumed by `DocumentDetail.tsx` | tables view shows `doc-payload-unavailable` muted line; download shows `doc-file-unavailable` line |
| 7 | document file | `documents.ts` `openSourceFile` (GET /api/v1/documents/<uuid>/file); consumed by `DocumentDetail.tsx` | same non-intrusive `doc-file-unavailable` line |
| 8 | chains | `scopes.ts` `fetchChain` (GET /api/v1/chains/<uuid>); consumed by `EditPanel.tsx` | null ⇒ single-artifact scope apply + visible "Chain unavailable — applied to this artifact only." notice; cascade preserved when resolvable |
| 9 | documents live-filter | `DocumentList.tsx` (control) | control HIDDEN with `// GATED(documents live-filter)`; `latest`/`⧗ superseded` chip wording kept in markup for the day it returns |

Comment pattern used everywhere:
`// GATED(<family>): <what> — operator decision memo pending
(notes/artilab-webapp-pilot-decision-memo.md)`.

## Verification evidence (all at HEAD `d1e44c7`)

- `npm run typecheck` (repo root, both workspaces): **0 errors**.
- Web suite (vitest from `packages/web`, jsdom): **21 files, 212/212
  passed**, 0 unhandled errors. Incoming was 191/191 → **+21 net**
  (artifact-list 3→8, documents 7→12, artifact-detail 1→3,
  document-detail 4→5, edit-panel 3→5, scopes 7→11, offline-reads
  17→20; artifact-view/debug-inspector/app/offline-app updated in place,
  counts preserved or shifted by ±1–2 within the same coverage).
- Server suite: **2 files, 16/16 passed** (untouched, sanity only).
- Envelope rule (ISSUES.md #2) pinned in tests: a wrong-envelope /mg 200
  fails as `contract_violation` on the list lane
  (`artifact-list.test.tsx`), the degrade lane (`documents.test.ts`), and
  the offline lane (`offline-reads.test.ts`).
- Fences respected: worktree-only edits; primary checkout untouched (no
  builds); memogarden-api read-only; no dev server; no requests to
  7428/8600/7400/7429; no push.

## Decisions / deviations / notes for the parent review

1. **Search limit pinned AT the cap (100), not below** — the spec said
   "pin at or below" the platform cap; `SearchRequest` `le=100` verified
   in `api/schemas/semantic.py:493-498`. 100 is the ceiling of the one
   entity-plane call there is.
2. **`isGatedFailure` in api.ts** — the degrade filter is shared by
   artifacts/documents/scopes, so it lives next to `isSessionDeadError`/
   `isCsrfError`. Contract-violation and 401 never degrade (spec
   fences); TypeErrors propagate untouched (offline wrappers own them).
3. **Degraded detail NEVER fabricates blocks**: `/mg get` composition
   sets the provenance blocks to `undefined` (UNKNOWN) and the strip
   renders nothing; the view carries the explanation. The offline DB
   additionally preserves previously-CACHED blocks through a degraded
   write-through (never overwrite known with unknown), but the degraded
   VIEW does not serve them — conservative truthfulness (stale-provenance
   risk). Flagged in case the operator prefers cached-blocks-plus-notice.
4. **fetchChain semantics changed**: gated non-OK now resolves null
   (was: throw). Rationale: on the platform the reserved 404 is
   indistinguishable from "no chain", and both must land in the same
   single-artifact + notice path; throwing only survives for the
   session/offline lanes. The old "captured note applies silently"
   behavior is superseded per the spec's explicit rule (404 ⇒ notice).
5. **401-on-gated-reads raise session-dead then propagate** — the offline
   wrappers serve cached pages for artifact reads (B1 semantics); the
   documents detail (no offline wrapper) shows its error line. Consistent
   with the pre-B2 split.
6. **List pages warm the body cache** (spec-mandated `content` on rows):
   `idbWriteThroughRows` stamps LRU bookkeeping for content-bearing rows
   and the wrappers fire `evictBodies()`. Body-cache population now
   includes browsed pages, bounded by MAX_BODIES/MAX_BODY_BYTES as
   before. IDB schema unchanged.
7. **Search `mode` param**: the old client never actually sent `mode`
   (it only echoed the response's); the type keeps `mode?` mapped to
   `strategy` per the spec, whitelisted to the platform's Literal set.
8. **Test cleanups riding the rewrite**: dead `localStorage
   'access_token'` setup lines dropped from the test files B2 touched
   (edit-panel, artifact-view, debug-inspector) — the B1 report deferred
   exactly this to B2. app/api guard tests keep their sanctioned uses.
9. **Prev pager** steps by PAGE_SIZE (20), not by previous-page actual
   rows — a short page's Prev can land mid-page; the Next button remains
   the truthful forward path. Noted as a known cosmetic approximation of
   the actual-rows paging rule.
10. **Not done here (by spec)**: server package untouched; no
    outbox.ts changes; no E2E/scratch work (Slice D); report not
    git-committed.

## Open questions for the decision memo

- Preferred final shape for the projections family (a/b options from the
  survey §9) — the client degrade above is the holding pattern only.
- Whether documents need a superseded view at all post-decision (the
  control is hidden; wording preserved in markup).
- Whether `mg explore` could express chains (survey's unverified item) —
  unchanged by this slice; fetchChain still targets REST.
