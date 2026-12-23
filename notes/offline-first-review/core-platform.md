# Offline-first adequacy review — core platform (server-side)

**Date:** 2026-12-24 · **Reviewer:** server-surface subagent (fan-out of 4)
**Scope:** memogarden-api/system, providers/, memogarden-search, memogarden-docling,
units/timers (sysinfo tracked copies), tunnel posture. Verdicts are against the
ratified stance (`notes/offline-first-stance.md`): (1) drop to localhost on
connection loss without crash-looping, (2) opportunistic sync while degraded,
(3) return online only on a stable connection. Read-only analysis; live unit
copies inspected but not modified.

**TL;DR** — The app layer is offline-clean: startup, auth, drain, SSE, search,
and provider scheduling are all local (SQLite / unix sockets / local JWT), and
provider runs fail soft with a last-success watermark that drains backlog on
restore. The one stance blocker is structural and already bit once: the bind
list is static in the unit environment and gunicorn treats any single
unbindable address as fatal (all-or-nothing), so a stale LAN IP still
crash-loops the whole server — the 12-23 fix was a hand-edit, and nothing
automates directive 1 or 3 yet. Secondary gaps: the (live-enabled) IdP lane
dead-ends offline after its 5-minute caches expire, LAN-local clients lose all
origins when WAN is down but the LAN is up, and SSE streams pin the worker's
12-thread pool.

---

## 1. Bind posture — 🔴 crash-loop class confirmed; no automation for directives 1+3

**How binds are consumed.** `memogarden-api/gunicorn.conf.py:36-42` builds the
gunicorn `bind` list by comma-splitting `MEMOGARDEN_BINDS` (falling back to
`MEMOGARDEN_BIND`, then `127.0.0.1:5000`). The live unit
(`~/sysinfo/systemd/user/memogarden.service:23`, mirrored at
`~/.config/systemd/user/memogarden.service`) pins
`MEMOGARDEN_BINDS=127.0.0.1:8600,192.168.1.49:8600,127.0.0.1:7400` with
`Restart=on-failure` / `RestartSec=5` (:43-44). The unit header (:11-22)
records the CLI-`-b`-replaces-conf gotcha and the travel-posture restore path.

**All-or-nothing confirmed from code.** Gunicorn (api venv, python 3.14)
`.venv/lib/python3.14/site-packages/gunicorn/sock.py:160-196`
(`create_sockets`): iterates every configured address, retries each 5× at 1 s,
then on persistent failure logs "Invalid address"/"Can't connect" and calls
`sys.exit(1)` — killing the master before any socket serves
(`arbiter.py:155`). So one stale LAN IP takes the loopback binds down with it.
This is exactly the 12-23 incident: `MEMOGARDEN_BINDS` carrying
`192.168.1.49:8600` on travel wifi produced exit 1 every ~11 s, counter 685
(`~/sysinfo/incidents/2026-12-23-memogarden-stale-lan-bind-crashloop.md`).
The failure class is *latent again today*: the LAN IP is back in the unit,
and every future network change re-arms it.

**Directive 1+3 status.** Today both are manual: drop-to-loopback = hand-edit
the unit + `daemon-reload` + restart (incident "Fix"); return-online =
hand-edit back (incident "Restore EXECUTED"). No dispatch hook, watcher, or
per-site generation exists on disk.

**Parked candidates — what each requires:**

| Candidate | What it requires | Directive fit |
|---|---|---|
| **NetworkManager dispatch hook** rewriting a drop-in on lease change | NM dispatcher script in `/etc/NetworkManager/dispatcher.d/` (root-owned 0700) mapping lease events (`dhcp4-change`, `up`/`down`) on the wifi iface → write `memogarden.service.d/binds.conf` with/without the LAN bind → `daemon-reload` + restart of the *user* unit from root context (via `XDG_RUNTIME_DIR`/`sudo -u`, or a small user-session helper the hook pokes). NM is active and manages `wlp2s0` (verified live: `nmcli` shows `thefoxhole:wlp2s0 activated`). Hysteresis for directive 3 ("stable connection") must be hand-rolled inside the script — dispatch fires per lease event, and lease flaps would restart the server repeatedly without a debounce (transient timer or lease-age check). Also needs subnet/SSID pinning so a *foreign* LAN (travel wifi) doesn't get a LAN bind at all — arguably loopback-only off home is the desired posture (incident: "loopback-only is also the right security posture on a shared hotspot subnet"). | 1 fully (drop on address loss); 3 with debounce + home-subnet pin. |
| **Generator-time `--bind` per deployment site** | Generator fix first: `scripts/install-user-service.sh:85` emits exactly `MEMOGARDEN_BINDS=$BIND,$PLATFORM_BIND` (two slots — cannot express the third bind) and emits no `MEMOGARDEN_SCOPE_ENFORCEMENT` line, so a reinstall silently reverts the RFC-011 flip and drops the LAN bind (both documented in the incident and the unit's travel-posture comment). Even fixed, this is a *manual per-site-move* action — satisfies neither directive automatically. | Neither (config hygiene only). |
| **Bind watcher (user-session)** | A small user unit (`memogarden-bind-watch.service`) polling the desired interface address (simple 30 s poll loop, stdlib-only) with: immediate drop on address loss (directive 1) and a stability window (e.g. lease must hold N minutes) before re-adding the LAN bind (directive 3); on change, write the drop-in + `daemon-reload` + `systemctl --user restart memogarden.service`. Restart churn bounded by the debounce; each restart drops SSE streams (acceptable; see §4 caveat). No root, stays in the user session, naturally trackable in sysinfo `systemd/user/`. | 1+3 most directly; most controllable hysteresis. |
| **`/-/health` mode surfacing** | Add bind/posture fields (e.g. `binds: [...]`, `mode: "online"\|"degraded"`) to the instance advertisement (`api/middleware/platform.py:554-593` — today it returns only status/instance_id/identity_mode/api_version/instance_name/apps) and/or `/health` (`api/main.py:350-356`). Server-side source of truth: MEMOGARDEN_BINDS + live interface addresses. S *effort*. Purely advisory — changes no behavior — but lets clients show offline banners, pause SSE reconnect, and defer drains. | Neither alone; supports the client half of the stance. |

**Structural alternative worth ranking alongside the candidates:** split the
binds so a bad LAN bind can never take down the core. `memogarden.service`
goes permanently loopback-only (`127.0.0.1:8600,127.0.0.1:7400` — the offline
core, always up, immune to network changes by construction); LAN exposure
moves to a separate LAN-reachable *proxy* unit (tiny TCP/HTTP proxy or Caddy)
forwarding to loopback. A stale IP then at worst crash-loops the disposable
proxy while the core keeps serving. Note the gunicorn single-worker
constraint (`gunicorn.conf.py:62-64` — SSEManager/_KDF_LOCK are in-process)
rules out a second gunicorn process as the LAN listener; it must proxy, not
re-serve. See W1/W3.

**Verdict:** 🔴 — the crash-loop class is confirmed, re-armed in the live
unit, and directive 1+3 have no mechanism on disk.

## 2. Connectivity hard-fail audit — 🟢 app clean; one degraded-class outbound surface (IdP)

**Startup path (`api/main.py:128-194`).** `initialize_database()` →
`init_system()` (local SQLite create/migrate/check, :80-125),
`cleanup_orphaned_runs()` (:164-166) and `expire_stale_enrollments()`
(:172-174) — all DB-local. Blueprint imports register routes only. No
startup-time or import-time external calls anywhere in `api/` or `system/`
(grep for requests/urllib/httpx/socket/getaddrinfo across both packages:
only unix-socket clients and `socket.gethostname()` at
`api/config.py:226`, which is local and DNS-free).

**The single outbound HTTP surface in the serving process:
`api/middleware/idp.py`.** Discovery + JWKS + token exchange via
`urlopen(..., timeout=10)` (:83, :113-117). Both caches are process-local
with a 300 s TTL (discovery :120-170; JWKS :173-212). **This lane is LIVE in
production:** `~/.config/memogarden/config.toml` sets
`identity_mode = "accounts.memogarden.net"` (the api-side docstring/default
still says inert-until-flipped — the disk truth is flipped). Offline
behavior after cache expiry:

- K1 IdP login (`/auth/login` :571-604, callback :606-618): discovery fetch
  fails → `ServiceUnavailable` 503 `idp_unavailable` (:145-150). Degraded,
  fails closed, no crash. Browser shows a 503 JSON, not a friendly offline
  page.
- K3 device-flow Bearer tokens: JWKS fetch fails → `jwt.InvalidTokenError`
  (:203-208) → `AuthenticationError` 401 via `decorators.py:311-315`.
  A device-flow operator client loses operator API access offline after ≤5
  min. **Existing sessions are unaffected:** BFF cookies are HS256-signed
  locally (`web_session.py:127` validate_session) and the password lane
  (`POST /auth/session`, :346) is a separate blueprint that stays available
  in IdP mode; API keys verify against core.db (`decorators.py:113-116`);
  local JWTs verify against the local secret.

**Classification summary:**

- Crash-loop class: **none in the app** (the only one on the box is the
  gunicorn bind list, §1).
- Degraded class (process lives, some requests fail): IdP lane as above.
- Everything else (drain, /mg verbs, SSE, search, providers run endpoint,
  console, /-/health, /health, apps hosting): fully local, offline-functional.

**Benign flags:** `After=network.target` on memogarden.service
(`sysinfo/systemd/user/memogarden.service:5`) — boots fine with no network.
`cloudflared-tada.service` and `memogarden-control.service` use
`After=network-online.target` with `Wants=` (not `Requires=`) so boot is not
blocked offline. `bypass_localhost_check` and TLS-time concerns: nothing
found — the only time-sensitive validation is standard JWT exp with leeway
30 (`idp.py:252`), local-clock only.

## 3. Outbound dependency inventory — 🟢 with two degraded-latency footnotes

| Dependency | Direction | Offline behavior | Evidence |
|---|---|---|---|
| **Ingest heartbeat** (`memogarden-ingest.timer` hourly, `Persistent=false`) → `curl -sf POST http://127.0.0.1:8600/api/v1/providers/run` | loopback only | API down ⇒ curl fails ⇒ oneshot fails; timer keeps ticking; on restore the next tick runs every due item (due = `next_due_at` NULL/past, `provider_registry.py:802-813`, accounts :773-790). Backlog drains via the success watermark (`get_last_success_at` :825-839, `WHERE last_status='success'`) — the 12-23 catch-up (gmail/gcal/sessions/whatsapp drained 21:35-21:37) is this mechanism working. | sysinfo `memogarden-ingest.service` ExecStart; incident "Watch-items → RESOLVED" |
| **Provider runs** (gmail×3, gcal, rss, sessions, whatsapp — all `transport=local`, run in-process; mg-android* = push, inbound) | outbound per provider | A failing provider must not crash the server: run thread exceptions caught, run marked failed, account stays active (`provider_runtime.py:540-554`; needs_reauth only on `auth_failure` :547-550). Uniform retry cadence: `next_due_at = finished_at + interval` for **success and failure alike** (`provider_registry.py:909-911`) — no adaptive backoff, no dead letters; a DNS blip costs a full interval of sync latency (1 h gmail/gcal/rss; 15 min sessions/whatsapp per core.db registry). No restoral poke: recovery waits for the next tick or a manual run. | provider_registry.py, provider_runtime.py; live error.log shows 35 DNS-failure lines, all captured as run errors (rss `fetcher.py:45-105` catches RequestException per feed, per-feed backoff with Retry-After :113-157) |
| **gmail/gcal credential refresh** | outbound (oauth2.googleapis.com) | Carefully classified: missing token/`invalid_grant`/HTTP <500 → `auth_failure=True` → account parked needs_reauth; **network/transport errors are NOT auth-shaped** → plain failed run, retried next heartbeat — correct offline behavior (no wrong parking on outages). | gmail `importer.py:178-205`; gcal `calendar_api.py:50-66` (urlopen timeout 30) |
| **whatsapp scan** (`memogarden-whatsapp-scan.timer` hourly, `Persistent=false`) | Terrarium local browser → web.whatsapp.com | Needs internet (WhatsApp Web). Skip-and-flag posture: exit 1 = benign skip, cursor untouched; spilled ticks dropped, never overlapped. Timer unaffected offline. | sysinfo `memogarden-whatsapp-scan.service` (`SuccessExitStatus=1`, :Persistent=false timer) |
| **cloudflared tunnel** (`cloudflared-tada.service`, egress-only, `Restart=on-failure`) | outbound to CF edge | No internet ⇒ tunnel down ⇒ `mg.ngjunsiang.me`/readly/artilab unreachable from anywhere (LAN included — they resolve the public hostname). Upstream (api :7400) dead ⇒ 502 at the edge (observed in the 12-23 incident). cloudflared itself retries without crash-looping; no ingress ports. | sysinfo unit; live `~/.cloudflared/config.yml` (readly/artilab/mg → 127.0.0.1:7400) |
| **memogarden-search embed daemon** | unix socket, local | Local inference (HF transformers); the API client degrades cleanly: `search()` returns None after a 15 s daemon-wake window → callers fall back to the lexical/keyword plane; `rerank_scores()` returns None → unranked results. Index catch-up rides the provider-run ping (best-effort, `provider_runtime.py:289-311`). Footnote: `REPO = "BAAI/bge-small-en-v1.5"` is a hub id (`embed_daemon.py:67`) — cold start while offline pays a hub-connect attempt before cache fallback (see W8). | `api/search_daemon.py:108-155, 158-190`; socket units in sysinfo |
| **memogarden-docling worker** | unix socket, local | `DocumentConverter` local pipeline, models under local `HF_HOME` cache (unit env); no outbound in the daemon (`docling_daemon.py:44-62`). `memogarden-docling-ingest.timer` is minutely **Persistent=true** — catches up on wake. Same HF-hub cold-start footnote as embed. | sysinfo `memogarden-docling.{socket,service}`, `memogarden-docling-ingest.timer` |
| **artifact handler** | unix socket, local | stdlib-only chunker, no venv, no models. | sysinfo `memogarden-artifact-handler.*` |
| **Notifications/triggers** | none outbound | No VAPID/web-push/ntfy/smtp/webhook anywhere in `api/` (grep clean; `notification_lanes.py` is creator-binding only, `triggers.py` has no callback surface). Notifications are DB entities consumed by clients over local API/SSE — server-side offline-clean. | api/notification_lanes.py, api/v1/triggers.py |
| **memogarden-control** (minutely evaluator) | loopback API | Talks to `127.0.0.1:8600`; `Persistent=false`, miss policy owned by the evaluator. Offline-local: fine as long as the API is up. | sysinfo `memogarden-control.{service,timer}` |
| **memogarden-devcd** | inbound webhook | **Not deployed on this host** (no unit files installed; the unit template targets `/opt/memogarden-webhook` root-land, RPi-shaped, ingress via Tailscale Funnel). When deployed: a deploy webhook arriving while degraded fails at the funnel/handler; no server-side impact; no queueing (client retries). | memogarden-devcd/systemd/*, `systemctl list-unit-files` (no webhook/devcd hits) |
| **telegram-importer** | (future) outbound MTProto | Spec-only (`providers/telegram-importer/README.md`); nothing to audit — the offline stance must be carried into its design when implemented (W9). | providers/telegram-importer/README.md |

## 4. Offline write-path integrity — 🟢 drain/SSE semantics solid under degradation; capacity + IdP caveats

**POST /mg/drain** (`api/semantic.py:232-263`; semantics
`api/handlers/drain.py`): batch cap 1000 (`MAX_DRAIN_BATCH_RECORDS`,
drain.py:184); per-record independence with statuses
mapped/duplicate/deferred/rejected (drain.py:50-67); idempotent by the
app-local internal uuid (`data.refs.<app_id>`), replay-safe including
in-batch replays; infrastructure failures abort the batch and the SDK
replays unacked batches safely. All storage is local SQLite (Core + Soil
write paths, dedupe under `BEGIN IMMEDIATE`, provider_runtime.py:454-472
pattern). Nothing in the drain path touches the network.

**Auth on the drain lanes is loopback-complete.** App-key lane: X-API-Key →
core.db lookup (`decorators.py:113-116`). Session lane: BFF cookie + CSRF,
`app_id` bound to the Referer's `/apps/<slug>/` path on the *request's own
host* (`drain.py:760-800` — host-relative compare) — fully functional at
`127.0.0.1:7400` / `memogarden.localhost:7400`. Scope enforcement
(`MEMOGARDEN_SCOPE_ENFORCEMENT=1`, unit :40) is DB-local (grants/labels in
core.db) — unaffected offline.

**Loopback-only binds are a fully-functional offline posture for
loopback-resident clients.** The platform Host allowlist always permits the
loopback set incl. `*.memogarden.localhost`
(`platform.py:202-252`, guard :313-319); `is_platform_request()` keys on
`SERVER_PORT == 7400` (:229-231) so the surface behaves identically on the
bare loopback origin; BFF cookies adapt to plain http
(`web_session.py:177-183`, per the parked Caddy recipe). What still breaks:

1. **IdP lane** — §2's degraded class (K1 login 503, K3 tokens 401 after
   cache expiry). Password lane + existing cookies + API keys carry
   everything else.
2. **Anything addressed via `mg.ngjunsiang.me`** — needs public DNS + the
   tunnel; offline that origin is gone for LAN *and* remote clients.
3. **LAN-local devices** — with loopback-only binds they have no reachable
   origin at all (the legacy LAN bind :8600 is the only LAN surface, and
   the PWAs live on the :7400 platform surface). Combined with (2): a home
   LAN with the router up but WAN down gives phones/tablets **no path in**
   even though the server itself is healthy. This is a server-side gap
   (W3), not just a client concern.
4. **SSE under degradation** — semantics are sound (in-process queues,
   30 s keepalive `events.py:405-421`; publish-side lookups fail closed
   without failing the write :218-225; drain brackets watermarks
   `semantic.py:259-263`), but: events during a disconnect are **not
   buffered** (documented MVP limitation, `events.py:360`), and **each
   stream pins one gthread worker thread** (`gunicorn.conf.py:60-67` —
   `gthread`, `threads=12`; the generator blocks in `queue.get` for the
   stream's lifetime, `events.py:411`). ~12 concurrent streams exhaust the
   pool: further requests queue unserved until streams drop, and there is
   no server-side rate limit on `/mg/events` connections — a reconnect
   storm after a degradation window can starve the worker. Client backoff
   discipline is the client agents' half; the server half is W6.

## 5. Work items

| id | item | why | priority (blocker?) | effort | anchors |
|----|------|-----|--------------------|--------|---------|
| W1 | **Eliminate the bind crash-loop class + automate directives 1+3.** Decide among: (a) NM dispatch hook rewriting a `memogarden.service.d/binds.conf` drop-in on lease change (debounce + home-subnet pin for stability), (b) user-session bind watcher with immediate-drop / stability-window-re-add, (c) structural split: core service permanently loopback-only + separate LAN proxy unit so a bad LAN bind can never kill the core. (c) composes with (a)/(b) and is the only option where the failure class is structurally impossible rather than merely handled. | One stale LAN IP still kills the entire server incl. loopback (gunicorn `sys.exit(1)`, sock.py:193-196); the 12-23 fix was a hand-edit and the LAN IP is back in the unit today. Directive 1 (drop to localhost) and 3 (stable-only return) have no mechanism on disk. | **P0 (stance blocker)** | M | memogarden-api/gunicorn.conf.py:36-42; sysinfo systemd/user/memogarden.service:23,43-44; .venv .../gunicorn/sock.py:160-196; incident 2026-12-23 |
| W2 | **IdP-lane offline degradation.** Serve discovery/JWKS from stale cache on fetch failure (bounded staleness, e.g. 24 h, warning-logged) instead of 503/401; give K1 login an offline-friendly failure surface; document password lane as the offline login path. | `identity_mode = "accounts.memogarden.net"` is LIVE in config.toml; after 5 min offline, IdP logins 503 and device-flow operator tokens 401 — an operator-lane dead-end while everything else keeps working. | P1 | S-M | api/middleware/idp.py:120-212, 571-618; api/middleware/decorators.py:311-315; ~/.config/memogarden/config.toml `[platform] identity_mode` |
| W3 | **LAN-client offline origin.** Make the platform surface reachable on the home LAN without WAN (fold into W1 shape (c): LAN proxy unit also fronting :7400, plus a hostname-allowlist decision — a LAN-IP Host on :7400 currently fails closed at `hostname_allowed`). | Internet-down/LAN-up is a first-class offline case per the stance: today phones on the home LAN have no reachable origin (loopback-only :7400; mg.ngjunsiang.me needs the tunnel). | P1 | M | api/middleware/platform.py:202-252; ~/.cloudflared/config.yml; incident "loopback-only is also the right security posture" |
| W4 | **Posture surfacing on `/-/health` (+ `/health`).** Add binds/mode fields so clients can show offline state, pause SSE reconnects, defer drains. | Clients currently have no machine-readable way to learn the server's bind/connectivity posture; supports the client half of the stance across all PWAs. | P2 | S | api/middleware/platform.py:554-593; api/main.py:350-356 |
| W5 | **Generator hygiene.** Fix `install-user-service.sh` to emit ≥3 bind slots and preserve operator-added env (or move operator overrides to drop-ins so reinstall can't revert `MEMOGARDEN_SCOPE_ENFORCEMENT`). | A reinstall silently reverts scope enforcement and drops binds — the 12-23 restore had to hand-edit because the generator path is unsafe. | P2 | S | memogarden scripts/install-user-service.sh:30-31,46-48,85; incident "generator path ruled out" |
| W6 | **SSE capacity/reconnect resilience.** Lift the 12-thread ceiling for long-lived streams (dedicated executor or thread-free SSE) and/or bound connections per principal; backlog item: Last-Event-ID replay buffer for the disconnect gap. | Each `/mg/events` stream pins one of 12 gthread threads for its lifetime; a post-outage reconnect storm can starve all request handling. | P2 | M | gunicorn.conf.py:60-67; api/events.py:360, 401-428 |
| W7 | **Provider recovery latency.** Shorten transport-failure retry (e.g. `min(interval, 5 min)` next_due on non-auth failures) and/or poke `run_all_due` on network restoral. | DNS blips currently cost a full interval (1 h gmail/gcal/rss) of sync delay; correctness is fine (success watermark drains backlog) but staleness after restore is avoidable. | P2 | S | api/provider_registry.py:909-911; api/provider_runtime.py:540-559 |
| W8 | **HF offline pinning.** After cache warm, set `HF_HUB_OFFLINE=1` (or verify offline fallback latency) in memogarden-embed/docling units so offline cold starts don't pay hub-connect timeouts. | Both daemons load hub-id models (`BAAI/...`) at cold start; offline cold start may stall on the hub before cache fallback. Latency-only, self-healing. | P3 | S | memogarden-search/embed_daemon.py:67; sysinfo memogarden-embed.service / memogarden-docling.service (HF_HOME) |
| W9 | **Telegram importer design gate.** When implemented, its spec must carry the offline stance (MTProto listener buffering/reconnect semantics). | Spec-only today; cheapest to pin the stance now. | P3 | S | providers/telegram-importer/README.md |
| W10 | **devcd degraded-webhook note.** When the webhook lands on a host, document behavior when a deploy webhook arrives while degraded (funnel down ⇒ delivery fails; no server impact; client retries). | Not deployed on this host; zero current exposure — record-keeping only. | P3 | S | memogarden-devcd/systemd/* |

Adjacent, not an offline item: the hourly ingest cadence vs Google's ≤30 s
sync requirement (2027-02-01) is tracked in the compliance roadmap
(`notes/google-api-compliance-roadmap.md`; memory addendum open item 2) —
W7's restoral mechanics are complementary but the 30 s decision is separate.

## Unverified claims

1. **gthread pins one thread per live SSE stream** — inferred from
   gunicorn's gthread design (thread pool sized by `threads`, response
   = blocking generator) + `events.py:411`; not measured under load.
2. **HF `from_pretrained` falls back to the local cache when offline**
   (with a hub-connect attempt first) — believed standard transformers
   behavior; not tested offline on this box.
3. **NM dispatcher can restart a user-session unit from root context
   cleanly** (env-/-permission mechanics) — assumed feasible; not
   prototyped.
4. **The 12-23 DNS-failing gcal/gmail run did not park any account** —
   inferred from the code classification (`auth_failure=False` on
   transport errors); all accounts read `active` today, but I did not
   correlate the specific 15:20 failure row.
5. **cloudflared 502-when-upstream-dead posture** — taken from the
   incident report; not re-verified live (out of scope: no service
   poking allowed).
6. **Boot-time behavior of `After=network-online.target` + `Wants=` with
   no network** — standard systemd semantics (waits for wait-online
   timeout, then starts); not observed on this host.
7. **`memogarden-ingest.timer` fires catch-up promptly post-restore** —
   confirmed only via the incident's recorded resolution, not re-tested.
