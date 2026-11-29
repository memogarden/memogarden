# HANDOVER — docling-extractor (document ingestion + classification lane)

Mechanics home for `providers/docling-extractor/` per the doc-layering
policy (design/intent → `plan/statement_ingestion_decision_register.md`
+ root#14; this file = how it actually works, commands, gotchas, current
phase states). Status source-of-truth updates land here + the sysinfo
incident (2026-11-26-memogarden-docling-documents-ingest.md).

## Pipeline (as of 2026-11-29)

```
~/Documents/*.pdf (watch, minute timer memogarden-docling-ingest.{service,timer}, flock)
  1. sha256 → content-addressed copy (AttachmentStore: <h2>/<h4>/<sha>.pdf)
  2. Attachment fact (Soil) — gmail shape, provider=docling, scopes=[Triage]
  3. mirror to ingested/ (relative path preserved)
  4. docling worker (unix socket, content-agnostic, memogarden-docling repo)
  5. Document fact (Soil, _type=Document) — engine output, store-ref JSON
     (data: content_type/format/sha256/content_path/size/pages;
      metadata: engine, engine_version, derived_from=<attachment>, scopes)
  6. Artifact (Core entity) — markdown content (400k cap, truncated flag),
     data.source = {document_uuid, attachment_uuid, sha256, origin_path},
     data.doc_class + data.classification (rules-v1, evidence-carrying),
     category="unknown" (categorisation deferred — stage-3 decides)
```

Remediation (designed; build pending — see the remediation-loop HANDOFF in
agent memory): flagged artifacts → Message fact (triage lane) → GLM-OCR
handler → superseding Document → artifact re-derived. Documents supersede;
artifacts re-derive; staleness surfaces via the Document fact's
superseded_by (api rows/detail/filters + console badge/banner).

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
- `tests/test_doc_class.py` — run with the api venv:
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
