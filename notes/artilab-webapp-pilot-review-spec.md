# Artilab webapp-mode pilot — spec-alignment review (2026-12-14, read-only subagent)

Verdict: **ALIGNED WITH ADVISORIES** — branch `feat/webapp-mode` @ `f2df263`
(worktree `~/memogarden/.wt/artilab-webapp`, diff base artilab master
`b95db9e`) vs client-platform spec §4.1/§4.2/§11.1–§11.4/§13.1/§13.2 and the
pinned pilot spec's fences + decision gate. Zero blockers. Web unit suite
independently re-run at HEAD: **21 files / 212 tests passed**; E2E logs on
disk (`/tmp/artilab-e2e-run{1,2}.log`) confirm **33/33 steps, two consecutive
green runs**, prod health up at start and end of both.

## Per-claim

1. **Manifest §4.1/§4.2 — ALIGNED.** `memogarden.app.yaml` (repo root): all
   required fields present (slug/name/version/modes/grants.request/entry);
   slug `artilab` matches the §4.2 pattern (`^[a-z][a-z0-9]*(-[a-z0-9]+)*$`,
   7 chars, starts with a letter) and is absent from the §4.2 reserved
   platform-path list; `modes: [webapp]`; `store: false`; `entry.webapp:
   dist/`. Capability coverage proven by fetch-target census of `src/`:
   live lanes are exactly POST `/mg` (api.ts:148 via MG_PATH api.ts:55) +
   `/auth/session` GET/POST (api.ts:223, session.ts:95) → `[mg_api]`
   correct; zero `x-api-key`/`EventSource`/`text/event-stream`/`/mg/drain`
   matches in src/ (grep exit 1). The only other fetch targets are the
   seven GATED REST call sites (see 4) — deliberately retained, always-404
   on the platform, not a new capability lane. `store: false` consistent:
   no drain code, no local JSON store — IDB remains a cache (schema
   untouched, no `createObjectStore`/version diff b95db9e..f2df263).
2. **SW discipline §11.2 — ALIGNED.** Registration path-scoped:
   base.ts:13-18 (`APP_BASE '/apps/artilab/'`, `SW_URL=${APP_BASE}sw.js`,
   `SW_SCOPE=APP_BASE`) + sw-register.ts:99 — never above the prefix;
   PROD-only via main.tsx:35-39. sw.js v4: `BASE='/apps/artilab/'`,
   `VERSION='v4'` (sw.js:65-66); PASS_EXACT = the app-prefixed precache
   manifest + PASS_PREFIX `['/mg','/auth']` as drift insurance (sw.js:75-76)
   — no `/api`, `/health`, `/cdn-cgi`; Access artifacts absent file-wide
   (kid `1dd97ff0`, ACCESS_LOGIN, loginRedirect, isAuthRedirect, opaque-302,
   ngjunsiang — only retirement-prose comments remain, and
   webapp-mode.guard.test.ts:18-27 bans the literals across src/ while
   sw-offline.test.ts:77,86 does the same for sw.js). Legacy eviction is
   scriptURL-gated (sw-register.ts:45-57: exactly `<origin>/sw.js` or
   under-prefix scripts; foreign scripts and script-less registrations
   never eligible) + scope gate (isBroaderScope:26-37); exercised in the
   E2E (steps: root worker installed from the rehearsal `/sw.js`, evicted,
   single `/apps/artilab/` registration remains — e2e-webapp.mjs:419-452).
   Plain-cache + re-auth posture: navigation race 300ms with non-OK never
   winning (sw.js:183-201), guarded cachePut choke point (sw.js:167-177),
   re-auth owned by the app layer. One-origin hygiene: activate deletes
   only `artilab-*` caches (sw.js:126-139, legacy v3 pair included); every
   `caches.match` names its cache (sw.js:184,217,230). Hosting contract
   asserted in the E2E (no-cache on html/sw/precache, Service-Worker-Allowed
   `/apps/artilab/`, 308 canonical redirect, unknown-slug 404).
3. **Auth/probe/CSRF §11.4 — ALIGNED.** Probe semantics exact
   (session.ts:92-105): 401 ⇒ dead; TypeError ⇒ outage (no verdict); 200 /
   403 / 5xx / opaque-redirect ⇒ not a verdict; shared in-flight probe
   (session.ts:85,93). Login panel non-blocking: the app view always
   renders; a `session-expired` banner hosts `<LoginPanel/>` (App.tsx:193-204,
   217); no auto-redirect anywhere, never navigates (main.tsx:13-16, App.tsx).
   X-MG-CSRF double-submit (api.ts:141-144 from the `mg_app_csrf` cookie,
   session.ts:43,58-73) + refresh-and-retry-once on 403 `csrf_failed`
   (api.ts:207-220). The csrf token cache is the ONLY session state in JS
   (session.ts:53); localStorage census: api.ts:70 (retired-key purge — the
   sanctioned exception, guard test pins it surgical), theme.ts +
   settings.ts (app-local preferences, §13.2-sanctioned), index.html
   pre-paint theme — zero session state. Cookie rule untouched: HttpOnly
   session never touches JS (session.ts:41-42), only `mg_app_csrf` read.
   login() is `raiseOn401:false` (api.ts:242) — 401 = bad creds, panel
   maps it in-form (LoginPanel.tsx:32-36). Outbox: 401 and surviving
   csrf_failed both PAUSE as `session-expired`, queue kept verbatim,
   never quarantined (outbox.ts:284-303,351-367); `resumeAfterLogin`
   re-drains (outbox.ts:422).
4. **Decision gate fidelity — ALIGNED.** All seven gated families carry
   `// GATED(<family>)` comments at their call sites naming the decision
   memo: spans (artifacts.ts:35, ArtifactDetail.tsx:66), artifact file
   (artifacts.ts:344, ArtifactDetail.tsx:222), flag (artifacts.ts:133,
   ProvenanceStrip.tsx:53), projections (artifacts.ts:324, documents.ts:219,
   + component markers), document payload (documents.ts:240,
   DocumentDetail.tsx:188), document file (documents.ts:265,
   DocumentDetail.tsx:172), chains (scopes.ts:52, EditPanel.tsx:126) —
   plus the hidden documents live-filter control (DocumentList.tsx:87).
   Every `/api/v1` reference in src/ is one of these sites; nothing new
   invented. No api-side workarounds: `git status` in memogarden-api /
   -system shows only pre-existing untracked operator files
   (`.python-version`, `start-dev.sh`); the 404-on-`/api` reality is
   honestly degraded, not routed around. Truthful degradation:
   `isGatedFailure` excludes 401 and contract-violations (api.ts:118-120);
   degraded details compose from `mg get` with provenance blocks UNKNOWN
   (`undefined`, rendered as nothing/notice — artifacts.ts:322-342,
   documents.ts:217-238, ProvenanceStrip renders null when degraded), never
   fake "none" rows; cached provenance is never served as fresh (B2 report
   decision 3, verified in offline-db.ts degrade-aware write-through).
   Decision-independent re-platforming complete: list → `mg query`
   type Artifact, LIST_PAGE_SIZE 20, start_index paging, actual-rows paging
   (artifacts.ts:48,247-258,263-276); search → `mg search`
   entity/content, SEARCH_LIMIT=100 pinned at the platform cap, strategy
   whitelisted + echoed, client-side doc_class post-filter, truthful
   `limited` notice replacing Next (artifacts.ts:54,286-318;
   ArtifactList.tsx:181-184); documents → `mg query` facts type Document
   live-only with dotted `metadata.*` filters, live control hidden
   (documents.ts:139,187-215; DocumentList.tsx:87-95); `/auth/login` →
   `/auth/session` BFF (api.ts:241-243). Envelope contract (ISSUES.md #2)
   enforced on the /mg lane (api.ts:183-190), status note updated
   (ISSUES.md #2).
5. **Deep links / no SPA fallback — ALIGNED (see A2 for the cold-load
   edge).** All six client routes APP_BASE-anchored in hrefFor and parsed
   by prefix-stripping parsePath (paths.ts:18-58); Topbar's brand link
   routed through hrefFor; no root-absolute route literals in src/
   (paths.test.ts:64-85 asserts anchored + never-root-absolute). Manifest
   shortcut `/apps/artilab/search` + share_target `/apps/artilab/capture`
   with title/text params (manifest.webmanifest:20-33); index.html anchors
   hand-pinned and guarded (index.html:27-28, build-anchors.test.ts:28-46);
   start_url/scope/id anchored (manifest:5-7). Deep-link serving rides the
   SW navigation race (a 404ing network answer loses to the cached shell,
   sw.js:187-199) — the E2E verifies the offline shell reload through that
   path, though no step opens a deep link cold (A2).
6. **§13.2 — ALIGNED.** artilab artifacts are Core-side: no import /
   migration code exists anywhere in the diff (grep: only the manifest's
   "nothing migrates" comment); outbox/IDB remain app-local with unchanged
   schema; B2's body-cache LRU bookkeeping adds row fields, not stores.
7. **Scope fence — ALIGNED.** 63 changed files (b95db9e..f2df263) all
   in-repo (packages/web, scripts, root manifest/README/ISSUES/.gitignore/
   package.json); memogarden-api/-system/-utils unmodified (untracked
   operator files only; the `memogarden-utils/memogarden-utils` untracked
   dir predates the pilot — mtime 2026-11-19); primary artilab checkout
   clean at b95db9e (build fence respected); no remote exists
   (`git remote -v` empty) — commits local, nothing pushed; 6 commits,
   one-per-slice discipline visible in history.
8. **Packaging — ALIGNED.** `scripts/package-app.mjs` guards verified in
   the script: wrong-repo-dir refusal (package-app.mjs:51), missing
   sw.js/manifest/precache (:55), root-anchored index.html (:65), non-JSON
   or off-base precache URLs (:71-81), slug mismatch (:84-85); slice-c
   report verified the staged layout `<out>/artilab/{memogarden.app.yaml,
   dist/}` with byte-identical manifest copy + diff -r dist equality and
   fired the negative guards on /tmp scratch copies. Root
   `package:app` script chains web build + packager.
9. **Zero app-scoped credentials — ALIGNED.** No x-api-key/api_key/Bearer/
   Authorization anywhere in web src (grep + guard test webapp-mode.guard
   .test.ts:18-27); the browser holds only the operator BFF session cookie
   + the JS-readable csrf half.

## Advisories

- **A1** (test-coverage gap vs the readly precedent): artilab has NO unit
  test for `sw-register.ts` — readly ships `test/sw-register.test.ts`
  covering `isOurWorkerScript`/`unregisterBroaderWorkers`, including the
  negative cases (a foreign platform-level root worker is never evicted;
  script-less registrations skipped). Artilab's coverage for the eviction
  gate is E2E-positive-only (own legacy root worker evicted); the
  foreign-worker-survival rule is asserted nowhere in this repo (the
  `/legacy-sw.js` rehearsal route exists in api_scratch.py:9-19 precisely
  for it, but no E2E step registers from it). The logic is a verbatim
  readly copy, so risk is low — but the guard is the one piece protecting
  sibling apps' workers at cutover; port the readly test file (adapting
  only the header) as a cheap follow-up before the operator cutover.
- **A2** (cold deep-link load, pre-SW-install): the platform serves
  `entry.webapp` verbatim with no SPA fallback (memogarden-api
  `api/apps.py:320-351` — `send_from_directory` + NotFound 404 for missing
  files), so the very first visit to `/apps/artilab/a/<uuid>` or the
  manifest shortcut `/apps/artilab/search` on a profile with no installed
  worker gets the platform 404 JSON; the SW navigation race (cached shell
  wins over a non-OK answer) covers deep links only after the worker is
  installed by a first shell load. Consequences: share_target/shortcut
  need one prior visit per profile, and the 09:00 manual-review procedure
  URL update (cutover checklist) should note the automation's browser
  profile must have loaded the shell once post-cutover. The E2E has no
  direct deep-link navigation step (all reloads run on list/documents
  routes); a one-line `page.goto(APP_URL + 'a/<seed uuid>')` step would
  pin the installed-worker deep-link path.
- **A3** (minor asymmetry): `openPdf` wraps its fetch in
  `watchForAuthDeath` (artifacts.ts:352-357) but `downloadPayload` /
  `openSourceFile` (documents.ts:252-277) do not — a network-level death
  on those two gated lanes won't trigger the session-dead probe. Harmless
  today (both lanes 404 on the platform and the component surfaces every
  rejection via `doc-file-unavailable`), worth normalizing whenever the
  operator decision lands on the file lanes.

Per-claim review of the five slice reports found their claims accurate
against the code, including the flagged deviations (file-name sw-offline
vs sw.test; guard-test removal exemption pinned surgical; PAGE_SIZE shrink
to 20; search pinned AT cap 100; fetchChain null-on-gated-failure with
visible single-artifact notice). Nothing in the reports overstates the
landed state.
