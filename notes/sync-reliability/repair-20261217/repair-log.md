# Repair log — 2026-12-17: resurrection repair via /mg verbs (not direct-DB)

Operator-approved (AUQ 2026-12-17): retire the contradicting done-float
rows, stamp the ended series. Executed via the PLATFORM'S OWN VERBS
(`POST /mg forget` / `POST /mg edit` with the operator-grade agent key) —
NOT direct DB — so the hash chain, change_log, delta cursor, and tombstone
machinery all stayed canonical. Pre-state of all rows:
`pre-state-5-rows.txt` (same dir).

## Actions

| row | what | op |
|---|---|---|
| `2843b407` Buy travel insurance (lane-era) | superseded via forget (tombstone created) | forget ✓ |
| `3cb82b01` laundry detergent (lane-era twin, re-created 12-16 23:34 UTC) | superseded via forget | forget ✓ |
| `5aa0b238` laundry detergent (importer-era ORIGINAL — duplicate twin) | superseded via forget | forget ✓ |
| `b420c34e` Review Rooot lighting quotation (lane-era) | superseded via forget | forget ✓ |
| `8591dfa7` Eat grapes (series) | `set {status:'cancelled', source_status:'ended'}` | edit ✓ |
| `144eb6a6` Change toothbrush head (series, tada_source=ticktick) | same edit | edit ✓ |

Verified live after: title queries for the floats return total 0; both
series read `cancelled` / `ended`. The operator's next companion walk
converges the UI (P1 deletion reconciliation drops the retired rows from
replicas; §10.54 stops occurrence generation on the cancelled templates).

## Findings recorded during the repair

1. **Duplicate-by-recreate** (new defect, follow-up): lane CREATEs mint
   even when an importer-era entity already holds the same native uid —
   "laundry detergent" existed twice (Dec-7 importer row + 12-16 lane
   re-create, identical `source_id`). The native-uid adopt (api `f2f038f`)
   covers AMENDS only; create-side adoption is the follow-up. Retired both
   twins here.
2. The completion amends on the floats drained with `status: confirmed`
   and refs backfilled — the adopt path worked; the payload was
   completion-blind (the spec below fixes the translation).

## Rollback

- Floats: each forget created a Tombstone entity and set
  `superseded_by = <tombstone uuid>` on the row. Rollback = direct DB:
  `UPDATE entity SET superseded_by = NULL, superseded_at = NULL WHERE uuid
  IN (<4 row uuids>); DELETE FROM entity WHERE type='Tombstone' AND uuid
  IN (<the tombstone uuids>);` — tombstone uuids recoverable from
  `superseded_by` before deletion (also in the change_log `insert` rows at
  repair time ~2026-12-17T02:1xZ). The 4 rows' pre-state data is verbatim
  in `pre-state-5-rows.txt`.
- Series: rollback = `UPDATE entity SET data = json_set(data, '$.status',
  NULL) ...` — simpler: `json_remove(data, '$.status', '$.source_status')`
  for both series uuids.
