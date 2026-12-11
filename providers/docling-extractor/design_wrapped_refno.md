# Design note — wrapped-cell Ref-No rectification (issue #30, extractor half)

Branch: `fix/row-extractor-wrapped-refno` · worktree
`/home/kureshii/memogarden-wt-wrapped-refno` · awt-registered (zcode).
Scope: detection in `row_extractor.py` + tests + read-only verification
harness ONLY. No repair execution, no HANDOVER.md, no doc_class/dispatch
edits, no real ref numbers/amounts committed anywhere (public repo).

## STATE (2026-12-11, second session — implementation written, shell bricked by host memory thrash mid-verification — handoff)

Branch: `fix/row-extractor-wrapped-refno`, worktree
`/home/kureshii/memogarden-wt-wrapped-refno`, awt claim LIVE (heartbeat
done at session start). `git merge main --no-edit` DONE clean (brought in
enrollment docs, doc_class fix, #29 remediation merge; NO conflicts).

Done (all on disk, NOT YET COMMITTED — `git status` shows:
modified row_extractor.py; untracked tests/test_row_extractor_wrapped_refno.py,
verify_wrapped_refno.py; modified this design note):
1. `row_extractor.py` implemented per pinned spec below: wrap constants
   (`_WRAP_REF_VALUE_RE`, `_WRAP_SLACK_PT=8.0`, `_REFLESS_ROW_EXCLUDE_RE`
   covering paymt/payment/thank-you/rebate/fee(s) with word boundaries),
   `_bbox_edges` (dict shape + docling 4-list [l,t,r,b]; non-BOTTOMLEFT
   origin → None → silent skip), `_apply_wrapped_refno_folds` (H6
   association rule, sibling-convention gate from drafts, eligible =
   ref-less + not excluded-kind, reading-order nodes descending t each
   claiming the bottom-most remaining eligible row, claimed/grid/dup/doc-
   level `claimed_digits` skips, `wrapped_refno_unmatched` only when node
   adjacent+unclaimed but no eligible target; rule-3 no-convention skip is
   SILENT), and the 3-phase `_extract_tables_impl` (draft rows → fold →
   row_key derivation) + thin `extract_tables` wrapper (bare list kept) +
   new `extract_tables_detailed` → `{"tables", "anomalies"}`. In-grid
   continuation flag wired into BOTH skip branches (balance no-movement +
   card amt-None; card iso/desc computation moved BEFORE the amt skip —
   pure move, behavior preserved). Read back post-edit: file intact.
2. `tests/test_row_extractor_wrapped_refno.py` written (17 tests, ALL
   synthetic fixtures — zero-padded digit runs + EXAMPLE-* merchants).
3. `verify_wrapped_refno.py` written per harness spec + `--all-tier-a`
   flag (only 16/53 Tier-A rows live in the 19-artifact corpus — 14 of 19
   corpus artifacts carry Tier-A rows; corpus uuids verified joinable;
   all 4 negative-control uuids ARE in the corpus). UNTESTED — see below.

BLOCKER — do this first next session:
- Bash died mid-session (host memory thrash): every command now exits 1
  with no output, even `/bin/echo`, sandboxed and unsandboxed. Do NOT
  retry-storm; if the shell works again, proceed.

First actions next session:
1. Run ONLY the new test file:
   `PYTHONPATH=/home/kureshii/memogarden-wt-wrapped-refno/providers/
   docling-extractor /home/kureshii/memogarden/memogarden-api/.venv/bin/
   python -m pytest /home/kureshii/memogarden-wt-wrapped-refno/providers/
   docling-extractor/tests/test_row_extractor_wrapped_refno.py -q`
2. DEBUG BEFORE ANYTHING ELSE: last observed run (mid-thrash, treat with
   suspicion but verify) reported `7 failed, 10 passed`: failed = happy,
   payment, rebate+fee, duplicate-nodes, two-nodes, in-grid,
   api-shape; passed = all guard/negative tests (which pass trivially if
   tables/anomalies come back empty). Two observed sites:
   `test_...wrapped_refno.py:308 IndexError` (in-grid test, `out["tables"][0]`
   — suggests tables EMPTY for that fixture) and `:420 assert
   detailed["anomalies"]` empty. BUT static re-read of the intact
   row_extractor.py says the CC fixtures classify as card_ledger (header
   ["Transaction Date","Post Date","Description","Amount (S$)"] → Path 2:
   date_idx 0, desc_cols [2], amt_idx 3 — no _NON_LEDGER_HEADER_MARKERS
   hit) and the happy path SHOULD fold. First probe (3 lines):
   extract_tables_detailed(_cc_doc(HAPPY_ROWS, nodes=[_loose_ref(
   REF_NODE_A)]), period="2026-07") → print len(tables), rows, anomalies;
   then classify_ledger_table verdict for the fixture grid. Suspects
   ranked: (a) environmental/stale state in that run — the run happened
   as the thrash began, and exit-120-style weirdness followed it; (b) a
   real logic bug my re-read missed. Decide from live output, do not
   assume either.
3. After green: full provider suite (287+ tests + these 17) with the
   PYTHONPATH invocation in §Tests; then run the harness (§ below) with
   default corpus AND `--all-tier-a`; record fold counts here; commit
   incrementally; heartbeat/deregister awt.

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

## Proposed Tier-A repair pass (LATER, gated — 1 paragraph)

After the extractor lands green: a `repair_wrapped_refnos.py` mirroring
`repair_statement_rows.py` exactly — hard-coded plan generated from the
53 Tier-A rows, per-artifact ops `op = fold_refno(table_fp, row_key,
ref_digits)` each guarded by `verify_pdf_contains` needles
(`Ref No. : <digits>` + merchant prefix) run through
`pdftotext -layout` (reuse `repair_statement_rows.verify_pdf`), applied
only on needle success, stamping `classification.tables_review`
(method `agent-pdf-reference-fold`, by zcode, repairs summaries + old→new
row_key mapping for glossary remap), committing per artifact, idempotent
on identical stamps. Desc repair changes content-addressed row_key — the
stamp MUST record old→new (scan report §5.3: meaning travels on the row
dict; stmt_row pointers live only in the Q&A ConversationLog). Tier B (26
rows) stays untouched pending per-row PDF verification.
