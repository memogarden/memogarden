# Readly v2 recon — current shipped state (read-only)

- **Date**: 2026-12-26
- **Readly repo HEAD**: `18511a0` (2026-12-13, merge feat/webapp-mode) — working tree clean
- **Sessions (terrarium) HEAD**: `90a62bc` (bubble_records; save-page `dc70412` in history)
- Scope: establish what already exists so readly-v2 planning doesn't re-plan shipped work.

---

## 1. Readly repo inventory (`~/memogarden/memogarden-readly`)

npm workspaces (`packages/*`), React 19 + Vite + TS, node >= 22. No top-level
`src/` — the app lives in `packages/web/src/`.

### Feature set TODAY

- **Feed sidebar + entry list + reader pane** (`packages/web/src/App.tsx`,
  `components/Sidebar.tsx`, `components/EntryList.tsx`, `components/Reader.tsx`).
- **Reader**: feed-provided HTML sanitized via DOMPurify then rendered inline
  (`dangerouslySetInnerHTML` + sanitize); text/plain entries render as `<pre>`.
  Sticky collapsing title header (IntersectionObserver sentinel), bottom-docked
  action bar, prev/next navigation, toggle-unread, Android/PWA back closes the
  reader. Article title is the ONLY path to the original (opens a new tab) —
  there is **no fetch-the-full-page / reader-mode conversion**: a
  partially-included feed article shows only what the feed gave.
- **Read state**: IndexedDB (`readly-offline` db) is authoritative, per device.
  Marks are local commits (replica + store, outbox row deleted inline) so they
  work with the platform down. Read flags inherit across the
  `"<feed xml_url>\n<entry_id>"` identity chain, so re-created facts stay read.
  Cross-device sync is deliberately paused until read state has a Core schema
  home. Store is append-only.
- **Sync**: probe-guarded top-up walk — `factProbe` (1-row query per fact type:
  total + newest uuid) detects change cheaply; only a moved probe walks pages
  newest-first under a persisted `realized_at` high-water mark. Idle pull =
  two 1-row queries, zero article bodies.
- **Auth**: platform BFF session (`POST /auth/session`, `mg_app_session`
  HttpOnly + `mg_app_csrf` double-submit via `X-MG-CSRF`); 401 ⇒ in-app login
  banner (`components/LoginPanel.tsx`), never a redirect.
- **PWA**: path-scoped service worker v4 (`packages/web/public/sw.js`) +
  `/apps/readly/` build base; precache; offline durability across reloads.
- **Packaging**: MemoGarden app manifest (`memogarden.app.yaml`, slug `readly`,
  `modes: [webapp]`, `store: false`) + `scripts/package-app.mjs` →
  `build/apps/readly`. This is the working reference for the app-package shape.
- **E2E**: `scripts/e2e-webapp.mjs` headless browser suite over a scratch
  platform harness (`scripts/e2e-scratch/`, real api app, ports 17400+18600).
  Unit suites in `packages/web/test/` (wire contracts, offline logic, SW).
- **Legacy server** (`packages/server`, `readly serve` on :7428): retained in
  repo but RETIRED in deployment — `readly.service` is `inactive` + `disabled`
  on this machine (cutover operator steps done; the README's "until cutover"
  framing and its Deploy checklist are stale docs, not stale deployment).

### What does NOT exist in readly

Dependencies are exactly `react`, `react-dom`, `@tanstack/react-query`,
`dompurify` (`packages/web/package.json`). Zero occurrences of `epub`, `pdf`,
`newsletter`, `readability`, annotation, or reader-mode logic anywhere in
`packages/*/src`. Known limits (README): mark-all-read covers loaded pages
only; publisher revision Notes ignored; no keyboard nav, no stars/saved, no push.

## 2. Recent work

Full history is 29 commits (2026-11-18 → 2026-12-13). **Nothing landed after
2026-12-13** — HEAD is the cutover-day webapp-mode merge itself.

Post-cutover commits: none. The cutover day itself shipped the whole
webapp-mode pilot: `18511a0` (merge), `941cae6` (review round: durable
interrupted walks, fresh flush, sibling data ping, scoped worker eviction),
`dfd0a7b` (E2E + README), `eef068a` (offline.ts header doc), `2e7b056` (SW v4
merge), `679fa05` (webapp mode client), `c68533a` (app packaging), `502dd4d`
(path-scoped SW), `aa06815` (app base constant).

Scroll fixes: `e4af5bc` "fix(reader): stop mobile scroll jam at the header
collapse boundary" (merge `9ef921f`) is dated **2026-12-11** — it predates the
cutover and is already in HEAD. Nothing scroll-related landed after 12-13.

## 3. Adjacent surfaces (existence + shape)

### PageView fact type — NOT a fact type; PageVisit (session diary) is LIVE

- `schemas/types/facts/` has **no** `pageview`/`page_visit` schema. The 16
  fact types are: action, actionresult, artifactdelta, document, email,
  entitydelta, entry, event, file, item, message, note, notification-event,
  subscription, systemevent, toolcall.
- **PageVisit facts exist and are live** — but as the browser-session diary:
  `schemas/sessions.yaml` ("planned streams: PageVisit facts (per-navigation,
  ALL sessions — C3) … BOTH IMPLEMENTED 2026-11-19 (provider `e29f438`; daemon
  visit capture `73f8a03`)"), enriched 2026-12-01 (in_page SPA transitions,
  dom_ready_ms, frame_hosts; actor reflects navigating actor). Failed
  navigations stay SessionEvent, never PageVisit.
- `schemas/relations.md` (mirrored in
  `memogarden-system/system/schemas/memogarden/relations.md`) **anticipates**
  `File → PageView` `originated_from` pairings — first live pairing 2026-12-17
  (muse.ai save-page bundle originated_from the session-history PageVisit of
  the share URL) — and `with_context` exists as a DORMANT kind (zero edges,
  no minter) sized for "file downloaded after PageViews inspired by an open
  email". So the relation vocabulary is pre-wired for link-tap provenance;
  the fact type itself is not.
- Note: the readly README + `memogarden.app.yaml` cite "spec §13.2" for
  URL-visits-as-facts; actual `plan/client_platform_specification_v0_1.md`
  §13.2 only rules that read state/app-local preferences without a Core schema
  home stay app-local — it never mentions URL-visit facts. The schema-home
  decision is still open.

### Newsletter detection — classification only, no ingestion

- `providers/gmail-importer`: no newsletter logic at all. It filters
  TRASH/SPAM, passes `gmail_labels` through as metadata, supports a `--label`
  ingestion filter (`gmail_importer/importer.py`, `ingest.py`). Nothing
  creates feeds from email.
- `triage-model/` (root): newsletters exist as a **classification class** —
  `ontology.py` ("Routine or disposable: spam, newsletters, shipping/delivery
  updates…"; "unclassified is a positive class: spam, notifications,
  newsletters…") and `rules_baseline.py` regexes (`r"newsletter"`,
  `r"weekly digest"`, `r"daily digest"`, from-addresses `newsletter@`,
  `news@`, `promo@`, `mailer@`, `updates@`…). This feeds triage scope recs,
  not ingestion.
- No Substack integration, no email→Entry digest pipeline, and no
  `newsletter@ngjunsiang.me` address anywhere.

### Note / Annotation schema

- `schemas/types/facts/note.schema.json`: Note = base Item type
  (`title` + `description`, both required, `additionalProperties: false`).
- **No Annotation fact type anywhere.** The only "annotation" hits in
  `schemas/` are unrelated: the sessions-importer File-metadata `annotations`
  key (pre-arm context object, whatsapp slice) and "x-immutable annotation"
  doc convention in `operator.schema.json`. The roadmap's "Annotation extends
  Note with book + char-position ref" is greenfield.
- Candidate substrate that DOES exist: **FragmentSpan** infra —
  `memogarden-artifact-handler` (markdown in → fragment spans out, §15.6
  validation persisted by the api bridge) and artilab
  (`packages/web/src/lib/markdown.ts`: `FragmentSpan { fragment_id, ord,
  content, block_hash, block_type, start_char, end_char, abs_start, abs_end }`;
  `artifacts.ts` `getArtifactSpans(uuid)` → `/api/v1/artifacts/<uuid>/spans`).
  Char-position refs already have a working precedent shape.

### epub / PDF in client surfaces

- **readly**: zero `epub|pdf` hits in `packages/*/src`.
- **artilab** (`memogarden-artilab/packages/web/src/`): pdf hits only —
  `artifacts.ts` `openPdf` (fetch artifact bytes → blob URL → native browser
  PDF viewer) wired into `components/ArtifactDetail.tsx` ("Open PDF" button +
  unavailable-error state + "extraction truncated (400k-char cap) — open the
  PDF" notice), plus Document-side fetch/download reuse in `lib/documents.ts`.
  Artilab also has the Documents tab (browse docling Documents). **No epub
  anywhere in the workspace** (only false-positive hits on the word
  "updated"). No PDF annotation tools, no column detection, no PDF→ebook
  conversion.
- **PDF→Document pipeline EXISTS server-side**: `memogarden-docling`
  (PDF → DoclingDocument JSON + markdown over unix socket) +
  `providers/docling-extractor` (`~/Documents` watch → Triage-scoped File
  facts + Document facts + Artifacts). `schemas/types/facts/document.schema.json`
  = the hash-bound record of a document-understanding engine's output
  (`format: 'docling_document'`, `pages` count), explicitly GENERATED, never
  hand-edited; Artifacts are CREATED works derived from the current Document.

### Terrarium capture (for the reader-view item)

- Save-page capture LANDED + INSTALLED 2026-12-17 (`dc70412` sessions /
  `bf5bffa` root; terrarium-sessions 0.1.0-35): ≡ menu / Ctrl+S modal / agent
  verb; modes `mhtml | html | html+assets`; File facts with
  `capture:'save_page'` metadata + resource `contained_by` edges. Captures are
  **Files, not Documents** (Document = docling engine output only).
- **No reader-mode feature in terrarium**: the only "reader" strings in
  `memogarden-sessions/memogarden_sessions/` are asyncio stream readers.
  Zero `readability` (the library/algorithm) anywhere in the workspace.

---

## 4. Verdict table

| Roadmap sub-item | Verdict | Evidence |
|---|---|---|
| Feeds → NEWSLETTERS (subscribe address / triage detect / Substack API / GMail digest) | **NOT STARTED** (detection-adjacent infra only) | gmail-importer has no newsletter logic (`providers/gmail-importer/gmail_importer/importer.py` — TRASH/SPAM + label filter only); triage-model classifies newsletters as a scope class (`triage-model/rules_baseline.py` L30/L35, `ontology.py` L6/L71); no Substack or email→feed code anywhere |
| Terrarium Reader view → capture as Documents; partial articles reader-converted; link taps as PageViews | **NOT STARTED** as a feature; strong adjacent infra | Reader-mode: zero (`grep readability` workspace-wide: none). Capture: terrarium save-page LANDED 2026-12-17 (`dc70412`/`bf5bffa`, `notes/terrarium-save-page-final-report.md`) but mints **File** facts, not Documents. PageVisit session-diary facts LIVE since 2026-11-19 (`schemas/sessions.yaml` C3); general PageView fact type absent from `schemas/types/facts/`; `schemas/relations.md` reserves File→PageView `originated_from` + dormant `with_context` |
| EBOOKS (reader UX, Annotation schema, frag-id, TOC, typography, gestures, multi-view) | **NOT STARTED** | Zero epub in workspace code; no Annotation fact type (`schemas/types/facts/note.schema.json` = bare title+description base); FragmentSpan infra exists (`memogarden-artifact-handler`, artilab `lib/markdown.ts` `FragmentSpan` with char offsets) as the nearest substrate |
| PDFS (convert to Document/eBook, annotation tools, column detection + zoom-to-column) | **PARTIAL** — conversion pipeline + viewing exist; annotations/column detection/ebook output do not | memogarden-docling PDF→DoclingDocument LANDED (`schemas/types/facts/document.schema.json`; AGENTS.md repo list); artilab `openPdf` blob-URL viewer + Documents tab (`memogarden-artilab/packages/web/src/components/ArtifactDetail.tsx` L233-244, `lib/documents.ts`); no annotation UI, no column handling, no PDF→epub |

## 5. Already exists — don't re-plan

- **Platform webapp mode end-to-end**: `/apps/readly/` serving, app-package
  manifest + packager, BFF session auth + CSRF, path-scoped SW v4. Readly is
  the working pilot; any v2 client work inherits this instead of re-deriving it.
- **IDB-authoritative per-device read state** with identity-chain inheritance
  and local-commit marks (offline-durable) — including the explicit ruling
  that cross-device sync waits for a Core schema home.
- **Probe-guarded top-up walk** (`factProbe` + `realized_at` high-water mark) —
  the cheap change-detection pattern any v2 feature reading more fact types
  should reuse rather than re-fetch.
- **Reader UX basics**: DOMPurify-sanitized rendering, collapsing sticky
  header, bottom action bar, prev/next, session back/forward, back-closes-
  reader, mobile scroll-jam fix (`e4af5bc`, already in HEAD).
- **terrarium save-page capture** (2026-12-17): three modes, agent verb,
  resource bundling, provenance metadata contract in `file.schema.json`.
- **PageVisit session-diary facts** + enrichment (in_page SPA transitions,
  actor attribution) — live since 2026-11-19.
- **Relation vocabulary pre-wiring**: `originated_from` File→PageView pairing
  demonstrated (muse.ai, 2026-12-17); dormant `with_context` kind already
  named for the in-between provenance case.
- **PDF→Document engine pipeline** (docling) + Document fact schema + artilab
  Document browse/PDF open.
- **FragmentSpan chunking** (artifact-handler + artilab spans API) — plausible
  substrate for the ebook frag-id/char-position requirement.
- **Newsletter-as-classification** in triage-model (regexes + ontology class).

## 6. Open questions

1. **Where is the retreat roadmap doc?** Not found in `~/memogarden`
   (greps for "more than just a feed reader", "readly v2", "retreat" in
   notes/plan all miss). It may live outside the workspace or be uncommitted —
   verdicts above are against the sub-items as quoted in the recon mission.
2. **PageView naming collision**: sessions already own `PageVisit` (session-
   diary, per-navigation). A general app-originated "PageView" fact needs a
   deliberate schema decision (same type with a source stamp vs. a new type)
   before link-tap capture is planned. The README's "spec §13.2" citation for
   URL-visits-as-facts does not match the actual spec §13.2 — the schema home
   is genuinely undecided.
3. **"Capture pages as Documents"**: today save-page produces Files; Document
   facts are reserved for document-understanding engine output (docling). If
   v2 wants captures as Documents, that's a schema-semantics change (or a
   docling pass over captures), not a flag flip.
4. **Deployment doc staleness**: README still says "until cutover" and keeps
   operator-cutover steps, but `readly.service` is inactive+disabled — worth a
   small README touch-up in any v2 slice; deployment itself is already
   platform-native.
5. **Newsletter address**: `newsletter@ngjunsiang.me` (roadmap idea) has no
   infrastructure behind it yet — mail routing (Cloudflare Email Workers per
   the idp/cf stack?) vs. Gmail ingestion via gmail-importer is an unmade
   decision.
