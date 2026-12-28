# Phase-0 close-out — offline-first groundwork (2026-12-26)

**Status: 11/11 Phase-0 items landed.** 10 deployed; D5 (android) merged-
pending-device-E2E. Execution followed `suggested-tackle-order.md` Phase 0
(exceptions noted). All work followed the ratified review flow: plans doc →
operator annotations → pinned specs → fresh-session worktree subagents →
parent review → merge → deploy.

## Landed

| Item | Result | Where |
|---|---|---|
| PL-3 A1 | Scope enforcement unconditional default-ON; env gate retired (one startup warning if set) | api `449ef45` DEPLOYED (restart; warning + both surfaces verified); env line removed from live + sysinfo units (`abf26db`+follow-up); `docs/configuration.md` retired; RFC-011 flip is permanent architecture |
| PL-3 A2 | Generator env-preservation via `memogarden.service.d/local-overrides.conf` + `--print-only` (behavior-neutral; print-only + sandboxed real-mode drills) | root `8f49abd`; sysinfo convention `abf26db` |
| PL-2 | tada#2 filed + per-TYPE probes fix — resurrection-class stale-device bug closed on the primary task surface | tada `62512b7` DEPLOYED (`index-0qh3nO2N.js`) |
| PL-1 | OF-09 re-directed by the operator: **no RFC** — delta sweep instead. 27-doc universe swept; 9 note-style amendments (PRD principle block + ruled mode vocabulary; client-platform §9.1/§11.3/§8.2/§9; RFC-001 §7 binds; RFC-004 units+`BIND_ADDRESS=0.0.0.0`; RFC-007 health axis; RFC-015 live-query console; RFC-018 identity-pinning anchor; RFC-019 three threads; IdP spec). 0 deletions. 6 planning-session questions parked (`of09-stance-delta-sweep.md`) | root `86a86f9` |
| OF-31/29 | tada SW header prose + `lane-seen-active` marker (offline cold boots queue with a sync-pending banner instead of throwing) | tada `9a62d7e` DEPLOYED (`index-LWZMYPJ…` — `index-LLWZMYPJ.js`) |
| OF-30 | billy wake-only SW background sync (`billy-drain` tag, dumb-pager SW, Safari feature-detect, SW purity tests) | billy `f973a1b` DEPLOYED (`index-CdIlZVuD.js`) |
| OF-39 | android reconnect-fast: CONNECTED constraints + backoff + `SyncFailure` classifier (transport→retry, content→recorded) + NetworkCallback flush. **Device E2E (adb-driven, 2026-12-27): mechanism PASS post-fix** — v0.3.0 installed; the original inline callback **died after its first edge** (zero response on edges 2–3, process alive) → defect; **fixed** (`fc48a10`, callback anchored as a class property) and re-proven across 3 reconnects / 6 `onAvailable` edges (every edge fired the flush; first flush 59 s after reconnect). **Pre-existing gap surfaced: media-lane uploads 404 on the platform surface** ("unreserved top-level path" — the upload path was never reserved post-cutover; every pictures-lane candidate fails; notifications unaffected via reserved `/mg`) → **android#1**. Also: the pictures lane defaults OFF per-device (operator enabled it during the test). D5 merged `0cfbcb2` | android `0cfbcb2` MERGED + pushed |
| OF-34 | Session-expiry machine-readable discriminators (`missing_auth` / `session_expired` + `sessionExpiresAt`/`sessionLastRefreshedAt` / `invalid_session`); 90d cap reclassified from invalid_session → session_expired (aligns with artilab's parser); backward-compat proven against all three apps' wrappers | api `4203af0` DEPLOYED (restart; live probe: unauth `/auth/session` → `missing_auth` shape verified) |
| OF-25 | `HF_HUB_OFFLINE=1` in all four embed/docling unit copies (models verified cached per unit's HF_HOME first); socket-activated → next cold start | sysinfo `096451c`+ (the OF-25 commit; live units + daemon-reload) |
| OF-33 | readly repo dist — resolved dropped-from-expectations (gitignored build output; installed dist was built from HEAD at cutover) | no changes needed |
| OF-37/15/SYS-1 | artilab README/HANDOVER/ADR refreshed; deployment.md pre-trip ritual section; sysinfo PROTOCOLS candidate (provisional) + SECURITY-INVENTORY :7429 tombstone + 5353 watch-row | artilab `eb73280`, root `adfc1ea`, sysinfo `9039b2a`+`bc42a84` |

Plus: artilab entries in AGENTS.md + docs/repositories.md refreshed
(found by the OF-37 sweep beyond named scope); C's 6 planning-session
questions parked in the sweep doc.

## Deploy lessons pinned (standing rules §6.6)

1. **Webapp chain order** — root `npm run build` = legacy dist only; the
   platform webapp needs chain + `build:webapp -w <pkg>` (tada:
   core→adapters→appkit→web; billy: tsc chain + `build:webapp -w @billy/web`).
2. **Marker-grep before install** — verify the change marker (new symbol/
   prose) in the BUILT output before installing; a silent-stale install
   shows as an identical bundle hash. Caught twice (tada tsc failure +
   stale packager output; billy root-build trap).

## Follow-ups owed

- **android#1 (NEW, from the device E2E)** — media-lane uploads 404 on the
  platform surface ("unreserved top-level path"; every pictures-lane
  candidate fails; 592-attempt churn per reconnect = wasted battery until
  fixed). Server-side decision owed: reserve/serve the upload path for app
  keys, or move uploads onto a reserved lane; design together with the
  OF-40 consent gate. **Operator note: the pictures lane churns while #1
  is open — consider toggling it off in-app until the fix.**
- **hooks.ts UI affordance follow-up (tada)** → **OF-41** (tada#4,
  filed 12-28) — `useWriteLaneActive()` reads `state.active` only; the
  operator's 12-28 screenshots widened the residual: a settled non-ok probe
  (CF 530 error page) actively un-sets the flag mid-session, hiding the
  composer and inerting writes even after a live boot. Priority + fix
  direction live in `00-synthesis.md` OF-41 (P2).
- **OF-34 consumer slice** — apps render the "offline since X — sign in to
  resume sync" copy from the new discriminators (api half deployed; the
  app half is a later slice, low urgency).
- **5353 attribution** — next root batch (`/tmp/sysinv-root.log`
  regeneration).
- **OF-36 artilab PDF caching** — remains P3; not Phase-0 scope.
- **RFC-011 amendment** — the delta sweep amended 9 docs; RFC-011 itself
  got no amendment (no note needed — the env gate's retirement is recorded
  in docs/configuration.md + the unit comments; if the operator wants an
  RFC-011 note, it's a one-liner for the planning session).

## Entry paths

Planning session: `rulings-of-record.md` → `00-synthesis.md` →
`suggested-tackle-order.md` Phases 1–4 → `of09-stance-delta-sweep.md`
questions → `of01-bind-mechanisms-brief.md` + follow-up study.
