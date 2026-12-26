# Phase-0 plans review doc — authoring spec (pinned, v2 UI pattern)

**Mission:** write `notes/offline-first-review/phase0-plans-review.html` —
the operator reviews the four Phase-0 work plans and the agent's proposals,
per `suggested-tackle-order.md` Phase 0, before execution starts. Same v2
UI pattern (selectable state; no accept/reject flags; comments = additions).

**Read fully, in order:**

1. `notes/offline-first-review/suggested-tackle-order.md` — Phase-0 scope
   + working agreements.
2. `notes/offline-first-review/00-synthesis.md` — §2 rows OF-05, OF-09,
   OF-23; §5 quick-wins table (the sweep's item source); §3 OF-01 detail.
3. `notes/offline-first-review/rulings-of-record.md` — R1 outcome, ruled
   mode vocabulary, thread-3 cert approach (PL-1's content source).
4. `notes/offline-first-review/of01-followup-study-and-open-questions.md` —
   §1.4 conditions, §1.7 unverified claims (the 5353 + drift flags).
5. `~/memogarden/scripts/install-user-service.sh` — generator facts for
   PL-3's proposal (two-slot emit at ~:85, no SCOPE_ENFORCEMENT line).
6. `notes/offline-first-review/of01-bind-decision.html` — reuse machinery
   verbatim (CSS, fmt(), IndexedDB, toolbar, print block, clear-selection,
   export/import, IDB-failure path).

## Document structure

- **Header**: "Phase 0 — plans & proposals for review"; subtitle
  (generated 2026-12-26; order `156c2dd`; rulings `8bf4d06`); `.statusbar`:
  "Four work plans — pick per-item where a real choice exists; execution
  starts on your export".
- **§0 Context** (short): Phase 0 = groundwork before the structural split
  (no cutover risk); what's already ruled (link rulings-of-record) vs what
  this doc decides (the four PL items below). Execution note: each approved
  slice = fresh session + registered awt worktree; tests via run_tests.sh;
  webapp UI merges auto-deploy per standing rules.
- **PL-1 — OF-09 stance formalization** (radio).
  Proposal text (verbatim-faithful to the spec section below), then ONE
  radio group, 4 options, recommendation first.
- **PL-2 — OF-05 tada delta-probe defect** (radio).
  Proposal text, then ONE radio group, 3 options, recommendation first.
- **PL-3 — OF-23 generator hygiene** (radio).
  Proposal text (NOTE the behavior-neutral sequencing point), then ONE
  radio group, 3 options, recommendation first.
- **PL-4 — quick-wins sweep** (CHECKBOX group — multi-select is the honest
  control here; same capturable-state principle). One checkbox row per
  sweep item (id chip + title + repo + effort), ALL pre-UNCHECKED (the
  operator opts in per item; the recommended set is chipped "(rec)" on
  each row the agent recommends — see list below). Plus two read-only
  sysinfo notes at the end of the section (5353 attribution needs the
  next root batch — not agent-executable; drift tombstone is a checkbox
  item).
- **§5 Execution order** (read-only): PL-3 → PL-2 → PL-1 → sweep (sweep
  items parallelize per repo); what each slice produces; operator gates in
  Phase 0 = none (merges/tests only; deploys auto per standing rules).
- **Closing**: export instructions.

## The four plans (verbatim-faithful content for the cards)

### PL-1 proposal — formalize the stance as RFC-021 + PRD principle

Draft **RFC-021 "Offline-First Platform Constraint"**: normative stance
(every feature/app offline-first; no "you must be connected" dead-ends;
offline changes queue for sync), the 3-point server directive as design
constraint, the ruled mode vocabulary (offline default / online
enhancement / degraded = local server absent), the three-tier naming
scheme, the TLS cert approach (thread 3), the handshake direction as an
explicit open section (pointer to rulings thread A). Delta map per the
RFC-019 landing gates: amends RFC-019 §12 app-platform (LAN tier),
references client-platform spec + webapp-write-lane memo as implementation
substrate. PRD gets one principle block + pointer (its zero-"offline" gap
closes). Operator ratifies the draft before it lands as RFC.

Options:
1. **RFC-021 + PRD principle (Recommended)** — full normative home in the
   RFC series (offline-first IS a design constraint; RFC-019 landing-gate
   precedent), PRD visibility closes OF-09's grep gap.
2. **PRD-only** — one doc fewer, but the PRD is the wrong genre for
   constraint detail and the RFC slot is genuinely earned here.
3. **Non-RFC specification** (client-platform genre) — avoids RFC ceremony;
   weaker discoverability for a standing constraint.
4. **Defer to the planning session** — draft there instead.

### PL-2 proposal — file + fix the tada delta-probe defect

File the issue in `ngjunsiang/tada` (the defect's home — appkit package;
the 12-24 sweep confirmed no issue exists in any tracker), body = the
synthesis row + delta-report addendum evidence (`replica.ts:654`/`:694`,
`entityTypes[0]` first-type filtering; billy-contrast). Fix = port billy
v0.2.0's per-TYPE probe pattern (`8ffb0e2`) into tada appkit: probes become
per-entity-type cursors so a non-first-type-only amend converges without a
full walk; port billy's probe test shape; verify the resurrection case
(Recurrence-only series-end stamp) converges. Deploy after tests + review
(webapp merge auto-deploys per standing rules).

Options:
1. **File + fix this phase (Recommended)** — S–M, independent, closes a
   silent-divergence P1.
2. **File now, fix next phase** — issue tracks it; fix lands with Phase-3
   app-layer work.
3. **File in the memogarden org instead** — cross-repo tracker; weaker
   (defect lives in the tada repo).

### PL-3 proposal — generator env-preservation via drop-ins (behavior-neutral now)

Rework `scripts/install-user-service.sh`: (1) always emit
`MEMOGARDEN_SCOPE_ENFORCEMENT=1` (or honor an existing line), (2) read the
existing live unit's env lines the generator does NOT own and write them
into `memogarden.service.d/local-overrides.conf` (never silently dropped —
the 12-23 hand-edit trap), (3) keep the two owned slots as-is for now; the
loopback-only default flips in Phase 1 WITH the split, so this slice is
strictly behavior-neutral today (a dry-run reinstall must reproduce all
three current binds + scope enforcement). Unit header + sysinfo tracked
copy updated; README note in `systemd/user/`.

Options:
1. **Full env-preservation via drop-ins now (Recommended)** — behavior-
   neutral, kills the reinstall trap permanently, Phase-1 safe.
2. **Scope-enforcement emission only** — thin fix; extra env lines still
   dropped on reinstall.
3. **Defer into the Phase-1 slice** — one fewer Phase-0 item, but the
   reinstall trap stays live through Phase 1's own unit work.

### PL-4 — the sweep (checkboxes; all opt-in, "(rec)" chips on recommended)

| id | item | repo | eff |
|---|---|---|---|
| OF-31 | tada SW header prose fix ("read-only viewer" → write lane + SSE) | ngjunsiang/tada | XS (rec) |
| OF-37 | artilab README/HANDOVER refresh to platform-webapp reality | memogarden-artilab | XS (rec) |
| OF-33 | readly repo `packages/web/dist` rebuild (or drop from expectations) | memogarden-readly | XS (rec) |
| OF-15 | first-visit load-once ritual docs (+ sysinfo PROTOCOLS candidate) | root + sysinfo | XS (rec) |
| OF-25 | `HF_HUB_OFFLINE=1` pinning in embed/docling units (takes effect next cold start; no restart needed) | sysinfo units | XS (rec) |
| OF-29 | tada persist "lane seen active" (cold boot never ReadOnlyViewerError) | ngjunsiang/tada | S (rec) |
| OF-30 | billy SW background sync, wake-only worker (no credentials/IDB in worker) | ngjunsiang/billy | S (rec) |
| OF-34 | long-offline session copy + IdP-era lifetime verify | memogarden-api | S |
| OF-39 | android `NetworkType.CONNECTED` constraints + retry/backoff + restoral one-shot flush | memogarden-android | S (rec; needs device E2E) |
| SYS-1 | sysinfo record-sync: artilab :7429 tombstone + note the 5353 flag | sysinfo | XS (rec) |

Read-only note under the table: the `0.0.0.0:5353` UDP listener
ATTRIBUTION needs a root probe — queued for the next root batch, not part
of this sweep.

## Data + export

- `PLANS` array: PL-1..PL-3 as radio groups ({id, title, proposal,
  options:[{title, recommended, detail}]}); PL-4 as a checkbox group
  ({id:"PL-4", items:[{id, title, repo, eff, recommended}]}).
- Export v2: `{"doc":"phase0-plans-review","version":2,"generatedAt":"…",
  "items":[
    {"id":"PL-1","selectedOption":0-3|null,"optionTitle":"…","comment":"…","decidedAt":"…"},
    {"id":"PL-2", …},{"id":"PL-3", …},
    {"id":"PL-4","selectedOptions":["OF-31",…]|[],"comment":"…","decidedAt":"…"}
  ],"docComment":""}`.
  Filename `phase0-plans-annotations-YYYY-MM-DD.json`.
- Import: v2 of THIS doc only; validate doc id; per-item merge; range-
  checks; wrong-doc inline refusal.
- IndexedDB: same db/store; records keyed PL-1..PL-4 (PL-4 record carries
  `selectedOptions` array); debounced autosave; saved ✓; IDB-failure
  warning; confirm-guarded reset. Progress reads "n/4 plans decided"
  (PL-4 counts as decided when ≥1 checkbox OR explicitly submitted via its
  "none — skip sweep" clear link).

## Technical constraints

Identical to the v2 pattern (single file, zero external assets, no fetch,
vanilla JS, 44px targets, viewport meta, print block hides toolbar and
expands textareas, no `alert()`, comments are values never innerHTML).
Radio groups `pl-1..pl-3`; checkboxes `pl-4-item-<id>`; clear-selection
links per radio card; PL-4 gets a "clear all" link.

## Verification (do all, report results)

1. Extract `<script>` → `node --check` passes.
2. 3 radio groups with the pinned option counts (4/3/3), recommendation
   first, never pre-selected; 10 checkbox rows all unchecked on load with
   "(rec)" chips matching the table.
3. Export v2 shape incl. `selectedOptions` array on PL-4; import paths by
   code trace (v2-of-doc only, wrong-doc refusal).
4. Self-review: radio clear-links, checkbox toggle + clear-all, chips,
   autosave on every mutation, print block.

**Constraints:** read-only except that ONE file. No commits (parent
commits). **NO deletions of anything.** No servers. Shell discipline: no
kill/pkill chains.
