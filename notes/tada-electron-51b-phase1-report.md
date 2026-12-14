# Slice 5.1b phase 1 report — platform fact-drain lane (api + system)

Implementing session 2026-12-14. Implements ruling R1
(`notes/tada-electron-companion-fact-drain-ruling.md`) + design decisions
1–10 (`notes/tada-electron-51b-design-decisions.md`) + spec §7.3
(`plan/client_platform_specification_v0_1.md` lines 443–565). All work in
the two registered worktrees; primaries untouched; no merges to main.

## What landed

### memogarden-system — branch `feat/fact-drain-lookup` (off `40849fb`), pushed

Commit **`14418e2`** — "feat(soil): type-agnostic fact lookups for the
drain fact lane":

- `system/soil/database.py`: `Soil.find_fact_by_ref(ref_key, ref_value,
  include_superseded=False)` (`metadata.refs."<key>"` json_extract,
  regex-validated ref_key `^[a-z][a-z0-9_-]{0,63}$`) and
  `Soil.find_fact_by_source(source, source_id, day=None, item_type=None,
  include_superseded=False)` (`metadata.source` + `data.source_id` for
  Event / `metadata.task_source_id` for Note; `day` narrows on
  `metadata.day`; `item_type=None` = type-agnostic OR-match over both
  columns, a type restricts to that type's column, any other type is
  invalid input → ValueError). Both mirror
  `EntityOperations.find_by_ref` conventions: superseded-excluded by
  default, parsed-dict return (data/metadata JSON-decoded, uuid in
  stored `soil_`-prefixed form), loud ValueError on ambiguity and
  invalid input. Plus small private helpers `_row_to_fact_dict` /
  `_fact_source_column`.
- `tests/test_soil_fact_lookups.py` (new): 24 tests — ref hit/miss/
  type-agnostic/superseded-excluded (+ loud ambiguity when superseded
  rows participate)/ambiguous-ValueError/invalid-ref_key (6 charset
  cases)/empty-ref_value; source adopt via data.source_id (Event),
  metadata.task_source_id (Note), type-narrows-to-own-column,
  no-type-matches-either-column, day-narrow on recurring events,
  no-day-ambiguous → ValueError, miss variants, superseded excluded,
  invalid source/empty source_id/empty day/unknown item_type.

### memogarden-api — branch `feat/drain-facts` (off `ac67add`), pushed

Commit **`e2bdd2d`** — "feat(drain): fact lane — Event/Note records
drain into Soil with cross-lane adopt":

- `api/handlers/drain.py`:
  - `DRAINABLE_FACT_TYPES = frozenset({"Event", "Note"})` router —
    per-record type discriminator (decision 1); entity records take the
    unchanged entity path (existing drain tests green, `Task`/etc.
    still entities, entity results carry no `via`).
  - `_validate_fact_record`: op = `create` only (amend/other → rejected
    "facts are immutable"), closed payload shape `{data, metadata,
    canonical_at, relations}`, `data` dict required, metadata collision
    guards (`metadata.drain`, `metadata.refs.<app_id>`, non-object
    refs), `metadata.source` must equal `app_id` when present,
    canonical_at string check, relation-entry validation identical to
    entities.
  - Resolution per decision 4: (a) in-batch overlay → `find_fact_by_ref`
    → `duplicate` with `via="ref"`; (b) adopt via `find_fact_by_source`
    keyed on the PAYLOAD's importer identity (`data.source_id` for
    Event / `metadata.task_source_id` for Note, `metadata.day` narrow
    when a string) → `duplicate` with `via="adopt"`; ambiguity from
    either lookup → rejected (`"ambiguous …"`), never mint. (c) mint:
    `payload.data` untouched, metadata overlay = payload.metadata +
    `refs.<app_id>` + `_drain_provenance` block (same fields as
    entities), scope-consistent triage stamp (see finding below),
    `canonical_at` preserved or `realized_at`, `Fact` +
    `generate_soil_uuid` + `soil.create_fact`, fidelity `full`,
    `realized_at` now → `mapped` with `via="mint"`.
  - Facts mint inside `with get_soil() as soil: soil.write_txn()` around
    the fact-record loop — separate DB from `core.write_txn()`
    (decision 8). `handle_drain` partitions records by index (router),
    runs the entity loop in the core txn, the fact loop in the soil
    txn, and assembles results in request order. Separate per-lane
    overlays (entity plain uuids / facts `soil_`-prefixed) so a fact
    relation target can never resolve onto an entity uuid.
  - Fact relations (decision 7): overlay → `find_fact_by_ref` →
    type-agnostic adopt lookup → else `deferred` (entity deferral
    semantics verbatim: record not applied); `soil_`-prefixed targets
    existence-checked and passed through; `core_`-prefixed targets
    rejected outright (no legitimate fact producer; a defer would retry
    forever). The in-batch overlay records ADOPTED uuids as well as
    mints — a same-batch Note resolves its Event even when that Event
    was an adopt (this is what makes the feeder's Event→Note ordering
    work across the adopt path). Relation rows built exactly like the
    importer runtime: `SystemRelation(kind=relation_type,
    source/target_type="item", created_at=current_day())` — tada's
    `_RELATION_EPOCH` is `datetime(2020,1,1,UTC)`, identical to
    `system.soil.current_day()`.
  - `_result` gains optional `via` (additive; entity results unchanged).
- `api/handlers/soil.py` (`handle_query_facts`): dotted filter paths
  extended for nested keys — `-` joined to the field charset and each
  dotted segment individually double-quoted in the JSON path (see
  nested-path finding below).
- `tests/test_drain.py`: +30 fact-lane tests in 4 classes
  (Mint/Adopt/Relations/Validation) covering every case in the task
  spec: Event mint (metadata.refs/drain, canonical_at preserved, data
  untouched, triage stamp), canonical_at absent → realized_at, batch +
  in-batch replay duplicates with same uuid, mixed-batch request order
  (core_ vs soil_ globals interleaved), explicit payload scopes win
  (incl. explicit `[]`), cross-lane adopt, adopt replay-stable across
  batches, day-narrowed adopt, no-day ambiguity rejected (never minted),
  Note adopt via task_source_id+day, Note contained_by in-batch Event
  (relation row with soil uuids, both mapped in order), wrong-order
  defer → retry resolves, Note→adopted-Event as target (same batch),
  Note→importer Event via bare-target adopt (Event record absent),
  soil_-global passthrough + unknown-global reject, core_-target
  reject, deferred mints nothing across retries, amend rejected,
  Message rejected (unsupported fact type), metadata collision guards,
  metadata.source mismatch rejected, unknown payload field rejected,
  data/metadata/canonical_at/relations/client-timestamp shape rejects.
- `tests/test_semantic_api.py`: +1 nested-metadata-filter test
  (`metadata.refs.tada` hit/miss + dash-bearing `metadata.refs.my-tada-app`).

## Test counts

| Suite | Recipe | Before | After |
|---|---|---|---|
| memogarden-system | `cd /home/kureshii/.wt/system-51b && ./run_tests.sh` | 373 passed | **397 passed** |
| memogarden-api | `cd /home/kureshii/.wt/api-51b && PYTHONPATH=/home/kureshii/.wt/system-51b ./run_tests.sh` | 1211 passed | **1242 passed** (+30 drain fact, +1 nested filter) |

(Initial baseline attempts were red on BOTH suites — 373 errors / 1050
errors, all `FileNotFoundError` for the SQL schema — because a fresh
system worktree does not materialize the `system/schemas/memogarden`
submodule and the file-fallback's `<worktree-parent>/schemas` sibling
does not exist under `.wt/`. Fixed with `git -C
/home/kureshii/.wt/system-51b submodule update --init` — checkout at the
branch's pinned commit `efa8184`, verified byte-identical to the
primary's `/home/kureshii/memogarden/schemas/sql/{core,soil}.sql` before
any baseline was recorded. Nothing else environmental was touched; the
accidental empty `poetry run` venv created under the api worktree was
removed again — `./run_tests.sh` itself pins `VIRTUAL_ENV` to the
primary checkout's venv per its worktree-aware header.)

## Scope-consistency finding (decision 9)

Trace of `providers/tada-importer` → `api/provider_runtime.py` for a
tada Event/Note fact: `translate.py` yields no `metadata.derived_from`,
`parent_uuid`, or `email_uuid`, so `_inherit_derived_scopes` and
`_inherit_parent_scopes` are both no-ops; the outcome comes entirely
from `_apply_scope_policy` — payload has no `metadata.scopes`, so
`_match_policy_scope` returns the policy default, whose ratified
fail-closed value is `"triage"` (RFC-011 §4.8, 2026-11-12), resolved by
`_make_scope_resolver` → `utils.scope.resolve_scope_ref` (builtin alias
"triage" → Scope label "Triage / Untrusted"); unresolved → the fact is
left unscoped with a logged miss. Explicit `metadata.scopes` in a
payload wins untouched (SG-7, incl. explicit `[]`).

Implemented mirror: on mint, if the effective metadata has no `scopes`
LIST, the handler stamps `metadata["scopes"] = [resolve_scope_ref(core
._conn, "triage")]` — the ONE shared ref grammar, the same fail-closed
default, same leave-unscoped-on-miss posture (warning logged). Explicit
payload scopes pass through untouched. Verified by test
(`test_event_mints_mapped_with_metadata_refs_and_drain` asserts the
exact triage uuid; `test_explicit_payload_scopes_win_over_triage`).

Documented limitation: the drain lane consults neither the registered
provider manifest's `scope_policy` rules nor per-account overrides —
the drain protocol has no provider/account context (app_id is not a
provider identity), and inventing that mapping would be a new scope
mechanism, which decision 9 forbids. For tada-as-registered (no
manifest/account policy) the outcomes are identical; if an operator
later sets a tada scope_policy, importer facts follow it while
drain-minted facts go to triage — flagged here for the operator.

## Nested query_facts finding (decision 13)

The existing dotted-path builder passes `metadata.refs.<app_id>`
through as `$.refs.<app_id>` — nested keys were NOT flattened, and
SQLite (3.55, both pythons here) resolves such paths for plain labels.
BUT the filter-field regex `[A-Za-z_][A-Za-z0-9_.]*` rejects dash
segments, and the app_id grammar (`[a-z][a-z0-9_-]{0,63}`) allows
dashes — so the remap re-derivation query worked for `tada` but 400'd
for any dash-bearing app_id. Minimal extension applied (same slice,
per decision 13): `-` added to the field charset and each dotted
segment individually quoted (`$."refs"."my-tada-app"`); quoted labels
are valid for every charset the regex admits and quotes themselves are
excluded, so the quoting cannot be escaped. Existing single-segment
filters (`metadata.status`, plain data fields) are unaffected — all
pre-existing query tests pass. Test pins both the plain and dashed
forms.

## Deviations / judgment calls vs decisions 1–10

1. **Fact payload is a CLOSED shape** — unknown payload keys are
   rejected ("unknown payload field(s) …"). Decision 2 enumerates the
   payload fields; the mint would silently DROP an unknown key (a
   typo'd `canonical_at` would corrupt fidelity invisibly), so the
   closed reading is enforced rather than assumed. Feeder shapes
   (decision 12) are unaffected.
2. **In-batch overlay records ADOPTS, not only mints.** Decision 7's
   chain (overlay → find_fact_by_ref → adopt-lookup) cannot resolve a
   composite internal uuid like `<uid>::<day>` against an importer-lane
   target keyed on the raw `data.source_id` — recording the adopted
   uuid under the record's own internal uuid at resolve time closes
   that gap and is what makes the feeder's same-batch Event→Note
   ordering work when the Event was adopted. Tested
   (`test_note_relation_to_importer_event_adopted_as_target`), plus the
   bare-target variant (`…_without_its_record`) which exercises the
   decision-7 adopt-lookup directly.
3. **Ambiguous relation target → rejected (terminal), not deferred.**
   Decision 5's "ambiguous → rejected, NEVER mint-on-ambiguity" is
   applied to targets too; a defer would retry forever without
   converging. The record is still not applied (no partial state).
4. **`core_`-prefixed fact-relation targets are rejected** (not
   deferred): fact remap VALUES are `soil_`-prefixed (decision 12), so
   such a target has no legitimate producer; the entity lane likewise
   rejects unknown globals.
5. **`payload.data` is not collision-guarded** (no `refs`/`drain`
   checks on data): decision 2 guards metadata only, decision 3 keeps
   data untouched, and facts keep their idempotency key in metadata —
   a data-level collision cannot corrupt the mapping. The app-side
   feeder bug-guard (decision 15) covers the wire.
6. **Adopt `source_id` comes from the payload** (`data.source_id` /
   `metadata.task_source_id`), per the phase-1 spec's resolution order
   ("source_id = data.source_id for Event / metadata.task_source_id for
   Note") — the feeder's deterministic internal uuid `<uid>::<day>` is
   the REF key only; the importer identity is the payload's own field,
   which is what makes adopt lane-order-independent at all.

## State

- Branches pushed: `memogarden-system` `feat/fact-drain-lookup`
  (`14418e2`), `memogarden-api` `feat/drain-facts` (`e2bdd2d`). No
  merges to main, no pushes to main.
- Worktrees left registered in awt (`system-51b`, `api-51b`) with
  clean `git status` (system's schemas submodule checkout is untracked
  materialization at the pinned commit; gitlink unchanged).
- E2E (decision 19) not started here — this report covers phase 1 only;
  the `API_REPO`/PYTHONPATH worktree pointers in decision 19 are now
  real (this suite ran exactly that way).
- Untouched per fences: `tada.service`, `~/.local/share/tada`, prod
  :7400, CF/tunnel/config state.
