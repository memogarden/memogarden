# Operator decision memo — phase 5 decomposition (billy + tada, post-survey)

**RULING 2026-12-14 (operator AUQ): slice 5.1 — the tada Electron vertical.**
Implementation handed to a fresh session (the established pattern); billy =
slice 5.2 after the template + SDK exist.

**From**: the artilab/pilot session · 2026-12-14 · Survey of record:
`notes/billy-tada-webapp-survey.md` (root `a94611e`, read-only, tada `2f276b9`
+ billy `c664c0e`). Companion: client-platform spec §6/§7/§12/§13.1/§13.2.

## The structural finding

Phase 5 as roadmap-numbered ("billy+tada: local store + drain + the /cmd
pre-gate") collides with two spec pins:

- **§5.3**: webapp mode = IndexedDB cache only, store:false, **drain: no**.
- **§13.2**: the local-store migration rides **each app's first ELECTRON
  release** — and the Electron shell template (§12) is unlanded.

Both apps are **offline-first writers** (IDB outbox, client-minted uuidv7,
opId replay; billy's offline expense capture is the operator's primary use).
A store:false webapp can only be a cache-only companion — authoring, tada's
reminder engine (20 s sweep + web-push + retract, 4 live devices), and
billy's rules/FX/queues have no home in webapp mode. **There is no webapp
cutover for these two apps** — the phase is an Electron chapter or it is
groundwork only.

## The decomposition (phase 5 = tada vertical; billy follows)

**Recommended: build the tada Electron vertical first** — the shell template
and store/drain SDK get designed against a real first consumer (the readly
pilot pattern), and tada is the cheapest consumer in the family:

- tada's `items/<uid>.json` file store **IS the §6.1 store-layout precedent**
  (the spec was partly written from it); its importer already translates
  items→Task / series→Recurrence / snapshots→Event/Note — the one-time
  migration is nearly free.
- Its cutover retires the first `/cmd` surface + 3 of the 9 remaining Access
  apps + proves the whole Electron pipeline (shell, store §6, drain §7,
  notifications) before billy — whose slice is the heavy one (SQLite→§6 ETL
  over 19,838 txs + 168 rules with NO importer translation + an amendment to
  three standing write-lane rulings).

### Slice 5.1 — tada Electron vertical (recommended start; fresh session)
1. Electron shell template (§12.3: contextIsolation, thin preload bridge,
   Appendix-A memory levers; system-electron major validation) + the
   appkit store/drain SDK (§5.2 store/drain/session adapters) — designed
   against tada's real shape, extracted as the reusable template after.
2. tada store migration (§6: `items/<uid>.json` → store root; one-time
   importer with counts+hash verification recipe written BEFORE running) +
   drain wiring (§7.3 endpoint is live).
3. Reminders → Electron notifications (the sweep + retract port; the 4 push
   devices re-enroll); TickTick lane moves into the app (its `/reload` +
   store-layout dependency dies with the unit).
4. Cutover (operator-gated): Electron app live-verified → 3 tada Access apps
   deleted → tunnel re-point/retire → `tada.service` + wrapper + trigger key
   retired → zombie-mirror sweep FIRST (32 entities + 6 ghost edges),
   importer deregistered at cutover (prompt retirement — gotcha 9).
5. Folded-in groundwork: billy sysinfo README row + unit-mirror hygiene;
   billy#2 stays open for the billy slice.

### Slice 5.2 — billy Electron vertical (its own focused phase, after 5.1)
SQLite→§6 ETL (19,838 txs + FX + claimed occurrences + soft-deletes +
Monefy provenance), the rules decision (168 rules → Core Recurrence vs
`app_local` §6.2 — amends the 12-02 ruling), the /cmd write-lane flip
(amends the 12-10 SimplyGo + 12-11 utility rulings + glossary §Operating
protocol — the recon automation's STEP 2b-quater edits as a first-class
cutover step, coupled to the drain-direction flip), cutover + Access
teardown + importer retirement.

### Deferred decisions (each app's cutover memo decides, not now)
/cmd replacement shape, billy rules → Core or app_local, importer-retirement
timing vs mirror freshness, reminder re-enrollment gesture, cross-device
live-sync (§15 candidate: drained-record live mirror).

## Alternatives (not recommended)
- **Platform-groundwork-only** (shell + SDK in the abstract, no pilot):
  templates drift without a consumer; readly/artilab proved pilot-first.
- **Webapp companion v1** for either app: regression-heavy and the spec
  calls it cache-only — no cutover exists, so it doesn't advance §13.1.
- **Re-order to missy + /operator** (cheap phase-6 items) and defer the
  Electron chapter: legitimate if you'd rather bank two easy cutovers
  first; the survey's zombie-mirror gotcha mildly favors starting billy's
  chapter sooner instead.

## Estimates (agent-slices, pilot calibration)
5.1 ≈ 4–6 slices (template+SDK 2–3, tada port 1–2, cutover 1);
5.2 ≈ 4–5 (ETL 1–2, rulings/automation 1, port 1, cutover 1). Electron §12
ratification criteria (two majors without shell surgery) start ticking at
5.1.
