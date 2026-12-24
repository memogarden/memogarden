# OF-01 brief — bind mechanisms for the crash-loop class

**Date:** 2026-12-25 · **For:** the OF-01 operator ruling · **Framing:** OF-02
annotation 12-24 — offline-first is the DEFAULT stance. **Inputs:**
`core-platform.md` §1/§5 · `00-synthesis.md` §3–4 · sysinfo incident
2026-12-23 · `notes/offline-first-stance.md` · anchors re-verified 2026-12-25.

## 0. The problem in one paragraph

The bind list is a static unit-file line — today
`127.0.0.1:8600,192.168.1.49:8600,127.0.0.1:7400`
(`~/sysinfo/systemd/user/memogarden.service:23`). Gunicorn opens all of those
addresses once at startup: 5 retries at 1 s each, then `sys.exit(1)` kills
the process before ANY socket serves, loopback included (gunicorn `sock.py`
`create_sockets`, verified :181–201). With the unit auto-restarting every
5 s (`Restart=on-failure`/`RestartSec=5`, unit :43–44), that becomes exit 1
every ~11 s, forever — exactly 12-23: counter 685 on travel wifi, tunnel
502s, all PWAs down (incident). Nuance for §2: the loop fires on *restart
attempts* — a running server whose IP vanishes serves on until its next
restart, but any restart on a wrong network (deploy, reboot, crash) starts
the loop. The class is re-armed: the home IP is back in the unit; the next
network change re-rolls the dice.

## 1. The reframed goal (per the OF-02 ruling direction)

Offline-first is the default: internet absent, LAN/localhost present.
"Online" (multi-device availability of recent changes) is an enhancement;
the old "online → degraded drop, stability-gated return" framing is
superseded. The core should serve loopback **always** — loopback addresses
exist whether or not wifi is up. Two sub-problems:

- **(A)** Guarantee the core never binds anything that can fail: no
  lease/interface-dependent address ever enters the core's bind list.
- **(B)** Expose LAN without risking the core. The tunnel's upstream is
  already loopback (`~/.cloudflared/config.yml` — all hostnames →
  `127.0.0.1:7400`), so WAN already hangs off a loopback-only core; only
  LAN exposure rides the fragile shared bind list. OF-22 (phones on a
  WAN-less home LAN have no origin) is B's content.

Terms: "drop-in" = a small systemd override file
(`memogarden.service.d/*.conf`); "lease" = the DHCP-given IP per network.

## 2. The mechanisms

### 2.1 NetworkManager dispatch hook

**How it works.** Root-owned script in `/etc/NetworkManager/dispatcher.d/`,
run by NM on every lease event (`up`/`down`/`dhcp4-change` on `wlp2s0`; NM
active — core-platform.md §1). It decides whether the current lease is home
(subnet/SSID pin), writes a `binds.conf` drop-in with/without the LAN bind,
and triggers `daemon-reload` + restart of the *user* unit from root context.

**Connection drops.** NM fires within seconds; a restart attempt before the
hook's rewrite lands still loops (§0) — bounded to seconds if the hook works.

**Connection returns.** LAN bind re-added on the next home-lease event; NM
fires per lease event including flaps, so stability gating must be
hand-rolled in the script (lease-age check or timer) or every flap
restarts the server.

**Tradeoffs.** Root-owned script outside the user session (outside sysinfo
`systemd/user/` tracking). Restart churn per flap; each restart drops SSE
streams (each pins one of 12 gthread threads, `gunicorn.conf.py:60-67`;
disconnected events not buffered, `api/events.py:~360`). Failure is silent:
a crashed hook leaves the unit static and the old failure mode returns.
Root→user-unit restart mechanics unprototyped (core unverified claim 3).
Subnet-pinned foreign-LAN posture is good — off home, no LAN bind
(incident: loopback-only is the right posture on shared hotspot subnets).

**Verdict:** crash-loop *handled* — hook failure or a bad line it writes
re-arms the class on the core itself.

### 2.2 Generator-time `--bind` per deployment site

**How it works.** `scripts/install-user-service.sh` generates the unit from
flags (defaults already loopback, :30–31) but emits exactly two slots —
`MEMOGARDEN_BINDS=$BIND,$PLATFORM_BIND` (:85) — and no
`MEMOGARDEN_SCOPE_ENFORCEMENT` line, so a reinstall can't express three
binds and silently reverts the RFC-011 flip (incident "Restore EXECUTED";
unit :16–22). A fix = ≥3 slots + overrides moved to drop-ins (OF-23). A site
move = run the generator with that site's LAN IP.

**Connection drops.** Nothing — manual per-site action; network changes do
exactly what they do today.

**Connection returns.** Manual regeneration or hand-edit — the 12-23
restore had to hand-edit because the generator couldn't express three binds
(incident).

**Tradeoffs.** Cheapest to understand, no new moving parts, stays in the
user session. But config hygiene only — satisfies neither directive, and
every future network change re-arms the class until the operator remembers.
Worth doing regardless (the scope-enforcement revert is a live trap, OF-23).

**Verdict:** neither impossible nor handled — the class stays, with cleaner
config around it.

### 2.3 User-session bind watcher

**How it works.** Small always-on user unit (`memogarden-bind-watch.service`)
polling the interface address every ~30 s (stdlib only). On change: write
the drop-in + `daemon-reload` + `systemctl --user restart memogarden.service`.
Desired-state logic lives here: immediate LAN-bind drop on address loss;
stability window (lease must hold N minutes) before re-adding.

**Connection drops.** The *running* server keeps serving (binds already
open — §0); only the next restart is at risk. The watcher rewrites within
one poll (~30 s), so a restart landing in that window loops briefly —
bounded, since the rewrite ends it.

**Connection returns.** Stability window is native — LAN bind returns only
after the lease holds N minutes, exactly directive 3. Churn = one restart
per real transition, debounced by design.

**Tradeoffs.** No root, user-session-native, naturally tracked in sysinfo —
most controllable hysteresis of the dynamic options (core-platform.md §1).
One more always-running unit; same subnet/SSID pin question as the hook;
restarts drop SSE streams (§2.1). Watcher death freezes the config — benign
then, but the class quietly re-arms.

**Verdict:** *handled*, tightest control loop. Watcher death re-arms the
class lazily (only on the next restart after a network change).

### 2.4 `/-/health` mode surfacing

**How it works.** Add `binds`/`mode` fields to the instance advertisement
(`api/middleware/platform.py:554-593` — today only status/instance_id/
identity_mode/api_version/instance_name/apps) and/or `/health`
(`api/main.py:350-356`), sourced from MEMOGARDEN_BINDS + live addresses.
Purely advisory.

**Connection drops.** No protection. Buys *visibility*: clients show
offline banners, pause SSE reconnects, defer drains instead of hammering a
dead origin.

**Connection returns.** Clients learn the posture change from the same
fields; no gating implied.

**Tradeoffs.** Small effort, zero risk, composes with everything. On its
own touches neither directive — the client half of the stance, not a bind
mechanism.

**Verdict:** neither — observability only; a complement to all others.

### 2.5 Structural split — loopback-only core + separate LAN proxy

**How it works.** `memogarden.service` goes permanently loopback-only
(`127.0.0.1:8600,127.0.0.1:7400`). LAN exposure moves to a separate
disposable proxy unit (tiny TCP/HTTP proxy or Caddy) forwarding to loopback.
It must **proxy, not re-serve**: a second gunicorn process is ruled out by
the single-worker constraint (`gunicorn.conf.py:62-64` — SSEManager and the
HACM `_KDF_LOCK` are in-process; two servers split SSE state). Caddy is
already proven SSE-safe on this box (sysinfo
`agent-observations/localhost-reverse-proxy-caddy-recipe.md`).

**Connection drops.** The core's binds are loopback addresses, which exist
independent of wifi — nothing to lose. A stale LAN IP at worst crash-loops
the *proxy* while the core keeps serving loopback and (when WAN is up) the
tunnel. Operator experience: this box's apps always work; only LAN/phone
clients lose their origin, briefly.

**Connection returns.** Two shapes. (a) Proxy binds the LAN IP: the
watcher/hook from §2.1/§2.3 manages the *proxy* unit instead of the core.
(b) Proxy binds wildcard (`0.0.0.0`): a wildcard socket keeps listening as
addresses come and go — **zero restarts, zero rebinds, ever**. Exposure
becomes a firewall question: one static rule allowing the home subnet to
the LAN ports blocks foreign-hotspot clients automatically — no daemon, no
dynamic edits (renumbered home subnet = one rare static edit).

**Tradeoffs.** One more unit/process (small) and one more debugging hop.
Churn: (a) restarts only the proxy — LAN-side SSE drops, core-side
untouched; (b) none. Wildcard + firewall needs one root-owned rule; (a)
stays fully user-session. Proxy crash = LAN origin lost, core untouched —
degradation lands where it belongs. Caveat: a raw LAN-IP `Host` on :7400
fails closed (`platform.py:237-252`, 403 guard :313-318) — the OF-22
hostname decision is required either way.

**Verdict:** makes the class **structurally impossible** for the core — no
mechanism, failure, or bad edit can hand the core an unbindable address,
because it never binds one. The only option here with that property
(core-platform.md §1, W1).

## 3. Compositions

- **Split + wildcard proxy + static home-subnet firewall rule** — the
  layered end state: core up by construction; LAN attach/detach with no
  restarts, no daemons; the gate is a static rule that cannot crash.
- **Split + bind watcher** — same core immunity; watcher manages a
  LAN-IP-bound proxy with a stability window, fully user-session. (Synthesis
  ruling 1's recommendation: split composed with (a)/(b).)
- **`/-/health` surfacing** — composes with every option (clients' half).
- **Generator fix (OF-23)** — needed under every option: under the split,
  its two loopback slots are already the right shape (OF-23 shrinks to
  env-preservation); under watcher/hook-alone it must also emit ≥3 slots or
  reinstalls re-arm the class.

## 4. Implications table

| Mechanism | Loss survivability | Return behavior | Restart churn | Added parts | Impossible? | Effort |
|---|---|---|---|---|---|---|
| NM dispatch hook | Core survives while hook works; brief loop-window | Per lease event; gate hand-rolled in script | Restart per flap w/o debounce | Root script, outside user session | No — hook failure re-arms | M |
| Generator `--bind` | None (manual per site) | Manual regeneration/edit | Reinstall only | None | No | S (owed as OF-23 anyway) |
| Bind watcher | Core survives while watcher lives; loop bounded ~1 poll | Native stability window | One restart per transition | One user unit | No — watcher death re-arms lazily | M |
| `/-/health` surfacing | None (advisory) | Advisory fields only | None | None | No | S |
| Structural split | Core survives **by construction**; proxy at worst loops | Wildcard: instant, no restarts; LAN-IP: via watcher/hook on proxy | Wildcard: none; LAN-IP: proxy-only | One proxy unit (+ firewall rule if wildcard) | **Yes — for the core** | M |

## 5. Decision menu

**Option 1 — Structural split + wildcard proxy + static home-subnet
firewall rule (recommended).** Only option where the loopback core's
survival is structural, not best-effort; LAN attach/detach needs zero
restarts and zero daemons; the foreign-LAN gate is a static rule that
cannot crash. *OF-22:* natural carrier — proxy fronts :7400 too;
hostname-allowlist decision owed (`platform.py:237-252` fails closed on
raw LAN-IP Host). *OF-23:* shrinks to env-preservation.

**Option 2 — Structural split + bind watcher on a LAN-IP-bound proxy.**
Same core immunity; explicit stability-window gating, fully user-session;
choose if the root firewall rule is unwelcome. *OF-22:* same carrier +
allowlist decision. *OF-23:* env-preservation + proxy drop-ins.

**Option 3 — Bind watcher alone (keep today's topology).** Smallest change
automating directives 1+3 on the current unit; class stays
handled-not-impossible (a dead watcher re-arms it). *OF-22:* stays open —
the LAN bind is :8600 only; phones get no :7400 LAN origin. *OF-23:*
critical (≥3 slots + preservation, or reinstall re-arms).

**Option 4 — NM dispatch hook alone.** Same automation as option 3 but
root-owned, unverified root→user restart mechanics (core unverified claim
3), hand-rolled debounce. *OF-22/OF-23:* as option 3.

**Option 5 — Generator fix only (defer the ruling).** Hygiene now; class
stays re-armed on the next network change. *OF-22:* untouched. *OF-23:*
done, nothing else improves.

## 6. Open questions to answer alongside

1. **Is LAN exposure wanted long-term at all?** Loopback-everywhere +
   tunnel-only is the simplest end state but leaves OF-22 unsolved
   (WAN-down/LAN-up is first-class per the stance) — the stance argues
   *for* a LAN surface; its shape is this ruling.
2. **Where should the stability/foreign-LAN gate live** — static firewall
   rule keyed on the home subnet (opt 1), watcher window (opt 2/3), or
   dispatch script (opt 4)?
3. **OF-22 hostname decision:** allow raw LAN-IP `Host` on :7400 (currently
   403) or mint a LAN name (e.g. `memogarden.home`) in `platform_hostnames`?
4. **Wildcard exposure ceiling (if opt 1):** firewall rule as the only
   gate, or also app-layer source checks?
5. **Does the split become the pattern for other LAN-facing services,** or
   memogarden-only topology?

---

*Read-only brief; the only write was this file. Anchors re-verified 2026-12-25.*
