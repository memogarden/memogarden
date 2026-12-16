# Billy webapp migration — decision memo (operator rulings 2026-12-16 night)

Rulings by AUQ (this memo is their durable record). Sources: survey
`notes/billy-tada-webapp-survey.md` (§12 open questions), write-lane memo
`notes/webapp-write-lane-design.md` (RULED 12-14), client-platform spec
§13.1/§15. Kickoff: fresh implementation session per the 12-13 delegation
rules (spec-stands-alone; this memo + survey + the ruled write-lane memo
are its contract).

## R1 — Mode shape: WEBAPP-FIRST (amends §13.1 Electron-first for billy)

Keep `billy.ngjunsiang.me` alive until the platform webapp is FULLY
functional to replace it; then retire per the readly precedent (Access
deletion + ingress line removal). Electron desktop app alongside at LOWER
priority — the Electron shell template (§12) is NOT a blocker for billy.
The billy webapp lands at `mg.ngjunsiang.me/apps/billy/` (12-16 mg-host
consolidation ruling), platform BFF login, session-auth write lane per
the ruled write-lane memo (slug-bound, cookie+CSRF, one-time flip to
Core-as-write-truth after verified full drain).

## R2 — /cmd: RETIRE-WITH-APP (sequencing-only)

`/cmd` dies at billy's cutover moment. The recon automation's write lane
(SimplyGo STEP 2b-quater + utility lane) flips to Core Transaction edits
AT that step. **Ruling amendment**: the "corrections go via Billy, never
Core" standing rulings (12-10 SimplyGo, 12-11 utility, glossary §
Operating protocol) RETIRE with Core-as-state-truth; back-propagation to
billy goes via `refs.billy` amend where a correction must reach billy.

## R3 — 168 recurrence rules: SELECTIVE drain to Core Recurrence

Drain to Core Recurrence at migration — **selectively**: rules no longer
relevant (expired before migration day) do NOT drain. Selection criterion
(implementer's provisional choice, record it): a rule drains iff it can
still produce a future occurrence as of migration day; expired/dead rules
stay in billy's local store as history and never become Core entities.
Confirms the 12-02 shared-Core-Recurrence ruling for the live subset.

## R4 — Sequencing: APP-SIDE GROUNDWORK FIRST

Billy's groundwork proceeds now without waiting for the Electron shell
template (§12): webapp migration + write-lane enablement + selective
rules drain. Electron desktop app alongside lands later, lower priority
(R1). No `/cmd` key-gate work (R2 retires it with the app).

## Implementation-session pointers

- Survey (facts of record, line-verified):
  `notes/billy-tada-webapp-survey.md` — §2 store census (SQLite WAL),
  §3 route map, §6 write model, §7 /cmd census, §11 gotchas ranked.
- Write-lane contract: `notes/webapp-write-lane-design.md` (RULED).
- Precedents: readly (`feat/webapp-mode` 941cae6, cutover 12-13) +
  artilab (option A SERVED_API_PREFIXES, 12-14) packaging.
- Drain lane: §15 (5.1b/c, schema 20261130); flip tooling exists (5.1c).
- Platform surface: mg.ngjunsiang.me consolidation (12-16) — apps on the
  mg host, hostnames list holds the slot.
- Repos: billy `master` (private, github.com/ngjunsiang/billy), 240
  tests; build trap applies (primary-checkout builds ship prod — survey
  §1).
