# Spec C — Phase-1 proxy artifacts (certs config, Caddyfile, units)

**Repos touched:** user config dirs (`~/.config/memogarden/`) + sysinfo
(`~/sysinfo/systemd/user/`). **You write files ONLY — the parent runs
openssl / systemctl / caddy / cp.** Do NOT execute any of those.

**Context (all ruled, do not re-decide):** R1 structural split — core
permanently loopback-only; proxy = Caddy (installed at /usr/bin/caddy,
v2.11.7, NOT the shipped system unit) in a USER unit, wildcard :8443, TLS
terminating with an internal-CA leaf; firewall rich rule tcp/8443 from
192.168.1.0/24 already live. Cert approach: ECDSA P-256, CA 10 y
name-constrained, leaf 5 y (SANs below). Port 8443. mDNS advertisement for
`memogarden.local` runs as a tiny avahi-publish user unit (reverse record
must be SKIPPED: the host's own PTR for 192.168.1.49 already exists as
js-xiaomi.local — a reverse record collides, verified live 2026-12-26).

**Write these 6 files exactly (create dirs as needed; no other files):**

1. `/home/kureshii/.config/memogarden/tls/ca.cnf` — openssl config with
   sections `[req]` (distinguished_name = dn, string_mask = utf8only,
   default_md = sha256), `[dn]` (CN = MemoGarden Internal CA, O =
   MemoGarden), and `[v3_ca]`:
   - subjectKeyIdentifier = hash
   - authorityKeyIdentifier = keyid:always,issuer
   - basicConstraints = critical, CA:true, pathlen:0
   - keyUsage = critical, keyCertSign, cRLSign
   - nameConstraints = critical, permitted;DNS:memogarden.local,
     permitted;DNS:memogarden.internal, permitted;DNS:memogarden.localhost,
     permitted;DNS:localhost, permitted;IP:127.0.0.0/8,
     permitted;IP:10.0.0.0/8, permitted;IP:172.16.0.0/12,
     permitted;IP:192.168.0.0/16, permitted;IP:0:0:0:0:0:0:0:1/128
   Top comment: what this CA is, mint date 2026-12-26 (offline-first phase
   1), key custody note: `ca.key` 0600 file here (HACM not operationally
   live — deviation recorded per PHASE1-BRIEF), name-constrained purpose
   (apps may pin the CA key for the future identity handshake, OQ-4).

2. `/home/kureshii/.config/memogarden/tls/leaf.cnf` — same `[req]` shape,
   `[dn]` CN = memogarden.internal, and `[v3_leaf]`:
   - subjectKeyIdentifier = hash; authorityKeyIdentifier = keyid,issuer
   - basicConstraints = critical, CA:false
   - keyUsage = critical, digitalSignature
   - extendedKeyUsage = serverAuth
   - subjectAltName = DNS:memogarden.local, DNS:memogarden.internal,
     DNS:memogarden.localhost, DNS:localhost, IP:127.0.0.1, IP:192.168.1.49,
     IP:0:0:0:0:0:0:0:1
   Top comment: leaf validity 1825 days, minted by the parent's openssl
   run; rotate by re-minting (CA unaffected).

3. `/home/kureshii/.config/memogarden/proxy/Caddyfile` —
   ```
   {
   	admin off
   	auto_https disable_redirects
   }

   https://:8443 {
   	tls /home/kureshii/.config/memogarden/tls/leaf.crt /home/kureshii/.config/memogarden/tls/leaf.key
   	reverse_proxy 127.0.0.1:7400
   }
   ```
   with a short comment block above the site block: LAN front door (R1
   split, 2026-12-26); TLS = internal-CA leaf; upstream = platform surface
   loopback :7400 (is_platform_request auto-detects via SERVER_PORT); gate
   = firewalld tcp/8443 from home subnet only; auto_https redirects
   disabled because the HTTP counterpart port would be privileged (:80) in
   a user unit; admin API off (listener surface minimal); SSE streams by
   default. Make the cert/key paths and upstream EXACTLY as shown.

4. `/home/kureshii/sysinfo/systemd/user/memogarden-proxy.service` — user
   unit running `/usr/bin/caddy run --config
   %h/.config/memogarden/proxy/Caddyfile`; Description mentioning LAN proxy
   (TLS front door, :8443 → loopback :7400); After=network.target;
   Type=simple; Restart=on-failure; RestartSec=5; WantedBy=default.target.
   Comment block: R1 split (2026-12-26) — core is loopback-only, this unit
   owns LAN exposure; gate = firewalld tcp/8443 from 192.168.1.0/24;
   proxy death degrades LAN attach only (core + tunnel + local agents
   unaffected — cloudflared upstreams are loopback :7400 and never
   traverse the proxy); SSE-safe per the sysinfo Caddy recipe; the shipped
   system caddy.service stays disabled — only the binary is used.

5. `/home/kureshii/sysinfo/systemd/user/memogarden-mdns.service` — user
   unit: `ExecStart=/usr/bin/avahi-publish -a -R memogarden.local
   192.168.1.49`; After=network.target; Type=simple; Restart=on-failure;
   RestartSec=10; WantedBy=default.target. Comment block: OQ-3 mDNS
   advertisement (offline-first phase 1); `-R` is LOAD-BEARING (reverse
   PTR for this host's own address collides with js-xiaomi.local — live
   verified 2026-12-26; static /etc/avahi/hosts cannot skip reverse, which
   is why this unit exists); lease-drift caveat: the IP is pinned in the
   unit, update + redeploy if the DHCP lease moves; requires the system
   avahi-daemon.service (enabled 2026-12-26).

6. `/home/kureshii/sysinfo/systemd/user/memogarden.service` — EDIT the
   existing tracked copy (read it first). Change ONLY this: replace the
   comment block starting `# LAN bind 192.168.1.49:8600 RESTORED
   2026-12-23` through the line
   `Environment=MEMOGARDEN_BINDS=127.0.0.1:8600,192.168.1.49:8600,127.0.0.1:7400`
   with: (a) the existing A2 generator-preservation comment (UPDATED
   2026-12-26 / drop-ins win / preview with --print-only) kept but
   reworded from "Travel posture + any operator bind/env edits" to
   "Operator bind/env edits" (the travel-posture phrase is obsolete —
   loopback-only is now permanent); (b) a new comment block: LOOPBACK-ONLY
   since 2026-12-26 (offline-first phase 1, R1 structural split) — the LAN
   bind is REMOVED, LAN exposure belongs to memogarden-proxy.service (TLS
   wildcard :8443 → loopback :7400, firewalld-gated to the home subnet),
   the stale-lease crash-loop class is structurally dead; (c) the env line
   `Environment=MEMOGARDEN_BINDS=127.0.0.1:8600,127.0.0.1:7400`.
   Everything else in the file stays byte-identical.

**Permissions:** `chmod 700 /home/kureshii/.config/memogarden/tls` and
`/home/kureshii/.config/memogarden/proxy` if newly created; config/cnf
files 600 (tls dir) and 644 (Caddyfile, units).

**Discipline (no hooks cover you):** NO deletions (no rm/rm -rf anywhere);
no sudo; no systemctl/openssl/caddy/git push; no writes outside the 6
files + the 2 directory creations; never end a compound command inside a
directory a later step might remove; absolute paths always.

**Report:** the 6 paths, `cat` of each file (so the parent can review
verbatim in your report), and any deviation from the spec with reasons.
