# Rulings of record — offline-first review (operator annotations, 2026-12-25)

Source: the operator's annotated export
(`offline-first-review-annotations-2026-12-25.json`, landed via terrarium at
`~/.local/share/memogarden/sessions/default/downloads/`). Every item came
back `decision: "changes"` — a UI artifact, not a signal: the v1 doc's bare
"Accept" button did not map semantically to an option, so the operator used
the comments as the ruling channel (their own note confirms this). **The
comments below are the rulings of record**, transcribed verbatim. The
docComment ("options as radio buttons or other capturable state in lieu of
Accept… comments box for additional comments") is the binding spec for the
v2 review doc.

Interpretations below are the recording agent's; where a comment admits more
than one reading, the interpretation is flagged ⚠ for operator correction.

## R1 — OF-01 bind crash-loop class — **RULED: structural split (option 1)**

Round 1 (12-24): information requested — delivered as
`of01-bind-mechanisms-brief.md`. Round 2 (12-25, `of01-decision-annotations-2026-12-25.json`,
export v2): **selectedOption 0 — "Structural split + wildcard proxy +
static home-subnet firewall rule"** (the recommendation).

> "My understanding is:
> - memogarden binds on localhost only, always available
> - memogarden-proxy binds on 0.0.0.0, forwards received packets to localhost
>
> This seems structurally cleanest, and doesn't involve mid-uptime
> rewriting/restart rules which seem prone to crash fragility.
>
> Subtask study: is this setup friendly with other network services when
> installed as a user service?
>
> I'm going to need the open questions unpacked for me, they are too dense
> and context-dependent for me to comprehend."

Ruling: option 1 of the brief (core permanently loopback-only; separate
LAN proxy binding wildcard; foreign-LAN gate = static home-subnet firewall
rule). The operator's two-line understanding is confirmed **correct**.
Two follow-ups requested under this ruling, both in flight:
1. **Subtask study** — user-service compatibility of the wildcard proxy
   setup with this box's other network services.
2. **Open-questions unpack** — the brief's §6 questions re-presented
   implications-first (they were too dense).

## R2 — OF-02 mode model — **RULED: reframe (offline-first default)**

> "Why would we need a degraded mode for an offline-first app? There would
> be offline mode and online mode, with offline mode being the default
> stance and online mode enhancing the default stance with multi-device
> availability of recent changes. The assumption that there might not be an
> internet network connection available percolates throughout the entire
> design (but assuming LAN/localhost connection is there; absence of either
> can then be considered degraded and only allow temporary operation)."

Ruling: the synthesis's "online/degraded + stability-gated return" framing
is superseded. The model of record: **offline is the default stance** (full
functionality, loopback/LAN-served, no internet assumed throughout);
**online is an enhancement** (multi-device sync, tunnel reachability);
**degraded = even the local server is unreachable** — temporary operation
only (app-cached). ⚠ Interpretation check: "absence of either" is read as
"absence of the local (LAN/localhost) server" — i.e. losing the internet
alone is just *offline* (the default stance, fully functional), not
degraded. If the operator meant "absence of internet alone is degraded",
correct this line. Consequences: OF-01's mechanisms are evaluated under
"loopback core always up, LAN/WAN attach as enhancement" (the brief does
this); `/-/health` mode fields (W4) should express
online/offline/degraded in this vocabulary.

## R3 — OF-38 console — **RULED: live-query, not online-only**

> "For localhost/LAN operation, this is unnecessary. For remote use, yes
> this will require an online connection. Correct me if I'm mistaken."

Ruling: reject "online-only by design". The console is **live-query by
design** (no offline replica), and live queries work without internet on
localhost today. One correction to the mental model (not to the operator's
thrust): **LAN** access is currently blocked by the platform Host
allowlist failing closed on LAN-IP hosts — that is exactly OF-22 (LAN
offline origin). So today: localhost = works offline-of-internet ✓; LAN =
blocked until OF-22 lands; remote (tunnel) = needs internet, by nature.
The console work item becomes: truthful "server unreachable" notice
(instead of an "offline" notice), documented live-query posture.

## R4 — OF-20 project studio — **RULED: scuttle & rewrite**

> "Scuttle existing project, salvage any reusable parts, rewrite from
> ground zero — memogarden has shifted significantly since existing
> version."

Ruling: not revive, not park — **scuttle** (salvage reusable parts:
Svelte 5 stack, any §15 span-UI work), rewrite against the current
platform (BFF session, `/mg`, app.yaml, path-scoped SW, offline family).
Rewrite inherits the offline-first stance from day one.

## R5 — OF-07 tada desktop — **RULED: keep, first-class Electron migration**

> "Intention: Keep as first-class app (to be migrated to Electron), parity
> with mobile PWA."

Ruling: enroll-or-retire is answered — **keep as first-class**, target =
Electron app with mobile-PWA parity (offline family included). Open
implementation detail carried under this ruling: reconcile the **half-armed
flip** (`[apps.tada] write_lane = true` live, no `flip.json` — parent-verified)
per the flip runbook when the desktop lane is built; stale 12-15 build
redeployed from main at that point (DESK-2/3 fold in as gated sub-items).

## R6 — OF-08 Takeout — **RULED: Takeout lane (full scope)**

> "Scope: Takeout lane"

Ruling: option 1 — Takeout lane **with attachment binaries + calendar
path** (memogarden#33), before the 2027-02-01 Addendum deadline.

## R7 — OF-14 Caddy loopback :80 — **RULED: ratify, low priority (cosmetic)**

> "Ratify for completeness; we avoid bare 127.0.0.1:PORT URLs that user can
> easily get wrong. But consider this low-priority, cosmetic rather than
> functional."

Ruling: **ratify** the parked recipe (with sysinfo citizenship records on
landing), scheduled as cosmetic/low priority — explicitly behind any
functional offline work.

## R8 — OF-10 spec §14 / shared-appkit refactor — **RULED: amend now, defer refactor**

> "Refactor will be necessary, but defer it for a later phase; let's get
> offline-first working, then refactor"

Ruling: amend P14 (and the OQ bookkeeping) to match the R2 write-lane
reality **now** (docs-only); the shared-appkit refactor is **explicitly
deferred** until offline-first works — schedule it as a named later phase,
not a maybe.

## R9 — OF-40 android oversized files — **RULED: approval-gated ingestion**

> "Primary concern is the ingestion accidentally taking in multi-GB files
> the user intends as transient (e.g. using phone to transfer it
> elsewhere, or to upload to Telegram, etc — phones get used as
> interstitial digital places pretty often.) Consider how to get user's
> approval to ingest large files: prompt in notification perhaps?"

Ruling: reframe from "completeness" to **consent**: the risk is accidental
ingestion of transient multi-GB files. Direction: a user-approval gate for
large files (operator suggests a notification prompt); skip-and-record
remains the default until approved. Design lands in the android slice;
sizing threshold + prompt UX = open design details for that slice.

## R10 — OF-12 readly read state — **RULED: read/unread is app state; Core records read events**

> "Read/unread is app state; in memogarden, reading an article would be an
> item GET event. User marks items read/unread for bookkeeping in app, but
> might not necessarily treat bookkeeping as ground truth (e.g. marking an
> article unread for later review, even if operator has skimmed it
> already)."

Ruling: do NOT promote read/unread to Core ground truth. Core's home =
**read/visit event facts** (the URL-visit-facts direction readly's design
already anticipated); per-device read/unread stays app-local bookkeeping;
cross-device mirroring of bookkeeping (if built) is a convenience
sync, never truth. The small RFC (OF-12) drafts the event-fact shape
instead of a read-state schema.

## UI feedback of record (future review docs)

Options must be individually capturable (radio/select); no bare
Accept/Request-changes buttons disconnected from what they accept;
comments = additional notes. Doc-comment verbatim:

> "Suggestion: present options as radio buttons or other capturable state
> in lieu of Accept, perhaps a Request changes button alone is unnecessary
> and comments box for additional comments"

Folded into the v2 review doc + recorded in agent memory (design-session
style).
