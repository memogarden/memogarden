# Report — tada zz-prefixed test item cleanup (operator-directed)

Date: 2026-12-16 · Spec: `/tmp/billy52-specs/spec-tada-zz-cleanup.md` ·
Executor: zcode subagent (billy52 session)

## Summary

Enumerated zz-prefixed test items across both lanes (live Core via POST /mg
on the legacy X-API-Key lane; read-only sqlite
`file:/home/kureshii/.local/share/memogarden/core.db?mode=ro`), retired the
5 live zz Recurrences via the sanctioned `/mg forget` verb (soft delete only
— tombstone + supersession), and verified 0 live zz-prefixed Tasks and 0
live zz-prefixed Recurrences afterward. Nothing hard-deleted. Nothing not
zz-prefixed touched.

## Verb used (precedent note)

The spec pointed at the billy-importer as the retire precedent; that
importer's own header says "no retire lane this slice"
(`providers/billy-importer/billy_importer/provider.py:31`). The actual
`retire_entity` precedent lives in the provider run lane
(`memogarden-api/api/provider_runtime.py:781`, tada Task→Event conversion)
— and its docstring states it is "the exact mechanism /mg forget uses"
(fresh Tombstone + `core.entity.supersede`). The sanctioned operator verb
is therefore **`forget`**, dispatched as
`POST /mg {"op":"forget","target":"<core_uuid>"}`
(`api/handlers/core.py:475 handle_forget`). All writes went through that
verb only; no direct DB writes, sqlite was opened mode=ro, no kill/pkill
used.

## Found set (BEFORE any delete; both lanes agreed)

Live zz set — 5 Recurrences, 0 Tasks (case-insensitive `zz%` on
`data.title`; live Recurrence count 46, live Task count 73 at enumeration):

| uuid | type | title | created_at | source_id (native uid) |
|---|---|---|---|---|
| core_9c0331e6-1217-46de-aabc-d185f2bbd2ca | Recurrence | zz ui adopt | 2026-11-19T00:30:14.325970Z | 01a1aa9d-622f-7225-a144-4be72461c035 |
| core_bece08e7-85eb-463a-9fe0-6402971aa03c | Recurrence | zz adopt me | 2026-11-19T00:30:14.328292Z | 01a1aa9b-ed68-756d-878f-c3ae6da743ca |
| core_bd8ebaf3-5786-4592-a3f8-c3dc76d64491 | Recurrence | zz ui series | 2026-11-19T00:30:14.330945Z | 01a1a8e4-45bc-7316-8150-14bf2c56f094 |
| core_59f72dc4-e955-4c9a-bf68-b8cc6a3bf9bb | Recurrence | zz test series | 2026-11-19T00:30:14.333447Z | 01a1a8dd-daa0-707b-8e44-90e18b3714b1 |
| core_5e23e572-154e-4fd1-af23-bcae9cbe845f | Recurrence | zz test series (edited) | 2026-11-19T00:30:14.335974Z | 01a1a8dd-f61f-76b4-95bb-5837b604ee14 |

All 5 carry `source: "tada"`, tags `zztest` on three of them, empty scopes.

**Claimed occurrences:** `Task.recurrence_of` stores the Recurrence's
NATIVE uid (= `source_id`), not the entity uuid (task.yaml: "NATIVE uid of
the Recurrence") — the first occurrence cross-check matched on entity uuids
and was corrected to match on source_ids, title-agnostic. Result: **no
live Task (any title) claims any of the 5 zz series.** The only claim-Tasks
in history are two already-superseded zz Tasks (see below).

**Already-superseded zz history — left untouched (8 Tasks, all superseded
2026-11-19 during earlier testing churn, not live, cannot render):**

| uuid | title | superseded_by |
|---|---|---|
| core_9a89668c-8f32-4b2b-bbcb-29ac296da460 | zz layout check | 9d1472e5-7a83-431f-a65f-b1904959a410 |
| core_ab53b3e9-4c3e-4079-ad98-c9a322ecb14f | zz adopt me (→ series 01a1aa9b) | c19ed914-efcc-4a7a-80d9-73999e031ab7 |
| core_928a58b0-1037-4c32-801a-6a320ddd8ccf | zz ui adopt (→ series 01a1aa9d) | e35a560e-9d76-4920-afd4-67dc08411a9a |
| core_43a9de0b-5688-42ed-86d0-819c7add228e | zz adopt me | b8d15cae-d142-4d0c-af04-1d41f50eb4d8 |
| core_065f4a39-6943-4560-a001-ace30cd2ec0e | zz-verify deferred row (temp) | c6bf8ff6-a5c6-4347-aec9-2a69f66ea0d6 |
| core_80dda673-326f-432f-8801-3edd79dc4cd9 | zz lag-fix verification | d204b404-fe5a-48d8-b534-b382d2f2cfec |
| core_d470c95c-73ab-4a34-9dfb-c2fea7ffa8d1 | zz-test unified card | 972c8f38-7242-4d72-a72b-96f1df8396c5 |
| core_9e5bc5a2-fd8c-4d06-b1c6-99bedcd568ee | zz-test unschedule | 33b554d7-5223-4652-b9d4-a4c9346ee4ca |

No zz-titled rows exist in any other entity type (all-types sqlite scan).
Cross-check: every live sqlite zz row was also visible via the API lane (no
scope-visibility misses).

## Retire calls (order and rationale)

Because zero live claimed occurrences existed, the occurrences-first
ordering the spec anticipates had nothing to order — the 5 series were
retired directly, in the found-set order above. Each call:
`POST /mg {"op":"forget","target":"<uuid>"}` → fresh Tombstone as
`superseded_by`:

```
ok:True target:core_9c0331e6-1217-46de-aabc-d185f2bbd2ca title:'zz ui adopt' type:Recurrence result_superseded_by:core_bab7eff7-7a9b-498e-91e3-9887d9cff35f
ok:True target:core_bece08e7-85eb-463a-9fe0-6402971aa03c title:'zz adopt me' type:Recurrence result_superseded_by:core_20ca9273-7428-4593-b39e-4e01321858ab
ok:True target:core_bd8ebaf3-5786-4592-a3f8-c3dc76d64491 title:'zz ui series' type:Recurrence result_superseded_by:core_5abe7ad9-32c5-45e5-9b5f-fdc2ff58fe73
ok:True target:core_59f72dc4-e955-4c9a-bf68-b8cc6a3bf9bb title:'zz test series' type:Recurrence result_superseded_by:core_b82352ff-62f3-4717-ad54-b6b3cf9dd1dc
ok:True target:core_5e23e572-154e-4fd1-af23-bcae9cbe845f title:'zz test series (edited)' type:Recurrence result_superseded_by:core_ddfedbf5-ded5-43a5-b3dd-e00ba3753d8d
```

## Post-check (after)

- API lane `/mg query`: **0 live zz-prefixed Tasks, 0 live zz-prefixed
  Recurrences** (73 live Tasks — unchanged; 41 live Recurrences — down by
  exactly the 5 retired).
- sqlite ro: the 5 rows now `superseded_at 2026-12-16T13:27:24–25Z` with
  the tombstone uuids above; the 8 historical zz Tasks still carry their
  2026-11-19 supersession — untouched, as history.
- Occurrence re-check: still no live Task claims any retired series (no
  dangling claims created).
- Non-zz items (M1, SIMBA Seniors Plan, Eat grapes, NTUC groceries check,
  Review Rooot lighting quotation, Review Dec NR, …) untouched: live Task
  count identical before/after, and only the 5 named uuids were ever sent
  a write.

## Surprises / notes

1. Spec's billy-importer pointer: that importer has no retire lane this
   slice; the operative precedent is `provider_runtime._retire_entity`,
   which documents itself as "the exact mechanism /mg forget uses". Used
   `/mg forget` — no invented verbs.
2. `recurrence_of` matching must use the series' native `source_id`, not
   the entity uuid; first-pass check was corrected before any delete.
3. "zz adopt me" / "zz ui adopt" adoption experiments left no live claims
   on real tasks — nothing real points at a zz series.
4. 8 zz Tasks were already superseded history from 2026-11-19 testing;
   left as-is per soft-delete-only discipline (retiring them again would
   be a no-op at best).
