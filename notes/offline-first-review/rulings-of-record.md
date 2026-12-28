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
in lieu of Accept, perhaps a Request changes button alone is unnecessary
and comments box for additional comments"

Folded into the v2 review doc + recorded in agent memory (design-session
style).

## Phase-2 thread resolutions (2026-12-28)

Source: the Phase-2 planning session (docs before code; Phase-1 ground
truth absorbed — `phase1-close-out.md` incl. the 12-27 phone addendum).
These are the session's rulings of record; items needing an operator call
are flagged. Spec docs land from this session's worktree: Thread A =
`plan/server_identity_handshake_specification_v0_1.md` + pointer
amendments; Thread C = client-platform §9 + RFC-019 §10 amendment
blocks; Thread B = `notes/offline-first-review/phase2/front-door-design.md`.

### Thread C — naming tiering (ratified against the phone findings)

**C-1 The four tiers survive AS-IS** (names unchanged:
`memogarden.localhost` / `.local` / `.internal` / `.net`). What changes is
role:

- `.localhost` — same-computer tier (RFC 6761). Unchanged.
- `.local` — mDNS tier: alive on mDNS-capable desktop platforms
  (Linux+avahi, macOS, Windows 10+); empirically DEAD in Android browsers
  (12-27 addendum). **Loses the "auto-discovery default" role** — it is
  the mDNS-capable tier and the DNS-SD identity-advertisement carrier
  (Thread A).
- `.internal` — the static DNS tier = the universal LAN name, resolved by
  explicit configuration: **router DNS entry RECOMMENDED** (one config,
  covers every LAN device incl. phones — operator action item), desktop
  hosts-file fallback, first-touch bootstrap as the no-config lane.
  ICANN-reserved private TLD (2024), safe from delegation.
- `.net` — remote/tunnel tier; online enhancement (R2). Unchanged.

**C-2 Discovery re-homes** from a name-default to the handshake's
discovery plane (Thread A lanes D1/D2/D3). The "mDNS as auto-discovery
default" assumption is RETIRED as dead on Android.

**C-3 Phone-on-LAN un-parking** (the 12-27 PARK ruling):

- **RECOMMENDED un-park (operator action item): router DNS entry**
  `memogarden.internal A 192.168.1.49`. Config-once on the home router;
  zero code — CA (already trusted on the phone), SANs, and the allowlist
  exact-entry are all live, so the phone's Chrome works immediately.
  Firefox stays the default browser but is not the LAN browser of record
  (its per-browser system-store toggle remains an operator-optional
  fix).
- **PROPOSED, operator ruling at spec review: identity-verified host
  lane** — the Host allowlist gains a rule accepting a raw-IP Host ONLY
  when the connection's TLS cert chains to the instance CA (IP SAN
  covered) AND the instance identity verifies (handshake). Browser-side
  TLS hostname validation already kills DNS-rebinding for browser
  clients (our cert carries no attacker-name SAN), so the exact-name
  model keeps its defense; the 12-27 raw-IP ban is superseded ONLY
  within this verified posture. Default stays closed until the operator
  rules.

  **DISPOSITIONED (2026-12-28, operator direction): the lane is PARKED
  — stays closed.** The Android surface gets revisited first in light
  of the mDNS limitation (the MG Android app is to be extended in
  subsequent phases as an MG satellite, secondary API source — see
  `notes/android-satellite-design-direction.md` for the platform facts
  and design tensions). Mechanics correction of record: the proposal's
  "CA-chained TLS" condition is client-side enforcement (browsers
  validate automatically; the proxy cannot observe it) — the real
  ruling axis was SCOPE, and parking it while the satellite direction
  matures is the minimal choice. The router DNS entry stands as the
  near-term action item (static DNS confirmed available on the home
  router 12-28).

**C-4 Cert approach RATIFIED by execution** (minted CA + leaf live
2026-12-26; sweep Q1 closed). Mint-at-install is the standing model; the
leaf re-mints INDEPENDENTLY of the CA, so SAN churn (e.g. LAN IP change)
needs only a proxy cert redeploy — never device re-trust. TOFU-SPKI
(client-platform §9.4 / RFC-019 §10.2/§15.3) is superseded as the LAN
DEFAULT by CA-distributed trust + instance pinning (Thread A); TOFU-SPKI
remains the native-app fallback where no CA is installed. Those sections
are amended accordingly.

**C-5 Advertiser: avahi is the LANDED advertiser** (Phase-1,
operator-gated; address record today). Client-platform §9.2's
"python-zeroconf ruled default" is superseded (zeroconf-in-process
stays an allowed alternative for packaged installs). DNS-SD service
advertisement (TXT identity fields) = Thread A's design.

### Thread A — server-identity handshake (spec of record)

**A-1 Spec home: a new process spec**
`plan/server_identity_handshake_specification_v0_1.md` (house rule:
process specs take `<topic>_specification_vN_M.md`; OF-09 PL-1 —
implementation details don't belong in RFCs). **RFC-021 NOT minted**
(the tackle-order's RFC-021 candidate is superseded by the process-spec
rule; the number stays free). RFC-019 §10/§11.1, client-platform
§8/§9/§11.1, and RFC-018 §5/§6 receive note-style pointer amendments
(delta-review style).

**A-2 Identity anchor: a separate instance identity keypair** (Ed25519,
minted at install/first boot; custody `~/.config/memogarden/identity/`
0700 dir / 0600 keys, HACM when live — same lane as the TLS keys). NOT
the TLS leaf key: identity must outlive leaf rotation, and leaf re-mints
(SAN churn, e.g. LAN IP change) must not rotate identity. Precedent:
Tailscale/HomeKit — identity = long-term key, never network location.

**A-3 Identity surface: new reserved path `/-/identity`** (unauthenticated
like `/-/health`; public material only: `instance_id`, `instance_name`,
`pubkey`, `key_id`, `tls_ca_fingerprint`, `tls_leaf_fingerprint`). Active
proof: `?nonce=<random>` → `proof` block = Ed25519 signature over
`(nonce || instance_id)`. Channel binding (TLS exporter) = optional
hardening, noted, not v1.

**A-4 Enrollment pinning (the wire detail)**: the RFC-018 §6 step-5
completion payload gains `server_identity` {`instance_id`, `pubkey`,
`key_id`, `tls_ca_fingerprint`, `tls_leaf_fingerprint`}; apps record it
in the connection registry (client-platform §8.1 gains the fields;
fail-closed extends to pubkey/CA-fingerprint change → user-confirmed
re-pin). First-touch pre-enrollment capture is allowed (public
metadata); the enrollment response MUST match the captured pin
(mismatch = abort).

**A-5 Verification profiles per lane**: LAN = internal-CA chain +
name/IP-SAN validation + instance pin (+nonce proof); tunnel = web PKI
(CF edge cert) + instance pin; **plain-HTTP fallback = DISCOVERY ONLY,
never verification** (an identity document served over plain HTTP is
unauthenticated; verification REQUIRES the TLS+CA layer; the
scoped-key-only rule is unchanged).

**A-6 The handshake state machine**: discover → connect (TLS) → verify
(instance) → authenticate (existing lanes, unchanged) → operate.
Discovery lanes: **D1** DNS-SD `_memogarden._tcp` + TXT
(mDNS-capable platforms; fields of record: `instance`, `pk`, `name`,
`ver`, `idm`, `tls=1`, `port=8443` — supersedes client-platform §9.2's
list, incl. port 7400→8443), **D2** static names (router DNS / hosts),
**D3** typed/first-touch entry; reconnect uses stored config (no
discovery; steps 2–3 only; §9.3's no-IdP-round-trip rule stands).
Failure at any step = local-first posture (no dead ends, no
auto-re-enroll).

**A-7 Increment ladder (live vs designed, honest)**: **v0 = live
today** (TLS CA-chain + `/-/health` `instance_id`; the 12-27 403-proof
already proved the TLS layer end-to-end incl. Chrome IP-SAN match);
**v1 = the design of record** (+ `/-/identity`, TXT identity
advertisement, enrollment `server_identity` — awaiting an
implementation slice); **v2 optional** = channel binding.

**A-8 What stays**: RFC-018 §12 HTTP-only (the handshake rides
HTTPS/HTTP like everything else — no second transport); RFC-019 §10.3
ruled rejections; client-platform §11.4 cookie rules. Threat-model
honesty is recorded in the spec: defends against wrong-server contact,
LAN MITM without the CA key, and name/IP churn; does NOT defend against
CA/instance-key compromise or plain-HTTP first-touch MITM.

### Thread B — LAN front door (ratified + invariant; after A)

**B-1 The front door of record** = ONE gated LAN listener (proxy :8443,
home-subnet firewall rule) + the tunnel, both terminating at the
platform (loopback :7400). Platform-hosted apps at `/apps/<slug>/`
already ride it — **nothing moves**: all seven surfaces migrated per
client-platform §13.1 (ports 7427–7431 retired). OQ-5's concern is
answered: apps know standard hostnames, verify server identity
(Thread A), authenticate — no per-app firewall config.

**B-2 Standing invariant (platform law)**: NO MemoGarden component ever
binds a non-loopback interface; LAN exposure exists ONLY through the
front door. New apps inherit it by construction (platform statics +
BFF). Providers/agent daemons stay loopback/unix-socket (the unaffected
lane).

**B-3 `memogarden.app.yaml` `server:` block — DESIGNED, PARKED** (no
live use case): optional declaration for user-created NON-platform
backends (`listen: 127.0.0.1:<port>`, path prefix
`/apps/<slug>/srv/`) reverse-proxied by the front door; the loopback-bind
invariant holds. Landing waits for the first real user-created-backend
app.

**B-4 Firewall posture of record**: ONE rich rule tcp/8443 from
192.168.1.0/24 (landed Phase-1); new apps NEVER add firewall rules;
foreign-LAN = default-deny.

### Loopback recognition ruling (operator, 2026-12-28)

> "add 127.0.0.1 to Host allowlist, but consider it untrusted: any
> on-device app with requisite permissions can serve on 127.0.0.1 (and
> actually on any private hostname on non-android systems). Require
> successful handshake to be recognised as a Memogarden source. So any
> app scanning for memogarden sources should only display
> successfully-handshaken servers. This is the fallback path on Android
> for PWAs."

Ruling (recording agent's decomposition):

- **Recognition rule (client-side law, all apps):** a source at ANY
  address form — loopback, LAN name, raw IP, tunnel — is recognized as
  MemoGarden ONLY after a successful handshake (instance-identity
  verification). Scanning/discovery UIs MUST display only
  successfully-handshaken servers.
- **Loopback and on-device names are UNTRUSTED by default:** any local
  process can serve on `127.0.0.1`, and on desktop systems any local
  process can claim any hostname (hosts-file). On-device, neither
  ports, names, nor addresses are trust anchors — keys are.
  `127.0.0.1` is acceptable as a CANDIDATE source address (the Android
  satellite lane), never as trust.
- **Server-side Host allowlist: UNCHANGED by this ruling** — `127.0.0.1`
  is already accepted on the loopback listener (client-platform §11.3 of
  record); the raw-IP lane stays PARKED (C-3 disposition above).
- **The Android PWA fallback path of record:** PWA → on-device satellite
  over loopback, gated by the recognition rule — complementing the name
  origin (router DNS entry) and the tunnel.
- Lands as: handshake spec §8 loopback profile + §9 threat-model note +
  §4 pointer; client-platform amendment block (recognition rule);
  `notes/android-satellite-design-direction.md` gains the ruling + the
  elevated first design question (what a satellite proves — its own app
  identity; the instance key lives on the server).
