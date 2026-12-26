<!-- SYNC RULE (operator directive 2026-12-26): the operator READS the HTML twin
(v2-queue.html). Every change to this file must land together with its HTML
counterpart in ONE commit — never update one without the other. -->
# App-upgrade roadmap → v2 queue (THREAD 3, 2026-12-26)

Source: retreat page-11 roadmap = Artifact core_d468c254 (scan file copy committed in the retreat-scan repo at 831d7aa). Method: every roadmap item was checked against the shipped state on 2026-12-26; the recon reports `recon-{readly,formit,terrarium,tada}.md` live in this directory. Design companion: Projects schema design = Artifact core_b0a7d939, section "memogarden-projects".

## Sizing key

S = one focused session slice · M = 2–3 slices or cross-repo (app + api/schema) · L = epic — design doc first, then multiple slices. Same S/M convention as `notes/offline-first-review/suggested-tackle-order.md`.

## Shipped-state scorecard

| Roadmap item | Ask | State 2026-12-26 |
|---|---|---|
| 1. ZCode: session spawning | spawn sessions (≠ fork); cross-project? control marker? | **LANDED** — a ZCode product feature, present in the source since at least 4.0.0 and live on the installed 4.2.0: CreateSession / ListSessions / SendToSession for agent sessions and the UI; cross-project spawn = yes (project param); spawned sessions are independent peers — discovery via the session list, and the spawn call itself is the handoff marker. DROPPED from the queue. |
| 2. tada: task-and-event timeline | evolve into one | **LANDED (v1 core view)** — TimelineView renders tasks and events as one stream (recon-tada §4). |
| 3. tada: Event reviews | project-thread reviews | **PARTIAL** — v1 day-review exists (core `op: review`, event reconciliation, zero project awareness); project-thread review NOT STARTED → a design point inside the Projects slices. |
| 4. tada: Projects | entity / threads / tab / dormant / close | **NOT STARTED both sides** — no Project entity in memogarden (entity types have none), single-string `follows_from`, zero Projects code in tada, no Projects branch (HEAD 8288510 is a defer-reject fix; recon-tada §2/§5). |
| 5. tada: schedule_on / defer_until / expire_on | date-driven retire/renew | **NOT STARTED** — only `start_at` + the `appear_after` defer gate exist; `expire_on` interacts with the Task conversion ontology (recon-tada §3). |
| 6. readly: newsletters | newsletter feeds | **NOT STARTED** — but Substack (and most newsletters) expose RSS at `https://{pub}.substack.com/feed` (no official API; paywalled posts excluded) → the RSS path is nearly free; the email-only lane needs gmail-importer detection (triage already classifies newsletters and carries `newsletter@` address patterns) (recon-readly). |
| 7. readly: terrarium reader view + PageViews | reader-convert articles; taps become facts | **NOT STARTED** — no readability code workspace-wide; PageVisit facts and the File→PageView `originated_from` reserve are live; save-page mints Files, not Documents (recon-readly + recon-terrarium). |
| 8. readly: ebooks | ebook reader + annotations | **NOT STARTED** — zero epub anywhere; no Annotation schema (Note is bare title+description); FragmentSpan infra is the nearest frag-id substrate; Jan driver: "ingest CCC, ESV Bible" in the execution plan (recon-readly). |
| 9. readly: PDFs | convert / annotate / column zoom | **PARTIAL** — PDF→Document (docling) and artilab blob-URL PDF viewing are landed; annotation tools, column detection, PDF→ebook are NOT STARTED (recon-readly). |
| 10. formit: PDF form fill & sign | new app | **NOT STARTED** — zero trace workspace-wide; substrate exists: pikepdf ^10.18.4 already an api dep (AcroForm-capable; used only for unlock today, commit 4f428bb), ingestion metadata hook points, byte-exact raw PDF serve, artilab `openPdf`; missing: any interactive PDF UI, signature capture, a derived-binary storage concept (recon-formit). |
| 11. terrarium v2: PWA install/uninstall | chrome parity | **NOT STARTED** — Electron has no chrome install API; a shell-native path is needed (manifest fetch + dedicated session + `.desktop` entry; the `default`-handoff / `terrarium.desktop` patterns exist) (recon-terrarium). |
| 12. terrarium v2: move tab to session | cross-session tab move | **NOT STARTED** — URL-handoff between processes is feasible via the existing second-instance forward path (recon-terrarium). |
| 13. terrarium v2: Android native viewer | view items natively | **NOT STARTED** — memogarden-android has no session-item / terrarium code (recon-terrarium). |

## Already shipped — do not re-plan

- ZCode session spawning (scorecard row 1).
- tada v1 core: unified timeline, daily review with event reconciliation, defer via `appear_after`, recurrence series (billy rendering included), P4–P8 sync stack (session lane, write lane, companion webapp, entity-change SSE).
- readly webapp-mode platform/PWA/offline/sync machinery (cutover 2026-12-13, HEAD 18511a0, quiet since).
- PDF→Document pipeline (docling) + artilab PDF viewing.
- terrarium save-page custody capture (merge dc70412, HEAD 90a62bc).

## The v2 queue (genuinely next)

**Band: Now — Dec (execution plan: "readly v2")**

1. Newsletters, RSS path (S) — subscribe newsletter feeds in readly (Substack `/feed` pattern); optional source-kind tag; no schema change.
2. Terrarium reader view (M) — readability stage + capture as Document (save-page mints Files today); enables partially-included feed articles and general reading.
3. PageView facts (S–M) — reading/link-tap facts riding the live PageVisit + `originated_from` reserves; pairs with #2.
4. Newsletters, email-only lane (M) — gmail-importer detection → reading lane; design point: digest vs Entry conversion.

**Band: Jan (execution plan: "memogarden-projects" + CCC/ESV ingest)**

5. Projects core slice (M) — Project entity + schema yaml; task→project association on the git-HEAD latest-task model (v1 single-thread projects ride the existing single `follows_from`); `contained_by` item→entity registry extension (open point); Projects-acquire-Scope composes with the existing Scope entity.
6. Projects UI slice (M) — Projects tab (threads view), project chip in task view, explicit close vs dormant (N-day rule needs an update-signal definition).
7. Multi-`follows_from` extension (M) — task.yaml string→array (+ relations.md promotion), all three tada lanes (core types / session lane / electron mapping); gates thread MERGE only — deliberately after 5–6.
8. Ebooks schema design (S–M design gate; build = L) — Book/Document model + Annotation schema extending Note (book + char-position; images as x,y %); frag-ids via the FragmentSpan precedent; the Jan CCC/ESV ingest is gated on this.

**Band: Backlog — design-gated**

9. tada schedule fields (M) — design first: `appear_after` vs `defer_until`; `expire_on` vs the conversion ontology (convert / retire / mark?).
10. formit field-detection spike (M) — pikepdf AcroForm enumeration at ingestion → Document/Artifact metadata; no UI yet.
11. formit app + fill UI (L) — app-shape decision (new PWA vs artilab extension), pdf.js interactive layer, derived-binary storage concept, signature custody lane.
12. PDF annotation tools (M–L) — shares the canvas/overlay substrate with #11 (column detection, zoom-to-column); sequence after the #11 decision.
13. terrarium move-tab-to-session (S–M) — second-instance URL handoff.
14. terrarium PWA install/uninstall (M–L) — shell-native design first (no chrome API path).
15. Android native viewer (L) — cross-repo (memogarden-android + sessions render surface).

Dependency notes: #2→#3 pairing; #5 gates #6/#7; #8 gates the CCC/ESV ingest; #11 gates #12; #14 design-gated.

## Cross-cutting design threads (from recon open questions)

- `appear_after` vs `defer_until` vs `expire_on` and the conversion ontology (tada).
- `contained_by` item→entity registry extension (relations.md row 3 pins item→item today).
- extend-vs-build for event reviews (v1 day-review vs project-thread review).
- formit app shape + derived-binary storage + signature custody.
- newsletter email-lane shape (digest vs Entry).
- Annotation/Book schema RFC (ebooks).

## Notes & corrections

- Terrarium architecture correction: Electron session shell + python bridge daemon — NOT a Chromium extension + native host; "0.1.0-35" is the AUR pkgrel (sysinfo `aur/terrarium-sessions/PKGBUILD`).
- The terrarium HANDOVER's save-page "P5 live-E2E pending" line is stale vs the landed merge — fold the update into the next terrarium touch.
- The mission hint "tada Projects work has landed" resolves to: Recurrence/series rendering, defer-accounting, and the P4–P8 sync stack landed; Projects proper has zero code (verified: no Projects branch anywhere; only post-12-17 commit is the defer-reject fix 8288510).
- Substack: no official API; every publication exposes RSS at `https://{pub}.substack.com/feed` (works on custom domains; paywalled posts excluded).
