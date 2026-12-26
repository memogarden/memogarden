# Recon: tada current shipped state (v2 roadmap input)

- **Date**: 2026-12-26
- **Repo**: /home/kureshii/ngjunsiang/tada (main checkout, branch `main`; stale worktrees ignored)
- **HEAD**: `8288510299bda15981edb6d6fafec9fa6c85fd66` — `8288510` "fix: discarded rejected CREATE tears down its ghost draft (memogarden#35 defer-reject)" (2026-12-26)
- **Latest CalVer tag**: `v2026.12.09`
- Read-only recon; no git mutations, no deletions.

## 1. Repo structure and post-2026-12-17 activity

Layout (npm workspaces):

- `packages/core` — `@tada/core`: pure domain (zod schemas in `src/types.ts`, command dispatcher in `src/commands/`, rollover, recurrence, **review**, follow-on chains)
- `packages/adapters` — FileStore + cached store + web-push notify engine
- `packages/web` — `@tada/web`: React UI (vertical timeline, review, detail card, session/companion lanes)
- `packages/electron` + `packages/electron-shell-template` — desktop (Core drain + TickTick sync)
- `scripts/` (e2e, systemd), `PRD.md`, `README.md`, `memogarden.app.yaml` (platform manifest)

Commits after 2026-12-17: **exactly one**.

- `8288510` 2026-12-26 — write-lane defer-reject ghost-draft fix (memogarden#35). Not Projects, not scheduling design.

Everything else in `git log -40` is dated 2026-12-17 or earlier and is the P4–P8 sync sprint (session adapter, companion webapp, delta walks, entity-change SSE merge `8b19de2`, CLI retirement `f0c38d6`) — matches the known 2026-12-17 state. Branch list (local + remote) contains **no Projects or scheduling branches**; locals are legacy feature branches (`feat/deferred-on-timeline`, `feat/series-*`, etc.), remotes are sprint branches.

## 2. Projects

**Not started.** Every "project" hit in the webapp source is either:

- TickTick-sync `projectId` (transitional sync in `packages/electron/src/ticktick.ts`, `packages/adapters/test/sync-reconcile.test.ts`), or
- the verb "project" (projecting Core replica rows onto tada Items — `packages/web/src/lib/session-lane.ts`, `mg.ts`).

No project association on tasks, no Projects tab (the topbar nav has exactly one tab: `review` — `packages/web/src/App.tsx:290-295`), no project entity rendering, no dormant/closed states.

**follows_from is single-valued everywhere in tada's data handling:**

- Domain: `followedFrom: Uid.optional()` — one uid, "Carried by the new item only; the reverse direction is computed by scanning" (`packages/core/src/types.ts:59-63`)
- Read side: `followedFrom: isUuid(data['follows_from']) ? ... : undefined` (`packages/web/src/lib/mg.ts:274`)
- Write side: `follows_from: item.followedFrom ?? null` plus a single `relations: [{relation_type: 'follows_from', target}]` entry (`packages/web/src/lib/session-lane.ts:157,189`)
- Electron lane mirrors it single (`packages/electron/src/mapping.ts`, asserted in `packages/electron/test/mapping.ts:131-134`)

## 3. Scheduling fields

**Partial — defer exists (as `appear_after`); schedule_on / defer_until / expire_on not started anywhere.**

tada domain item fields (`packages/core/src/types.ts:36-71`): `start` (naive local minute), `duration` (ISO), `appearAfter` ("Visibility gate: hidden from frame and timeline before this date"), `completedAt`, `reschedules[]`, `recoveries[]`, `recurrenceOf`, `followedFrom`. No expiry, no separate scheduled-vs-started pair.

Live behavior:

- **schedule/defer**: `op: 'defer'` sets `appearAfter` (`packages/core/src/commands/items.ts:301-304`); detail card shows "hidden until" row and validates "can't defer into the past" (`packages/web/src/components/ItemDetail.tsx:52,791`). Round-trips to Core in BOTH lanes: `appear_after: item.appearAfter ?? null` (`packages/web/src/lib/session-lane.ts:152`, `packages/electron/src/mapping.ts:74`).
- **No retire/renew on a date.** The only "retire"-adjacent behaviors: Recurrence series end by STAMPING `source_status: 'ended'` → rendered cancelled (`mg.ts:249-254`), and rejected-effect dead letters auto-retire their toast at 15s (UI-only, unrelated).

Schema side (`/home/kureshii/memogarden/schemas/task.yaml`, mirrored in `memogarden-system/system/schemas/memogarden/task.yaml`): data fields are `source_id, title, kind, status(confirmed|tentative), start_at, duration, time_zone, appear_after, notify, focus, tags, recurrence_of, follows_from`. **No schedule_on, no defer_until, no expire_on.** Task lifecycle ends in CONVERSION (Event fact + retire_entity), not a stamp — a renewal/expire design would interact with this conversion ontology.

## 4. Event reviews / timeline

**Partial — v1 daily review + unified timeline already exist; the v2 project-thread review does not.**

- **Review (v1)**: core op `review` (`packages/core/src/commands/queries.ts:186-235` `handleReview`) builds a per-day report — event rows with outcomes `done | cancelled | rescheduled | unreviewed | open`, floated rows from `recoveries`, and done snapshot entries. UI: `packages/web/src/components/ReviewView.tsx`, topbar `review` tab (`App.tsx:291`). Events are reconciled in review, NOT completed (`items.ts:155,292`: "events are reconciled in review, not completed"). This is day-reconciliation, unrelated to project threads.
- **Timeline (v1)**: `packages/web/src/components/TimelineView.tsx` — the vertical timeline IS the product view: one scroller, done days above the now divider, afloat frame pinned center, future days below. Tasks and events are the same `Item` type on it ("Every item — task or event — is a calendar-event record", README). No month-grid calendar view; day jumping via search/jump-to-day.

## 5. MemoGarden server side (quick)

- **follows_from**: single native string field only — `schemas/task.yaml:103-108` ("NATIVE predecessor uid… Written on the successor only; the reverse direction is derivable by query"). RELATIONS section: "None required v1. recurrence_of / follows_from are native references (promotable to relations when a consumer needs graph linkage)". `schemas/relations.md` has **no follows_from kind** (12 kinds, none follow/project). Multi-follows_from: **not supported** schema-side (`type: string`).
- **Project entity**: **does not exist.** Entity types (system `types/entities/`): agent, artifact, calendar, contextframe, conversationlog, entity, event, label, notification, operator, recurrence, scope, task, transaction, trigger, view, viewmerge. No project anywhere in api/system code (all "Project" hits are Project Studio). Footnote: `context_frame.project_uuid` exists (`schemas/sql/core.sql:203,217`) — attention-tracking ContextFrame column, not a Project entity/container. Scope entity DOES exist (`scope.schema.json`), so "projects acquire a Scope" composes with existing machinery.

## Verdict table (per roadmap bullet)

| Roadmap bullet | Verdict | Evidence |
|---|---|---|
| Projects (threads, Projects tab, project entity, dormant/closed) | **NOT STARTED** (both sides) | §2, §5 — no project code in tada; no Project entity in memogarden |
| Multi-follows_from (thread branch/merge) | **NOT STARTED** (schema says single string; tada reads/writes one uuid) | `types.ts:63`, `mg.ts:274`, `task.yaml:103` |
| schedule_on / defer_until / expire_on (retire/renew) | **NOT STARTED** (closest existing: `start_at` + `appear_after` defer gate; no expiry anywhere) | §3 |
| Event reviews (project-thread design) | **NOT STARTED** (but a v1 day-review flow exists — extend vs. build is a design decision) | §4 |
| Evolves into task-and-event timeline | **ALREADY THE V1 CORE VIEW** — unified vertical timeline renders tasks and events as one stream; v2 is evolution of this, not greenfield | `TimelineView.tsx`, README |

## Already exists — do NOT re-plan

1. **Unified task+event vertical timeline** (`packages/web/src/components/TimelineView.tsx`) — tasks and events are one Item stream; "task-and-event-focused timeline" is the shipped product view.
2. **Daily review flow with event reconciliation** (core `op: 'review'` + `ReviewView.tsx`; events reconcile, never complete).
3. **Defer** via `appear_after` visibility gate — domain command, UI ("hidden until"), schema field, round-trip through both sync lanes.
4. **start_at scheduling** with duration + time_zone conversion (naive-local ⇄ UTC).
5. **Follow-on chains** (single `follows_from`, PRD §10.32) with follow-on links in the detail card.
6. **Recurrence series** — Recurrence entity, kind-gated rendering (billy series excluded), series-end stamp → cancelled.
7. **P4–P8 sync stack** — session lane (pull + delta walks), write lane (outbox effects), companion webapp, entity-change SSE push, Electron Core drain, CLI/backend retirement (`f0c38d6`).
8. **Deep links** `/i/<uid>` on the platform webapp; offline-first posture (background-sync pull triggers).

## Open questions for planning

1. **Event reviews semantics**: does v2 "Event reviews" extend the existing v1 day-review (queries.ts) or introduce a new review surface? The existing review command is day-scoped with zero project awareness.
2. **contained_by endpoint types**: the registry pins `contained_by` as item → item (`schemas/relations.md` row 3). "Items are contained_by the Project" needs item → entity endpoints (open-vocabulary extension, `triggers` precedent) or a different kind — registry work is unpinned.
3. **appear_after vs defer_until**: `appear_after` is a pure visibility gate with no expiry semantics. Does v2 `defer_until` replace it, extend it, or coexist? And `expire_on` interacts with the Task conversion ontology (a Task never stamps terminal state — does expiry convert, retire, or mark?).
4. **Dormant computation**: "no updates in N days → dormant" needs an update-signal definition on Core entities (updated_at exists, but follow-on-task activity vs project-task activity may differ).
5. **context_frame.project_uuid** — prior art to build on, or unrelated attention-tracking machinery to leave alone?
6. **Task.status enum** is `confirmed | tentative` only; any v2 state (renewed, retiring, dormant-project membership) rides entity fields/metadata, not status — plan accordingly.
