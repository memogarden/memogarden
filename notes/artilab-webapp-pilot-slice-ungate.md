# Artilab webapp-mode pilot — un-GATE slice report (RESTORED lanes)

Subagent report, persisted on arrival 2026-12-14. Worktree
`~/memogarden/.wt/artilab-ungate`, branch `fix/ungate-restored-lanes`
(based on artilab master `0621118`), one commit: **`8e40440`** —
`docs(web)+test: un-GATE — RESTORED-lane documentation, failure-path test
semantics, E2E positive-path flip (ruling 2026-12-14)`; 21 files,
+424/−223. Zero functional changes: every REST call site, the failure
handling around it, and the degradation tests are byte-identical in
behavior. memogarden-api READ-ONLY throughout (the harness only reads its
venv + code; main `ac67add` confirmed carrying `SERVED_API_PREFIXES`).
No git-commit of this report. Scratch ports 17400/18600 only; pid-file
kills + separate verifies by the harness; prod ports probed only (up at
start AND end of every run).

## Per-scope-item changes

### 1. GATED comments → RESTORED comments (9 call sites + headers)

Every `// GATED(<family>): … operator decision memo pending` comment is now
`// RESTORED(<family>):` stating: served on the platform surface via the
transitional cookie lane (ruling 2026-12-14, operator AUQ; memogarden-api#110
tracks the /mg verb end-state; this lane retires when #110 lands) — plus the
permanent-hygiene note. Failure-handling code untouched everywhere.

- `packages/web/src/lib/artifacts.ts` — module header + 4 sites: spans
  (`getArtifactSpans`), flag (`flagArtifact`), projections (`getArtifact`
  try/catch), artifact file (`openPdf`); `DetailResponse.degraded` docstring
  reworded.
- `packages/web/src/lib/documents.ts` — module header (now also records the
  documents-list decision of record) + 3 sites: projections (`getDocument`),
  document payload (`getDocumentPayload`/`downloadPayload`), document file
  (`openSourceFile`); `ListDocumentsParams.live` and `SourceFile` comments
  updated.
- `packages/web/src/lib/scopes.ts` — chains (`fetchChain`): comment + the
  docstring now describe failure semantics (any non-OK — including the api's
  genuine no-chain 404 — resolves null); cascade flow untouched.
- `packages/web/src/lib/api.ts` — `api()` helper docstring (RESTORED
  families, transitional lane, do-not-add-new-users kept) and
  `isGatedFailure` docstring (failure semantics; identifier NAME kept —
  a rename would ripple through offline wrappers + tests for zero
  behavioral gain; flagged here for the parent's review).
- Components: `ArtifactDetail.tsx` (spans query, degraded notice, Open PDF),
  `DocumentDetail.tsx` (file, payload, degraded notice), `DocumentList.tsx`
  (live-filter → DECISION OF RECORD comment), `EditPanel.tsx` (chains
  fallback), `ProvenanceStrip.tsx` (flag visibility, degraded-null).
- `packages/web/test/api.test.ts` header wording.

### Truthfulness sweep (user-visible copy)

The two degraded-notice strings no longer claim a pending operator decision:

- ArtifactDetail `detail-degraded`: "Provenance unavailable — showing the
  artifact record only (the source, document, and remediation reads failed)."
- DocumentDetail `doc-degraded`: "Chain and derived-artifact context
  unavailable — showing the document record only (the projection read failed)."

### 2. Reserved-404-pinning tests → failure-path semantics

All 404 stubs and their assertions stay (real failure paths); only the
wording that stated the platform RESERVES /api as fact changed:

- `artifact-detail.test.tsx`: projections-degrade comment; spans test renamed
  "…when the spans route fails".
- `document-detail.test.tsx`: projections-degrade comment; "payload lane
  gated too" → "the payload lane fails too in this scenario"; source-file
  button comment.
- `edit-panel.test.tsx`: chains comment → RESTORED failure path (no-chain
  404 / outage / lane retirement all land on the same path).
- `scopes.test.ts`: describe → "fetchChain (RESTORED chains failure paths)";
  "404 (platform reserved / no chain)" → "404 (no chain / failure)"; 403/5xx
  test name mentions outage/lane retirement.
- `documents.test.ts`: header, describe names (REST projections / RESTORED
  document lanes / RESTORED flag lane), ISSUES-#2 pointer ("until the /mg
  verb extensions retire the lane").
- `offline-reads.test.ts`: "gated-404" → "fails (404 stubbed)".

### 3. E2E positive-path flip (`scripts/e2e-webapp.mjs`) — 34 → 37 steps

Pinned shapes (read from memogarden-api main, never guessed):

- Step 10 FLIPPED: artifact detail renders the FULL REST projection —
  provenance strip present (truthful "none (captured note)" rows for the
  source-less seed), `detail-degraded` ABSENT.
- Step 10a NEW: spans lane serves — 200 with the §15.5 contract shape
  (`status` ∈ ok/pending/none + spans array + artifact_uuid/content_version),
  no span-count guess. OBSERVED on this machine: `status:"ok", 2 spans` —
  the socket-activated artifact-handler shares the user runtime dir with the
  scratch instance, so the seed IS chunked (the spec's "no span rows in the
  scratch db" premise was false; run 1 caught it — assertion rewritten to
  the contract shape per "assert the true shape, never guess").
- Step 10b FLIPPED (Open PDF): page-fetch pins the STORE-layer 404 —
  `{"error":{"type":"ResourceNotFound","message":"Artifact has no source
  fact"}}` — explicitly NOT the router's reserved
  `{type:"NotFound",message:"unreserved top-level path"}`; then clicks Open
  PDF (BY TEXT — see selector note) and asserts the permanent soft
  "Source unavailable" line still renders (seed has no source bytes).
- Step 10c NEW (flag lane): the seeded note is a captured note, so the api's
  own validation answers BEFORE any mint — POST with session cookie +
  `X-MG-CSRF` (read from GET /auth/session) → 400 ValidationError
  "captured notes are not flaggable"; nothing minted. UI: the flag control
  is asserted correctly HIDDEN (`.prov-flag-row` absent — rule-based, not
  gate-based). DEVIATION from the task's "flag control VISIBLE" expectation,
  recorded per the seam rules: visibility requires `sourceFact` AND
  `document.engine` on the ladder (`ProvenanceStrip` showFlag); the seed
  carries neither, so a visibility assertion would have asserted a falsehood.
  Making the flag visible would have required a seed change (functional) —
  out of scope. The dialog-open/cancel assertion the task asked for is
  covered by the existing ProvenanceStrip unit tests (dialog markup is
  decision-independent).
- Step 10d NEW: chains lane serves — GET /api/v1/chains/<uuid> with the
  session cookie → the api's genuine no-chain 404
  `ResourceNotFound "Artifact has no source-file link — nothing to resolve"`
  (pinned from `api/v1/chains.py`), never the router shape.
- Deep-link step FLIPPED: `detail-degraded` asserted ABSENT + strip present
  (was: degraded wait).
- Step 14 (scope edit) retitled "no chain to resolve → direct apply +
  notice" — assertions unchanged (the notice text is the landed component's).
- Documents live-only UNCHANGED (step 11): the list still renders live rows
  from /mg; the live-filter control stays hidden — comment now records the
  decision of record (wording below).
- CSRF negative, legacy-worker eviction, offline durability, rotation steps:
  UNCHANGED (still true post-A).
- Selector trap found in run 2: with the strip restored, its ALWAYS-IN-DOM
  hidden flag dialog contributes extra `.actions .btn.primary` matches
  ("Mint request" sorts first, invisible → click timeout). Fixed: Open PDF
  clicked by text; the flag-hidden check scoped to `.prov-flag-row`.

### 4. README + manifest

- README "GATED route families — operator decision pending" section →
  "RESTORED lanes — the transitional cookie lane (ruling 2026-12-14)": the
  how-it-serves-now table (families 1–8 RESTORED; family 9 documents list =
  EXCEPTION, decision of record), the #110 end-state + retirement note, and
  the failure-hygiene paragraph. Architecture diagram line, Client-surface
  `api()` row, E2E description, and Known limits updated to match.
- `memogarden.app.yaml`: `version: 1.0.0` → **1.1.0**.

### 5. ISSUES.md #2

Appended the mandated status line (historical body kept):
"**RESOLVED 2026-12-14**: the /mg lane fix (envelope validation, slice B1)
plus the restored REST lanes (ruling 2026-12-14) remove the drift class this
issue described; envelope validation stays permanent."

### Riding along (truthfulness)

`docs/manual-review.md` step 1 said the app's Open PDF button "is GATED
pending the operator decision" — stale the moment the ruling landed same
day; updated to the RESTORED state (in-app Open PDF returns once the
restored build deploys; the Soil `content_path` fallback stays as an
always-valid machine-side lane).

## Restored-lanes inventory (what serves each family now)

| # | Family | Serves via | End-state |
|---|--------|------------|-----------|
| 1 | spans `/artifacts/<u>/spans` | transitional cookie lane (GET) | #110 verbs absorb; lane retires then |
| 2 | artifact file `/artifacts/<u>/file` | transitional cookie lane (store bytes) | binaries → future /operator re-homing |
| 3 | flag `/artifacts/<u>/flag` | transitional cookie lane (POST + CSRF) | #110 verbs absorb |
| 4 | projections `/artifacts/<u>` | transitional cookie lane (GET) | #110 verbs absorb |
| 5 | projections `/documents/<u>` | transitional cookie lane (GET) | #110 verbs absorb |
| 6 | document payload `/documents/<u>/payload` | transitional cookie lane (store bytes) | binaries → future /operator re-homing |
| 7 | document file `/documents/<u>/file` | transitional cookie lane (store bytes) | binaries → future /operator re-homing |
| 8 | chains `/chains/<u>` | transitional cookie lane (GET) | #110 verbs absorb |
| 9 | documents list | STAYS ON /mg, live-only — DECISION OF RECORD (below) | superseded view waits for the #110 verb mode |

## The documents-list decision-of-record wording (verbatim, as recorded)

README (and mirrored in `documents.ts` header / `DocumentList.tsx` comment /
E2E step 11 comment): **"EXCEPTION — decision of record: stays on `/mg`,
LIVE-ONLY. The fact query is `superseded_by IS NULL` by construction; the
live-filter control stays hidden and superseded document views remain
unavailable in-app until the `/mg` verb extensions grow the mode."**

## Verification evidence (all at HEAD `8e40440`)

- `npm run typecheck` (both workspaces): **exit 0, 0 errors**.
- Web suite (vitest from `packages/web`, jsdom): **22 files, 235/235
  passed** — identical counts to incoming (235/22), as expected for a
  wording-only flip.
- Server suite: **16/16 passed** (untouched, sanity).
- `npm run build` (web): green; dist anchors still `/apps/artilab/`
  (`"/apps/artilab/"` literal in the bundle; `base: APP_BASE` in
  vite.config) — build-anchors test green within the suite.
- E2E (37 steps each, run from the worktree root):
  - Run 1: 16/17 — FAILED at my spans step (asserted the guessed
    `status:"none"`; the machine's artifact-handler chunks the seed →
    `status:"ok"`). Assertion rewritten to the contract shape. Scratch root
    kept by the harness, wiped by run 2's step 1.
  - Run 2: 17/18 — FAILED at the Open PDF click (the restored strip's hidden
    in-DOM flag dialog makes `.actions .btn.primary` ambiguous). Selectors
    fixed.
  - Run 3: **37/37 GREEN** — scratch root removed, prod health up start+end.
  - Run 4: **37/37 GREEN** — two consecutive greens on the final code;
    scratch root removed, prod health up start+end.
  - New-step detail (both green runs): spans → `200 status "ok", 2 spans`;
    Open PDF → `ResourceNotFound "Artifact has no source fact"` + soft line;
    flag → `400 ValidationError "captured notes are not flaggable"`, nothing
    minted, control hidden; chains → `ResourceNotFound "Artifact has no
    source-file link — nothing to resolve"`; deep link renders the full
    projection.

## Deviations / notes for the parent review

1. **Flag visibility (task item 3)** — the task expected the flag control
   VISIBLE on a statement-class seed with dialog open/cancel asserted. That
   expectation is impossible without functional changes: `showFlag` requires
   a source fact AND a ladder document engine, and the seed carries neither
   (captured-note shape). Implemented the truthful positive probe instead
   (lane-serves validation 400, no mint; control hidden for captured notes —
   the api enforces the same rule) and kept dialog coverage in the unit
   tests. Recorded above; ratify-by-diff.
2. **Spans premise** — "no span rows in the scratch db" was false on this
   machine (socket-activated artifact-handler shares the runtime dir, so
   seeded artifacts get chunked → `status:"ok"`). Asserted the contract
   shape (200 + status enum + array) so the step is truthful on any machine;
   observed values reported above.
3. **`isGatedFailure` identifier kept** (comment-only change) — renaming is
   cosmetic and would widen the diff; the docstring now carries the failure
   semantics.
4. `docs/manual-review.md` updated (not in the enumerated scope list, but it
   carried the stale GATED claim about the Open PDF button the day the
   ruling landed).
