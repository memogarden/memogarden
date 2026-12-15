# Notification trigger syntax v0.1

`provisional(2026-12-15)` — S0 output of the unified-notification-layer
Slice A (`notes/unified-notifications-slice-a-spec.md`). Owner of record:
the design memo `notes/unified-notifications-design-memo.md` (§4 Trigger
contract, §7 Control semantics) — AUTHORITATIVE wherever this doc and the
memo disagree. This doc pins the concrete condition/action grammar for
memo §4's required vocabulary so that N1's `trigger.schema.json`, N2's
fail-closed verb validation, and N3's evaluator all enforce ONE syntax.

**v0.2 (2026-12-15, same day — operator syntax direction applied):**
actions are VERB-GENERIC (§3 — `{verb, args}` on the `/mg` namespace;
notify family = the v1 execution allowlist) and the event conditions are
pinned as three first-class kinds (§2.2 `on_fact` / §2.3 `on_entity` /
§2.4 `on_relation` — shapes VALIDATED, evaluation unimplemented,
create-side rejected until the on_event slice lands). v0.1's
`kind: "notify"` action shape RETIRES pre-deploy (nothing ever served —
free change). Change-log §8.

Scope: `at_time` conditions ONLY are implemented in Slice A.
`on_event` is **documented and RESERVED** (memo §10: lands after
`at_time`); `digest` on_miss, webhook / `/mg`-write actions are reserved
vocabulary — validators must reject them fail-closed (the
caps-without-routes lesson: never accept syntax no route can execute).

## 1. The Trigger entity shape (data contract summary)

A Trigger is a Core entity (`_type: "Trigger"`). Natural key:
`{creator, source_key}` (memo §4). Required-ness is pinned so the upsert
contract's key-fields-non-null rule is satisfiable: `creator` and
`source_key` MUST be present, non-null, non-empty strings in the create
payload (runtime-enforced, not schema-enforced — notification.schema.json
precedent).

```json
{
  "creator": "tada",
  "source_key": "task-123:start",
  "target_uuid": "core_0f0e1d2c-3b4a-4c5d-8e9f-0a1b2c3d4e5f",
  "mode": "once",
  "condition": {
    "kind": "at_time",
    "at_time":   { "kind": "target_field", "field": "start_at" },
    "while":     { "field": "notify", "equals": true },
    "on_miss":   "drop"
  },
  "action": {
    "verb": "notify.create",
    "args": {
      "title": "Task due: {target.title}",
      "body": "{target.title} — {target.start_at}",
      "open_path": "/apps/tada/tasks/{target.source_id}",
      "priority": null
    }
  },
  "status": "armed",
  "status_reason": null
}
```

Field table (top-level `data` fields):

| Field | Type | Required at create | Notes |
|---|---|---|---|
| `creator` | string | yes, non-null | The acting principal (lane-bound: enrolled key → enrollment name, BFF session → `/apps/<slug>/` slug, agent-bound key → Agent label; operator lane → explicit). Natural-key half. The reserved principal `control` names memogarden-control's evaluation-state lane. |
| `source_key` | string | yes, non-null | Creator-chosen stable id; makes re-creates idempotent. Natural-key half. SHOULD be stable across the app's own re-syncs. |
| `target_uuid` | string (`core_`-prefixed) or null | required for `target_field` / `recurrence_slot` conditions; null-legal for `absolute` | The attention referent — the live entity the condition reads. |
| `mode` | enum `once \| every` | no (default `once`) | `once` = one execution → `fired`; `every` = re-arms after each execution (repeating / class-level matches). `recurrence_slot` conditions ignore it (per-slot re-arm). |
| `condition` | object | yes | Grammar §2 — kinds `at_time`, `on_fact`, `on_entity`, `on_relation` (the `on_*` kinds create-REJECTED until their evaluator lands, §2.2–§2.4). Fail-closed validation. |
| `action` | object | yes | Grammar §3 — verb-generic `{verb, args}`; v1 execution allowlist = the notify family. |
| `status` | enum `armed \| fired \| cancelled` | create always mints `armed` | Writer partition (memo §4): the creator owns intent + the cancel transition; Control owns evaluation stamps (`fired`, auto-cancel). |
| `status_reason` | enum `app_cancelled \| resolved \| superseded` or null | no | Set with a terminal status. |
| `refs` | object | no | Creator-local cross-references (free-form, `refs.<system>` house pattern). Never part of the key. |
| `scopes` | array | no | Runtime scope labels (entity convention, `data.scopes`). |

Derived/runtime notes: `created_at`/`updated_at`/`hash`/`version` ride the
entity machinery. Recurring timing lives in the condition expression
(recurrence-derived slots re-arm by re-evaluation) — there is NO separate
recurrence field (memo §4).

## 2. Condition grammar

`condition.kind` ∈ {`at_time`, `on_fact`, `on_entity`, `on_relation`} —
anything else is a validation failure (400, fail-closed). Slice A
implements `at_time` EVALUATION; the three `on_*` kinds are shape-pinned
below but create-REJECTED with distinct reserved codes
(`reserved_on_fact` / `reserved_on_entity` / `reserved_on_relation`)
until the on_event evaluator slice lands — never accept syntax no route
can execute (the flip to accept-at-create lands WITH that slice).

### 2.1 `at_time`

```json
"condition": {
  "kind": "at_time",
  "at_time": { ... one of the three forms below ... },
  "while":   { "field": "<data field>", "equals": <json scalar> },
  "on_miss": "drop"
}
```

**`at_time`** (required) — three forms:

1. **absolute** — one fixed instant.
   `{ "kind": "absolute", "at": "2026-12-16T09:00:00Z" }`
   `at` is a timezone-aware ISO 8601 datetime (naive datetimes are a
   validation failure — ground truth is absolute, events.py precedent).

2. **target-field** — the instant rides a field of the LIVE target
   entity; re-read every pass (the reconciliation posture: a wrong fire
   is structurally impossible, memo §4).
   `{ "kind": "target_field", "field": "start_at" }`
   `field` names a top-level `data` field of the target entity that
   carries a timezone-aware ISO datetime. Absent target_uuid →
   validation failure. Field absent/null on the target at evaluation →
   no slot (a floating task has no start to remind about — absence IS
   the state, task.schema.json precedent).

3. **recurrence-slot** — the instants are the occurrences of a series.
   ```json
   { "kind": "recurrence_slot", "anchor_field": "start_at",
     "rrule_ref": "recurrence_of" }
   ```
   `anchor_field` names the target's anchor datetime field;
   `rrule_ref` names the target's data field carrying the uid of the
   Recurrence entity whose rule expands the series (Core Task
   `recurrence_of` convention). Expansion rides
   `utils.recurrence.generate_occurrences` (python-dateutil confined
   there — house rule). Each generated occurrence is a slot; slots
   materialized by a child occurrence are SUPPRESSED (§4).

**`while`** (optional liveness clause) — `{ "field": "notify",
"equals": true }`: the trigger is live only while the target entity's
named data field equals the given JSON scalar. Kills the
disabled-but-armed failure declaratively (memo §4): the series stays
armed but silent while the user muted it, and reconciliation treats a
liveness failure as a resolved condition (§5.3). The field must exist
on the target at evaluation; a missing target resolves the condition
(§5.3). Absent `while` = unconditionally live while the target is live.

**`on_miss`** (optional, `at_time` only) — `drop` (default) |
`catch_up`. What happens to a slot that fell out of the firing window
(§5.2) unseen: `drop` never fires it (stale protection); `catch_up`
fires it at the next evaluation after an outage — bounded to the MOST
RECENT due slot only (an outage never dumps a pile: notify.ts sweep
posture port). `digest` is RESERVED future vocabulary — validators
reject it fail-closed until the digest round lands.

### 2.2 `on_fact` — fact created/superseded (shape-pinned; evaluation unimplemented)

```json
"condition": {
  "kind": "on_fact",
  "event": "created" | "superseded",
  "id":   "<soil_ uuid>",
  "type": "<fact _type>",
  "match": { "<field>": <value>, ... }
}
```

`event` required; at least one of `id` / `type` / `match` required. `id`
pins the condition to ONE specific fact ("when THIS note is superseded");
without `id` it is class-level ("when any Transaction fact matching
`match` is created"). Consumes the SystemEvent filtered log's fact
creation/supersession events (memo §3; the log ignores SystemEvent
creation — recursion guard 1).

### 2.3 `on_entity` — entity created/modified/retired (shape-pinned; evaluation unimplemented)

```json
"condition": {
  "kind": "on_entity",
  "event": "created" | "modified" | "retired",
  "id":   "<core_ uuid>",
  "type": "<entity _type>",
  "match": { "<field>": <value>, ... }
}
```

Same pin-or-class semantics as §2.2; consumes EntityDelta events. `id`
names the watched entity itself (`{event.*}` substitution exposes it;
`{target.*}` remains the trigger's `target_uuid` object).

### 2.4 `on_relation` — relation created/modified (shape-pinned; evaluation unimplemented)

```json
"condition": {
  "kind": "on_relation",
  "event": "created" | "modified",
  "relation_type": "<registry name>",
  "subject": { "id": "...", "type": "...", "match": {...} },
  "object":  { "id": "...", "type": "...", "match": {...} }
}
```

`relation_type` required (relations-registry names); `subject` /
`object` selector objects optional, each field within them optional, at
least one selector constraint total. Matches the relation's endpoints —
type and field matches inclusive (operator direction). `{event.subject.*}`
/ `{event.object.*}` / `{event.relation.*}` feed action substitution.

## 3. Action grammar — verb-query (v0.2)

Actions are VERB-GENERIC (operator direction 2026-12-15: "anything that
can be done with memogarden verb-query"): an action is ONE `/mg` verb
call, executed by Control through the `/mg` dispatcher with its lane
key, results read via the standard `{ok, result}` envelope. Verbs live
in the `/mg` namespace — the api#110 end-state; the notify family lands
dispatchable on `/mg` alongside its `/api/v1` app lanes (semantic
dispatch precedent: `POST /mg/drain = semantic.drain`).

```json
"action": {
  "verb": "notify.create",
  "args": {
    "title": "Task due: {target.title}",
    "body":  "{target.title} — {target.start_at}",
    "open_path": "/apps/tada/tasks/{target.source_id}",
    "priority": null,
    "category": null,
    "audience": null
  }
}
```

| Rule | Notes |
|---|---|
| `verb` | required; dotted `/mg` verb name. Unknown verb → 400 `unknown_verb` (checked against the `/mg` verb registry at create). |
| Execution allowlist | v1 = `notify.create`, `notify.update`, `notify.retire`. The GRAMMAR is verb-generic; the v1 executable set is a rollout guardrail — explicitly provisional, first candidate to widen at operator lookover. Known-but-not-allowlisted → 400 `verb_not_executable` (flips to accept when widened). |
| `args` | required object. Notify-family payloads: `title` (required, non-empty post-substitution), `body`, `open_path` (click-routing hint under `/apps/<creator-or-app>/`, memo §5 — tada's `<uid>` / `<uid>@<start>` convention ports as `{target.source_id}` / `{target.source_id}@{slot}`), `priority`, `category`, `audience` (schema enum), optional `target_uuid` override (defaults to the trigger's). |
| v0.1 `kind` field | RETIRED (pre-deploy, never served). |

**`{target.<field>}` substitution** — every `{target.<field>}` token in
`title`/`body`/`open_path` resolves against the target entity's LIVE
data at execution time (memo §4). Rules:

- Unknown field on a live target → the token resolves to the empty
  string and the mint carries `content_state: "partial"` (fail-visible,
  never guessed content).
- No target (absolute-condition trigger) → tokens resolve to empty;
  templates SHOULD avoid `{target.*}` there.
- Values are stringified (booleans `true`/`false`, null → empty,
  datetimes rendered as stored ISO).
- Substitution NEVER re-reads a stale cache — execution re-loads the
  target (live-state rule).

The resolved rendering mints/updates a Notification via the verb
family with `origin: "derived"`, `creator: "control"`,
`source_key: "<trigger.source_key>|<slot>"` (§5.1 slot identity),
`derived_from → Trigger`, `target_uuid` carried from the trigger.

### 3.1 Slot identity (the idempotency + supersession backbone)

Every evaluated condition derives a **slot key** — the ISO instant the
condition currently names:

- absolute → the stored `at`
- target_field → the field's current live value
- recurrence_slot → the occurrence instant under evaluation

Minted notifications key on it:
`source_key = "<trigger.source_key>|<slot>"`. Consequences:

- Re-firing the same slot is a no-op (natural-key upsert + synthesized
  etag — the FireMark lesson, entity-backed now, memo §7).
- A withdrawn slot notification (superseded/resolved) is NEVER
  resurrected by a re-fire: the mint checks the stored row first and
  skips when `status == "withdrawn"`.
- "Watched time moved" detection = the trigger's current slot ≠ the
  slot an active control-minted notification was minted for (§5.3).

## 4. Materialized-slot suppression (recurrence-slot parity)

For recurrence-slot conditions, a generated slot is SUPPRESSED — the
template trigger skips it — when a materialized child occurrence owns
it (notify.ts parity):

> A live entity X (same `_type` as the target) exists with
> `X.recurrence_of == target.recurrence_of` (same series) and
> `X[anchor_field] == slot`.

The materialized child owns the slot: its own reminders (if any) are
the child's triggers' business. The template must not double-fire.
Suppression is evaluated against LIVE state each pass (an un-materialized
virtual occurrence fires from the template; once materialized the child
owns it — the notify.ts `materialized` set semantics).

## 5. Evaluation semantics (Control, normative summary)

Full loop: memo §7. The syntax-level rules this doc pins:

### 5.1 Live-state rule
Every pass re-derives conditions from live target state. No cached
fire-time is ever trusted (memo §4: "a wrong fire is structurally
impossible").

### 5.2 Firing window
`due(slot) := slot <= now AND slot > now - GRACE`, **GRACE = 15 min**
(notify.ts `GRACE_MS` port). Slots older than the window fall out
silently under `on_miss: drop`. Under `catch_up`, the most recent due
slot outside the window still fires (§2.1) if its notification was
never minted or is not active.

### 5.3 Reconciliation predicates (port of notify.ts finishedPredicate)
For every ACTIVE control-minted notification (`creator: "control"`,
derived from a trigger):

- **target resolved** — the target entity no longer exists or is
  superseded (forget/conversion) → withdraw `reason: "resolved"`.
- **liveness failed** — the `while` clause reads false (field missing
  or ≠ expected) → withdraw `reason: "resolved"`; the trigger
  auto-cancels (`status: cancelled`, `status_reason: "resolved"`).
- **watched time moved** — the trigger's current derived slot ≠ the
  slot this notification was minted for (reschedule, defer, or the
  series no longer generating the fired start — the §10.51 virtual-slot
  binding port) → withdraw `reason: "superseded"`. The next pass mints
  the successor slot when due.
- An ARMED trigger whose target resolved (or liveness failed) with
  nothing left to fire auto-cancels (`status_reason: "resolved"`) —
  inert-trigger cleanup (memo §7 step 4).

### 5.4 Status stamps
Firing stamps `status: "fired"` on one-shot triggers (absolute /
target-field). Recurrence-slot triggers STAY `armed` (slots re-arm by
re-evaluation); their per-slot state lives in the slot-keyed
notifications. All stamps are idempotent writes; Control's lane is the
only non-operator writer of evaluation state (writer partition, memo §4).

## 6. Validation contract (N2, fail-closed)

- Unknown `condition.kind` / `at_time.kind` / `on_miss` value → 400.
  RESERVED vocabulary (`on_fact` / `on_entity` / `on_relation` until
  their evaluator lands, `digest`) → 400 with the distinct codes of
  §2 — never a silent accept.
- Unknown `action.verb` → 400 `unknown_verb`; known-but-not-allowlisted
  → 400 `verb_not_executable` (v1 allowlist = the notify family;
  widens by operator ruling only).
- `mode` ∈ {`once`, `every`} when present (default `once`).
- `at_time.at` / target datetime fields must parse as timezone-aware
  ISO 8601; naive → 400.
- `target_field` / `recurrence_slot` conditions require `target_uuid`
  (non-null, `core_`-prefixed, existing + live at create).
- `while.field` / `anchor_field` / `rrule_ref` / `at_time.field` must
  match `^[A-Za-z][A-Za-z0-9_]{0,63}$` (JSON-path-safe field names).
- `title` (and `body`/`open_path` when present) must be strings ≤ 2000
  chars post-validation (pre-substitution length cap; substitution can
  only shrink or lightly grow — execution-side caps still apply).
- Duplicates (same natural key, converged payload) no-op silently —
  the natural-key upsert + synthesized etag rule.
- Creator-scope: a creator cannot write another creator's rows
  (update/cancel lane-scoped; operator exempt; `control` is the
  reserved evaluation-state writer).

## 7. Worked examples (tada parity)

One-shot task reminder (the §13.1 gate shape):

```json
{ "creator": "tada", "source_key": "task-abc123:start",
  "target_uuid": "core_…",
  "condition": { "kind": "at_time",
                 "at_time": { "kind": "target_field", "field": "start_at" },
                 "while": { "field": "notify", "equals": true },
                 "on_miss": "drop" },
  "action": { "verb": "notify.create",
              "args": { "title": "tada — {target.title}",
                        "body": "{target.title} — {target.start_at}",
                        "open_path": "/apps/tada/items/{target.source_id}" } } }
```

Series template (virtual occurrence, materialized-child suppression):

```json
{ "creator": "tada", "source_key": "series-xyz:slot",
  "target_uuid": "core_…",
  "condition": { "kind": "at_time",
                 "at_time": { "kind": "recurrence_slot",
                              "anchor_field": "start_at",
                              "rrule_ref": "recurrence_of" },
                 "while": { "field": "notify", "equals": true } },
  "action": { "verb": "notify.create",
              "args": { "title": "tada — {target.title}",
                        "open_path": "/apps/tada/items/{target.source_id}@{slot}" } } }
```

(`{slot}` is the slot key under evaluation — substitution namespace:
`target.*` plus the reserved scalar `slot`.)

Absolute one-shot (no target):

```json
{ "creator": "operator", "source_key": "pack-list:at",
  "target_uuid": null,
  "condition": { "kind": "at_time",
                 "at_time": { "kind": "absolute",
                              "at": "2026-12-20T08:00:00Z" } },
  "action": { "verb": "notify.create",
              "args": { "title": "Pack for the trip" } } }
```

---

## 8. Change log

- **v0.1 (2026-12-15)** — S0 initial pin: `at_time` grammar (absolute /
  target_field / recurrence_slot), `while`, `on_miss`, notify action
  (`kind: "notify"`), slot identity, materialized-slot suppression,
  reconciliation predicates, validation contract, worked examples.
- **v0.2 (2026-12-15, operator syntax direction)** — actions VERB-GENERIC
  (`{verb, args}` on the `/mg` namespace; v1 execution allowlist =
  notify.create/update/retire; `kind` field retired pre-deploy);
  event conditions pinned as three first-class kinds (`on_fact`
  created/superseded · `on_entity` created/modified/retired ·
  `on_relation` created/modified with subject/object type+match
  selectors) — shapes validated at create but REJECTED with distinct
  reserved codes until the on_event evaluator slice lands; `mode`
  (`once` | `every`) added to the record shape.

## 9. Deferred design — boolean/negation extension (NOT pinned)

**PROPOSED, provisional design to be discussed — operator, 2026-12-15:
marking deferred; pinning happens during/after the next design session;
nothing in this section is committed grammar.** Direction under
consideration: predicate composition over state-predicate leaves
(`all` / `any` / `not` inside `while`; `not` = negation of *current
state* only), event-absence as a standing non-goal with the
deadline+predicate escape hatch, and a `field_offset` time expression
for exactly that pattern. Until pinned and implemented, the v0.2
leaf-only `while` (`{field, equals}`) is the sole valid form — composed
forms fail validation fail-closed (§6).

Plain-language anchor for the discussion session: `while` is the
trigger's mute switch — at every evaluation the named target field must
still equal the given value, or the trigger stays silent (e.g.
`while notify=true` stops the reminder the moment the task's notify
flag goes off). The booleans are simply AND/OR/NOT over several such
checks.
