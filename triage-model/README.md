# Triage decision model

Classifies triage-queue trees into the operator's scope ontology (or
`unclassified`, or nothing = escalate) and feeds recs to the operator
console (`GET /api/v1/triage` badges, `GET /api/v1/triage/eval` tracker).
**Unit = the provenance tree, not the item** (RFC-017 §4.8, cutover
2026-12-07): one rec per tree, gold keyed by tree (a real-world document
votes once), eval at tree granularity.

## Ecosystem (what lives in this folder + where it plugs in)

| piece | role |
|---|---|
| `build_trees.py` | tree-level dataset builder — SERVER venv, imports the canonical provenance graph (`api.provenance._load_graph`); writes `gold_trees`/`pool_trees`/`tree_manifest` |
| `recommend.py` | sidecar generator (see Production below); writes `nn_dist` per entry (cosine distance to nearest decided anchor — the exploration signal, 2026-11-24; the routine gate since 2026-12-07, see Production) |
| `extend_train_cache.py` | run between `build_trees.py` and `recommend.py`: append new gold trees' embeddings to the frozen train cache — skipped = new decisions silently never vote (round-4/5 lesson: the gap hit 1,578 members) |
| `eval_round.py` | offline round eval BEFORE the next regen: scores decisions since `generated_at` against the frozen sidecar (same join as the tracker, full round; `--recs PATH` scores dev sidecars; targets resolve to canonical trees via `tree_manifest.json`) — regen resets the tracker window (round-4 lesson) |
| `build_dataset.py` | legacy r≤9 ITEM-era builder — kept for history; do NOT run for v4 |
| `smoke_trees.py` | 12 synthetic-DB scenarios for `build_trees.py`; run under the server venv: `.venv/bin/python -I smoke_trees.py` |
| `eval_matrix.py`, `results/` | offline evaluation artifacts |
| `family_reset.py` | ONE-TIME (executed 2026-11-22): reset never-labeled parents of triage attachments into Triage via batch `/mg amend` |
| `ontology.py` | the operator ontology — authoritative criteria text |

Search embeddings (`build_search_index.py` / `embed_daemon.py`) moved to
the memogarden-search repo (`memogarden-embed.{socket,service}`).

Console integration (memogarden-api): `/api/v1/triage` rec badges +
`/api/v1/triage/eval` agreement tracker + `/api/v1/items/search`
(semantic mode → memogarden-search) + `/item/<uuid>` inspector. Docs:
`~/memogarden/docs/api.md` §"Decision-model recommendations + item URLs";
history in sysinfo `incidents/2026-11-22-triage-decision-model.md`.

Sidecar entries carry `gate: pass\|escalate` (binary per the operator
verdict; routing on escalated items = suggestion only) and `soft: true`
for low-confidence leans (display-only, never in the eval). Keyed by
ORIGIN uuid (`soil_`-prefixed; canonical = lexically smallest), published
under ALL of the tree's origins (alias keying) — the queue joins
`origins[0]`, the tracker joins the origin the Action named. Alias
expansion only publishes entries that exist, so absence (escalation)
stays meaningful. Eval joins are tree-granularity on both sides:
`amend` + `decide` Actions resolve any member/origin target through
`member_to_origin` (`tree_manifest.json`); a tree decided twice scores
once, latest wins.

## Production (v4 tree model, RFC-017 §4.8 — cutover 2026-12-07)

- **Model**: `bge-knn5` ALONE — kNN (k=5, sharpened distance weights) over
  bge-small-en-v1.5 embeddings of the operator's gold decisions; regex
  opt-in only (`--with-regex`, item-era verdict).
- **Binary gate semantics**: `gate: pass` = confident unclassified
  (bulk-clearable); `gate: escalate` = needs human (pred/confidence there
  = router SUGGESTION; 4-scope routing secondary). ⚠️ `pool_size` counts
  TREES; `gates` counts canonical entries only (pre-alias).
- **Two tiers**: `conf >= τ` hard rec (badge + apply, counts toward the
  eval); `τ-0.2 <= conf < τ` soft lean (muted `✦?`, display only). τ=0.5
  shipped. No backfill (2026-11-22): pass items keep the flash UX until
  confirmed. Below τ-0.2 escalates with NO output at all — the docs always
  said so, but pre-2026-12-07 code actually emitted a soft entry for every
  sub-τ item; the discrepancy was closed 2026-12-07 (floor now enforced).
- **Routine radius (ρ=0.10, operator ruling 2026-12-07)**: the model is a
  ROUTINE detector — it follows prior classifications ONLY for
  template-following items; anything beyond routine lands in triage on
  the shadow of a doubt (no recommendation at all). Measured basis
  (cached embeddings + live sidecar): LOO hit median nn_dist 0.007 vs
  miss median 0.213; band correctness <0.10 → 93–100%, 0.10–0.20 →
  64–74%, >0.20 → 19–26% — the cliff sits at 0.10. Selection:

  | entry | requires |
  |---|---|
  | hard rec | `conf >= τ` AND `nn_dist <= ρ` (gate pass additionally requires `pred=unclassified`) |
  | soft lean ✦? | `τ-0.2 <= conf < τ` AND `nn_dist <= ρ` |
  | (none) | anything else — lands in triage, operator decides unaided |

  OOD types (not Email/File/Document, e.g. Message) are never hard: soft
  lean only, same radius and floor conditions. Regex entries (rule
  matches, no `nn_dist`) are exempt from the radius; `--rho 1.0` =
  legacy no-radius behaviour (minus the soft floor, which is enforced as
  documented). Revisit ρ via the console eval tracker, not by taste.
- **Sidecar**: `~/.local/share/memogarden/triage-model/recommendations.json`
  (atomic; mtime pickup; `MEMOGARDEN_TRIAGE_RECS` overrides; doc has
  `"unit": "tree (RFC-017 §4.8)"`); `nn_dist` powers `?sort=explore`
  (farthest-from-decided first).
- Calibration history (item-era): every logreg head squashed/collapsed
  (recommend-mb-*.log); kNN needs none of that — seconds warm.
- ⚠️ Item-era caches dead for the tree model (`bge_train_emb.npz` etc.
  untouched): tree caches are `bge_trees_{train,pool}_emb.npz` (+ metas)
  and `evalmat_bge_trees.npz`.

## Regenerate after a triage session (seconds warm once caches exist)

```bash
cd ~/memogarden/triage-model
python3 -I eval_round.py                          # 1. record the round's numbers (pre-regen only!)
~/memogarden/memogarden-api/.venv/bin/python build_trees.py   # 2. SERVER venv — rebuild tree gold/pool from the canonical provenance graph
HF_HOME=$PWD/hf-cache .venv/bin/python extend_train_cache.py bge-small   # 3. append new gold-tree embeddings (NECESSARY — round-4/5 lesson)
HF_HOME=$PWD/hf-cache .venv/bin/python recommend.py bge-small --tau 0.5  # 4. regenerate sidecar (atomic swap; api picks it up by mtime)
```

- Step 2 MUST run under the SERVER venv: it imports the canonical
  provenance graph, so tree identity matches the console queue/decide
  machinery exactly. Everything else stays in triage-model's `.venv`.
- Dev/agent runs: `TRIAGE_MODEL_DATA=<scratch dir>` overrides the dataset
  dir; `recommend.py --out PATH` overrides the sidecar target — default
  is the LIVE sidecar, never point dev runs at it.

## Dataset (details live in `build_trees.py`'s docstring)

- **gold = 6,164 trees**: unclassified 5,597 / Finances 311 / Household
  198 / Personal 39 / NS 19 (NS = r9's 19 anchors exactly; Finances folds
  r9's 382 item-votes into 311 trees). Split 4,982/1,182 — eval =
  unclassified only, template-bucket leakage-aware per tree.
- **Label = ORIGIN authority + contradiction guard**: uniform manual label
  on all origins → that label, UNLESS any member votes differently (then
  review, not gold). Explicit-`[]` → unclassified; legacy per-item
  cascade stamps (never-labeled origins + uniform manual member votes)
  still anchor; anything mixed → review.
- **Pool = the unified queue's predicate in lockstep**: undecided ∧
  uniform-or-single ∧ not deriving (§4.5 gate) → 3,292 trees (console
  queue minus chat-domain).
- **Excluded by ruling**: Message facts (chat-domain — cascade stamps
  live in the Public/NYJC heuristic space; had inflated NS gold 18×) and
  entity origins chats/calendars/tasks (no recs; decided via the decide
  verb, no ✨ marks).
- **Representative = origin text** (sender/subject/body, File filename)
  **+ the head of the tree's nearest live Artifact content** (docling
  markdown lane) — the signal r9 never had: 310 File golds anchor on real
  statement content now.

## Results (2026-12-07 tree-granularity eval, bge-small kNN-5)

`results/re-verification_bge_trees.json` (LOO excludes EVERY corpus copy
of the query tree — manual trees sit in train AND scoped, and a
scoped-index-only exclusion let the train copy self-vote; found
cross-checking the P3 anatomy, 2026-12-07):

- Unclassified holdout **94.7%** (1,182 eval trees; clean by construction).
- Scoped recall under the PRODUCTION corpus (unclassified prior included):
  **87.1%** — Finances 98.1% (n=311), Household 79.3% (n=198), NS 73.7%
  (n=19), Personal 46.2% (n=39).
- Scoped-only corpus (prior excluded — "how do scoped neighbours vote"):
  94.5%; the gap is the 90%-unclassified prior flattening small classes
  once the same-document duplicates are gone.
- Escalate curve τ=0.5 → 99.5% coverage @ 92.4% precision; τ=0.9 →
  91.4% @ 95.2%.

Vs the r9 ITEM-era run (`results/re-verification_bge.json`: scoped LOO
98.3%, uncls holdout 93.3%): r9's scoped number had the SAME self-vote
construction, so both of its absolutes were inflated; the honest
comparison is the holdout (93.3% → 94.7%) and the per-class recall above.
Finances held ~99% across both units because of the content lane.

**Router anatomy (2026-12-07, operator input wanted)**: under the
production corpus the weak classes are Personal (46.2% recall, most
misses predict Household) and NS (73.7%, n=19) — Household lands mid-pack
at 79.3%, losing mainly to unclassified-prior votes, with a
Personal↔Household semantic overlap behind the rest. The ontology
boundary (Personal "legal wills, sensitive family matters" vs Household
"family events, helper admin") and any anchor expansion are the
operator's call — thresholds are revisited via the console eval tracker,
not by taste.

History — 2026-11-22 item-era matrix (616 held-out decisions; absolutes
leakage-inflated — the honest number is the console tracker, first 100
operator decisions on non-escalated trees):

| model | latency p50 | peak RSS | curve (coverage @ precision) |
|---|---|---|---|
| regex rules | 0.6ms | ~0 | 23% @ 87% |
| d1-omni-600M zero-shot + granularity post-rule | 3,455ms | 1.8GB | 29% @ 94% (τ=0.7) |
| ModernBERT-base + logreg | 232ms | 2.2GB | 62% @ 96.5% (τ=0.6) |
| bge-small + logreg | 121ms | ~0.5GB | (inflated — near-duplicate leakage) |

## Known behavior

- 16 rec-less Message-single cards (12-01 orphans) + 7 entity cards in
  the queue: deliberate — no recs by ruling (exclusions above).
- ⚠️ `extend_train_cache.py` skipped = new gold silently never votes
  (round-4/5 lesson).
- ⚠️ `eval_round.py` BEFORE regen, or the window is gone (round-4 lesson).

## Ontology (authoritative source: operator, refined 2026-11-21/22)

In `ontology.py` — classification = sensitivity/work-context partition,
unclassified is a positive class (cycle notifications, newsletters,
existence-only gov notices), NS requires unit-material or embedded
specifics (granularity rule), household context beats financial substance,
sensitive helper docs flagged within Household. Rules baseline in
`rules_baseline.py` (kept as the instant fallback path).
