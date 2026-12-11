# Design note — wrapped-cell Ref-No rectification (issue #30, extractor half)

Branch: `fix/row-extractor-wrapped-refno` · worktree
`/home/kureshii/memogarden-wt-wrapped-refno` · awt-registered (zcode).
Scope: detection in `row_extractor.py` + tests + read-only verification
harness + the Tier-A repair tool (`repair_wrapped_refno.py`, --dry
default; the --wet run itself stays gated to the parent). No HANDOVER.md,
no doc_class/dispatch edits, no real ref numbers/amounts committed
anywhere (public repo).

## STATE (2026-12-11, third session — IMPLEMENTED + VERIFIED ✅)

Branch: `fix/row-extractor-wrapped-refno`, worktree
`/home/kureshii/memogarden-wt-wrapped-refno`. Session history: (1) design
pinned → host thrash; (2) implementation written, shell bricked mid-
verification (work rescued by operator as commit `749862d`); (3) this
session: debugged, verified, all green.

Root cause of the 7 red tests: FIXTURE bug only — `_cc_table` passed
`CC_HEADER` (a bare row) to `_table`, whose `header_rows` parameter takes
a list of ROWS; each header string iterated per-character into junk
single-char "header rows" and `classify_ledger_table` correctly returned
None → 0 tables for every CC fixture. Fixed by wrapping `[CC_HEADER]`
(commit `33a5503`). Extractor logic needed NO changes.

Verification results (2026-12-11):
- New file: 17/17 wrapped-Ref-No tests pass.
- FULL provider suite: `304 passed` (287 pre-existing + 17 new), 4.26s.
- Harness (read-only, `verify_wrapped_refno.py`), corpus mode:
  `tier_a_suspects_seen=16 folded=16 unfolded=0 row_not_found=0;
  negative_controls=4 pass=4 fail=0; anomalies_total:
  wrapped_refno_folded=16 wrapped_refno_unmatched=0
  ingrid_continuation_suspect=0` over 19 artifacts, 0 docling missing.
- Harness `--all-tier-a`: **53/53 Tier-A rows FOLD** (51 artifacts +
  corpus overlap = 56 artifacts processed, 0 docling missing),
  `negative_controls=4 pass=4 fail=0`, and ZERO
  `wrapped_refno_unmatched` / ZERO `ingrid_continuation_suspect` across
  the whole sweep — no false-positive noise anywhere. Known-bad ground
  truth confirmed: `1ba8010b` u6c:bbd → new row_key m4u (matching the
  202608 twin's shape), `5d37b6bc` u6c:0vf → l1b, `1497e9cd` both nodes
  fold (rko→ctj, not→3d6), `9fd2935a` both nodes fold (990→9f5,
  rs0→li5) — the bottom-most-remaining reading-order assignment resolves
  multi-node tables correctly.
- Old→new row_key pairs for all 53 folds are printed by the harness run
  (`--all-tier-a` output) — that listing is the repair pass's input.

Extract-half scope COMPLETE. Next (gated, separate pass): Tier-A repair
execution per the sketch below + Tier B per-row PDF verification.

Deviations from pinned spec (intentional, recorded): (1) `claimed_digits`
fold-dedup is DOC-level across tables, not per-table — prevents one node
folding into two same-page ledger tables; consistent with "a node whose
number duplicates an earlier fold is skipped". (2) `wrapped_refno_folded`
anomaly carries `row_key` (the NEW post-fold key) alongside kind/table_ord/
row_ord/raw_cells — repair-pass convenience. (3) non-BOTTOMLEFT coord
origins are treated as non-associable (silent) rather than inverted.
(4) `wrapped_refno_unmatched` carries `node_text` (doc content, allowed).

## Verified drop mechanism (from scan, report.md §1)

Docling emits the wrapped continuation as a loose `texts[]` item directly
below the table bbox (same page, inside x-range); `extract_tables()` reads
only `doc["tables"]` → the Ref-No line is silently dropped from the row's
desc. Tier A: 53 rows / 51 artifacts (chronic ~1/monthly UOB CC statement,
2021-11 → 2026-10). A second, theoretical drop site exists in-grid
(no-movement continuation rows are skipped in the extractor's balance/card
branches) — flag-only audit anomaly, never fold.

## Row model constraints

- No ref field: Ref No lives inside `desc` (and `raw_cells`), tail shape
  `Ref No. : <~23-digit>` (label regex used corpus-wide:
  `ref\s*(?:no|number)?\.?\s*[:.]?\s*(\d{6,})\b`, re.I — scan.py's H6).
- `row_key = base36_id(row_canonical(date, desc.lower-normalized, amount,
  direction, currency))` — CONTENT-ADDRESSED: the fold MUST mutate `desc`
  BEFORE `row_canonical()` runs in `extract_tables` (row_extractor.py
  line ~670), or keys churn. So the fold belongs inline in the row-building
  loop, not as a post-pass over finished tables.
- Ref-less row kinds that legitimately lack refs (exclusion guard,
  scan report H1 FP families): payment (`PAYMT`, `PAYMENT`, `payment thru`,
  `payment - thank you`), rebate (`REBATE`, `cash rebate`), fee
  (`membership fee`, `annual fee`, `CARD MEMBERSHIP FEE`). Match on the
  desc prefix/keywords, case-insensitive.

## Association rule (fold target)

For each extracted (ledger) table T on page p with bbox B:
1. Collect loose nodes from `doc["texts"]`: text matches REF_LABEL_VALUE_RE,
   `prov[0].page_no == p`, and node bbox sits at/below B's bottom edge
   (BOTTOMLEFT origin docling bbox: y grows UP, so "below" = node `t` <=
   B.bottom + slack (~6pt tolerance; the known node straddles slightly:
   node t=96 vs table b=93.17)) and node x-range overlaps B's x-range.
   Slack constant: `_WRAP_SLACK_PT = 8.0`.
2. Skip node if its digit-run already appears in any row desc of T
   (claimed/fused) or in T's grid text (grid_blob check, mirrors scan.py
   H6 "fused into a grid cell" skip).
3. Skip if T lacks the sibling convention: no OTHER row of T carries a
   full ref tail (ref_frac must be > 0 counting only non-excluded rows;
   scan ground truth: 13/14 siblings carry refs).
4. Target row = the LAST extracted row of T whose desc has NO ref tail and
   is NOT payment/rebate/fee-kind, choosing the node-nearest by y if
   multiple candidates (multiple loose nodes per table: process in
   descending node `t` = reading order top→bottom, each claims its own
   nearest unref'd eligible row; a node whose number duplicates an earlier
   fold is skipped).
5. If no eligible target → emit NO fold; leave a flag-only anomaly
   (`wrapped_refno_unmatched`) so nothing is silently dropped.
6. Fold = append ` f"Ref No. : {digits}"` to the row's `desc` (single
   space join, matching the stored twin convention `"PRIME SUPERMARKET
   Singapore Ref No. : …"`) and to the corresponding desc cell inside
   `raw_cells` (find first raw cell whose stripped text equals the old
   desc; append there too so raw_cells stays consistent with desc —
   twin rows in the corpus have the ref inside raw_cells).
   NEVER touch date/amount/balance/currency/direction.

Guards (all required for a fold): node is Ref-No-shaped AND number
unclaimed in descs AND grid AND table has sibling convention AND target
row eligible (ref-less, not payment/rebate/fee kind). Deterministic: pure
function of the doc dict; no DB access.

## In-grid continuation flag (theoretical site)

While building rows: a grid body row that (a) is skipped by the extractor
with a populated desc-shaped cell and blank/unparseable movement cell,
(b) sits in a table whose other rows carry refs... — simpler, cheaper
form per task spec: a body row whose date cells are empty, movement cells
empty, and desc cell non-empty with no ref tail, directly beneath a
numbered row in a ref-convention table → anomaly
`ingrid_continuation_suspect` (kind + table_ord + raw_cells), NO fold.
Emit from the existing skip branches (row_extractor.py ~line 632-636
balance_ledger no-movement branch, ~line 651 card_ledger amt None branch);
keep it cheap: only when the table has the sibling ref convention.

## Anomaly shape + public API

Follow `audit_tables`' convention (flat dicts with `kind` + context:
table_ord, row_ord, raw_cells, no sensitive content beyond what's already
in the doc). New kinds: `wrapped_refno_folded`, `wrapped_refno_unmatched`,
`ingrid_continuation_suspect`.

Keep `extract_tables()` signature AND list-return intact (backfill_tables
calls it at process_statements ~line 536). Implementation:
- Rename current body to internal `_extract_tables_impl(doc, ...) ->
  tuple[list[dict], list[dict]]` returning `(tables, anomalies)`.
- `extract_tables(doc, ...)` = thin wrapper returning `tables` only.
- New public `extract_tables_detailed(doc, ...) -> dict` returning
  `{"tables": [...], "anomalies": [...]}` for the harness / future repair
  pass / audit integration.

## Verification harness: `verify_wrapped_refno.py` (provider dir)

READ-ONLY, stdlib + row_extractor import only. Mirrors
`backfill_tables.resolve_docling_json` (reuse it via
`import backfill_tables as bt`; bt's helpers are import-safe without DB).
Flow: load regression corpus JSON (path from
`~/.cache/memogarden-recon/wrapped-cell-scan/regression-corpus.json`,
overridable `--corpus`), open core.db/soil.db via `bt.open_ro_sqlite`
(mode=ro URIs only), fetch each artifact by uuid (entity table,
`superseded_by IS NULL`), resolve docling JSON via
`bt.resolve_docling_json`, ALSO fetch the artifact's STORED tables[] (the
Tier-A suspects live in stored descs), run
`row_extractor.extract_tables_detailed` fresh, and report per corpus
entry: uuid + label + folded/not-folded booleans per suspect row key
(match folded rows against the 53 Tier-A suspect (table_fp,row_key)
pairs in `samples.json` tiers.tierA... — join key: artifact_uuid +
table_fp + row_key) + negative-control rows must show zero folds.
OUTPUT RULE: print uuid, table_fp, row_key (old and new when folded),
folded bools, counts ONLY — never print desc tails, ref values, amounts.
Docstring carries usage instructions. Exit 0 always; never writes.
For Tier-A counting: a suspect row "folds correctly" iff the fresh
extraction of its table yields a row whose (a) date+amount+direction
match the stored suspect row and (b) desc now carries a ref tail absent
from the stored desc. Negative controls (`14d5b125` One Account,
`bb15a7bf` COMBINE, `087cadb5` Debit 201901, `39e81c0b` Debit 202509):
assert zero `wrapped_refno_folded` anomalies.

## Tests (new file `tests/test_row_extractor_wrapped_refno.py`)

Style: mirror test_row_extractor.py helpers (`_cell/_grid/_table/_doc`),
extend `_table` to accept a bbox in `prov` and `_doc` to accept structured
texts entries `{"text": ..., "prov": [{"page_no": 1, "bbox": {...}}]}`.
ALL fixture values fabricated (`Ref No. : 00000000000000000000123456`
style, merchants like `EXAMPLE MART SINGAPORE`). Cover:
1. happy-path fold (UOB CC-shaped card_ledger: 3 sibling rows with refs +
   1 ref-less desc row; loose node below bbox → desc gains tail, raw_cells
   too, row_key changes vs no-node baseline, anomaly kind
   `wrapped_refno_folded` emitted once);
2. payment-kind exclusion (ref-less row `PAYMT THRU E-BANK (EP12345678)`
   → no fold, node flagged `wrapped_refno_unmatched`);
3. claimed-by-desc skip (node number already in a sibling desc → no fold,
   no anomaly);
4. multi-loose-node ordering (2 nodes → 2 distinct eligible rows in
   reading order);
5. no-sibling-convention no-op (table with zero ref-carrying rows → no
   fold);
6. in-grid continuation flag-only (grid body row blank date+amount with
   desc, in ref-convention table → `ingrid_continuation_suspect` anomaly,
   desc unchanged);
7. negative controls (no loose nodes → output identical to baseline
   extract_tables, zero anomalies; also plain texts entries without prov
   are ignored);
8. API-shape regression: `extract_tables` still returns bare list
   (backfill_tables compatibility), `extract_tables_detailed` returns
   both keys.

## REPAIR-PASS (2026-12-11, fourth session — TOOL LANDED, wet run GATED)

`repair_wrapped_refno.py` implemented on this branch (commits `ee3bc35`,
`6f963d7`, `23a1bd5`); tests `tests/test_repair_wrapped_refno.py` (31).
FULL provider suite: **335 passed** (304 pre-existing + 31 new), 4.7s.
The wet run is NOT executed here — the parent runs it after review.
Wet usage (mirrors `repair_statement_rows.py --apply`):
`PYTHONPATH=providers/docling-extractor <api-venv>/bin/python \
    providers/docling-extractor/repair_wrapped_refno.py --wet
    [--plan PATH | --samples PATH] [--data-dir PATH]`

Mechanism (per artifact): load plan join keys (uuid/table_fp/row_key —
from samples.json tierA or `--plan`) → resolve docling JSON read-only →
`extract_tables_detailed` fresh → match each stored suspect row to the
freshly folded row → PDF-verify needles via
`repair_statement_rows.verify_pdf` → fold the tail into the STORED row
(desc + strip-equal raw_cells cell + content-addressed new row_key) →
stamp `classification.tables_review` → `core.entity.update_data` +
`core._get_conn().commit()` PER ARTIFACT. ConversationLogs and everything
outside the artifact content update are untouched.

Live dry verification (read-only, 2026-12-11): **53/53 suspects derived,
51/51 artifacts would_apply**; new row_keys reproduce the harness ground
truth (1497e9cd rko→ctj + not→3d6, 1ba8010b bbd→m4u, 5d37b6bc 0vf→l1b,
9fd2935a 990→9f5 + rs0→li5). Output leak-checked: only uuid hex segments
contain digit runs — no ref values/amounts/labels printed anywhere.

Deviations from the sketch above (intentional, recorded):

1. **Detector-endorsed matching, not the harness's first-match scan.**
   Live dry exposed a wrong-twin hazard `_match_suspect` misses: artifact
   `61e90827` table `dmr` has a sibling row legitimately carrying its OWN
   in-grid `Ref No. :` tail on an IDENTICAL desc base as the suspect
   (stored `93i` vs suspect `9gd`, both "same merchant + same
   date/amount/direction"). First-match pairs the suspect with the wrong
   twin → would duplicate 93i's ref into it and re-key TWO rows to the
   SAME new row_key. The repair therefore requires the target fresh row
   to be endorsed by an actual `wrapped_refno_folded` anomaly: same-ord
   preferred (folds mutate descs in place, ords stable), unclaimed-
   endorsed fallback (one anomaly each for identical-base twins); a tail
   without endorsement is refused as `fold_unconfirmed`. The harness stays
   untouched (its fold-DETECTION job was correct; only repair routing
   needs the stricter pairing).
2. **Needle = digit run + merchant prefix**, not the full
   `Ref No. : <digits>` tail — pdftotext spacing/punctuation of the label
   varies across corpus families; the ~23-digit run and merchant prefix
   are invariant. Both needles must hit or the artifact is `verify_failed`
   (never touched).
3. **Stamp shape**: `classification.tables_review` =
   `{method: "agent-pdf-reference-fold", at, by: "zcode", tool, repairs:
   [{op: fold_refno, anomaly_kind, table_fp, old_row_key, new_row_key,
   ref_digits_len, raw_cells_matched, summary}, ...]}` — structured
   entries (not strings) so the old→new mapping is machine-readable for
   glossary/`stmt_row:` remap; `ref_digits_len` carries the LENGTH only
   (no digits/desc/merchant/amount — public repo). An existing stamp of a
   DIFFERENT family is preserved verbatim under `prior` (live artifact
   `1ba8010b` carries an `agent-pdf-reference` stamp from
   repair_statement_rows.py — verified in the DB); same-family stamps
   union-merge by (table_fp, old_row_key).
4. **CLI**: `--dry` is the DEFAULT (explicit flag accepted), `--wet`
   writes — differs from repair_statement_rows' `--apply` per task spec.
   Idempotency is per-row: the stamp gate runs BEFORE the stored-row
   lookup (post-repair the old row_key no longer exists in stored
   tables); an unstamped row already carrying a tail reports
   `already_folded` and never writes.
5. **Privacy**: plan entries keep ONLY the three join keys (samples.json
   desc/label/amount dropped at load); needles/digits live in memory only.

Test coverage (synthetic fixtures only): plan join-keys-only privacy,
fold re-derivation (incl. the twin-sibling regression for the dmr
hazard), fold op desc/raw_cells/row_key consistency, stamp
shape/prior-preservation/union-merge + privacy of the persisted stamp,
PDF-needle gating, idempotency, and FULL tmp-DB CLI runs — dry (keys-only
output + zero writes) and wet (real `system.core` `init_db` +
`entity.create` + per-artifact commit, second run skips, prior-stamp
preservation). Zero live data in tests.

Remaining (parent, after review): run `--wet` against the live corpus
(one commit per artifact; expect the entity_fts catch-up note), then
spot-check a couple of repaired artifacts against their PDFs. Tier B (26
rows) stays out of scope pending per-row PDF verification.
