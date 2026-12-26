# PHASE 1 BRIEF — the structural split (spawned session, 2026-12-26)

You are the Phase-1 session of the offline-first campaign. Mission: execute
`suggested-tackle-order.md` Phase 1 — **the structural split** (steps 5–10)
— under the rulings in `rulings-of-record.md` (R1 outcome + the five OQ
outcomes). This brief is the pinned handoff; everything below cites
committed artifacts.

## The ruled design (do not re-litigate)

`memogarden.service` goes **permanently loopback-only**
(`127.0.0.1:8600,127.0.0.1:7400`); LAN exposure moves to a separate
disposable **proxy** unit binding wildcard `0.0.0.0` on a distinct
unprivileged port, forwarding to loopback; the foreign-LAN gate = a static
**firewalld** rich rule keyed to the home subnet `192.168.1.0/24`.
Evidence + conditions: `of01-followup-study-and-open-questions.md` Part 1
(§1.4 conditions: distinct ports — wildcard cannot share :7400/:8600, the
root-owned firewall rule is load-bearing, the OF-22 hostname decision must
land or LAN clients 403).

Ruled sub-decisions you inherit: **LAN surface = yes, platform lane**
(OQ-1) · **naming tiers** `memogarden.localhost` (same machine, no TLS
needed) / `memogarden.local` (mDNS) + `memogarden.internal` (static) on
LAN / `memogarden.net` (internet) (OQ-1 comment) · **mint a LAN hostname
in platform_hostnames + mDNS advertise** (OQ-3) · **gate = firewall +
existing app auth** (OQ-4) · **cert approach = install-minted
name-constrained internal CA (ECDSA P-256, 10 y, key custody in HACM or a
0600 file if HACM is not operationally live — check first), leaf per site
(2–5 y, SAN: memogarden.local + memogarden.internal + memogarden.localhost
+ loopback + current LAN IP 192.168.1.49)** (thread 3 recommendation,
rulings-of-record) · the SW-secure-context constraint is WHY the proxy
terminates TLS.

## Execution order (from suggested-tackle-order.md Phase 1)

1. **Mint CA + leaf.** Check whether HACM is operationally usable for the
   CA key (`hacm` CLI; the memory notes HACM is a paused submodule — if
   not live, store the CA key at `~/.config/memogarden/tls/ca.key` 0600
   and SAY SO in the report as a deviation). Leaf key lives next to the
   proxy config, 0600. openssl one-shot minting is fine (no new
   dependencies); name-constraints extension per the cert recommendation.
2. **Platform allowlist += `memogarden.internal`** (and `memogarden.local`)
   — config.toml `[platform] hostnames` (check the config key name in
   `api/config.py` / `api/middleware/platform.py` hostname_allowed).
   Config-only; no restart yet (rides the cutover restart).
3. **OPERATOR GATE — firewall.** Via the `sudo-gate` skill: add the
   rich rule allowing tcp/<proxy-port> from 192.168.1.0/24 (firewalld
   permanent + runtime), and reshape/retire the existing tcp/8600 rich
   rule WITH THE OPERATOR (the android pairing lane uses it — its fate is
   an operator call: the core keeps its loopback :8600; the LAN :8600
   reachability dies with the LAN bind unless the proxy also fronts 8600
   — ask). Record in sysinfo SECURITY-INVENTORY + the sysinfo
   systemd/user conventions.
4. **OPERATOR GATE — the cutover.** Land `memogarden-proxy.service`
   (user unit; tech default = **Caddy** with our cert files — proven
   SSE-safe per the sysinfo agent-observation; the stdlib TCP forwarder is
   the accepted alternative if the operator prefers zero new packages —
   AUQ once), core unit drops the LAN bind
   (`MEMOGARDEN_BINDS=127.0.0.1:8600,127.0.0.1:7400` — live unit +
   sysinfo tracked copy + note the local-overrides drop-in now carries any
   operator deltas), `daemon-reload` + **restart memogarden.service**
   (ask the operator — it's the cutover moment), enable + start the proxy.
   Verify: phone-on-LAN reaches `https://memogarden.internal:<port>/apps/
   billy/` WAN-less over TLS with a trusted cert; pull the WAN → core +
   tunnel upstream unaffected; crash-loop class structurally dead.
5. **mDNS**: enable avahi + advertise `memogarden.local` for the LAN IP
   (avahi is inactive+disabled today; enabling = one system service —
   ruled at OQ-3). sudo-gate territory.
6. **Ride-alongs:** `/-/health` posture fields (binds/mode — OF-02/W4,
   ruled mode vocabulary: online/offline/degraded per R2) and OF-21
   (IdP lane stale-cache serving: serve discovery/JWKS from bounded-stale
   cache on fetch failure; offline-friendly K1 failure surface) — both
   api slices, worktree + tests + merge; the restart for these rides the
   cutover restart if sequenced together, else their own.

## Environment facts (verified 2026-12-25 unless noted)

- Live unit: `~/.config/systemd/user/memogarden.service` — 3 binds
  (loopback :8600, LAN 192.168.1.49:8600, loopback :7400); the generator
  (A2) now preserves operator env into
  `memogarden.service.d/local-overrides.conf` — use `install --print-only`
  to preview any regeneration.
- firewalld public zone covers wlp2s0; existing rich rule = tcp/8600 from
  192.168.1.0/24 (android pairing lane, added 2026-12-15). NM
  dispatcher.d is empty. avahi inactive+disabled. linger OFF (user units
  exist only while logged in — unchanged posture).
- Occupied ports: 53, 631, 1714–1764 (KDE Connect — avoid), 7400, 7455,
  7499 (retreat-scan scratch, transient), 8600, 11434, 20241, 40237,
  47821. Proxy port(s): pick free high port(s) and record.
- `/tmp/sysinv-root.log` root-probe recipe exists for listener inventory
  (sudo-gate).
- Tunnel: `~/.cloudflared/config.yml` — ALL ingress → 127.0.0.1:7400
  (never traverses the proxy; verify you don't touch it).

## Working agreements

Worktrees + `awt register` per repo slice; tests via run_tests.sh;
sysinfo citizenship for the new unit + firewall record + SECURITY-
INVENTORY; marker-grep deploy discipline (standing rules §6.6); NO
deletions outside worktrees; shell discipline (no kill/pkill chains).
**The two operator gates above are the ONLY pauses** — everything else
proceeds on green tests. If the operator is unreachable at a gate, land
everything short of it and surface the gate clearly.

## Entry docs

`notes/offline-first-review/phase0-close-out.md` (deploy lessons) ·
`rulings-of-record.md` · `of01-followup-study-and-open-questions.md` ·
`suggested-tackle-order.md` · `of09-stance-delta-sweep.md` (your §-refs
for amendments already applied to RFC-001 §7 etc.).
