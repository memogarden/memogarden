# Phase-1 close-out — the structural split (2026-12-26 evening)

**Status: Phase-1 steps 5–10 executed.** The two operator gates cleared
2026-12-26 evening (proxy-tech AUQ + cutover-restart authorization, plus
the tcp/8600-retirement AUQ and two sudo-gate batches); the **structural
split is LIVE + verified** — `memogarden.service` permanently
loopback-only, LAN exposure on the new TLS proxy, mDNS advertisement up,
api ride-alongs merged. Sysinfo records:
`incidents/2026-12-26-offline-first-phase1-cutover.md` (+ SECURITY-INVENTORY
§2, systemd/user manifest rows).

## Landed

| Item | Result | Where |
|---|---|---|
| Firewall pair | Rich rule tcp/8443 ACCEPT from 192.168.1.0/24 (permanent + runtime) added; tcp/8600 android-pairing rule RETIRED (AUQ — lane idle since 12-15: 31 LAN hits all on 12-15, none since; phone pairs via the tunnel domain) | firewalld public zone, wlp2s0 |
| Core loopback-only | `memogarden.service` binds `127.0.0.1:8600,127.0.0.1:7400` (live unit + sysinfo tracked copy + R1 comment block); **generator A2 auto-preserve confirmed via `install --print-only`** — operator env rides `memogarden.service.d/local-overrides.conf`, so regeneration keeps the posture; one authorized restart ~23:5x (PWAs reconnect on retry) | memogarden-api unit + sysinfo `systemd/user/memogarden.service` |
| Proxy unit | `memogarden-proxy.service` (user unit, Caddy 2.11.7 at `/usr/bin/caddy` — operator AUQ chose Caddy over the stdlib forwarder): TLS wildcard `*:8443` → upstream loopback `:7400`, `admin off`, `auto_https disable_redirects`; shipped system `caddy.service` stays disabled/inactive (only the binary is used); SSE-safe | `~/.config/memogarden/proxy/Caddyfile` + sysinfo `systemd/user/memogarden-proxy.service` |
| Certs | `~/.config/memogarden/tls/` (dir 0700; `ca.key`+`leaf.key` 0600; `ca.crt` 0600, `leaf.crt` 0644): ECDSA P-256, CA 3650 d name-constrained (DNS memogarden.local/.internal/.localhost + localhost; IP dotted-netmask 127/8, 10/8, 172.16/12, 192.168/16, ::1), leaf 1825 d (SANs + 127.0.0.1 + 192.168.1.49 + ::1); rotation ≈2036-12-24 (CA) / ≈2031-12-25 (leaf, independent re-mint) | `~/.config/memogarden/tls/` |
| mDNS | `avahi-daemon` enabled (system unit; was inactive+disabled) + `memogarden-mdns.service` user unit advertising `memogarden.local` → 192.168.1.49 (`avahi-publish -a -R`); live check: name resolves | sysinfo `systemd/user/memogarden-mdns.service` + system avahi |
| Allowlist | `config.toml` `[platform] hostnames` += `memogarden.local` + `memogarden.internal` as EXACT entries (config-only; rode the cutover restart); **raw IP NOT allowed** — an allowlist raw-IP entry would weaken the exact-name model (operator-call fallback, see checklist) | `~/.config/memogarden/config.toml` |
| api ride-alongs | Slices `5e5a71f`+`2eeff7a` merged to memogarden-api main, **1549 tests** green: `/-/health` gains `binds` + `mode` (online/offline/degraded per R2; degraded arm = `_impairment_active()` seam returning False today — no in-process safe_mode accessor exists, finding recorded on the seam); OF-21 IdP bounded-stale cache (discovery/JWKS served from cache on fetch failure, `_IDP_STALE_CACHE_SECONDS = 7 * 86400`; error surfaces unchanged past bound) | memogarden-api main `2eeff7a` |
| Post-cutover battery | ALL GREEN: binds correct (LAN 8600 gone); TLS chain verify 0 via loopback + true LAN path; `/apps/billy/` 200 via proxy; legacy :8600 ok; tunnel 200 (never traverses the proxy); mDNS resolves; plain HTTP on :8443 → 400 | live checks, 2026-12-26 |

## Deviations (recorded, none blocking)

1. **HACM custody** — HACM not operationally live (no CLI on PATH, no
   initialized store) → CA key = 0600 file at `~/.config/memogarden/tls/ca.key`;
   the exact fallback PHASE1-BRIEF pre-authorized. Migrate when HACM goes live.
2. **openssl CIDR syntax** — openssl 4.1.1 rejects CIDR suffixes in
   nameConstraints config parsing; dotted netmasks are the accepted syntax
   (probed + verified live 2026-12-26). The minted CA uses dotted netmasks.
3. **avahi "hosts-file" key** — NOT a valid avahi config key (`/etc/avahi/hosts`
   is read unconditionally); the invalid line was removed in the second sudo
   batch (hence two banner ids, 154/156).
4. **Reverse-PTR collision** → advertisement is unit-based (`-R` skips the
   reverse record, which would collide with the host's own `js-xiaomi.local`
   PTR — live-verified); the static `/etc/avahi/hosts` line NEVER publishes
   (documented no-op).
5. **Linger drift as-found** — linger is ON (`/var/lib/systemd/linger/kureshii`
   exists) vs the sysinfo systemd/user README's "disabled 2026-11-05" claim;
   NOT flipped by this session — recorded in the README, not silently fixed.

## Phone-verify checklist (operator device work)

```markdown
# LAN reachability check — memogarden proxy (phase-1 verify)

Prereq: phone on the home wifi ("thefoxhole").

1. Install the internal CA on the phone as a CA credential:
   copy `~/.config/memogarden/tls/ca.crt` from the box to the phone, then
   Settings → Security → Install a certificate → CA certificate.
   (Without this, every step below fails on TLS trust.)
2. Try mDNS first: open `https://memogarden.local:8443/apps/billy/`
   - Resolves + loads (after trusting the CA) → mDNS tier works; go to 4.
   - Unresolvable → Android mDNS is unreliable; `memogarden.internal`
     needs a phone hosts edit (root/adb-su):
     add `192.168.1.49 memogarden.internal`, then try
     `https://memogarden.internal:8443/apps/billy/`.
   - If neither name can be made to work:
     a) raw-IP allowlist entry (`https://192.168.1.49:8443/...`) is a
        CONFIG-ONLY fallback but WEAKENS the exact-name allowlist —
        operator call; or
     b) use the tunnel lane (`https://mg.ngjunsiang.me/apps/billy/`)
        while WAN is up (not a WAN-less check).
3. Login on the new origin needs WAN (IdP at accounts.memogarden.net) or
   the break-glass password. Sign in.
4. Install the PWA (billy) from the new origin.
5. WAN-less verification: airplane-mode the phone's wifi-to-WAN path
   (or pull the WAN at the router) and confirm `apps/billy/` still loads
   and operates WAN-less over the LAN proxy.
   Throughout: core/loopback + tunnel lanes are unaffected by any of this.
```

## Phone-verify addendum (2026-12-27, adb-driven)

The device-side check ran the same day (adb-driven, realme X11 5G / Android 15,
LAN IP 192.168.1.2). Findings of record:

- **CA install: clean.** Pushed + installed via Settings → Credential storage;
  toast "CA certificate installed". (realme gates the credential screens with
  a biometric check — dark screen ≠ frozen, it is waiting for the operator.)
- **mDNS tier: dead in Android browsers.** Chrome could not resolve
  `memogarden.local` ("Address Not Found") — the OQ-3 "poor mDNS on Android"
  reality, empirically confirmed. `.internal` stays closed without a phone
  hosts edit (root).
- **TLS + reachability: PROVEN end-to-end over the LAN.** Chrome (user CA
  trusted, IP SAN matched) reached `https://192.168.1.49:8443/-/health` and
  got the deliberate fail-closed guard:
  `{"error":{"message":"Host not allowed: 192.168.1.49:8443","type":"InvalidHost"}}`.
  Every layer works except the Host allowlist — by design.
- **Firefox is the phone's default browser and IGNORES Android user CAs**
  (own NSS store; "certificate issuer is unknown" even with the CA installed).
  Fixable per-browser via Firefox Settings → "Use system certificate store";
  **Chrome is the LAN browser** for this device.
- **Operator ruling (decision point ①): PARK for Phase 2** — no raw-IP
  allowlist entry; the allowlist stays exact-name-only and phone-on-LAN app
  access waits for the Phase-2 handshake/naming thread (mDNS-TXT identity /
  per-app names). Until then the phone uses the tunnel lane when WAN is up.
  The WAN-pull (modem) test is likewise deferred with it — the proxy lane is
  structurally WAN-free (static certs, no OCSP URL, loopback upstream), and
  the host-side LAN-path TLS check above stands in for the WAN-less proof.

## Follow-ups owed

- **~~Phone verify~~** — DONE 2026-12-27 (addendum above): CA trusted, TLS+
  reachability proven via the 403-proof, mDNS tier confirmed dead in Android
  browsers; **app access PARKED for Phase 2 per operator ruling** (no raw-IP
  entry; tunnel lane stays the phone's path until then).
- **WAN-pull verify** — deferred with the parking (proxy lane structurally
  WAN-free; host-side LAN-path check stands in).
- **Degraded-arm future holder** — `_impairment_active()` seam returns
  False today; wiring a real safe_mode accessor = W4 follow-up.
- **`.local`-on-phone reliability** — OQ-3 tiering reality (Android mDNS
  is the weak tier; `.internal` hosts-edit or the OQ-2 handshake design
  may supersede — planning-session material).
- **HACM custody migration** — when HACM goes live.
- **`/etc/avahi/hosts` dead line** — documented no-op (never publishes);
  removable at the next sudo batch.
- **Caddy autosave path** — `~/.local/share/caddy/autosave.json` is
  caddy's state file; noted for future unit/config work.

## Entry paths

Planning session: `rulings-of-record.md` → `suggested-tackle-order.md`
Phase 2 threads (design threads: OQ-2 handshake protocol, Q3 multi-backend
front door, Q4 allowlist universe, Q5 provider-runtime absence mechanics,
Q6 R2 interpretation flag). OF-09 sweep resolution note: **Q4 partially
resolved by this phase** — the allowlist LAN entries landed as exact names
(`memogarden.local`, `memogarden.internal`), raw IP NOT allowed; the
suffix-vs-exact-vs-identity question otherwise stays open for the
planning session. Phase-1 record: sysinfo
`incidents/2026-12-26-offline-first-phase1-cutover.md`; brief:
`phase1/PHASE1-BRIEF.md`.
