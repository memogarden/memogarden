# HANDOVER — docling-extractor (document ingestion + classification lane)

Mechanics home for `providers/docling-extractor/` per the doc-layering
policy (design/intent → `plan/statement_ingestion_decision_register.md`
+ root#14; this file = how it actually works, commands, gotchas, current
phase states). Status source-of-truth updates land here + the sysinfo
incident (2026-11-26-memogarden-docling-documents-ingest.md).

## Pipeline (as of 2026-12-01)

```
~/Documents/*.{pdf,html} (watch, minute timer memogarden-docling-ingest.{service,timer}, flock)
  0. CONTENT DEDUPE GATE (issue #21, 2026-12-01, keyed on sha256):
     a live Document+Artifact chain (any fact version) for the sha →
     DUP — the file just moves to the mirror, NOTHING is minted (never
     a parallel chain); only superseded facts for the sha → DUP too
     (CSS20: history is not a mint queue); a live fact without a chain
     → reuse it (that is the heal); nothing → mint. make_artifact
     re-checks the sha guard so fresh/heal/idle-large paths are all
     covered — the worker is never touched for a covered sha. Before
     this gate the watch minted parallel chains per firing (871
     Artifacts for 374 PDFs by 11-30; dedupe_artifacts.py was the
     post-hoc heal racing the watch).
  1. sha256 → content-addressed copy (AttachmentStore: <h2>/<h4>/<sha>.pdf)
  2. File fact (Soil) — gmail shape, provider=docling, scopes=[Triage]
  3. mirror to ingested/ (relative path preserved)
  4. docling worker (unix socket, content-agnostic, memogarden-docling repo)
  5. Document fact (Soil, _type=Document) — engine output, store-ref JSON
     (data: content_type/format/sha256/content_path/size/pages;
      metadata: engine, engine_version, derived_from=<file>,
      scopes = the File's CURRENT labels with Triage fallback — SG-9
      inheritance 2026-11-30; was an unconditional Triage stamp, which
      dumped decided chains' derived planes into Triage)
  6. Artifact (Core entity) — markdown content (400k cap, truncated flag),
     data.source = {document_uuid, file_uuid, sha256, origin_path},
     data.scopes = same inheritance as the Document (2026-11-30),
     data.doc_class + data.classification (rules-v1, evidence-carrying),
     category="unknown" (categorisation deferred — stage-3 decides)
  7. OCR AUTOFILE (issue #29, 2026-12-11): a mint whose extracted
     content carries ZERO alphanumeric characters (image-only scan, no
     text layer — the exact vacuous_content_no_alnum predicate of the
     api scripts/dedupe_artifacts.py, hand-copied in
     remediation_requests.is_vacuous_content) files a
     remediation.request.v1 Message + `triggers` edge right at the
     artifact mint (make_artifact → mint_ocr_request_guarded) — a
     conversion-process gap, not a dedupe edge case (operator ruling
     2026-12-10); the GLM-OCR dispatch lane re-extracts it, and once
     real text exists content-identity dedupe resumes normally (no
     dedupe special-casing anywhere). DOCLING_OCR_AUTOFILE=0 disables
     (kill switch, read at seam time). The document-mint backfill
     (phase 4) does NOT auto-file — the existing vacuous corpus is
     backfill_vacuous_ocr.py's job (--dry default, --wet writes).
  8. HTML (2026-12-17): text/html mint, no pdfinfo probe (worker reports
     pages itself), quarantine reason `not_html`. srcdoc iframes are
     unwrapped pre-conversion (DOCLING_SRCDOC_FLATTEN=0 disables;
     preprocess marker on the Document fact).
  9. Chain refresh (2026-12-17): the minted-once guard blocks re-extraction
     for a fact EVEN after its chains are retired (no liveness filter — the
     2026-12-09 duplicate-bug invariant). Re-extraction recipe (applied via
     scripts/refresh_savepage_chains_20261217.py): amend the File fact (the
     new uuid dodges the guard; metadata merge carries any honesty stamps)
     → forget the Artifacts → the heal re-mints → supersede the stale
     Documents with the healed successors. Provenance edges referencing the
     old fact uuid need in-place retargeting (migrate-script UPDATE, not
     mint+retire).
```

Scope note on the gate: a File-fact amend (operator scope edit via the
API) supersedes the fact but does NOT cascade to derived planes — the
old behavior re-minted the chain through the heal (the accidental
propagation behind issue #21's duplicate waves); now the successor fact
is COVERED by the predecessor's chain and relabel propagation is the
D8 chain-cascade's job (console chain edit), not the ingest's.

Uuid guards (issue #21 audit, 2026-12-01): every lookup that matches a
soil uuid against stored data matches BOTH forms (`uid_plain` /
`uid_prefixed` IN-pairs) — the two-path reality bit once as the
document_liveness query in dedupe_artifacts.py and was latent in the
derived_from guard + missing_artifacts have-set. fact_exists_for_sha is
LIVE-only now (the unfiltered version could hand back a superseded
amend predecessor, minting chains into a dead lineage).

Remediation (**LIVE 2026-11-30** — piece 4 of the remediation-loop
HANDOFF in agent memory): flagged artifacts (artilab strip / POST
/api/v1/artifacts/<uuid>/flag) → `Message` fact (protocol
remediation.request.v1, lane triage) → **this lane**: the
`memogarden-remediation-dispatch.{timer,service}` tick tails the Soil
change_log from a checkpoint and routes requests to the GLM-OCR handler
in `dispatch_remediation.py` → superseding Document (engine glm-ocr,
format glm_ocr_document, `request_uuid` idempotency marker, scopes
copied from the source Attachment) → old Document's `superseded_by`
column set (THE staleness surface) → `document —result_of→ message` →
artifact re-derived (content + doc_class re-run, source pointer moved
to the live Document). Pending = live request with no result_of;
failures pin the checkpoint and retry (3 → parked dead letter, state in
`~/.local/share/memogarden/remediation/dispatch-state.json`). First-run
checkpoint = current feed high-water (no history reprocessing).
GLM-OCR: `/usr/bin/glmocr` (ollama, Vulkan-on-iGPU stable mode),
pdftoppm 150 DPI renders, 240 s/page timeout, one retry per page;
~1–2 min/page — budget 600 s/tick (`REMEDIATION_DISPATCH_BUDGET_S`).

## Files

- `ingest_documents.py` — the MemoGarden-aware seam. Phases: (1) fresh
  files ALWAYS first; (2) heal small facts; (3) idle tail: LARGE docs
  (>150 pp, preemptible, DOCLING_LARGE_S_PER_PAGE); (4) document-mint
  backfill (legacy artifacts without a Document fact —
  DOCLING_DOCUMENT_BACKFILL_BUDGET_S 480 s/tick, drains 375-doc backlog).
- `doc_class.py` — content-only classification rules (ENUM v2:
  statement/overview/bill/notice/policy/document/unknown + mixed edge
  value → Triage). Filenames are NEVER a signal. 15 tests.
- `backfill_doc_class.py` — one-shot doc_class backfill (dry/wet,
  idempotent by doc_class absence, --reclassify). WET-applied 2026-11-27.
- `dispatch_remediation.py` — the triage-lane dispatcher + GLM-OCR
  handler (units `memogarden-remediation-dispatch.{timer,service}`,
  sysinfo manifest). Queue = change_log item-inserts with
  protocol+lane; completion = the relation graph (result_of); writes
  are the make_document_fact store-ref pattern. Gotchas baked in:
  nested get_soil() breaks the context flag (reuse the tick's handle);
  superseded_by lives on the PREDECESSOR; provider lane never imports
  api code (SG-9 copied by hand).
- `remediation_requests.py` — the provider-side remediation.request.v1
  MINT (issue #29): the api flag route's fact shape hand-copied (SG-9) —
  Message (protocol/lane/from/derived_from/scopes, body.action=
  "remediate", body pointers soil-/core-prefixed) + the `triggers`
  causation edge. Home of `is_vacuous_content` (the shared no-alnum
  predicate — do not fork it) and the one-live-request-per-artifact
  guard (`find_live_request`, —triggers→ graph, both uuid forms
  in-SQL). Consumers: the drain seam (mint_ocr_request_guarded) and
  backfill_vacuous_ocr.py.
- `backfill_vacuous_ocr.py` — one-shot filing for the EXISTING vacuous
  corpus (issue #29): live Artifacts grouped by content sha256 (>1
  member, ALL zero-alnum = the dedupe script's vacuous_content_no_alnum
  class); one request per member, idempotent (live-request guard +
  PDF-provenance/dangling-File skips). --dry default, --wet writes.
  NOT yet wet-run (parent runs it after review; 2 groups/28 members
  expected per the 12-10 ruling).
- `tests/test_doc_class.py`, `tests/test_dispatch_remediation.py`,
  `tests/test_scope_inheritance.py`,
  `tests/test_ingest_dedupe.py` (issue #21 invariant: double ingest →
  one live chain per sha, second pass a no-op),
  `tests/test_ocr_autofile.py` + `tests/test_backfill_vacuous_ocr.py`
  (issue #29: the seam files one dispatcher-shaped request per vacuous
  scan mint, SG-9 ladder, kill switch, best-effort contract; the
  backfill's group/provenance/SG-9/idempotency pins) —
  run with the api venv:
  `PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest
  providers/docling-extractor/tests -q`

## State / ledgers

- 375 PDFs/118 MB ingested; all 375 have Artifacts (heal sweep converges).
- doc_class wet-applied: mixed 184 (→ Triage) · statement 142 · overview
  36 · bill 8 · policy 2 · notice 1 · document 1 · unknown 1.
- Document-mint backfill: draining (480 s/tick; ~1-2 days from 2026-11-29).
- Engine: docling 2.153.0 (experiment-verified vs PP-StructureV3 —
  sysinfo 2026-11-26-doclayout-engine-comparison.md). Scan table
  detection: knob-exhausted (heron/egret/scale — tables still missed on
  the HDB-loan scan) → GLM-OCR fallback is the remediation path.

## Gotchas (all hit live)

- systemd passes LISTENING fd 3 to socket-activated units — the daemon
  must accept on it, not self-bind (self-binding orphans connections).
- Soil/Core context managers are enforced; `core.entity.create` (not
  `.entities`); explicit commit after create (ingest's own connection).
- The heal sweep is FACT-side (attachment facts without artifacts).
- CSS20 poison-pill: killed runs re-enqueue redundant conversions —
  DOCLING_MAX_PAGES guard + restart the worker to drop stale backlog.
- Two-phase scheduler: fresh docs always first; >150 pp docs only in
  idle tail (DOCLING_LARGE_S_PER_PAGE 90 s/pp client timeout).
- generate_soil_uuid returns soil_-PREFIXED uuids; item.uuid stores
  prefixed. add_soil_prefix/strip_prefix normalize — never mix forms.
- Restarting the ingest service mid-tick waits for the oneshot to finish
  (the document-mint conversions run inside it) — harmless, just slow.
- envelope convention for requests (stage-2 remediation, pending build):
  Message facts on the `triage` lane, protocol remediation.request.v1,
  related artifact —triggers→ message, outcomes —result_of→.

## Ops

- `systemctl --user restart memogarden-docling-ingest.service` — kick a
  tick (waits for the running one; oneshot).
- Journal: `journalctl --user -u memogarden-docling-ingest.service` —
  DOC-BACKFILL / DOC-MINT lines are the document-mint progress markers.
- Registers/design: plan/statement_ingestion_decision_register.md (v2 +
  2026-11-29 addendum) · root#14.
