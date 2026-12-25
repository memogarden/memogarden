# OF-01 follow-up — user-service compatibility study + the five open questions unpacked

**Date:** 2026-12-25 · **Under:** R1 ruling (structural split, option 1 —
`rulings-of-record.md`, annotation `of01-decision-annotations-2026-12-25.json`) ·
**Delivers:** the operator's two requests from that ruling —

1. *Subtask study:* "is this setup friendly with other network services when
   installed as a user service?" → **Part 1**.
2. *"I'm going to need the open questions unpacked for me, they are too dense
   and context-dependent for me to comprehend"* → **Part 2**.

**Method:** read-only host probes only — `ss -tlnp` / `ss -ulnp`,
`systemctl --user list-units`, `systemctl list-units --state=running`,
`ip -4 addr show`, one python socket-bind semantics test (bind + close on a
free port; no service touched), and reading of unit/config files
(`memogarden.service` + drop-in, `cloudflared-tada.service`,
`~/.cloudflared/config.yml`, `/etc/firewalld/zones/public.xml`,
`/etc/NetworkManager/dispatcher.d/`, `~/.config/memogarden/config.toml`,
`memogarden-api/gunicorn.conf.py`, `api/middleware/platform.py`, sysinfo
`SECURITY-INVENTORY.md` + `systemd/user/` + `systemd/user/README.md`).
**No service, network, firewall, or file changes were made. Nothing was
deleted.** Evidence citations are per claim; anything not probed live is in
§1.7 "Unverified claims".

---

## Part 1 — user-service compatibility study

**The ruled setup being studied** (R1): `memogarden.service` permanently
loopback-only (`127.0.0.1:8600,127.0.0.1:7400`); a separate
`memogarden-proxy.service` (user unit) binding wildcard `0.0.0.0` on
unprivileged high port(s), forwarding to the loopback core; foreign-LAN gate
= a static firewalld rule keyed to the home subnet 192.168.1.0/24.

### 1.1 Listening-surface inventory (live, 2026-12-25)

`ss -tlnp` returned **14 TCP LISTEN rows** — the table below has exactly
14 rows, one per row of that output. "User" = runs inside the operator's
session (systemd user unit or user-session process); "System" = root-owned
system unit. Pids for root-owned processes are invisible to non-root `ss`;
those attributions come from the running system-units list plus the root
probe recorded in sysinfo (`/tmp/sysinv-root.log`, cited in
SECURITY-INVENTORY §2).

| # | Local address:port | Owner (process) | Unit / origin | Level | Bind pattern | Role |
|---|---|---|---|---|---|---|
| 1 | `127.0.0.53%lo:53` | systemd-resolved | `systemd-resolved.service` (system, running) | System | loopback stub | DNS stub (0.0.0.0-side absent) |
| 2 | `127.0.0.54:53` | systemd-resolved | same as #1 | System | loopback stub | DNS stub (second stub address) |
| 3 | `127.0.0.1:631` | cupsd | `cups.service` (system, running) | System | loopback | Printing (IPP) |
| 4 | `[::1]:631` | cupsd | same as #3 | System | loopback (v6) | Printing, IPv6 loopback |
| 5 | `127.0.0.1:11434` | ollama | `ollama.service` (**user** unit, sysinfo manifest) | User | loopback | LLM server (GLM-OCR encoder) |
| 6 | `127.0.0.1:20241` | cloudflared | `cloudflared-tada.service` (**user** unit) | User | loopback | tunnel metrics endpoint (config `metrics: 127.0.0.1:20241`) |
| 7 | `127.0.0.1:8600` | gunicorn (pids 206627/206630) | `memogarden.service` (**user** unit) | User | loopback | MemoGarden legacy API surface |
| 8 | `192.168.1.49:8600` | gunicorn (same pids) | `memogarden.service` (**user** unit) | User | **LAN IP (lease-dependent)** | MemoGarden LAN API — the bind that made the 12-23 crash-loop class (`MEMOGARDEN_BINDS=127.0.0.1:8600,192.168.1.49:8600,127.0.0.1:7400`, deployed unit `~/.config/systemd/user/memogarden.service`) |
| 9 | `127.0.0.1:7400` | gunicorn (same pids) | `memogarden.service` (**user** unit) | User | loopback | MemoGarden platform surface — tunnel origin (all `~/.cloudflared/config.yml` ingress lines → `http://127.0.0.1:7400`) |
| 10 | `*:1716` | kdeconnectd (pid 1909) | KDE Plasma session daemon — **not a systemd unit** | User-session | **wildcard (all interfaces)** | KDE Connect discovery/transfer |
| 11 | `127.0.0.1:7455` | python3 (pid 129754, `server.py`, cwd `~/ngjunsiang/retreat-scan-20261223/work/ui`) | ad-hoc scratch process | User-session | loopback | retreat-scan scratch test server |
| 12 | `127.0.0.1:7499` | python3 (pid 244256, `tests/srvtest/launch.py`, cwd `~/memogarden`) | ad-hoc scratch process | User-session | loopback | retreat-scan scratch test server |
| 13 | `127.0.0.1:47821` | ZCode (pid 3432) | agent tooling process | User-session | loopback | agent tooling IPC |
| 14 | `127.0.0.1:40237` | zcode-cli (pid 4160) | agent tooling process | User-session | loopback | agent tooling IPC |

Non-TCP surfaces seen in the same probe pass (not counted above — they are
not TCP LISTEN rows):

- **UDP**: `41641` wildcard ×8 rows (tailscaled, logged out — sysinfo R5);
  `*:1716` + ephemeral `*:34677/35955/34807` (kdeconnectd); `*:5353`
  (kdeconnectd) plus one **unattributed** `0.0.0.0:5353` row (§1.7);
  `224.0.0.251:5353` multicast (terrarium); ephemeral wildcard UDP
  `38927/38974/46123` (cloudflared — QUIC edge-connection sockets, outbound,
  not inbound listeners) and `34222` (firefox, WebRTC).
- **Unix-domain sockets** (no TCP surface, unaffected by any of this):
  `memogarden-embed.socket`, `memogarden-docling.socket`,
  `memogarden-artifact-handler.socket` — all socket-activated user units
  (sysinfo manifest rows).

System services that matter for context but listen on nothing relevant:
`firewalld.service` (running — see §1.4), `NetworkManager.service`
(running; `dispatcher.d/` exists but is **empty** — `ls` shows only the
stock `no-wait.d/pre-down.d/pre-up.d/` subdirs, zero scripts), avahi-daemon
(**inactive + disabled** — `systemctl is-active/is-enabled` both negative).

Inventory drift note: sysinfo SECURITY-INVENTORY §2's Listeners table still
shows `7429 artilab.service` as live; that unit retired 2026-12-14
(README tombstone row; deployed file on disk, `disabled`; live `ss` shows no
7429). Pre-existing strike-throughs exist for 7427/7428; the 7429 row needs
the same treatment on the next record-sync pass (left untouched here —
read-only task).

### 1.2 Precedent check — does any user service already bind wildcard?

**No systemd user unit on this box binds a wildcard TCP address today.**
Checking the inventory above: every user-unit listener is loopback
(ollama, cloudflared metrics, memogarden ×3) except memogarden's
`192.168.1.49:8600`, which is a **specific lease IP**, not a wildcard — and
that lease-dependence is precisely the OF-01 failure mode.

The **nearest analogue is `kdeconnectd`**: a *user-session* process (launched
by Plasma, not systemd-managed) binding `*:1716` TCP wildcard plus UDP —
i.e. user-context wildcard binds already happen on this box, and their
exposure is already governed by the firewalld public zone (ports
1714-1764 tcp/udp allowed in `/etc/firewalld/zones/public.xml`). That is
exactly the shape the ruled option proposes for the proxy: user-context
wildcard bind + firewall-scoped exposure. So the ruling has a working
in-box precedent at the process level, but **no systemd-user-unit wildcard
bind has ever shipped here** — `memogarden-proxy.service` would be the
first. (Historical footnote: the only flagged wildcard bind on this box,
`passimd` on `0.0.0.0:27500`, was a *system* service and was masked
2026-10-11 — sysinfo R7.)

### 1.3 What a user unit can and cannot do (privilege audit)

- **Binding unprivileged high ports (≥1024): works from a user unit, no
  capabilities needed.** Verified live: an unprivileged python process bound
  `0.0.0.0` on an ephemeral port and listened. The proposed proxy needs
  **no root, no `CAP_NET_BIND_SERVICE`, no AmbientCapabilities line** —
  contrast the Caddy :80 recipe (R7), which needs root/system machinery
  precisely because port 80 is privileged. On ports ≥1024 the ruled option
  needs none of that.
- **Firewall management: a user unit CANNOT do it.** The box's firewall is
  **firewalld, a root-owned system service** (`firewalld.service`, running;
  rules in `/etc/firewalld/zones/public.xml`, root-owned). A user unit
  cannot add, edit, or reload firewalld rules — by design. So the
  home-subnet gate rule is necessarily a **root-owned, static, system-level
  artifact**: one-time sudo-gate edit + sysinfo citizenship record. This is
  a feature of the ruled design, not a bug — the gate lives at a layer no
  user-session crash or bad deploy can touch. Note `NetworkManager/dispatcher.d/`
  is empty today: there is no dispatch-hook machinery in place to lean on
  (relevant to open question 2).
- **Sockets unit can create**: everything else (Restart=, MemoryHigh=,
  RuntimeDirectory=, etc.) — the same toolset `memogarden.service` already
  uses (see its memory-cap drop-in). No new systemd vocabulary required.

### 1.4 The proposed `memogarden-proxy.service` analyzed

**(a) Port-collision check against the inventory.**
A wildcard bind on port P collides with *any* existing bind on P on any
address, including the core's loopback binds — verified empirically on this
host: with `127.0.0.1` held on a free port (SO_REUSEADDR set on both
sockets), a `0.0.0.0` bind of the same port failed `EADDRINUSE`
(python socket test, 2026-12-25). Consequence, stated plainly:
**the proxy cannot take :7400 or :8600 on `0.0.0.0` while the core keeps
its loopback binds on those same ports.** The core keeps
`127.0.0.1:8600` + `127.0.0.1:7400` (that is the entire point of the split —
tunnel upstreams and local agents must not hop the proxy), so the proxy must
use **its own distinct port(s)** — any port outside the current occupied set
{53, 631, 1714-1764, 7400, 7455, 7499, 8600, 11434, 20241, 40237, 47821}
works, and none of the occupied ports are in a protected range. The
alternative shape — proxy binding the LAN IP `192.168.1.49` itself —
collides with nothing today (the core drops its `192.168.1.49:8600` bind
under the split) but reintroduces lease-dependence, i.e. brief option 2's
watcher-managed shape. (SO_REUSEPORT could technically let wildcard and
loopback share a port, but it makes the kernel load-balance connections
across both sockets — traffic would unpredictably land on the proxy or the
core — reject; distinct ports is the clean answer.)

**(b) Privilege requirements.** None, per §1.3: high ports + user unit.
This is the contrast with the Caddy :80 recipe — the ruled proxy needs
nothing root except the one-time firewall rule below.

**(c) Firewall ownership.** The box runs **firewalld** (system unit,
root-owned). Today's only project-related rule is the rich rule in
`/etc/firewalld/zones/public.xml`: `tcp/8600 ACCEPT from source
192.168.1.0/24` (added 2026-12-15, SECURITY-INVENTORY §2) — the android
trellis pairing lane. Under the ruled split the gate for the proxy is one
more static, source-scoped rich rule naming the proxy's port(s) + the home
subnet — root-owned via sudo-gate, recorded in sysinfo, **static thereafter:
it cannot crash, cannot fail to load, and needs no daemon beyond firewalld
itself (which already runs)**. A user unit neither owns nor needs to own
that rule — the division of labor is: user unit owns the *bind*, system
firewalld owns the *gate*.

**(d) Exposure posture — stated plainly.** A wildcard bind exists on
**every** network the laptop joins: home LAN, travel wifi, phone hotspot,
coffee shop. Today's posture is the opposite — the LAN bind simply doesn't
exist off-home (that "protection" was the crash-loop's other face). Under
the ruled design the bind is permanent and **the firewalld source-scoped
rule is the only network-layer gate**. Two honest caveats: (i) the gate is
off entirely if the firewall zone ever stops covering the interface —
today `public` covers `wlp2s0` (SECURITY-INVENTORY §2, zone XML cited) and
default-deny handles everything not explicitly allowed; (ii) the source test
`192.168.1.0/24` matches *any* network whose router uses that subnet — the
single most common consumer-router default — so a café on 192.168.1.0/24
admits its clients to the proxy's ports. The compensating layer is the
platform's own auth (every route key/JWT/BFF-gated except the rate-limited
public enrollment intake — SECURITY-INVENTORY 2026-12-15 note), which is
open question 4. Neither caveat is new to this design — but under a
wildcard bind they become load-bearing instead of theoretical.

**(e) Restart/crash blast radius.** Proxy dies or crash-loops: LAN/phone
clients lose their origin — and *only* that. The core keeps serving loopback
(agents, local tooling); the tunnel keeps serving the internet side because
**cloudflared's upstreams are all `127.0.0.1:7400`, which does not traverse
the proxy** (`~/.cloudflared/config.yml` — every ingress line, cited). WAN
enhancement and offline core are both untouched. Degradation lands exactly
where R2's vocabulary wants it: LAN attach is the piece that degrades, and
it is an enhancement layer. Contrast today: one gunicorn process holds all
three binds, so a bind-related death takes *everything* down at once
(12-23: tunnel 502s, all PWAs down, counter 685).

**(f) SSE pass-through.** Two proven-safe shapes on this box: Caddy as a
reverse proxy (SSE-safe per sysinfo
`agent-observations/localhost-reverse-proxy-caddy-recipe.md`, cited by the
brief §2.5) or a raw TCP proxy (byte-transparent — SSE-safe by
construction). What is **ruled out** is a second gunicorn re-serving the app
(single-worker constraint: SSEManager and the HACM `_KDF_LOCK` are
in-process — `gunicorn.conf.py:62-64`, brief §2.5). So the proxy can be
either a ~20-line stdlib TCP forwarder or Caddy; both are user-session
material. Note the proxy forwards and forgets — it pins no SSE state, so a
proxy restart drops in-flight LAN SSE streams only (core-side streams are
unaffected).

**(g) Session-scoped posture.** Linger is **off** for this user
(`systemd/user/README.md`) — every user unit, core included, exists only
while a session is active. The proxy inherits that: no LAN origin when
logged out, identical to the core's posture today. No new operational
surprise; just part of the compatibility picture.

**Verdict: friendly.** The ruled setup composes cleanly with this box's
network services — it adds one loopback-forwarding user unit and requires
no privileges, no new daemons, no changes to any neighbour's config. The
three conditions that make it friendly:

1. **Distinct ports** for the proxy (wildcard cannot share :7400/:8600 with
   the core's loopback binds — §1.4a) — pick from the free high-port space.
2. **The firewall rule is the load-bearing gate and is root-owned** — it
   must be added via sudo-gate + sysinfo citizenship *before* the proxy
   carries LAN traffic, and the existing `tcp/8600` rich rule must be
   revisited at the same time (its target port semantics change when the
   LAN bind moves — §1.5, firewall row).
3. **The OF-22 hostname decision must land** or LAN platform clients get a
   403 at the app layer regardless of the proxy working
   (`platform.py` Host allowlist fails closed on raw LAN-IP hosts —
   `hostname_allowed`, 403 guard at the `_path_routes` surface; the
   `memogarden.home` question is open question 3).

### 1.5 Interaction with each neighbour

| Neighbour | Interaction with the ruled proxy setup |
|---|---|
| `memogarden.service` (core) | Drops its `192.168.1.49:8600` bind → permanent loopback-only. Its failure mode (the crash-loop class) becomes structurally impossible (brief §2.5). Its unit shrinks; the memory-cap drop-in is untouched. |
| `cloudflared-tada.service` | **Untouched.** All ingress upstreams are `127.0.0.1:7400` — the tunnel never traverses the proxy; its metrics port (20241, loopback) is unaffected. WAN enhancement keeps working with the proxy dead. |
| firewalld + the `tcp/8600` rich rule | The one rule that must change shape: today it opens the *core's* LAN bind port to the home subnet; under the split the LAN-facing port(s) are the proxy's, so the rule's target port follows (or a second rule is added for the proxy port and the 8600 rule retires with the bind — operator's call at implementation). Root-owned edit, one time, static thereafter. |
| `kdeconnectd` (`*:1716` + UDP) | No bind conflict (1716 is KDE's, outside the proxy's free-port space; ports 1714-1764 should be avoided as a matter of hygiene since the firewall already treats them as KDE Connect's). Its wildcard+firewall-zone pattern is the precedent this design formalizes (§1.2). |
| `ollama.service` (`127.0.0.1:11434`) | None. Loopback-only, no port adjacency, no shared state. |
| systemd-resolved (:53 stubs), cups (:631) | None. Loopback system services; the proxy adds nothing on their ports or paths. |
| `tailscaled` (41641/udp, logged out) | None today (logged out). If re-enabled (R5), it is UDP-only on its own port — no TCP interaction with the proxy. |
| retreat-scan scratch servers (:7455, :7499) | None — ephemeral loopback scratch, will not persist; the proxy should simply not pick those ports (they'll be gone soon anyway). |
| socket-activated workers (embed/docling/artifact-handler) | None — unix-domain sockets only; no TCP surface exists to interact with. |
| avahi-daemon | Inactive + disabled — no mDNS advertisement exists today, so the proxy neither conflicts with one nor gets one for free (mDNS-based LAN name resolution is an *option* in open question 3, and it would mean enabling a system service — noted there). |

### 1.6 Summary judgment

The ruled OF-01 option (loopback-only core + wildcard user proxy + static
home-subnet firewall rule) is **compatible with everything this box runs
today**: zero collisions given distinct ports (the one real constraint,
§1.4a), zero privilege escalation, zero changes to any neighbour's unit or
config, and a strictly smaller blast radius per component than today's
single-process-holds-everything topology. The costs are exactly the three
conditions in §1.4's verdict: distinct ports, a root-owned one-time
firewall edit, and the OF-22 hostname decision.

### 1.7 Unverified claims (flagged per spec)

1. **Unattributed UDP listener `0.0.0.0:5353`** — a wildcard mDNS-port UDP
   socket whose owner is invisible to non-root `ss`. avahi is
   inactive+disabled, so it is *not* avahi; likely candidate classes are
   another system daemon or a root-owned process. Benign-looking (mDNS
   port, matches the 10-11 root-probe era inventory), but it needs the next
   root batch (`/tmp/sysinv-root.log` regeneration) to attribute. Flagged,
   not probed further (read-only constraint).
2. **cloudflared UDP wildcard sockets = outbound QUIC connections** —
   inferred from cloudflared's architecture (edge-dialing connector, unit
   comment "Egress-only… no inbound ports"); not independently proven that
   none is an inbound surface.
3. **Foreign-router subnet-collision frequency** — "192.168.1.0/24 is the
   most common consumer-router default" is general knowledge, not a
   measurement of the operator's actual travel networks.
4. **Per-device hostname resolution friction** (Part 2, Q3) — estimates of
   android/iOS hosts-file editability are platform knowledge, not probed on
   the operator's devices.
5. **Caddy SSE-safety** — cited from sysinfo agent-observations (per the
   brief); not re-tested here.

---

## Part 2 — the five open questions, unpacked implications-first

Shape per question: **what it's really asking** (one sentence, no jargon) →
**why it matters** (a scenario the operator has lived) → **options** (2-4,
mutually exclusive, trade-offs) → **recommendation** (labelled first, one
line why).

### Q1. Is LAN exposure wanted long-term at all?

**Recommendation: yes — keep a LAN surface, on the platform lane via the
proxy.** R2 made "offline is the default stance, with LAN/localhost assumed
present" the model of record; a LAN origin is part of that default, and the
tunnel is the *enhancement*, not the LAN story.

- **What it's really asking:** when the phone or another device at home
  needs the server, should it reach this laptop directly over the home
  network — or should every device always go out through the internet
  (Cloudflare) and back?
- **Why it matters:** you have lived this: ISP outage, router still up.
  Today on home wifi with WAN down, a phone cannot open any memogarden
  webapp at all — the tunnel is dead, and the platform surface has no LAN
  presence (the only LAN lane is the legacy key-gated :8600 REST surface,
  no apps). The offline-first stance (R2) says LAN/localhost present =
  fully functional; if we answer "tunnel only", the stance's first-class
  case (WAN down, LAN up — OF-22) silently doesn't exist.
- **Options:**
  1. **LAN surface yes — platform lane** (proxy fronts the platform surface;
     OF-22 hostname decision required). Apps, pairing, and push all work
     WAN-less at home. Cost: one proxy unit + one firewall rule + the Q3
     hostname work.
  2. **LAN surface = legacy :8600 only** (today's de-facto state): raw API
     reachable at home WAN-less, but no webapps on LAN (they 403 on
     :7400 via LAN IP and the tunnel needs WAN). Cheapest, but the stance's
     phone-on-LAN case stays unsolved for apps.
  3. **Loopback + tunnel only** (kill LAN exposure entirely): simplest
     topology, nothing new to build or gate — but OF-22 dies and the
     default stance degrades to "online is required for multi-device",
     contradicting R2.
- **Trade-off core:** convenience/robustness of WAN-less multi-device
  versus one more unit + one more gate to reason about. Options 1 and 2
  both ride the same structural split; they differ in which lane the LAN
  surface serves.

### Q2. Where should the foreign-LAN gate live?

**Recommendation: the static firewalld rule keyed to the home subnet** —
per the R1 ruling, it is the only option that cannot crash, silently fail,
or restart anything; the watcher/hook alternatives re-introduce exactly the
class of moving-part fragility the ruling rejected.

- **What it's really asking:** when the laptop joins a network that isn't
  home, what actually stops strangers on that network from talking to the
  server?
- **Why it matters:** you have lived this: 2026-12-23, travel wifi — the
  server crash-looped 685 times and every app went down. Today's
  protection was *accidental* (the LAN bind pointed at a home IP that
  doesn't exist on travel wifi). Under the wildcard design the bind always
  exists, so the gate must be *deliberate* — and its failure mode matters
  as much as its success mode (a gate that dies silently = open server).
- **Options:**
  1. **Static firewalld rule, source = 192.168.1.0/24** (ruled option):
     root-owned, loaded by firewalld at boot, touches nothing at runtime.
     Cannot crash, needs no daemon, survives any user-session failure.
     Weakness: any foreign router also using 192.168.1.0/24 defeats the
     source test (§1.4d) — mitigated by the app's own auth (Q4).
  2. **Bind-watcher stability window** (brief option 2/3): a user daemon
     watches the lease and adds/removes a *LAN-IP* proxy bind, requiring
     the lease to hold N minutes before re-exposing. Fully user-session,
     no root; but it is one more always-running unit whose death silently
     re-arms the exposure problem, and each transition restarts the proxy
     (LAN SSE blips).
  3. **NetworkManager dispatcher script** (brief option 4): root script
     reacting to every lease event. Same gate semantics as 2 but
     root-owned, outside the user session (outside sysinfo's
     `systemd/user/` tracking), hand-rolled debounce, and the dispatcher
     directory is empty today — the machinery would be net-new and its
     failure silent.
- **Trade-off core:** a static rule trades a small known blind spot
  (subnet collision) for zero moving parts; the dynamic options trade
  tighter network-level precision for daemons that can die silently —
  the exact trade R1 already made when it picked option 1.

### Q3. OF-22 hostname decision — what name do LAN clients use?

**Recommendation: mint a LAN hostname (e.g. `memogarden.home`), add it to
`platform_hostnames` in `~/.config/memogarden/config.toml`, and resolve it
per device via hosts-file entries.** It keeps the allowlist strict and the
guard's anti-rebinding purpose intact; raw-IP allowance stays available as
a fallback if per-device friction proves unacceptable in practice.

- **What it's really asking:** when a phone opens the server over the home
  network, the server currently refuses it — the Host header
  (`192.168.1.49:PORT`) isn't on the allowlist and the guard fails closed
  with a 403 (`platform.py hostname_allowed` + the 403 guard; allowlist
  today = loopback set + readly/artilab/mg ngjunsiang.me in
  `~/.config/memogarden/config.toml`). What should the phone be told to
  type so the server says yes?
- **Why it matters:** you have lived the failure: same ISP-outage scenario
  as Q1 — phone on home LAN, server reachable, and every URL 403s because
  of a name check. Also lived in reverse: R7's ruling — bare
  `127.0.0.1:PORT`-style URLs are easy for a user to get wrong, and a raw
  IP with a port is the same class of fragile.
- **Options:**
  1. **Allow the raw LAN-IP Host on the platform lane** (code change to
     `hostname_allowed`): zero per-device setup — type
     `192.168.1.49:PORT` and it works. Weakest security-wise: the
     allowlist exists to stop DNS-rebinding/cross-host scripting; private
     IP ranges in the allowlist are exactly what rebinding attacks target.
     Also the R7 URL-fragility concern (IP + port, memorable by nobody).
  2. **Mint a LAN hostname in `platform_hostnames`** (e.g.
     `memogarden.home`) + per-device resolution: config-only server side
     (the allowlist already reads this list); per device, one hosts-file
     line (`192.168.1.49 memogarden.home`). Client implications: android —
     hosts file needs root/adb (your realme is adb-manageable, so fine for
     your phone; guests' phones can't); iOS — no hosts file without
     jailbreak (iPad loses, unless raw IP fallback); other laptops — a
     normal hosts edit. Add PWA-install nuance: PWAs prefer a stable named
     origin over an IP:port (the WebAPK credentialless-manifest lesson,
     SECURITY-INVENTORY 10-23 carve-out).
  3. **mDNS name (`memogarden.local`)**: avahi (currently inactive+
     disabled) could advertise a `.local` name so *no* per-device hosts
     edit is needed on supporting clients. Cost: enabling a system service
     (root change, sysinfo citizenship), `.local` resolution is
     unreliable on some android browsers, and it adds a discovery surface
     the firewall zone currently treats specially (`mdns` is allowed
     zone-wide already — so the discovery channel would be open even on
     foreign networks).
  4. **Hosts-file per device with the raw IP** — i.e. option 2's mechanics
     without the hostname: pointless (the Host header is still the IP, so
     the 403 remains); listed only to close it.
- **Trade-off core:** per-device setup friction (option 2) vs a code-level
  loosening of the security guard (option 1) vs enabling a system service
  with patchy client support (option 3). The hostname in the URL is also
  the only option that survives the IP changing (DHCP leases drift — the
  laptop has moved .22→.23 already, SECURITY-INVENTORY §1).

### Q4. Wildcard exposure ceiling — firewall-only gate, or also app-layer checks?

**Recommendation: firewall rule + the platform's existing auth, with no new
app-layer mechanism** — the routes are already key/JWT/BFF-gated (except
the rate-limited public intake); the honest work is documenting the
subnet-collision blind spot in SECURITY-INVENTORY when the rule lands, not
building a second gate.

- **What it's really asking:** a network-address allowlist is the only
  thing between a wildcard-bound port and whoever is on the same wifi —
  is that enough, or should the app itself also verify who is asking?
- **Why it matters:** you have lived the exact collision case without
  noticing: coffee-shop / hotel / travel routers overwhelmingly default to
  192.168.1.0/24 — the same subnet as home ("thefoxhole",
  SECURITY-INVENTORY §1). On such a network, the static rule's source test
  passes for every device in the building; the firewall cannot tell your
  living room from a café.
- **Options:**
  1. **Firewall-only:** accept the subnet-collision residual risk. The
     actual exposure then depends entirely on the app's existing auth —
     which is real (every route key/JWT-authed except the rate-limited
     public enrollment intake, per the 2026-12-15 record) — but "firewall
     is the gate" becomes a lie on any 192.168.1.0/24 network.
  2. **Firewall + existing app auth, stated as the design** (recommended):
     no new code. The layered posture is: network gate keeps strangers'
     scanners off; the app's own credential gates are what actually
     protects data when the network gate is blind. Cost: honest docs +
     keeping the auth (don't weaken the key-gated routes; the seven gated
     REST families decision stays load-bearing).
  3. **Firewall + new app-layer source checks** (middleware that itself
     inspects client subnet): defense-in-depth on paper, but it
     re-implements the firewall inside the app with the *same* blind spot
     (a 192.168.1.x client still looks local), plus new code to maintain
     and new failure modes — complexity without closing the hole.
- **Trade-off core:** only option 3 claims to close the blind spot and
   fails to; options 1 and 2 differ only in whether the residual risk is
   written down and compensated deliberately. The wildcard bind makes the
   app's auth load-bearing everywhere, not just on the internet-facing
   lane — that is the ceiling being accepted.

### Q5. Does the split become the pattern for other LAN-facing services?

**Recommendation: memogarden-only topology for now** — after the webapp
consolidation there is exactly one LAN-facing candidate left (the platform
surface); keep the proxy recipe as the template, and generalize only when
a second concrete LAN-facing service actually appears.

- **What it's really asking:** when the next service wants to be reachable
  from other devices at home, do we repeat this design per service (each
  gets a proxy unit + a firewall rule), or build one shared front door —
  or is this a one-off?
- **Why it matters:** you have lived the consolidation that answers half
  of this: readly, artilab, billy, tada, missy were each once separate
  LAN/WAN-exposed services (7427-7431), and all five collapsed *into* the
  platform surface :7400 (12-13 → 12-17 cutovers). The platform already
  ate the per-app LAN problem. A second LAN-facing service would be
  net-new, not a refactor of existing sprawl.
- **Options:**
  1. **memogarden-only** (recommended): the proxy fronts the platform
     surface; any future LAN-facing service either joins the platform
     (like the five apps did — zero new exposure) or makes its own
     case-by-case ruling using this same recipe. No speculative
     machinery.
  2. **Generalize to a shared pattern now**: define a reusable
     "wildcard proxy unit + home-subnet rule" template (per-service
     instances) in sysinfo docs and apply it to every future service by
     default. Cost: codifying a pattern before a second user exists;
     risk of templating the wrong shape.
  3. **One shared multi-backend front door** (a single proxy unit
     forwarding many ports/services): one unit, one rule set — but it
     couples unrelated services' blast radii (one proxy crash takes every
     LAN surface down), which is precisely what the split exists to
     avoid for the core.
- **Trade-off core:** option 1 keeps blast radii separate and decides
  nothing speculatively; option 2 buys consistency cheaply but early;
  option 3 buys simplicity at the cost of the isolation that motivated
  the ruling.

---

## Constraints compliance + verification

- **Read-only session:** probes = `ss`, `systemctl list`/`is-active`/
  `is-enabled`, `ip -4 addr show`, `ps`/`/proc` cmdline reads, file reads,
  one python bind-semantics test on an ephemeral/free port (bind + close;
  no listener added, no service touched). **No service, network, or
  firewall changes; no unit edits; no commits; nothing deleted; no
  kills.** The only write is this file.
- **Verification checklist:**
  1. Inventory rows = **14**, matching the 14 LISTEN rows of live
     `ss -tlnp` (2026-12-25). ✓
  2. Each Part-2 question has what-it's-really-asking / why-it-matters /
     options / first-labelled recommendation. ✓
  3. Host claims cited to probe output, unit paths, config files, or
     sysinfo records; unverified items quarantined in §1.7. ✓

*Read-only follow-up; anchors re-verified 2026-12-25.*
