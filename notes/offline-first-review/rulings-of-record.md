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
Both follow-ups delivered (`of01-followup-study-and-open-questions.md`,
`openq-decision.html`); the five design decisions resolved 2026-12-26
(`openq-decision-annotations-2026-12-26.json`):

### R1 outcome — the five open questions

- **OQ-1 (LAN surface): RULED — yes, platform lane** (option 0), plus the
  operator's tiered naming scheme of record:
  > "to avoid hardcoding IP addresses (besides 127.0.0.1), let's use
  > memogarden.localhost (same computer), memogarden.internal (same LAN;
  > please advise if inappropriate, perhaps memogarden.local?),
  > memogarden.net (remote over internet)"
  **Advise-back** (recording agent): the scheme is coherent. `memogarden.localhost`
  — RFC 6761 loopback, already proven on this box. For LAN: `.local` is the
  mDNS-reserved domain (RFC 6762) — the right choice **if** advertised via
  mDNS (which the OQ-3 fallback does); `.internal` is the ICANN-reserved
  private TLD (2024) — safe from future delegation, resolved via router
  DNS/hosts, mDNS-independent; `.home` (the study's suggestion) is NOT
  standardized — the operator's `.internal` instinct beats it; `.home.arpa`
  (RFC 8375) is the standards-track home alternative. Suggested layering:
  mDNS `memogarden.local` as the auto-discovery default, `memogarden.internal`
  as the static fallback for platforms with poor mDNS (Android),
  `memogarden.net` for internet — which unifies with the PARKED
  managed-subdomains design direction (`notes/managed-subdomains-design-direction.md`:
  `*.memogarden.net` wildcard + CF-for-SaaS). ⚠ **Critical implication
  flagged:** service workers require a secure context — `http://memogarden.local`
  / `.internal` are NOT secure contexts, so PWAs on the LAN tier need either
  the proxy terminating TLS with an internally-trusted CA (distributed at
  enrollment, RFC-019 lane) or the LAN webapp tier stays native/API-only.
  The planning session MUST design for this — it shapes the proxy.
- **OQ-2 (gate placement): LEFT OPEN** — superseded direction:
  > "Do we have a detection/handshake/auth protocol? Detect presence of
  > memogarden server on LAN, query server identity etc and see if it is a
  > server the app has registered with before attempting connection?"
- **OQ-3 (hostname): RULED — mint a LAN hostname in `platform_hostnames`**
  (option 1), layered implementation note:
  > "When memogarden server is installed, attempt in order: 1. Mint LAN
  > hostname (on supported systems) 2. use mDNS, advertise memogarden.local"
  (enabling avahi = one system service — per the study §1.5, it is
  inactive+disabled today).
- **OQ-4 (exposure ceiling): RULED — firewall + existing app auth, stated
  as the design** (option 1), with a design thread opened:
  > "Use/design a handshake protocol to prevent inadvertent contacting of
  > incorrect server. Apps should verify memogarden server identity before
  > attempting connection. What do you propose for this use case? Any other
  > applications/services that have solved this problem already? What do
  > they use?"
  **Prior-art pointers** (recording agent): DNS-SD/mDNS **TXT-record
  advertisement** (discovery + identity in one — instance_id and a public
  key as TXT strings is the standard zero-config shape); **HomeKit/Matter
  commissioning** (pairing code → pinned Ed25519 identity — the strongest
  model, and the closest analogue to RFC-018 enrollment); **Tailscale**
  (identity = long-term node pubkey, never network location); Matrix
  `.well-known` server discovery; the anti-pattern: SSDP/UPnP (no identity
  model, historical vulnerability morass). A home-grown shape that composes
  with what already exists: mDNS TXT advertises `instance_id` + instance
  public key; apps pin the instance identity at enrollment (RFC-018/RFC-019
  already mint and register identity; `/-/health` already exposes
  `instance_id`); the "handshake" = verify the advertised identity against
  the enrolled instance before any session auth. Full protocol design =
  planning session.
- **OQ-5 (pattern scope): RULED — one shared multi-backend front door**
  (option 2 — **overrides** the study's memogarden-only recommendation):
  > "Recommend mitigations or improved designs. Users are likely to
  > create/adapt their own apps and shouldn't have to struggle with
  > firewall config etc. Ideally memogarden proxy handles all negotiation
  > on their behalf so apps only need to know standard hostnames, verify
  > server identity, then authenticate"

### Phase-0 annotations (2026-12-26, `phase0-plans-annotations-2026-12-26.json`)

- **OF-09 RE-DIRECTED (PL-1: all four options rejected)** — no new RFC:
  > "This stance doesn't seem suitable as an RFC; it simply imposes
  > constraints on the solution, for reasons that are already well
  > understood. Since implementation details don't belong in an RFC,
  > consider which existing RFCs need updating to reflect this stance."
  New shape: a **delta sweep over existing RFCs/plan docs** (RFC-019
  delta-review note style) — identify which existing documents carry
  online-assumptions or need stance reflections, apply note-style
  amendments, PRD principle included in the sweep proposal. The stance
  memo + AGENTS.md #6 remain the statement of record.
- **PL-2 APPROVED as proposed** — file in `ngjunsiang/tada` + fix this
  phase (per-TYPE probes ported from billy `8ffb0e2`).
- **PL-3 APPROVED with a scope addition (operator comment)**:
  > "We added that flag while still implementing scope enforcement, but
  > now it is very much a part of the architecture already. Let's switch
  > to having scope enforcement on by default (expected behavior), with a
  > run flag that can disable it. Disabling via config file or env var
  > deferred for when needed (we don't want to make it easy to disable
  > scope enforcement yet; this seems like a footgun for users)"
  Scope: (1) api — enforcement defaults ON in code; the
  `MEMOGARDEN_SCOPE_ENFORCEMENT` env gate RETIRED; disable path =
  launch-time flag, design deferred (config/env disabling deliberately
  excluded — footgun prevention). (2) generator env-preservation via
  drop-ins as proposed. This makes the RFC-011 flip permanent — RFC-011
  gets an amendment in the OF-09 delta sweep.
- **PL-4 APPROVED: all ten sweep items** (incl. OF-34, the one I left
  unchipped).

### New threads opened by R1's outcome (fold into the ladder at the planning session)

1. **Server-identity handshake protocol** (OQ-2 + OQ-4 + OQ-5 converge):
   LAN discovery → identity verification → negotiated connection; likely
   rides mDNS TXT advertisement + RFC-018/019 enrollment identity +
   `/-/health` instance advertisement. Prior art surveyed above.
2. **Multi-backend LAN front door**: the proxy generalizes beyond the core
   to user-created apps — negotiation handled on the app's behalf; apps
   know standard hostnames, verify identity, authenticate. Touches the
   client-platform spec's app model and concentrates firewall exposure
   into one gated place.
3. **Naming scheme + TLS-for-LAN**: the three-tier hostname plan
   (`memogarden.localhost` / `memogarden.local`+`.internal` /
   `memogarden.net`) + the SW-secure-context constraint on the LAN tier
   (proxy TLS with an enrollment-distributed internal CA, or LAN webapp
   tier native-only). Feeds the parked managed-subdomains direction.
   **Recommended cert approach (2026-12-26, agent recommendation):**
   mint-at-install — one internal CA (ECDSA P-256, 10 y, name-constrained
   to memogarden names + private IP ranges, CA key in HACM), one leaf per
   site (SAN: the three memogarden names + loopback + current LAN IP,
   2–5 y, key on proxy only), served by Caddy `tls cert key`; devices
   trust the root via the RFC-019 enrollment lane (iOS profile + trust
   toggle, Android user CA — Chrome trusts, native apps need
   `networkSecurityConfig`, Linux/macOS store import). mkcert = quick-start
   fallback only (no name constraints, no custody); step-ca = rejected for
   service minimalism; public-CA-for-public-name (Let's Encrypt DNS-01 on
   `*.memogarden.net`) = viable pocket option but changes the ruled naming
   and broadcasts the home IP via public DNS. Bonus: a name-constrained
   owned CA lets apps PIN the CA key for the OQ-4 handshake — server
   identity verification becomes TLS-level.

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
