# formit recon — existence + PDF infrastructure inventory

Date: 2026-12-26 (read-only recon, no code touched)
Scope: retreat-roadmap proposal "formit: PDF form fill & sign" — (a) does anything exist yet, (b) what PDF substrate formit would build on.

## Verdict

**formit overall = NOT STARTED.** Zero code, zero docs, zero issues, zero
directories. The only `formit` grep hits in the whole workspace are the
substring inside "uniformity" (false positives).

Per-bullet substrate:

| Roadmap bullet | Substrate exists? | Evidence |
|---|---|---|
| Detect form fields at ingestion, add as metadata | **None** — but a natural hook point exists (ingestion pipeline step 5–6 writes Document-fact metadata + Artifact `data.*`) and pikepdf (already an api dep) can enumerate AcroForm fields. Docling output does NOT include fields. | `providers/docling-extractor/HANDOVER.md` pipeline; `memogarden-docling/docling_daemon.py` (no AcroForm handling) |
| Option: modify PDF to add form fields | **Capability only, unused** — pikepdf (qpdf wrapper) can create AcroForm dicts; nothing in the workspace does. No qpdf CLI installed. | `memogarden-api/pyproject.toml:20` |
| One-click fill, no manual text-box drawing | **None** — no interactive PDF UI exists. artilab opens PDFs as browser-native blob URLs (fetch → `URL.createObjectURL`), no pdf.js, no canvas overlay, no field coordinate UI. | `memogarden-artilab/packages/web/src/lib/artifacts.ts:361-372` (`openPdf`) |
| Signature by free-form drawing; save signature | **None** — no canvas-drawing capture, no stored signature asset anywhere. All "signature" grep hits are JWT/`inspect.signature` false positives. | grep schemas/api/artilab |
| Future: digital signature, form security (lock) | **None** — though pikepdf already does PDF encrypt/permissions work in the unlock lane (adjacent capability). | `providers/docling-extractor/unlock_quarantined.py` |
| Single- & multi-signature flows | **None** — but the fact/chain/delta model (immutable Soil facts + deltas) is the natural audit-trail substrate. | Soil facts pattern (PRD) |
| Auto-fill by agent from known info | **None** — no form-specific fill path; the "known info" source (Core entities via Semantic API, agent-first) exists generically. No field-type detection to drive it. | agent-first philosophy; no form code |

## (a) Existence sweep — formit does not exist

- Workspace grep (`-ril formit` over .md/.py/.ts/.svelte/.yaml/.json, node_modules excluded): 2 hits, both false positives —
  `/home/kureshii/memogarden/triage-model/build_trees.py:331` ("uniformity"),
  `/home/kureshii/memogarden/triage-model/smoke_trees.py:163` ("vote uniformity").
- No `*formit*` directory in `/home/kureshii/memogarden/` or `/home/kureshii/ngjunsiang/`.
- `gh issue list memogarden/memogarden-api`: "formit" → 0 hits; "form" hits are unrelated UI-form issues (#106 console providers registration form, #104/#105 console fields).
- `notes/app-upgrade-roadmap-v2/` exists but was empty at recon time (dir created 2026-12-26 20:41); the roadmap text with the formit bullets is not on disk in this workspace.

## (b) PDF infrastructure inventory

### 1. memogarden-docling — PDF → DoclingDocument JSON + markdown (unix socket)
- `/home/kureshii/memogarden/memogarden-docling/README.md`: docling **2.153.0**, uv-pinned python 3.12, socket `%t/memogarden-docling/docling.sock`, socket-activated user units, idle self-exit 900 s. Response: `{markdown, document (DoclingDocument), pages, seconds}`.
- **No form-field/AcroForm/annotation handling** — grep of the daemon for `form_field|AcroForm|annot` yields only the `from __future__ import annotations` line. DoclingDocument is a layout/tables/text model; AcroForm fields are not extracted or passed through.

### 2. Python PDF libraries in the stack
- `memogarden-api/pyproject.toml:20`: **`pikepdf = "^10.18.4"`** — direct dep, added 2026-12-09 commit `4f428bb` "build: add pikepdf (PDF unlock for quarantined gmail attachments)".
- Sole usage: `/home/kureshii/memogarden/providers/docling-extractor/unlock_quarantined.py` — password-candidate unlock of encrypted PDFs (`pikepdf.open(password=...)` → save decrypted; `PasswordError`/`PdfError` handled, one attempt per candidate). **No form-field use anywhere.**
- No pypdf / pdfplumber / pdfminer / pymupdf(fitz) / reportlab / fillpdf in api or system pyproject/lockfiles; memogarden-system has no PDF dep at all.
- Note: pikepdf is a full qpdf wrapper — AcroForm read/write and encryption/permissions are in the dependency tree already, just unused for that.

### 3. PDF → Artifact flow today (`providers/docling-extractor/HANDOVER.md`)
```
~/Documents/*.{pdf,html} watch → sha256 dedupe gate → content-addressed copy
(AttachmentStore <h2>/<h4>/<sha>.pdf) → File fact (Soil) → docling worker
→ Document fact (data: content_type/sha256/content_path/size/pages;
  metadata: engine, derived_from) → Core Artifact (MARKDOWN content,
  400k cap, truncated flag, doc_class classification, data.source =
  {document_uuid, file_uuid, sha256, origin_path})
```
- Plus: OCR autofile for vacuous scans (remediation.request.v1 → GLM-OCR lane, kill switch `DOCLING_OCR_AUTOFILE`), HTML mint support, sha-guarded re-extraction recipe.
- Fragment spans: `memogarden-artifact-handler` chunks the Artifact's **markdown** into spans over its socket; the api bridge `/home/kureshii/memogarden/memogarden-api/api/artifact_spans.py` validates (§15.6) and persists into `artifact_fragment` / `artifact_span_set` / `artifact_span_status` (schema 20261130). **The original PDF binary never enters Artifact content — spans reference markdown only.**

### 4. Raw-PDF serving (api)
- `/home/kureshii/memogarden/memogarden-api/api/v1/documents.py:427-460` — raw document serve, PDF mime allowlist.
- `/home/kureshii/memogarden/memogarden-api/api/v1/artifacts.py:759-809` — `GET /api/v1/artifacts/<uuid>/file` serves the PDF **exactly as ingested** (sha256-verified at ingest), for the detail view's PDF pane.

### 5. PDF viewing UI (artilab only)
- `/home/kureshii/memogarden/memogarden-artilab/packages/web/src/lib/artifacts.ts:361-372` — `openPdf(uuid)`: fetch → blob URL (the console's openPdf pattern). Browser-native viewer only — **no pdf.js, no canvas, no annotation/overlay layer**.
- Server proxy passes binary PDF bodies through (`packages/server/test/proxy.test.ts:81-95`).
- `mg-project-studio` has no PDF code.

### 6. System tools
- Present: poppler 26.12 family — `pdftotext`, `pdfinfo`, `pdfunite`, `pdftoppm`, `pdftohtml`, `pdftocairo`, `pdfseparate` (`/usr/sbin/`).
- Absent: `qpdf`, `pdftk`, `mutool`.

### 7. Form-field / signature handling in api + system source
- `grep AcroForm|form_field|form_fields` over `memogarden-api/api` + `memogarden-system/system`: **zero hits**.
- Signature capture: **zero** (only JWT / `inspect.signature` false positives).

## Substrate that exists (build-on list)

1. **pikepdf ^10.18.4 already an api dependency** (qpdf wrapper: AcroForm enumerate/fill/create, encrypt/permissions) — currently used only for password unlock.
2. **Ingestion pipeline with metadata hook points** — Document-fact `data`/`metadata` and Artifact `data.*` are free-form JSON; field metadata could ride there at mint time.
3. **Content-addressed PDF storage + verified raw serve** — AttachmentStore sha256 blobs; `artifacts/<uuid>/file` endpoint serves originals byte-exact.
4. **PDF viewing entry point in artilab** — artifact browse + openPdf blob pattern; the natural (but not mandatory) host for a formit UI.
5. **Docling markdown + span pipeline** — irrelevant to form fields per se, but establishes the content-agnostic socket-worker pattern (docling, artifact-handler, embed daemon) formit's field-detection step could follow.
6. **Agent-first Core/Semantic API** — the "known info" source for auto-fill; no form-specific path needed beyond field detection.
7. **Fact/delta audit model** — substrate for multi-signature flow history.

## Open questions

1. **Where does a filled/signed PDF live?** Artifacts are markdown-content; binaries live in AttachmentStore keyed by the ORIGINAL's sha256, and `artifacts/<uuid>/file` serves "exactly as ingested". A derived filled copy needs a new storage/serve concept (e.g. derived-binary store or a new Artifact kind).
2. **Rendering engine choice:** pdf.js in a PWA (interactive field overlay + draw-signature canvas needs in-browser geometry) vs server-side-only fill (pikepdf sets field values; viewer stays browser-native and the "one-click" UX is form-submit driven).
3. **Field detection placement:** separate socket worker (docling/artifact-handler pattern) vs extending the docling daemon vs a post-mint step in docling-extractor; and where detected-field metadata lands in the Document fact / Artifact data schema.
4. **formit app shape:** new PWA (readly/artilab/missy pattern, own repo + platform webapp route) vs artilab extension (artilab already owns artifact browse + PDF open + relabel).
5. **Saved signature storage:** which credential lane / store owns a saved signature image (HACM vs AttachmentStore artifact vs app-local)?
6. **Non-AcroForm PDFs:** the roadmap's "modify PDF to add form fields" option covers scanned/flat PDFs — but flat-PDF overlay placement needs text-layer coordinates (docling gives page geometry; scanned PDFs may need OCR coordinates) — sizing the "option" is unscoped.
7. **pikepdf vs pypdf for the fill engine:** pikepdf is already pinned; pypdf's form API is higher-level. No new dependency is strictly required either way.
