# Travel offline audit — tada desktop, session lifetimes, phone notifications

Date: 2026-12-17 · Trip: Jakarta 17–23 Dec 2026 · Home server stays running.
All paths verified read-only on this machine today.

## Verdict

**Do not rely on the tada desktop app.** The installed copy was never
enrolled: it has no API base configured, no stored credential, and zero
cached data. It opens from disk offline but is an empty shell — nothing to
read, nowhere to sync. **Rely on the webapp at https://mg.ngjunsiang.me/apps/tada/**
(same offline-first store + outbox design, actually authenticated; BFF
session survives the trip; re-login needs only internet + password).
Phone notifications keep working after days offline: server keeps
notifications active until pulled; no TTL/purge found.

## 1. tada desktop (installed: ~/.local/opt/tada-electron)

- **API base: NONE — this is the fatal finding.** Base resolution reads the
  shared registry at `~/.config/memogarden/instances.json`
  (installed copy: packages/electron/src/main.ts:155
  `instanceUrl: async () => (await registry.resolveInstance('tada'))?.instance_url ?? ''`;
  registry path: packages/appkit/src/connection.ts:70-73). A missing
  registry reads as empty (connection.ts:85-90), `resolveInstance` returns
  null (connection.ts:109-119). **The file does not exist** (ls
  ~/.config/memogarden/ shows no instances.json). Every API call would
  target `''` and fail (packages/appkit/src/drain.ts:718
  `'instance URL is empty'`). The source repo has no hardcoded default
  either (grep for mg.ngjunsiang/localhost in ngjunsiang/tada/packages:
  no match in .ts sources). It would be dead off-home AND at home.
- **Never enrolled:** store ~/.local/share/memogarden/tada/store.json has
  `instance_id: null`, created 2026-12-15; `entities/` and `blobs/` are
  EMPTY; no `app_local/credentials.vault.json`, no `app_local/enrollment.json`,
  no `flip.json`. Corroborated by ~/.config/memogarden/config.toml:33-34
  ("webapp-first … the desktop migration never ran").
- **Opens with no network: yes** — UI loads from disk via the `app://tada`
  scheme out of packages/web/dist (shell template:
  packages/electron-shell-template/src/shell.ts:255
  `loadURL(origin + '/')`; protocol.ts:51+). But with the empty store it
  shows nothing.
- **Auth it would hold:** a long-lived api key (claim-once RFC-018 flow,
  appkit/src/auth.ts:120-159 → safeStorage vault, main.ts:147-152) —
  survives long trips by design. **Actual state: holds nothing.**
  Enrollment lane is native-only; no device-flow client exists in the
  installed appkit (grep: only auth.ts native intake), while the platform's
  identity_mode is now "accounts.memogarden.net" (config.toml:20) — even
  enrollment UX is unclear (ruled confusing 12-15).
- **Offline write design (moot but real):** local-first, store doubles as
  outbox, "works 100% offline" (packages/electron/src/tada-store.ts:5-6,193);
  post-flip drained-record edits queue redrain amends (main.ts:184-201,
  redrain.ts) with a 60s periodic drain on reconnect (main.ts:103-104,310;
  cache-refresh.ts authorized re-pull). Requires flip.json + enrolled key —
  neither exists here.

## 2. Session lifetimes

- **BFF session (webapp): 30d rolling / 90d absolute.**
  memogarden-api/api/middleware/web_session.py:53-55 (constants), :86
  (exp = now+30d), :203 (cookie max_age 30d), :166-167 (absolute-cap
  check). Rolling renewal re-mints at <15d remaining, anchor+csrf
  preserved (decorators.py:258-260; mint_session_renewal web_session.py:96-124;
  after_request ships the cookie, platform.py:385-392).
  **7 days of light use: survives without re-login.**
- **Re-login is internet-only:** password lane `POST /auth/session`
  (web_session.py:346-394) and IdP-mode entry `GET /auth/login` → 302 to
  accounts.memogarden.net /authorize → `GET /auth/callback` mints the same
  BFF cookie (api/main.py:471-483). Both hostnames are public (tunnel +
  Access); no LAN-bound step found.
- **IdP session: 30d rolling / 90d absolute** — memogarden-idp/src/config.ts:14-15;
  rolling touch extends idle window (src/db/sessions.ts:226-235), absolute
  cap enforced (:183, purge :430). Password login at accounts.memogarden.net
  (PBKDF2-100k+pepper, config.ts:5) — reachable with just internet.
- **Phone (android) auth: fine for 7+ days.** IdP device-flow refresh:
  90d absolute non-rolling (config.ts:29), access token 15min (:24),
  one forced refresh on 401 (memogarden-android/.../core/AuthResolver.kt:72-74);
  pairing-mode api-key lane also supported (AuthResolver.kt:36-64).

## 3. Phone notifications (offline for days)

- Nothing offline-critical depends solely on the phone app; the evaluator
  runs on the home server: `memogarden-control.{service,timer}` (minutely
  pass, ~/.config/systemd/user/memogarden-control.service) — trigger fires
  server-side and creates a Notification entity regardless of the phone.
- **No TTL/expiry/purge found** on the delivery path. Notification
  lifecycle is status-only: active → withdrawn via explicit retire
  (api/notify_ops.py:177,405,497); no expiry field on create (grep
  expires/ttl in notify_ops.py, handlers/notify.py, trigger_syntax.py: none).
- The phone is a poll-reconcile worker: 15-min periodic + on-start
  (NotificationSyncWorker.kt:262-269) pulling `type=Notification,
  filters={status: active}` (ApiClient.kt:170-177) and posting missing
  rows (:115-125). Notifications created while the phone is offline are
  delivered at the next successful poll; dismissal is sticky (no repost
  until etag changes) (worker docstring :39-46, :115-124).
- Trigger `on_miss` accepts only "drop" today (trigger_syntax.py:46,218) —
  affects missed evaluator slots, not phone-offline delivery.
- UNVERIFIED (device-side): how promptly Android WorkManager/Doze/OEM
  (realme-class, per worker comments) actually run the 15-min pass on the
  physical phone; code mechanism is as described but on-device behavior
  can't be confirmed from here.

## 3b. Waking off-home (flight / hotel), verified 2026-12-17

- Resume/hibernate is safe: processes freeze and resume — gunicorn keeps its
  loopback sockets (no re-bind), cloudflared retries forever and reconnects
  when internet returns.
- Loopback surface works offline: http://127.0.0.1:7400/apps/<slug>/ serves
  the shell live from the local api (200 verified for plain/localhost/
  memogarden.localhost Hosts; first visit per origin works — no SW needed
  while the local api is up). Writes drain same-origin into local core.db
  immediately; phone convergence later lands in the same Core (no split
  truth). Fresh IdP login mid-flight will NOT complete (accounts.memogarden.net
  unreachable) — log in before wheels-up.
- THE TRAP — reboot off-home: MEMOGARDEN_BINDS includes 192.168.1.49:8600
  (unit Environment=); gunicorn.conf.py:36-42 passes the list straight to
  gunicorn, which exits on a failed bind → memogarden.service dead, loopback
  surface included. Recovery (runs api without the LAN bind):
  `cd ~/memogarden/memogarden-api && MEMOGARDEN_BINDS=127.0.0.1:7400,127.0.0.1:8600 MEMOGARDEN_VERB=run .venv/bin/gunicorn --config gunicorn.conf.py --chdir . api.main:app`
  Post-trip fix candidate: make binds skip unbindable addresses with a
  warning instead of exiting.

## 4. Recommendation

Use **/apps/tada/ in the phone browser** as the primary tada surface:
- It is the surface that is actually authenticated and carries data
  (config.toml:33-39 — webapp-first, write_lane=true; desktop never
  enrolled, empty store as above).
- It is offline-first in its own right: IndexedDB replica, reads never
  depend on network, persistent outbox replays on reconnect
  (ngjunsiang/tada/packages/web/src/App.tsx:35-42,179-184; hooks.ts:172,195;
  path-scoped service worker /apps/tada/sw.js, main.tsx:19-27). Even a
  dead session says "offline work is safe; sign in to sync" (App.tsx:352).
- Session math: 30d rolling BFF cookie covers the whole trip; if it does
  lapse, re-login is internet + password (or IdP redirect), no home-LAN step.
- Desktop adds nothing for this trip (no data, no base URL) and a stale
  cache risk only if enrolled in a hurry — don't.
