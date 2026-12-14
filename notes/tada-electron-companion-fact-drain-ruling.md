# Ruling 2026-12-14 — slice 5.1b: tada fact-drain + platform webapp companion

Operator rulings on the just-landed slice 5.1 (tada Electron vertical,
merged tada `main` `2f3bb53`), recorded for the implementing session.
Companion context: `notes/tada-electron-slice-plan.md`,
`notes/tada-electron-migration-verification-recipe.md`,
`notes/tada-electron-slice-{ab,c,d}-report.md`, decision memo
`notes/billy-tada-phase5-decision-memo.md`, spec
`plan/client_platform_specification_v0_1.md` §5.3/§7/§11/§13.1.

## R1 — extend `/mg/drain` to facts (tada snapshots → Event/Note)

`/mg/drain` (spec §7.3; api `semantic.drain`, landed phase 3 `7574540`)
is the platform drain endpoint: one-way §6-store → Core transfer over
`X-API-Key` (`app_drain` capability), batches keyed on internal uuids,
mapping persisted as `data.refs.<app_id>`. v0.1 accepts **entities only**
(`api/handlers/drain.py:67`, baseline minus Scope) — that is why slice 5.1
kept tada's 2,341-day snapshot journal purely local under
`app_local/snapshots/`.

**Operator ruling**: extend tada's drain to include facts. The
immutability argument is confirmed — completed/cancelled snapshot entries
are immutable and append-only, so op = `create` only, replay = `duplicate`,
no amend lane, no §7.2 contention (snapshots live in `app_local/`, not as
entity records). **The overlooked hazard is not mutation contention but
DOUBLE-MINT vs the live importer fact lane**: `providers/tada-importer` has
already drained snapshots up to its cursor as Event/Note facts shaped
`data.source_id` + `metadata.source:"tada"` (+ `contained_by` Note→Event,
`canonical_at` = resolved time, optional `follows_from`/`recurrence_of`/
`tada_source` metadata). Both lanes writing the same entries would mint
duplicates during the transition window.

**Design of record**:
- Facts ride the SAME `POST /mg/drain` (record carries `type: "Event" |
  "Note"`; request schema gains a fact-records class or per-record
  discriminator — implementer's choice, keep `extra="forbid"` wire
  discipline).
- Idempotency key = `metadata.refs.<app_id>` on the minted fact (parallel
  to entities' `data.refs.<app_id>`); system gains a type-agnostic
  fact-ref lookup (`find_fact_by_ref`, superseded-excluded).
- **Cross-lane ADOPT**: before minting, look up an existing importer-lane
  fact by `(metadata.source = app_id, data.source_id = internal_uuid)`;
  if found, adopt it (status `duplicate`/`mapped` carrying the existing
  `soil_` uuid; appkit records it in `remap.json`) instead of minting.
  Makes lane ordering irrelevant and crash replay duplicate-safe.
- Event precedes its Note (`contained_by` resolves in-batch then remap);
  `canonical_at` preserved from the snapshot entry; payload shapes mirror
  the importer translation exactly (`providers/tada-importer/
  tada_importer/translate.py:59-139` is the shape of record).
- App side: appkit drain client gains fact-record support (`soil_`-prefixed
  globals in remap) + tada snapshot feeder (reads `app_local/snapshots/`,
  builds Event/Note records, orders Event→Note, feeds batches; runs in the
  Electron main; drain triggers unchanged).

## R2 — sequencing + notification gate

- The **companion slice ships BEFORE `tada.service` retirement**.
- The agent must **notify the operator BEFORE the `tada.service` retirement
  step** executes (explicit operator gate on top of the operator-gated
  checklist; reminders die at that step).

## R3 — hostname + overlap window (operator, superseding the earlier open choice)

**The new PWA stands at a NEW URL first, so the operator can
uninstall-old + install-new and switch devices BEFORE the old app/backend
retire.** Chosen anchor: the zone apex — **`ngjunsiang.me/apps/tada/`**
(operator's own suggestion; apex is not currently routed to the platform).
`tada.ngjunsiang.me` + the old PWA stay LIVE and untouched during the whole
overlap window; at cutover the old hostname retires entirely (ingress line
removed + Access apps deleted + old installs die → uninstall). No
same-hostname collision, no re-point dance.

Standing the apex requires (operator steps, ~minutes, reversible):
1. Tunnel ingress line `ngjunsiang.me → http://127.0.0.1:7400` in
   `~/.cloudflared/config.yml` (backup first) + `cloudflared-tada` restart.
2. `[platform] hostnames += "ngjunsiang.me"` in
   `~/.config/memogarden/config.toml` (0600, backup first) +
   `memogarden.service` restart.
3. Verify battery: `ngjunsiang.me/apps/tada/` 200 + BFF login gate,
   bogus-Host 403, siblings healthy. **No Access app needed for the apex**
   — the platform BFF login is the gate (readly/artilab model). No CF API
   calls.

Future option (not now): R6 allows `Domain=ngjunsiang.me` cookie sharing
across the user's own subdomains — one login for readly/artilab/tada later.

## Companion reality (explicit, §5.3)

Webapp v1 = cache-only **viewer**: reads drained Task/Recurrence via the
platform BFF (`/mg` query over the `mg_app_session` cookie). **No offline
capture on the phone** (webapp has no drain/write lane; undrained data
lives only in the desktop store; sync-back is the §15 open question) and
**no phone reminders** (the sweep lives in the Electron main). Capture
happens on the desktop Electron app.

## Addendum (2026-12-14, operator): phone-first usage reshapes the sequence

- **Operator fact**: they are seldom on desktop — the phone is the primary
  tada surface. The desktop Electron live-verify (checklist step 1) is
  **deferred, not cancelled**; nothing gates on it until cutover.
- The **new companion webapp becomes the near-term daily surface** to
  daily-drive — 5.1b should treat **mobile-first as the target** (the React
  UI is already the phone PWA's UI, so responsive rendering is mostly free;
  spend on login flow, scoped SW, manifest/install polish per the
  readly/artilab precedent).
- **Honest caveat (stated to operator)**: the companion is viewer-only v1 —
  during the overlap the OLD PWA (tada.ngjunsiang.me) remains the capture +
  reminder surface; do not uninstall it until the capture question is
  solved.
- **THE pre-cutover decision this surfaces**: post-cutover, a phone-first
  operator has no capture home for tada — Electron is desktop-only, and a
  webapp cannot write (§5.3 no drain; §7.2 forbids re-pull). The §15
  open question (drained-record edits / sync-back / a webapp write lane
  with Core-side records the desktop ingests) becomes LOAD-BEARING and
  needs a design + spec amendment before tada cutover. Billy 5.2 hits the
  same wall harder (offline expense capture is the operator's primary billy
  use). Owner: operator ruling + design session; NOT silently baked into
  5.1b.
- First companion logs in via the platform BFF password lane
  (`identity=none`); IdP SSO is the separate keystone slice and lands later
  without app changes.

## Slice 5.1b scope (fresh session)

1. Platform fact-drain lane (api schema + handler + system
   `find_fact_by_ref` + tests; scratch-verified).
2. Appkit fact records + tada snapshot feeder (adopt-lookup, Event→Note
   ordering, `app_local` untouched as local truth).
3. Companion viewer: `APP_BASE=/apps/tada/`-anchored web build, platform
   BFF login (readly/artilab pattern), read-only timeline/day/detail from
   `/mg`, apps-root package (`memogarden.app.yaml` gains `webapp` mode),
   no writes, no push, no SW Access-bake.
4. E2E extension (drain-facts + adopt + companion hosting checks) +
   README/checklist updates (service-retirement step now gated on 5.1b).

Hard fences: NO cutover steps (no Access/tunnel/CF changes, no unit
retirement, no real-store migration); scratch 17400/18600 only;
`tada.service` and `~/.local/share/tada` untouched; worktree + awt first.
