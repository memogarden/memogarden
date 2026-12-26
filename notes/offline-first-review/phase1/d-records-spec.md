# Spec D — Phase-1 records pass (sysinfo citizenship + close-out)

**Repos:** sysinfo (`~/sysinfo`, commit-only, NO push — no remote) + root
(`~/memogarden`). **You write files; the parent commits both repos
(explicit paths) and pushes the root.** No git commands for you at all.

**Context (verified facts — use verbatim):** Phase 1 of the offline-first
campaign executed 2026-12-26 evening: core `memogarden.service` now
permanently loopback-only (`127.0.0.1:8600,127.0.0.1:7400`); LAN exposure
moved to `memogarden-proxy.service` (user unit, Caddy 2.11.7 at
/usr/bin/caddy, wildcard `*:8443`, TLS with the minted internal-CA leaf,
upstream loopback :7400); firewalld rich rule tcp/8443 ACCEPT from
192.168.1.0/24 (permanent + runtime) replaced the retired tcp/8600 rule;
avahi-daemon enabled (system service) advertising `memogarden.local` →
192.168.1.49 via `memogarden-mdns.service` (avahi-publish -a **-R** —
reverse record collides with the host's own js-xiaomi.local PTR, live
verified); api ride-alongs merged to memogarden-api main `2eeff7a`
(1549 tests): `/-/health` gains `binds` + `mode`
(online/offline/degraded, R2 vocabulary; degraded arm = `_impairment_active()`
seam returning False today — no in-process safe_mode accessor exists,
finding recorded on the seam) and OF-21 IdP bounded-stale cache
(discovery/JWKS served from cache on fetch failure, 7-day bound,
`_IDP_STALE_CACHE_SECONDS = 7 * 86400`; error surfaces unchanged past
bound). Post-cutover verification battery all green: binds correct
(LAN 8600 gone), TLS chain verify 0 via loopback + true LAN path,
/apps/billy/ 200 via proxy, legacy :8600 ok, tunnel 200, mDNS resolves,
plain HTTP on 8443 → 400. Operator gates: Caddy chosen (AUQ), tcp/8600
rule retired (AUQ; evidence: 31 LAN hits all on 12-15, none since; phone
pairs via tunnel domain), sudo batch approved + fired via sudo-gate
(banner ids 154/156), cutover restart authorized ("restart now"). Caddy
chosen over stdlib forwarder; shipped system `caddy.service` stays
disabled/inactive. Certs at `~/.config/memogarden/tls/` (dir 0700; ca.key
+ leaf.key 0600; ca.crt 0600, leaf.crt 0644): ECDSA P-256, CA 3650 d
name-constrained (DNS: memogarden.local/.internal/.localhost + localhost;
IP dotted-netmask forms: 127/8, 10/8, 172.16/12, 192.168/16, ::1 —
**openssl 4.1.1 rejects CIDR suffixes in nameConstraints config parsing,
dotted netmasks are the accepted syntax, probed+verified 2026-12-26**),
leaf 1825 d SAN: memogarden.local/.internal/.localhost + localhost +
127.0.0.1 + 192.168.1.49 + ::1. HACM **not operationally live** (no CLI
on PATH, no initialized store) → CA key = 0600 file custody, deviation
per PHASE1-BRIEF. Two sudo gates fired (avahi "hosts-file" key is NOT a
valid avahi config key — /etc/avahi/hosts is read unconditionally; the
invalid line was removed in the second batch). An unattributed
0.0.0.0:5353 UDP listener is now ATTRIBUTED: systemd-resolved (root `ss`
in the gate log; resolved has MulticastDNS=yes on wlp2s0 + global); adb
also binds 5353; avahi coexists (journal warns "Detected another IPv4/IPv6
mDNS stack" — informational). /etc/avahi/hosts carries a static
`192.168.1.49 memogarden.local` line that NEVER publishes (reverse-PTR
collision at load) — it is a documented no-op; the live advertisement is
memogarden-mdns.service. Linger: `/var/lib/systemd/linger/kureshii`
exists (ON) — the systemd/user README's "disabled 2026-11-05" claim is
DRIFTED as-found 2026-12-26 (not flipped by this session; record the
drift, don't fix silently). Phone-verify + WAN-pull verify = operator
device work, checklist delivered; memogarden.internal on the phone needs
a hosts edit (root/adb-su) — try `https://memogarden.local:8443/apps/billy/`
(mDNS) first.

**Write/update these 5 files (read each before editing; additions only —
no deletions, no rewording of existing content except where pinned):**

1. **`/home/kureshii/sysinfo/systemd/user/README.md`** — two changes:
   (a) Manifest table: add rows for `memogarden-proxy.service` and
   `memogarden-mdns.service` immediately after the `memogarden.service`
   row, matching the table's column shape (Unit / What it runs / Schedule
   or trigger / Enabled via / Owning report → point "Owning report" at
   the new incident file). (b) The linger paragraph ("Linger is
   **disabled** for this user (disabled 2026-11-05 …)"): append one dated
   sentence noting the as-found drift — linger is ON again as of
   2026-12-26 (`/var/lib/systemd/linger/kureshii` exists; when/how it was
   re-enabled is unrecorded; this README's disabled-claim was stale) and
   that user units therefore survive logout (availability improvement for
   the proxy/core, posture noted 2026-12-26).

2. **`/home/kureshii/sysinfo/SECURITY-INVENTORY.md`** — four changes:
   (a) §2 "Network posture" firewall bullet: replace the Rich-rule
   sentence describing the 2026-12-15 tcp/8600 android-pairing rule with
   the 2026-12-26 state (rich rule tcp/8443 ACCEPT from 192.168.1.0/24 —
   the memogarden-proxy TLS front door; the tcp/8600 rule RETIRED
   2026-12-26 — the LAN :8600 bind is gone with the R1 structural split,
   lane had been idle since 12-15, android pairs via the tunnel domain;
   source-scoped so the port stays closed on foreign networks). Also
   mention avahi enabled + the mdns advertisement + the multi-mDNS-stack
   coexistence caveat in that bullet. (b) Listeners table: update the
   8600 row (loopback-only; LAN bind removed 2026-12-26 — the crash-loop
   class is dead), add an 8443 row (Caddy user unit, wildcard, TLS
   internal-CA leaf, firewalld-gated to home subnet; shipped system
   caddy.service disabled), and update the 5353 watch-row to RESOLVED
   (attributed systemd-resolved, root-ss evidence 2026-12-26 gate log,
   MulticastDNS=yes wlp2s0; adb + kdeconnectd also hold 5353; avahi
   coexists with a journal warning). (c) Standing credentials table: add
   a `~/.config/memogarden/tls/` row (dir 0700; ca.key + leaf.key 0600,
   ca.crt 0600, leaf.crt 0644; ECDSA P-256 internal CA (10 y,
   name-constrained) + leaf (5 y) for memogarden-proxy; HACM 0600-file
   custody deviation per PHASE1-BRIEF; rotation: CA rotation = re-trust
   all devices, leaf re-mint independent; treat like a credential). (d)
   "Services / packages" section, enabled system units list: add
   avahi-daemon to the enabled-system-units enumeration (it names
   bluetooth, cups, docker.socket, firewalld, NetworkManager, pcscd,
   plasmalogin, resolved, timesyncd, tailscaled).
3. **`/home/kureshii/sysinfo/incidents/2026-12-26-offline-first-phase1-cutover.md`**
   — NEW report: what landed (per-component roster: firewall, units,
   certs, allowlist config, api slices with hashes `5e5a71f`/`2eeff7a`,
   verification battery + results), the two operator gates + AUQ rulings
   (Caddy, retire 8600, approve batch, restart now), the avahi hosts-file
   key + openssl nameConstraints syntax findings (both live-debugged,
   exact errors cited), the 5353 attribution, HACM custody deviation,
   reverse-PTR collision finding (why -R and why the static hosts entry
   is a no-op), linger drift as-found, cutover restart blip (one
   authorized restart ~23:5x, PWAs reconnect on retry), open items (phone
   verify, WAN-pull verify, degraded-arm future holder, leaf/CA rotation
   dates 2031-12-25/2036-12-24, the memogarden.internal-on-phone
   hosts-edit reality + .local-first advice, the dead /etc/avahi/hosts
   line, caddy autosave note `~/.local/share/caddy/autosave.json`),
   revert paths (firewall one-liners, unit disable, allowlist line
   removal + restart), and pointers: memogarden
   `notes/offline-first-review/phase1-close-out.md` (close-out of record
   + phone checklist), PHASE1-BRIEF + rulings-of-record.
4. **`/home/kureshii/sysinfo/INDEX.md`** — add the incident row for the
   new report (match the file's existing row shape).
5. **`/home/kureshii/memogarden/notes/offline-first-review/phase1-close-out.md`**
   — NEW close-out (root repo): status (Phase-1 steps 5–10 executed;
   two operator gates cleared 2026-12-26 evening; structural split LIVE
   + verified), landed table (firewall pair, avahi+mdns, certs, proxy
   unit, core loopback-only + generator A2 auto-preserve confirmed via
   --print-only, allowlist, api slices `5e5a71f`+`2eeff7a` 1549 tests,
   post-cutover battery results), deviations list (HACM custody; openssl
   CIDR syntax; avahi hosts-file key; reverse-PTR collision → unit-based
   advertisement; linger drift as-found), the phone-verify checklist as
   a fenced markdown block (step-by-step: on home wifi → install
   `~/.config/memogarden/tls/ca.crt` as a CA credential → try
   `https://memogarden.local:8443/apps/billy/` (mDNS) → if unresolvable,
   memogarden.internal needs a phone hosts edit (root/adb-su) — else
   options: raw-IP allowlist entry is a config-only fallback that
   weakens the allowlist (operator call), or tunnel lane while WAN is
   up → login on the new origin needs WAN (IdP) or the break-glass
   password → install PWA → then airplane-mode the phone's wifi-to-WAN
   path or pull the WAN to verify WAN-less reachability; core/loopback
   + tunnel lanes unaffected throughout), follow-ups owed (phone verify
   = operator; WAN-pull = operator; degraded-arm future holder = W4
   follow-up; .local-on-phone reliability = OQ-3 tiering reality;
   HACM custody migration when HACM goes live; the /etc/avahi/hosts
   dead line (removable at next sudo batch); caddy autosave path),
   entry paths (rulings-of-record → suggested-tackle-order Phase 2
   threads for the planning session; of09 sweep Q4 resolution note: the
   allowlist LAN entries landed as exact names, raw IP NOT allowed).

**Discipline (no hooks cover you):** NO deletions; no git; no sudo; no
systemctl/openssl/caddy; only read + write the 5 files; anchors: read
before edit, additions-only for shared files (README/SECURITY-INVENTORY/
INDEX), full new files for the incident + close-out.

**Report:** the 5 paths + one-paragraph summary of what changed in each
(no verbatim cats needed — the parent reviews via git diff).
