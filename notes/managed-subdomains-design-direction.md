# Managed subdomains + config-free custom domains — design direction

Operator directive (2026-12-16 night, roadmap note): custom domains must
be **config-free for users beyond verification**. Design direction below
is the recommended mechanism; details get specced when the slice is
scheduled (client-platform multi-user track — parked defaults ~Jan-Feb
2027, pull earlier if wanted).

## The user-facing contract

1. User verifies a domain with the IdP (IdP spec §9 verified-domains —
   already specced; verification = the ONLY user step).
2. Their instance is reachable at `<username>.memogarden.net`
   automatically (wildcard lane) AND at their verified custom domain
   (CF-for-SaaS lane, one CNAME at their DNS provider).
3. Zero CF-dashboard config, zero tickets, zero per-user certs/records
   on our side.

## The three layers (recommended stack)

1. **Wildcard managed subdomains (config-free TLS + ingress).**
   `*.memogarden.net` DNS record → tunnel + one wildcard ingress line
   `*.memogarden.net → http://127.0.0.1:7400`. Universal SSL covers
   `*.memogarden.net` (first-level wildcard) automatically — new
   usernames get TLS + routing with NO config anywhere. Specific lines
   (accounts.memogarden.net etc.) stay ordered BEFORE the wildcard;
   unknown usernames fail closed at the platform layer.

2. **Dynamic Host resolution on the platform (the real work item).**
   `[platform] hostnames` is a static TOML list today; config-free
   custom/managed hosts need a resolver: Host header → IdP domain
   registry lookup (username subdomain OR verified custom domain) →
   that user's app surface; unknown → fail closed (current InvalidHost
   posture preserved). Static list survives as bootstrap/admin hosts.
   Resolution cache + the IdP lookup lane (agent key or public intake)
   = the design questions for the slice.

3. **Custom domains = Cloudflare for SaaS on `memogarden.net`.**
   After §9 verification, the IdP calls the CF API "create custom
   hostname" on the memogarden.net zone (CF issues the edge cert
   automatically; free tier includes custom hostnames). User adds ONE
   CNAME → SaaS endpoint → fallback origin (tunnel → :7400) → layer 2
   resolves. The IdP domains table IS the hostname→instance mapping —
   managed↔custom equivalence (and any canonical 301, either direction)
   is derived from it, no per-user edge config.

## Pricing (checked 2026-12-16, current)

- **Cloudflare for SaaS**: first **100 custom hostnames free** (Free/Pro/
  Business plans), then **$0.10/hostname/mo** (historically $2.00 —
  reduced), cap 50,000. Personal scale = $0 effectively forever.
- Universal SSL (`*.memogarden.net` wildcard), DNS, Tunnel, Workers
  (free tier 100k req/day), Cache/Redirect Rules, D1 (IdP store): all
  free-tier — the whole stack is $0/month until the 101st custom
  hostname. No plan upgrade required.

## Exit path beyond the 100 free custom hostnames (explored 12-16)

What CF-for-SaaS provides (per-hostname certs, edge ingress for
non-CF-DNS hostnames, client binding) is a swappable edge module — the
platform's registry-driven Host resolver, the IdP domain registry, and
the user contract (verify + one CNAME) are provider-agnostic and
unchanged by any exit. Per-user migration = "re-point the CNAME".

- **Path A ($0, CF-DNS users)**: user's domain zone on Cloudflare →
  proxied CNAME → mg.ngjunsiang.me (proxied-to-proxied works; their
  zone's free Universal/ACM cert terminates TLS at their edge; Host
  arrives as their domain → platform resolver maps it). Trade: DNS
  hosting moves to CF (responsibility shift, not cost).
- **Path B (non-CF DNS)**: needs TLS termination you control —
  (i) home-side Caddy with on-demand TLS (`ask` endpoint = IdP
  registry) + DNS-01 certs via the verification records — but traffic
  then needs an exposed home 443 (breaks the tunnel posture), or
  (ii) **Railway flat-fee ingress** (managed auto-TLS for attached
  custom domains even on Hobby) + a private Railway→home leg
  (Tailscale/frp — cloudflared is CF-only). ~$5/mo flat + a second
  ingress to operate, replacing per-hostname fees.
- Economics: $0.10/host/mo = $20/mo at 200 hosts. Exit is clean and
  per-hostname gradual; likely worth it only on a pricing change or at
  real-service scale.
- Design accommodation to encode NOW: platform Host resolution stays
  registry-driven (already the plan) + canonical-host redirect as a
  per-user registry field so both hostnames serve during any
  migration.

## Work items when scheduled

- Tunnel: wildcard DNS record + wildcard ingress line (after the
  specific lines).
- Platform: dynamic-Host resolver replacing/augmenting the static
  allowlist (fail-closed unknown hosts; IdP lookup + cache; LAN
  posture unchanged).
- IdP: hook §9 verification success → CF-for-SaaS custom-hostname
  creation (API token custody: scoped Custom token, custody lane —
  NOTE: zone-ruleset writes are 405-scheme-blocked for cfut_/cfk_ key
  classes on this account (12-16 finding); CF-for-SaaS custom-hostname
  APIs must be tested with a My-Profile Custom token early).
- Canonical-name policy: managed↔custom 301 direction (per-user
  preference or a global default — operator call at slice time).

## Related

- Platform phase 1 epic-gap: managed subdomains/bootstrap/LAN unlanded.
- IdP spec §9 (verified domains), §9.2 (redirect URI binding to
  verified-domain subdomains).
- 12-16 mg-host consolidation + worker (operator/own domains are
  hand-configured; this slice removes the hand-configuration for
  users).
