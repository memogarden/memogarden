# LAN front door — design memo (offline-first Phase 2, Thread B)

**Status:** rulings of record 2026-12-28 —
`notes/offline-first-review/rulings-of-record.md` §"Phase-2 thread
resolutions" → Thread B (commit `0aa51a8`). The `server:` manifest sketch
(§4) is `provisional(2026-12-28):` — DESIGNED-but-PARKED, not ratified;
it waits for the first real use case. Docs-before-code session: this memo
implements nothing.

**Related:**

- Client-platform spec `plan/client_platform_specification_v0_1.md` —
  §3 (app model), §4 (app manifest), §11 (the `/apps/<slug>/` namespace),
  §13.1 (migration surface inventory).
- Thread A — `plan/server_identity_handshake_specification_v0_1.md`, the
  identity model this memo inherits (landing in this same Phase-2
  session).
- Thread C naming ratification (rulings C-1..C-5, same rulings source).
- OF-09 sweep bind-posture amendments (applied 2026-12-26, PL-4): the
  RFC-001 §7 blockquote + the RFC-004 top amendment block.
- Phase-1 close-out (`notes/offline-first-review/phase1-close-out.md`) —
  the landed topology this memo describes.

## 1. The front door of record (B-1)

Two listeners, one origin class, one network gate:

- **One gated LAN listener.** `memogarden-proxy.service` — a Caddy user
  unit (operator AUQ chose Caddy; shipped system `caddy.service` stays
  disabled, only the binary is used) — TLS wildcard `*:8443` → upstream
  loopback `:7400` (`~/.config/memogarden/proxy/Caddyfile`; `admin off`,
  SSE-safe). Its only network gate is the Phase-1 firewall rule: one rich
  rule, tcp/8443 ACCEPT from 192.168.1.0/24, permanent + runtime
  (firewalld public zone). Foreign-LAN = default-deny.
- **One remote listener.** The Cloudflare tunnel → the same loopback
  platform (`:7400` directly; the tunnel never traverses the proxy —
  Phase-1 battery).
- **The core is permanently loopback-only** — the Phase-1 structural
  split: `memogarden.service` binds `127.0.0.1:7400` (+ the legacy
  `127.0.0.1:8600` dev/legacy lane, loopback-only per the split). Nothing
  in MemoGarden binds a LAN interface except the proxy.

That is the whole exposure story: one gated LAN port, one tunnel, one
loopback platform behind both.

OQ-5 ruled the pattern scope: ONE shared multi-backend front door (option
2 — overriding the study's core-only recommendation). The ruling,
verbatim:

> "Recommend mitigations or improved designs. Users are likely to
> create/adapt their own apps and shouldn't have to struggle with
> firewall config etc. Ideally memogarden proxy handles all negotiation
> on their behalf so apps only need to know standard hostnames, verify
> server identity, then authenticate"

**The concern is ANSWERED by the landed topology.** Platform-hosted apps
already ride the front door: they are statics + BFF under `/apps/<slug>/`
on the one origin, so an app ships with NO listener, NO port, NO firewall
rule of its own (§2, §3). "Apps only need to know standard hostnames,
verify server identity, then authenticate" is exactly the client-side
contract §5 restates; identity verification is Thread A's handshake.
Nothing moves.

## 2. Surface inventory — nothing moves

Transcribed from client-platform §13.1 as landed (B-1: all seven surfaces
migrated; ports 7427–7431 retired). Disposition for every row: **no
action.**

Behind the platform (ride the front door):

| Surface | Posture | Disposition |
|---|---|---|
| tada | `/apps/tada/` — Electron + webapp modes; own backend :7427 retired | no action |
| billy | `/apps/billy/` — webapp (Electron per the §13.1 plan, not yet the live surface); backend :7430 retired | no action |
| readly | `/apps/readly/` — webapp (`store: false`); thin backend :7428 retired | no action |
| artilab | `/apps/artilab/` — webapp, BFF session; dumb-pipe proxy :7429 retired | no action |
| missy | `/apps/missy/` — webapp, read-only viewer; dumb-pipe proxy :7431 retired | no action |
| console (operator) | `/operator` + BFF cookie (§10.6); legacy pages 302 | no action |
| android provider app | provider node — RFC-018 pairing + scoped api key; no backend, no listener; typed-IP discovery entry; not a client-platform app | no action |

Outside the front door by design (never exposed):

| Surface | Posture | Disposition |
|---|---|---|
| legacy `:8600` | dev/legacy lane, loopback-only per the structural split | no action |
| loopback providers + local agents | gmail, mbox, rss, gcal, sessions, whatsapp, docling-extractor importers on `X-API-Key` — the unaffected lane (§13.1 normative; IdP §11.4 holds) | no action |
| unix-socket daemons | embed, docling, artifact-handler — socket-activated unix sockets, not TCP at all | no action |
| mush / terrarium | loopback daemons | no action |

## 3. The standing invariant (B-2) — platform law

**NO MemoGarden component ever binds a non-loopback interface; LAN
exposure exists ONLY through the front door.** (§1 states the topology;
this is the law form.)

Enforcement posture, three layers:

1. **By construction (the norm).** New apps inherit the invariant without
   doing anything: the app model has no per-app listeners — an app is
   platform statics + BFF under `/apps/<slug>/` on the one origin
   (client-platform §3/§11), and there is nothing in a manifest to
   mis-bind.
2. **Review-time rule.** Any future component that wants a network
   listener must either (a) declare a loopback companion backend through
   the §4 `server:` block — the only sanctioned shape — or (b) justify a
   new exception in design review. Today there is no known case for (b).
3. **The firewall side needs exactly ONE rule forever (B-4).** The rich
   rule tcp/8443 from 192.168.1.0/24, landed Phase-1. New apps NEVER add
   firewall rules; foreign-LAN = default-deny. An app needing LAN
   reachability is a new path under the existing front door, not a new
   gate.

The OF-09 sweep already layered this onto the standing docs (2026-12-26
amendment blocks, PL-4): RFC-001 §7 carries a blockquote — the R1
structural split supersedes direct core binds (its §7.2 `0.0.0.0` /
§7.3 LAN-configurable) for the core process; RFC-004 carries a top
amendment block — units serve loopback with no network (OF-01 class),
`BIND_ADDRESS=0.0.0.0` superseded for the core by the proxy split,
opportunistic catch-up stated.

## 4. What `memogarden.app.yaml` declares (B-3) — `provisional(2026-12-28)`: DESIGNED, PARKED

The app manifest (client-platform §4.1) declares slug, modes, grants,
store, entry — no listener, because platform apps have none. B-3 designs
the ONE generalization that remains: an optional `server:` block for
**user-created NON-platform backends** — a companion process an app needs
locally (a sidecar daemon, a local compute helper) that is not
platform-hosted.

```yaml
# provisional(2026-12-28): Thread B sketch — parked until the first real
# user-created backend exists. Absent block = statics + BFF only (the norm).
server:
  listen: 127.0.0.1:8123          # companion backend, LOOPBACK-ONLY (invariant holds)
  path_prefix: /apps/<slug>/srv/  # fronted by the platform, not by proxy config
```

Semantics of record (as designed; none implemented):

- **(a) The PLATFORM reverse-proxies the declared prefix.** App
  registration wires `/apps/<slug>/srv/` → the declared loopback
  listener. This is the recommended shape. The alternative — a Caddyfile
  entry per app — is REJECTED for service minimalism: it multiplies
  proxy config per app, invites per-app firewall drift, and breaks
  "apps only need to know standard hostnames" (the OQ-5 contract).
- **(b) The loopback-bind invariant holds.** `listen` is loopback-only;
  the companion backend is reachable from the LAN only through the front
  door — same gate, same rule count (one).
- **(c) Same-origin client calls.** An app's backend calls ride the same
  origin as its statics (`/apps/<slug>/srv/…`): no CORS story needed,
  and the calls inherit the app's BFF session lane.
- **(d) Naming/certs/TLS need NO changes.** Same host, deeper path: no
  new SANs, no cert churn, no allowlist changes. This is why path-prefix
  beats per-app hostnames for the v1 sketch — per-app subdomains would
  need SAN/cert/allowlist churn for zero gain at this scale. Revisit
  only if a real use case needs host isolation.

## 5. What apps know (the client-side answer, inheriting Thread A)

An app (client) needs exactly three pieces of knowledge — all shared,
none per-app:

1. **The standard hostname tiers** (Thread C, C-1): `memogarden.localhost`
   — same-computer tier (RFC 6761); `memogarden.local` — the
   mDNS-capable tier (empirically dead in Android browsers; also the
   DNS-SD identity-advertisement carrier); `memogarden.internal` — the
   static LAN tier (router DNS recommended; hosts-file fallback;
   first-touch bootstrap as the no-config lane); `memogarden.net` — the
   tunnel tier, the online enhancement (R2).
2. **The handshake** (Thread A): discover → connect (TLS) → verify
   (instance) → authenticate → operate. The protocol, identity surface,
   and per-lane verification profiles live in
   `plan/server_identity_handshake_specification_v0_1.md` — cited, not
   re-specced here.
3. **Its own authn lane** — one of: BFF session (webapps; `mg_app_session`
   cookie, client-platform §11.4), scoped api key (native + provider
   clients; RFC-018 pairing), tunnel JWT (remote ingress).

And nothing else: NO per-app firewall config, NO per-app ports, NO
per-app discovery logic. That is OQ-5's contract, delivered by the
landed topology plus the two sibling threads.

## 6. Open questions + landing criteria

- **Landing trigger for the `server:` block:** the first real
  user-created app that needs a companion backend (operator call). Until
  then §4 stays parked — do not implement.
- **Open (recorded, undecided):**
  - *Companion-backend authn posture.* Today the loopback bind +
    front-door-only exposure IS the boundary. Whether companion backends
    must additionally enforce the app's BFF session at their own layer =
    decide with the first real use case.
  - *Lifecycle.* Who starts/stops the companion backend — a systemd user
    unit per app is the working assumption (matches house unit practice:
    `memogarden-proxy.service`, `memogarden-mdns.service`), to be
    formalized when the block lands.
- **Out of scope (explicit):** multi-instance-per-LAN (Thread A
  non-goal); per-app hostnames; per-app certs.
