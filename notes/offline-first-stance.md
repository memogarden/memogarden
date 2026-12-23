# Offline-first stance — operator directive

**Status:** RATIFIED stance (operator, 2026-12-23, on return from the phone-free
retreat; recorded 2026-12-24). This memo is the reference-of-record for the
stance. Formalization into the PRD / a dedicated RFC belongs to the upcoming
offline-first planning session (pending).

## The directive

- **MemoGarden must be offline-first in every feature we propose, discuss, and
  implement.** The trip surfaced that the memogarden server crash-loops when
  there is no internet connection, because it expects an available connection
  via ngjunsiang.me instead of falling back to memogarden.localhost (evidence
  below).
- **Every app that connects to MemoGarden must also be offline-first as a
  stance**, unless it doesn't make sense (apps that work as proxies for real
  online services cannot function offline — the exception is acknowledged, not
  stretched). Essentially: never create an app that fails the user with "you
  must be connected to the internet" and refuses all functionality. When
  offline, the app must continue functioning and present offline functionality
  to the user, including the ability to make offline changes for later syncing.

## The server-side directive (sysinfo incident, 2026-12-23)

From `~/sysinfo/incidents/2026-12-23-memogarden-stale-lan-bind-crashloop.md`
(the travel crash-loop) and the directive recorded in memory
(`memogarden-offline-robustness-direction`):

1. **Drop to localhost when there is no connection** — loopback-only binds as
   the offline posture; the service must survive network changes without a
   crash loop.
2. **Opportunistically sync while degraded/offline** — ingest timers, drains,
   whatever is queueable keeps working locally and catches up.
3. **Return to online mode only when the connection is stable** — LAN/online
   binds and externally visible surfaces come back only after stability, not
   on any transient lease.

## Scope

- Applies at three layers: the **platform server** (memogarden-api/system +
  units/timers/tunnel posture), **every app** that talks to MemoGarden (PWA,
  webapp, desktop, android), and **every future feature proposal** (design
  docs carry an offline consideration by default).
- Exception: proxy apps for live online services. Ambiguous cases get an
  explicit ruling in the proposal, not a silent assumption.

## Existing substrate (review targets)

- Client platform spec
  `plan/client_platform_specification_v0_1.md` — local store, drain protocol,
  BFF; its open-question list includes **offline-edit lanes** (this stance
  feeds that question's disposition). Its predecessor briefly carried the
  RFC-020 number (retired 12-13; the number was re-issued to the Provenance
  Ontology — an unrelated design).
- RFC-019 Round-7 F1 rationale (process isolation): "apps must survive a
  MemoGarden crash and keep working offline until the connection
  re-establishes" — canonical.
- sysinfo: the crash-loop incident (bind all-or-nothing class, restore
  gotchas), the parked Caddy loopback recipe (bare `memogarden.localhost`),
  the parked bind-watcher / per-site-bind direction.
- Travel offline audit reports `notes/travel-offline-audit/` (root
  `8716fd4`+`b233f76`): billy+tada webapp full-offline via outbox→`/mg/drain`;
  tada desktop never enrolled (dead); `memogarden.localhost` needs `:7400`.
- PWA offline-first rollout (12-04): 4 PWAs upgraded + offline-verified; 3
  durable SW invariants.

## Adequacy review (landed 2026-12-24)

`notes/offline-first-review/` — four per-surface adequacy reports + the
deduplicated, priority-ordered worklist (`00-synthesis.md`: 40 items, P0 =
OF-01 bind crash-loop class, 10 operator rulings owed). Planning session
starts from `00-synthesis.md` §7 (entry paths).
