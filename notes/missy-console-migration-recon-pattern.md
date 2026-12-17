# Missy + Console migration recon — the §13.1 webapp pattern as executed

Reconstructed 2026-12-17 from the records of the readly (2026-12-13) and
artilab (2026-12-14) cutovers, so the two remaining migrations (Missy
chat-log viewer, operator console re-home) can reuse the pattern. Every
claim cites its source; unsourced inferences are marked ASSUMPTION.

Primary sources:
- `~/sysinfo/incidents/2026-12-13-readly-webapp-cutover.md` (readly runbook of record)
- `~/sysinfo/incidents/2026-12-14-artilab-webapp-cutover.md` (artilab runbook of record)
- `notes/artilab-webapp-pilot-decision-memo.md` (seven-family ruling)
- `notes/cf-host-consolidation-rules.md` (12-16 mg-host worker)
- `notes/tada-electron-cutover-checklist.md` (gate-stack shape, 12-16 amendments)
- `notes/readly-webapp-pilot-e2e-evidence.md` (verification battery)
- `plan/client_platform_specification_v0_1.md` §13.1 (line 1089 ff), §10.6, §11.1
- Durable memory: `memogarden-platform-phase3b-readly`, `memogarden-artilab-app`,
  `memogarden-api-platform-surfaces`, `memogarden-platform-phase1`,
  `memogarden-missy-viewer`, `memogarden-operator-console-proposal`
- Platform code: `memogarden-api/api/middleware/platform.py`, `api/apps.py`,
  `api/middleware/web_session.py`, `api/middleware/decorators.py`, `api/main.py`

---

## 1. The runbook as actually executed

### 1.0 Context every cutover rode on

Platform surface = `memogarden.service` gunicorn dual-bind :8600 (legacy,
byte-identical lane) + :7400 (platform). Surface detection is
`SERVER_PORT == settings.platform_port` or Host ∈ `[platform] hostnames`
(`api/middleware/platform.py:165-184`); all platform guards are scoped to
that surface so legacy clients are untouched. The §13.1 gate of record:
**never remove an app's CF Access policy before its replacement is
live-verified** (spec line 1118-1120; RFC-019 §12.3). Writer apps extend
this with the write-capable-companion gate (spec:1122-1140) — not
applicable to readly/artilab/missy (all read-only against Core).

### 1.1 Readly cutover (2026-12-13 evening) — checklist order
[readly incident §"Changes" 1–6]

1. **App build landed first** (phase 3b pilot, separate session): SW v4
   re-based on `/apps/readly/` (`src/lib/base.ts` single source), platform
   client (direct `POST /mg` with cookie + `X-MG-CSRF` double-submit,
   `/auth/session` probe, LoginPanel in the auth-expired banner),
   `memogarden.app.yaml` + `scripts/package-app.mjs`, scratch E2E harness
   (`scripts/e2e-scratch/` + 26-step `scripts/e2e-webapp.mjs`). Merged
   `18511a0` with gates: 143 web / 30 server tests + E2E ×2 + manual
   browser battery. (`memogarden-platform-phase3b-readly` memory; evidence
   in `notes/readly-webapp-pilot-e2e-evidence.md`.)
2. **Pre-cutover data preservation** (readly-specific): operator opened
   old readly on each device so each IDB pulled the server `state.json`
   flags — same origin + same DB name + same fact uuids ⇒ flags carry
   over. (readly incident change 1.)
3. **Host allowlist**: `~/.config/memogarden/config.toml` gained
   `[platform] hostnames = ["readly.ngjunsiang.me"]` (backup
   `config.toml.bak-cutover-20261213`) + `memogarden.service` restart.
   Must happen BEFORE the tunnel re-point — allowlist fails closed 403
   (`platform.py:187-201,232-238`). Verify battery: public Host 200,
   bogus Host 403, legacy :8600 byte-compat. (readly incident change 2.)
4. **Apps-root install**: built + packaged in a THROWAWAY WORKTREE (never
   the primary checkout — build trap, §4 below), installed to
   `~/.local/share/memogarden/apps/readly/` (manifest + `dist/`). (change 3.)
5. **Tunnel re-point**: `~/.cloudflared/config.yml` readly ingress
   `7428 → 7400` (backup `config.yml.bak-cutover-20261213`) +
   `cloudflared-tada` restart; siblings verified back. Re-point PROVEN via
   the Access-bypass path: edge `/manifest.webmanifest` (still answered
   200 by the old backend directly) returned the platform router's 404
   shape through the edge. (change 4.)
6. **Operator live-verification** (§13.1 gate): operator confirmed the
   ported app in-browser (22 subs / 537 entries) BEFORE Access deletion.
   (change 5; memory.)
7. **Access deletion**: operator-minted Access-edit API token
   (`memogarden-app-cleanup`); the 3 readly Access apps (main +
   `/manifest.webmanifest` bypass + `/icons/*` bypass) deleted by full
   UUID (15 → 12 account apps). Post-deletion edge battery: `/apps/readly/`
   200 with `Service-Worker-Allowed`, `/mg` unauth → platform's own 401
   `missing_auth` (no Access wall), `/` → 404. Local token copy deleted
   post-use. (change 5; memory.)
8. **Retirement**: `systemctl --user disable --now readly.service`;
   port 7428 freed; agent key `~/.local/share/memogarden/agents/readly/env`
   DELETED (Tier-1 custody); `~/.local/share/readly/state.json` retained
   untouched. (change 6.)
9. **Records**: sysinfo incident + SECURITY-INVENTORY + unit untracked +
   INDEX (sysinfo `5fe6d7f`).

### 1.2 Artilab cutover (2026-12-14 early morning) — same shape, noted deltas
[artilab incident §"Changes" 1–6]

1. **Merge with gates** (operator-authorized "review in prod", no
   pre-review wait): master `3fac9ae`; 235/235 web + 16/16 server +
   typecheck + 34-step E2E ×2; two review rounds landed pre-merge.
   (change 1; `memogarden-artilab-app` memory — pilot structure: pinned
   spec → slices A/C/B1/B2/D → reviews, fresh subagents per slice.)
2. **Apps-root install** from the awt-registered worktree
   (`~/.wt/artilab-webapp`), `npm run package:app` →
   `~/.local/share/memogarden/apps/artilab/` (dist 14 files / 801 KiB).
   (change 2.)
3. **Host allowlist** + restart + battery — this time including "readly
   Host still 200" (multi-tenant check new at the second cutover).
   (change 3.)
4. **Tunnel re-point** `7429 → 7400`, proven the same way (manifest
   bypass app); siblings healthy (readly 200 through the edge, billy +
   missy still 302 to Access). (change 4.)
5. **Retirement**: `artilab.service` disabled + port freed +
   `~/.local/bin/artilab` wrapper deleted — artilab held ZERO secrets
   (dumb-pipe proxy, no EnvironmentFile), so no custody to unwind
   (divergence from readly, which retired an agent key). (change 5.)
6. **Automation deep links**: the 09:00 manual-review automation
   (`automation-142314f8`) deep links re-pointed to
   `/apps/artilab/a/<uuid>`; `docs/manual-review.md` updated (artilab
   master `0621118`). Queue query is machine-side sqlite-ro —
   migration-safe. (change 6 — artilab-specific; readly had no
   automations.)
7. **Access deletion NEXT MORNING** (divergence: readly deleted same
   evening; artilab waited for operator prod review — the incident
   records the resulting "double perimeter" as the §13.1 sequence, not a
   fault): 3 artilab Access apps deleted 09:05–09:15, 12 → 9 account
   apps, token re-minted + local copy deleted post-use. PWAs reinstalled.
8. **Post-cutover seven-family work** (artilab-only, §2 below): the REST
   families with no `/mg` equivalent stayed GATED at cutover → decision
   memo → operator ruling (option A) → api `ac67add`
   (`SERVED_API_PREFIXES`) → artilab un-GATE `8bf2c67` + v1.1.0
   redeploy.
9. **Records**: sysinfo `cc7e627` (incident + INDEX + systemd README row).

### 1.3 Post-dating both cutovers: mg-host consolidation (2026-12-16)

Both apps (and later billy/tada) now 301 from their old hostnames to
`mg.ngjunsiang.me/apps/<slug>/` via the account worker
`mg-host-consolidation-redirect` (path + query preserved; installed PWAs
keep working), with per-app `mg.ngjunsiang.me/apps/<slug>/sw.js` routes
doing an edge-cache bypass (`cf cacheTtl 0` + `Cache-Control: no-cache`)
— which KILLED the parked 4-hour sw.js gotcha. Worker source + route list
in `notes/cf-host-consolidation-rules.md` (worker `51ca64c6`, 6 routes at
billy; "billy adds one sw.js route when it migrates" — each new app adds
one 301-route + one sw.js-bypass route, wildcards only at hostname
start/path end so per-app exact routes are required). Zone-ruleset API
writes are scheme-blocked on this account (405 `10405` for every key
class) — the worker-route layer is the working mechanism. Rollback:
`npx wrangler delete` in `~/.local/state/cf-consolidation/worker/`.
Old tunnel ingress lines remain (harmless — edge redirects fire first);
`[platform] hostnames` cleanup is post-redirects, operator call.

**Net effect for the next migrations**: an app can (and billy/tada did)
land directly at `mg.ngjunsiang.me/apps/<slug>/` — no old-hostname
re-point step needed if there is no legacy hostname to retire, and the
old hostname (missy.ngjunsiang.me) gets a 301 worker route + sw.js bypass
route at cutover (ASSUMPTION from the billy precedent — not yet recorded
for missy).

---

## 2. The "7-family option A" `SERVED_API_PREFIXES` cookie-lane pattern

**Problem**: the platform surface defensively reserves `/api` — 404 like
any unreserved path (`RESERVED_DEFENSIVE`, `platform.py:59`; router step
`platform.py:254-272`). Artilab's client carried 11 REST call sites over
8 route families against `/api/v1/...`; the decision-independent ones
re-platformed to `/mg`, but **seven route families had no `/mg`
equivalent** (spans, artifact file lane, document payload, document file
lane, detail projections, chains, flag) and degraded gracefully until a
decision (`notes/artilab-webapp-pilot-decision-memo.md` table).

**Why the cookie lane already worked**: api_v1's blueprint before_request
routes every `/api/v1` request through `_authenticate_request`, whose
method 3 is `_authenticate_web_session` (`decorators.py:182`) — validates
the `mg_app_session` cookie, enforces CSRF on unsafe methods
(`decorators.py:233`), sets operator sovereignty (`g.grants=None`,
`actor_type:"operator"`). The ONLY blocker was the platform router's 404
(`memogarden-api-platform-surfaces` memory, bullet 2).

**The fix (ruling 2026-12-14, option A NOW)**: a narrow pass-through in
the router — `SERVED_API_PREFIXES = ("/api/v1/artifacts",
"/api/v1/documents", "/api/v1/chains")` (later `/api/v1/enrollments`)
plus an exact-shape regex for `POST /api/v1/providers/<name>/push`
(`platform.py:91-112`); matched in the guard's reserved-path step
(`platform.py:264`). Operator wording of record: "`/api` is defensively
reserved **for our api**, not for other apps". End-state = `/mg` verb
extensions absorb the families (memogarden-api#110); the transitional
REST lane retires then. Mechanism decision-of-record: prefix entries for
whole-blueprint families, exact-shape regex for single-endpoint subsets
(`platform.py:68-77` comment). Billy used the same mechanism for its
proxy blueprint and REMOVED it at its P4 flip (the router 404s the prefix
defensively afterward, `platform.py:79-90`).

**When an app needs it**: any platform-hosted app whose client still
calls `/api/v1/...` families that (a) have no `/mg` verb equivalent, and
(b) are already session-authable (JWT/session dual-lane handlers). Survey
the app's call sites first (artilab: `notes/artilab-webapp-survey.md`
call-by-call census); if everything can ride `/mg` (readly's case), no
prefix work is needed. Each added prefix = an api-repo change (tests +
deploy + restart), so it lands as its own api slice, per artilab ≈ 2
agent slices total.

---

## 3. App registration mechanics on the platform today

- **Apps root**: `settings.apps_dir` (TOML `[platform] apps_dir`, env
  `MEMOGARDEN_APPS_DIR`); prod installs live at
  `~/.local/share/memogarden/apps/<slug>/` (readly incident change 3;
  installed dirs today: artilab, billy, readly, tada).
- **Install = copy the package**: `<slug>/memogarden.app.yaml` +
  built `dist/`. No database registration, no restart — the registry
  scans `apps_dir` for `<slug>/memogarden.app.yaml`, cache keyed on
  root-dir mtime, per-app failure = warn+skip (`api/apps.py:251-301`).
  Slug MUST equal the directory name (`apps.py:143-147`).
- **Manifest validation** (`apps.py:98-212`): required slug/name/version/
  modes (webapp|electron), `grants.request{grants,capabilities}` (may be
  empty lists), `entry.webapp` (relative, must resolve inside the app
  dir), optional `store` bool (default true), `electron_major` when
  electron mode. Slug regex + reserved names (`platform.py:142-147`,
  69-name union).
- **Serving**: `apps_bp` Blueprint `url_prefix="/apps"` (`apps.py:313`),
  registered in `api/main.py:486-488`; routes `/<slug>` (308 → slash),
  `/<slug>/` → index.html, `/<slug>/<path>` (`apps.py:320-322`);
  `send_from_directory` for traversal safety (`apps.py:343`); sw.js gets
  `Service-Worker-Allowed: /apps/<slug>/` + no-cache (`apps.py:348`).
- **Auth requirements**: NONE declared per-app in the manifest — the
  platform BFF is the perimeter. Unauthenticated visitors get the app
  shell with an auth-expired banner (readly pattern) or a degraded view;
  `/mg` and served `/api/v1` routes 401/403 until
  `POST /auth/session` login (HttpOnly `mg_app_session` cookie,
  lane-sealed `typ:"web_session"`, 30d rolling / 90d absolute `anchor`,
  CSRF double-submit `mg_app_csrf` cookie + `X-MG-CSRF` header —
  `api/middleware/web_session.py:47-48,65-96,127-177,283`).
  `capabilities: [mg_api]` in both manifests is declarative bookkeeping;
  the cookie lane is operator-sovereign regardless (memory
  `memogarden-api-platform-surfaces`, bullet 2; ASSUMPTION on the
  capability field's enforcement weight — no per-app grant enforcement
  is wired for cookie-lane callers).
- **Current registration of the two migrated apps** (identical shape;
  installed manifests quoted):
  - readly: `slug: readly`, `modes: [webapp]`, `grants.request.capabilities:
    [mg_api]`, `store: false`, `entry.webapp: dist/`, version 1.0.0
    (`~/.local/share/memogarden/apps/readly/memogarden.app.yaml`).
  - artilab: `slug: artilab`, same shape, version 1.1.0
    (`~/.local/share/memogarden/apps/artilab/memogarden.app.yaml`).
  - `store: false` = pure webapp client (IDB cache only, nothing to
    drain) — the §13.1 thin-consumer disposition (spec §13.2, lines
    1155-1165).
- **Scratch verification recipe** (no prod touch):
  `MEMOGARDEN_DATA_DIR=<scratch> MEMOGARDEN_APPS_DIR=<repo>/api/examples
  poetry run flask --app api.main run --port 7400` (memory
  `memogarden-platform-phase1`; both apps ship `scripts/e2e-scratch/` +
  `scripts/e2e-webapp.mjs` on scratch 17400/18600).

---

## 4. Gotchas catalog (all cutovers through 12-16)

1. **Primary-checkout build trap**: never `npm run build` in the primary
   checkout while the old service is live — the unit serves its
   gitignored `dist/` per-request, so a build ships prod instantly.
   Build in a throwaway/registered worktree (readly incident change 3;
   artilab change 2; tada checklist §0). Still stands for missy (deploys
   via primary-checkout dist; artilab memory, sysinfo note).
2. **Same-origin legacy-worker trap**: the OLD root-scoped service
   worker (scope `/`) still controls `/apps/<slug>/*` after the re-point;
   the new build evicts it (scriptURL-gated), but if it wins its 300 ms
   navigation race it serves the old shell, whose code never evicts —
   and `/` + `/sw.js` 404 on the platform (defensively reserved) so it
   cannot self-update. Recovery: direct navigation + hard reload. Old
   installed PWAs (`start_url: /`) are dead → reinstall from the new URL.
   (readly incident gotchas; artilab gotchas.)
3. **Cold deep links 404** (NEW at artilab): the platform has NO SPA
   fallback under `/apps/<slug>/` — extension-less deep links 404 until
   the app's SW is installed (any prior visit to the app root); then the
   SW's non-OK nav fallback serves the shell. Operator flow: open the
   app root first. Automations keep their SW per browser profile.
   (artilab incident gotchas; `memogarden-artilab-app` memory.)
4. **Edge caches sw.js / precache-manifest 4 h**: CF default extension
   caching gives `max-age=14400` on `.js`/`.json`, overriding origin
   `no-cache` → up to 4 h deploy lag. Was parked as a zone Cache Rule
   (non-regex expression in the readly incident §Follow-ups); SOLVED
   12-16 by the consolidation worker's per-app sw.js bypass routes
   (`notes/cf-host-consolidation-rules.md`; live-verified
   `cf-cache-status: REVALIDATED`). For a NEW app: add its sw.js bypass
   route when it migrates.
5. **`instance_id` churn**: `/-/health` instance_id changes across every
   memogarden restart (§8.2 marker not persisting); nothing consumes it —
   do not use it as a deploy-verification signal. (readly + artilab
   incidents.)
6. **Apps-root reinstall nesting**: `cp -r src dst` NESTS when dst exists
   — silently left the old build serving for minutes. Use `cp -rT` or
   rm-then-cp and verify the version/bundle-hash after install.
   (`memogarden-artilab-app` memory, option-A section.)
7. **Double perimeter during transition**: Access (edge) + platform BFF
   (origin) both gate until the Access apps are deleted — two logins for
   the review pass; that is the §13.1 sequence, not a fault (artilab
   incident gotchas).
8. **Automation/browser-profile BFF session**: the 09:00 automation's
   browser profile held no platform BFF session post-cutover —
   machine-side diagnosis unaffected, but in-app visual checks show the
   login banner until that profile logs in once (artilab incident
   follow-up). Any automation with a visual step needs this.
9. **Access token hygiene**: mint a FRESH short-scoped Access-edit token
   per cutover (`memogarden-app-cleanup` auto-expired ~2026-12-20); local
   copy deleted immediately after use; delete Access apps by full UUID
   and verify the account app count before/after (readly incident;
   artilab memory: 15 → 12 → 9).
10. **Readly pilot code follow-ups** (both still open as recorded): F9 —
    stale hashed assets accumulate in `readly-*` SW caches within a
    VERSION epoch (fix = fold build hash into cache names); F11 —
    floating SW background-refresh promise not in `event.waitUntil`.
    (readly incident §Follow-ups; memory.)
11. **Host allowlist ordering**: add the hostname to `[platform]
    hostnames` BEFORE the tunnel re-point (fails closed 403 otherwise);
    Cookie Secure rides `X-Forwarded-Proto: https` from cloudflared.
    (readly incident; memory.)
12. **Zone-ruleset API writes are scheme-blocked** on this account (405
    `10405` for every key class, incl. Global API Key) — use the worker
    route layer, not Cache/Redirect Rules via API (`cf-host-consolidation-rules.md`).
13. **IdP recovery codes exercised before switchover** (readly pre-req,
    phase-3 trail ruling) — a pre-cutover break-glass check.
14. **Worker route wildcards**: allowed only at hostname start / path
    end → per-app exact sw.js routes (`cf-host-consolidation-rules.md`).
15. **Legacy-era Access gotchas that DISAPPEAR after migration** (for
    contrast): bypass apps reject inline policies; dead-session `kid`
    baked into sw.js + session.ts with a byte-sync test
    (`memogarden-artilab-app` memory §CF Access deploy gotchas). Missy
    still lives in that world today — its sw.js/session.ts carry a baked
    Access kid (`memogarden-missy-viewer` memory, deploy sequence).

---

## 5. Deltas for missy and console — what the runbook does NOT cover
(Open questions and sourced differences only; no decisions made here.)

### 5.1 Missy (`memogarden-missy`, :7431, missy.ngjunsiang.me)

Sourced facts: missy is the LAST user-facing app on the old pattern
(Access-first, dumb-pipe proxy on :7431, `missy.service` + wrapper,
localStorage operator-JWT login) — `memogarden-missy-viewer` memory
§"MIGRATION STATUS 12-17". The spec's §13.1 row assigns it a
**"minimal-change lane: already read-only; re-point at the memogarden
origin when convenient; no protocol change required"** (spec:1101), with
re-point timing an explicit open question — recommendation "after P5
[P5 = BFF session gate] ratifies; missy is read-only and urgent for
nobody" (spec:1236-1238; P5 gate criteria at spec:1182). The artilab
decision memo already notes "missy's minimal-change lane (§13.1) could
reuse the same lane [the cookie lane] later" (decision memo §A Cost).

What the readly/artilab runbook does NOT cover (open questions):

1. **`/api/v1/items` File-family lane**: missy's Details view reads
   `/api/v1/items` (memory: "Details hideaway with `/api/v1/items` File
   family"). That family is NOT in `SERVED_API_PREFIXES`
   (`platform.py:91-96`). Open: add a prefix entry (artilab option-A
   precedent) vs re-point the call site to `/mg`. Unlisted in the §13.1
   row's "no protocol change required" claim — reconcile before the
   slice.
2. **Missy's other read lanes** (`POST /mg query`, `/mg search` with
   client-side Message filtering) already ride `/mg`, so they port
   as-is — but `/mg search` ≥10 results has a pre-existing connection
   drop behind the proxy AND direct :8600 (`memogarden-missy-viewer`
   memory §UX fix) — verify it on :7400 during the slice; do not assume
   the re-point fixes or worsens it (unsourced either way).
3. **Auth swap mechanics**: missy's client holds `localStorage`
   `access_token` + Access `kid` baked into sw.js/session.ts (12-09
   deploy). The artilab-shaped slice is "BFF session + JWT retirement"
   (pilot slice B1) — missy's exact equivalent (does it adopt the
   readly-style LoginPanel-in-banner, given it is a deep-link-first
   canonical viewer?) is not recorded anywhere.
4. **Origin change data loss**: moving missy.ngjunsiang.me →
   mg.ngjunsiang.me/apps/missy/ changes the origin; IDB/localStorage
   reset per-origin was explicitly ACCEPTED for readly/artilab at the
   12-16 consolidation (`cf-host-consolidation-rules.md` prerequisites).
   Missy is read-only with no recorded persistent client state beyond
   sessionStorage caches — ASSUMPTION: nothing to preserve; confirm
   during the survey slice.
5. **Worker routes**: consolidation worker gains a missy 301 route + an
   sw.js bypass route IF the old hostname must keep working post-move
   (billy precedent). Not yet recorded for missy.
6. **Retirement inventory**: `missy.service` + `~/.local/bin/missy`
   wrapper + port 7431 + tunnel ingress line + the THREE Access apps
   created 12-09 (memory §URL LIVE) — the standard retirement/Access
   steps cover this, but missy (like artilab) is a zero-secret proxy, so
   no agent-key custody step.
7. **Timing/ordering**: roadmap order is missy (6) → `/operator` re-home
   (6) (`memogarden-artilab-app` memory; phase-1 memory keystone order),
   while the spec recommends missy AFTER P5 ratifies — and P5's operator
   lookover includes the `/operator` cookie flow, which implies console
   work may need to interleave. Unresolved in sources.

### 5.2 Operator console (in-process at :8600/console, operator.ngjunsiang.me)

Sourced facts: the console is ALREADY in the api process (`console_bp`
in-process in `memogarden.service`, same origin, no CORS —
`memogarden-operator-console-proposal` §Access & Stack) — it is NOT a
separate service and has no §13.1-style port/Access-app teardown of its
own app; its disposition is a **re-home to the `/operator` platform path
+ BFF cookie (§10.6)**, with `/console/*` already 302ing to `/operator/*`
on the platform surface (`platform.py:240-252`; spec:995; spec §13.1 row
line 1100: "legacy pages already 302").

What the app runbook does NOT cover (open questions):

1. **Different landing path**: `/operator` is a served-reserved platform
   path (spec §11.1 path map, line 966; RFC-019 §11.1 served set), not an
   `/apps/<slug>/` install — no manifest, no apps-dir copy, no slug. The
   §13.1 app runbook's install/registration steps do not apply; this is
   an api-repo template/route change (`api/middleware/console.py` +
   `api/templates/console_*.html` are the current surfaces).
2. **Auth widening debt (phase 6)**: console pages are auth-less shells
   whose `/api/v1` fetches are JWT-gated today; under the BFF cookie
   those management verbs must accept the session. Phase 1 recorded:
   `_authenticate_jwt()` must widen to operator-role-any-format "when the
   console re-homes to /operator and management verbs become
   cookie-reachable — PARTIALLY DISCHARGED in phase 2 (enrollment review
   verbs only); phase 6 consolidates for the remaining management verbs"
   (`memogarden-platform-phase1` §Amendment conformance). The exact set
   of console `/api/v1` families needing `SERVED_API_PREFIXES` entries
   (triage, providers, occurrences, audit, …) vs `/mg` re-points is NOT
   decided in any source.
3. **operator.ngjunsiang.me disposition**: today it ingresses to :8600
   behind an Access app (`72900575-…`, 168h session — console memory).
   Under mg-host consolidation + IdP keystone, whether the console lands
   at `mg.ngjunsiang.me/operator` (and what happens to the old hostname,
   its Access app, and its tunnel ingress line) is not recorded in any
   source. The keystone memory records IdP-mode login LIVE 12-16 with
   "break-glass = apps' own password forms" — interaction with the
   console's own login page unsourced.
4. **Console-specific ops gotchas that carry over regardless** (console
   memory §Sharp Gotchas): Jinja template caching (restart required for
   template edits — gunicorn caches), `console.css` is a BUILT artifact
   (Tailwind rebuild on new utility classes), `/api/v1/triage` is
   JWT-only (agent keys rejected), 1-worker gthread posture (2+ sync
   workers unsafe — SSE in-process, KDF lock).
5. **Ordering dependency**: the §13.1 missy row defers to console baking
   (spec open question 7), and the phase-1 epic scorecard lists
   `/operator` re-home as phase 6 after missy — the two are mutually
   entangled in different records (missy-after-console vs console-after-missy);
   flag for an explicit operator ruling before either slice starts.

---

## 6. Condensed checklist for the next §13.1 app migration
(readly/artilab distillation; each step cites §1/§4 above)

1. Survey + pinned spec → slices (A base+SW paths / C packaging / B1
   session+JWT retirement / B2 data plane / D scratch harness + E2E) —
   fresh subagents per slice, reports in `notes/` (artilab memory
   §Pilot structure).
2. Gates before cutover: full test suites + E2E ×2 + scratch battery
   (`scripts/e2e-webapp.mjs`, ports 17400/18600).
3. Build + package in a worktree (NOT primary checkout); `cp -rT` into
   `~/.local/share/memogarden/apps/<slug>/`; verify version/bundle hash.
4. `[platform] hostnames` += host (backup + restart) IF a legacy
   hostname still needs to serve; direct mg-host installs may skip this
   (billy precedent, tada checklist §2 supersession).
5. Tunnel re-point (if legacy hostname): ingress → :7400, backup +
   cloudflared restart; prove via a credentialless path returning the
   platform 404 shape.
6. Operator live-verification (the §13.1 gate) — screenshot + data
   counts.
7. Access apps deleted by UUID (fresh token, count check, token
   destroyed); post-deletion edge battery (shell 200 + SW-Allowed,
   `/mg` 401 shape, old root 404).
8. Retirement: `systemctl --user disable --now <app>.service`; port
   freed; wrapper/agent-key per custody inventory; data dirs retained.
9. Consolidation worker: 301 route for the old hostname + sw.js bypass
   route (wrangler deploy; REVALIDATED check).
10. Automation deep links + runbook docs updated; sysinfo incident +
    SECURITY-INVENTORY + INDEX; memory record updated.

For the console, only steps 1 (survey), 6 (verification), 8 (partial —
no service of its own), 10 apply, plus the §5.2 auth-widening work.
