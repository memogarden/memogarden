# Missy §13.1 migration recon — architecture map (missy half)

**Date:** 2026-12-17 · **Scope:** architecture recon of `memogarden-missy` to
prepare its migration onto the MemoGarden platform webapp pattern
(client-platform spec §13.1: app hosted at `/apps/<slug>/` on the platform at
`127.0.0.1:7400` / `mg.ngjunsiang.me`, platform BFF session replaces
Cloudflare Access, `missy.service` retires). Companion recon covers the
operator console; this file covers missy only.

**Sources:** repo read line-by-line; `systemctl --user cat missy.service`;
`~/sysinfo` (SECURITY-INVENTORY, `systemd/user/README.md`,
`incidents/2026-12-09-missy-deploy.md`, `incidents/2026-12-14-artilab-webapp-cutover.md`,
`incidents/2026-12-16-billy-webapp-cutover.md`, `incidents/2026-12-17-tada-retirement.md`);
`plan/client_platform_specification_v0_1.md` §11/§13.1/§15; memory file
`~/.zcode/cli/memories/projects/memogarden-f40cb8d6f24299e1/memory/memogarden-missy-viewer.md`.
All paths below are relative to `/home/kureshii/memogarden/memogarden-missy`
unless prefixed. Tests were NOT executed during recon (read-only constraint);
gate numbers are cited from the deploy-time records.

## 1. Repo layout

npm workspaces monorepo (readly/artilab family shape), clean tree, local
`main` `f8c913e` == `origin/main` (pushed, in sync; remote
`github.com/memogarden/memogarden-missy`). Recent history: `f8c913e`
captured-counts chips → `c73612a` real Access kid baked → `6c3ca61`
provision-access script → `c036279` /mg entity universe + grid + Message-only
search → `19b7097` E2E harness → `3e53f61` PWA → `acc1b07` views → `a5608e1`
scaffold.

- **Server** `packages/server` — TypeScript → `dist/`, stdlib `node:http`
  only, zero runtime deps:
  - Entry/CLI: `packages/server/src/bin/missy.ts:1-33` (`missy serve
    [--port N]`; port parse :14-23).
  - HTTP server + route map: `packages/server/src/serve.ts` —
    `DEFAULT_PORT = 7431` (:21), `DEFAULT_UPSTREAM = MISSY_UPSTREAM env ||
    127.0.0.1:8600` (:23); `GET /health` JSON probe (:66-68); proxied
    prefixes → `proxyRequest` (:70-79); static+SPA for GET/HEAD (:81-83);
    405 otherwise (:85); binds `127.0.0.1` only (:92-96). Static host with
    traversal guard (:121-124), SPA fallback for extension-less paths only
    (:129-134), `Cache-Control: no-cache` on everything static so the SW
    precache manifest always revalidates (:139-144).
  - Proxy: `packages/server/src/proxy.ts` — `isProxied` = `/api`, `/mg`,
    `/auth` exact-or-subpath (:39-41); hop-by-hop header strip (:18);
    verbatim method/path/header forward + two-way body pipe (:45-86);
    120 s timeout (:15); upstream connect failure → JSON 502 (:79-81).
  - `packages/server/src/version.ts` — VERSION string.
- **Web** `packages/web` — React 19 + TypeScript + Vite 6 +
  `@tanstack/react-query` 5 (`packages/web/package.json` deps). PWA: hand
  written `public/sw.js` (SW v3 family, `VERSION = 'v3'` at sw.js:37,
  precache-manifest + `// build:` hash stamp via `precache-plugin.ts`),
  `public/manifest.webmanifest` + icon sets. Views: `src/App.tsx` (login gate
  :69; list/search/log/message routes :104-116; dead-session banner :95-102),
  `src/components/{Login,LogList,Thread,SearchResults,MetaDialog,ErrorBoundary}.tsx`.
  Libs: `src/lib/api.ts` (fetch + JWT), `src/lib/session.ts` (Access
  dead-session recovery), `src/lib/missy.ts` (typed data access), 
  `src/lib/paths.ts` (URL-as-state-carrier router, :11-20).
- **Tests** — vitest in both workspaces: `packages/server/test/{proxy,serve}.test.ts`
  (16 tests at deploy per incident record), `packages/web/test/{app,loglist,
  missy,paths,sw,thread}.test.tsx?` (41 at deploy; grep counts 46 `it(`/`test(`
  occurrences — not re-run during recon). Run: `npm test` at repo root
  (README.md:40: `npm run test -w @missy/server && npm run test -w @missy/web`).
  E2E scratch harness `scripts/e2e-offline.mjs` (fake upstream + real Chrome;
  login → list → thread → deep link → search → offline shell; 10/10 at deploy).
  Build: `npm run build` (server tsc + web tsc && vite build, README.md:39).
  `dist/` dirs are **gitignored** (`.gitignore:2`) — the deployed :7431 build
  lives only on disk (`packages/web/dist/`, `packages/server/dist/`), same
  gotcha artilab hit at cutover (build in a worktree, never assume the
  primary checkout's dist is the live build).
- **Scripts**: `scripts/systemd/missy.service`, `scripts/install-systemd-user.sh`,
  `scripts/missy-wrapper.sh`, `scripts/provision-access.mjs` (Access apps,
  billy pattern), `scripts/make-icons.sh`, `scripts/e2e-offline.mjs`. No
  `package-app.mjs` — artilab's `memogarden-artilab/scripts/package-app.mjs`
  is the reference to port.

## 2. Auth model end-to-end

Two independent layers, edge and origin:

1. **Edge — Cloudflare Access** (perimeter only): tunnel ingress
   `missy.ngjunsiang.me → 127.0.0.1:7431` (`~/.cloudflared/config.yml`,
   tada tunnel `ed2e1782`). Three Access apps (created 2026-12-09 by
   `scripts/provision-access.mjs`): main `missy` (168h, app id `300d9259…`,
   aud/kid `4d45bc06…`, policy Allow `ngjunsiang@gmail.com`) + two 24h
   launcher-hidden bypass apps for `/manifest.webmanifest` and `/icons/*`
   (WebAPK install needs credentialless assets) —
   `incidents/2026-12-09-missy-deploy.md:31-39`. Still alive after the
   tada retirement: account apps 6 → 4 = "missy 3, operator 1"
   (`incidents/2026-12-17-tada-retirement.md:14-16`).
2. **Origin — operator JWT** (the actual data gate): the browser does
   console-style login — `POST /auth/login` `{username, password}` → 30-day
   JWT stored in `localStorage['access_token']` (`packages/web/src/lib/api.ts:8,114-132`)
   — and every fetch attaches `Authorization: Bearer` (:95-111). The missy
   server is a **dumb pipe**: it holds, injects, and logs no credentials;
   the JWT rides every proxied request untouched (`proxy.ts:1-11` docstring;
   server unit comment). Artifact routes being JWT-only server-side is why
   no server-held-key lane exists even in principle (api.ts:4 note).

Access-death handling is fully client-side and baked for this deployment:
`packages/web/src/lib/session.ts:72-73` `ACCESS_LOGIN_URL` and
`public/sw.js:61` `ACCESS_LOGIN` both hardcode the login URL with the real
kid `4d45bc06…` (sync-guard test `packages/web/test/sw.test.ts`). A dead
Access session is detected via `/health` probes with `redirect:'manual'`
(session.ts:86-100), shown as a non-blocking banner (App.tsx:95-102), never
auto-redirects; the SW answers dead-session navigations with a synthetic 302
to the baked login (sw.js:156-160) and guards every `cache.put` against
poisoning by login-page responses (`isLoginPageOrRedirect`, sw.js:141-151).

**What breaks if Access disappears:** at the edge, nothing breaks the data
plane — the API's JWT gate is independent of Access, so with Access removed
the :7431 origin would be reachable pre-login and the app would simply show
its own Login screen. What actually breaks is (a) the SW's baked
`ACCESS_LOGIN` synthetic-redirect lane (points at a dead `/cdn-cgi/` URL),
(b) the bypass apps that make WebAPK installs work, and (c) the perimeter —
the login page itself would be exposed to the open internet, which is
precisely why §13.1 retires the origin entirely rather than dropping Access
alone.

## 3. Upstream API surface (every call the app makes)

All data flows through the same-origin proxy (`/api`, `/mg`, `/auth`;
proxy.ts:39-41). Complete inventory:

| # | Call | Where | Kind | Used by |
|---|---|---|---|---|
| 1 | `POST /auth/login` → JWT | api.ts:114-132 | `/auth` (legacy console auth) | `Login.tsx` onboarding |
| 2 | `POST /mg {op:"query", target_type:"entity", type:"ConversationLog", paged 100}` | missy.ts:110-128 | `/mg` verb | log list (`App.tsx:128`) |
| 3 | `POST /mg {op:"query", target_type:"fact", type:"Message", filters:{"metadata.wa_chat_jid":key}}` | missy.ts:135-153 | `/mg` verb | thread transcript |
| 4 | `POST /mg {op:"get", target:<uuid>}` | missy.ts:156-158, 161-163 | `/mg` verb | message/log deep-link resolve |
| 5 | `POST /mg {op:"query", …, type:"ConversationLog", filters:{chat:key}}` | missy.ts:166-175 | `/mg` verb | message → thread resolve |
| 6 | `POST /mg {op:"search", target_type:"fact", coverage:"content", strategy:"lexical", …}` (client filters `type==='Message'`) | missy.ts:188-199 | `/mg` verb | FTS search |
| 7 | `POST /mg {op:"query", target_type:"fact", type:"Message", paged}` | missy.ts:208-242 | `/mg` verb | captured-counts chips |
| 8 | `GET /api/v1/items/<uuid>` (inspector: item + File family + parents) | missy.ts:180-182 | legacy REST (operator bp) | Details hideaway (`MetaDialog`) |
| 9 | `GET /api/v1/triage?entity_type=ConversationLog…` | missy.ts:94-99 | legacy REST (operator bp) | **DEAD lane** — `listLogsViaTriage` kept but unused (commit `c036279` moved listing to the /mg entity universe after triage returned zero classified-out rows; App.tsx:7 imports only `listLogs`) |
| 10 | `GET /health` (missy's own, not upstream) | serve.ts:66-68 | app-local | SW pass-through + session probe |

`/mg` route handlers live server-side in `memogarden-api` (semantic surface);
`GET /api/v1/items/<uuid>` is `@operator_bp.get("/items/<uuid>")` at
`memogarden-api/api/v1/operator.py:1377`, mounted under
`api_v1_bp` (url_prefix `/api/v1`, `api/v1/__init__.py:20,62`).

## 4. Deployment

- **Unit**: `systemctl --user cat missy.service` —
  `ExecStart=%h/.local/bin/missy serve --port 7431`, `Restart=on-failure`,
  `RestartSec=3`, `WantedBy=default.target`, active running, linger on.
  Tracked copies identical: repo `scripts/systemd/missy.service` + sysinfo
  `systemd/user/missy.service`; sysinfo row
  `systemd/user/README.md:51` ("deployed 2026-12-09 (v1 build; operator
  lookover pending — URL slice gated on it)"). Wrapper
  `~/.local/bin/missy` = `exec node $HOME/memogarden/memogarden-missy/packages/server/dist/bin/missy.js`
  (identical to repo `scripts/missy-wrapper.sh`).
- **Listener**: `127.0.0.1:7431` (verified via `ss`; node pid 822). No
  EnvironmentFile, no custody file — genuinely zero secrets
  (install-systemd-user.sh:3 comment; artilab precedent: "no custody to
  unwind", `incidents/2026-12-14-artilab-webapp-cutover.md` TL;DR).
- **Logs**: `journalctl --user -u missy` (install-systemd-user.sh last line).
- **Edge**: tada Cloudflare tunnel (connector renamed-historical:
  `cloudflared-tada.service` now serves mg/readly/artilab/missy/operator —
  sysinfo `systemd/user/README.md:28`), ingress rule
  `missy.ngjunsiang.me → http://127.0.0.1:7431`, Access-first order
  (`incidents/2026-12-09-missy-deploy.md:44-47`). Current edge posture:
  missy 302 (Access login wall) while readly/artilab 301 via the
  `mg-host-consolidation-redirect` worker and `mg.ngjunsiang.me` 200
  (`incidents/2026-12-17-tada-retirement.md:16-19`).
- **sysinfo paragraphs**: `SECURITY-INVENTORY.md:155-177` (missy tunnel +
  Access runbook reference), `:92-96,140-145` (post-billy/tada app counts +
  edge battery).

## 5. Known pending work — the "URL slice pending lookover"

The phrase traces to three stale doc surfaces, all last touched 12-09:
root `AGENTS.md:38`, `docs/repositories.md:245` ("public URL slice gated on
operator lookover"), `plan/client_platform_predecessor_notes.md:97`, and
sysinfo `systemd/user/README.md:51` ("operator lookover pending — URL slice
gated on it").

What actually happened per the memory file
(`memogarden-missy-viewer.md`, "URL LIVE 12-09 late" + "UX FIX DEPLOYED
12-09 late"): the URL **did go live** the same night (edge verified, "the
operator's first real login done (they clicked into chats from the URL)"),
and the still-open lookover is the **`f8c913e` captured-counts chips fix** —
"Operator lookover pending: hard-refresh missy (SW re-installs via build
stamp) → chips should appear on the 54 live chats." So: docs' "URL slice
pending lookover" wording is stale relative to the memory record; the live
pending item is the chips lookover (and, carried in both the memory file and
`incidents/2026-12-09-missy-deploy.md:69-73`, v1.1 candidates: desktop
two-pane, per-log last-message preview, origin-tracing view). Marking the
AGENTS.md/repositories.md wording for refresh is a trivial cleanup the
migration session can fold in. ASSUMPTION (docs-vs-memory conflict resolved
in the memory file's favor — it is the session-of-record narrative; no
separate lookover-completion record was found).

Also carried from deploy, pre-existing API-side: `/mg` lexical search with
`limit ≥ 10` dropped the connection ("socket hang up", direct :8600 too) —
surfaced truthfully in missy's search UI
(`incidents/2026-12-09-missy-deploy.md:59-61`). Worth re-checking before the
migration drive; if still broken it will show on the platform surface too.

## 6. Migration-fit analysis (§13.1 for missy specifically)

§13.1 disposition row (client_platform_specification_v0_1.md:1101): missy →
"minimal-change lane: already read-only; re-point at the memogarden origin
when convenient (open question §15) | no protocol change required." §15
open question 7 (:1237-1239): "keep the dumb-pipe proxy until the /operator
cookie lane has baked (P5), or re-point immediately after Phase 1.
Recommendation: after P5 ratifies; missy is read-only and urgent for
nobody." The memory file's 12-17 migration-status note confirms missy is
now the LAST app on the old pattern (billy+tada flipped 12-16, tada retired
12-17, readly/artilab 301'd onto the platform).

**What the migration requires, per layer:**

1. **Data plane — almost nothing.** Seven of nine upstream calls are `/mg`
   verbs, and `mg` is a served-reserved top-level path on the platform
   (`memogarden-api/api/middleware/platform.py:44-47`); artilab's webapp
   already proves `POST /mg` rides the BFF cookie lane
   (`memogarden-artilab/packages/web/src/lib/api.ts:1-8`: platform client =
   `POST /mg` + `/auth/session`, JWT lane retired). No SERVED_API_PREFIXES
   lane is needed for the core reading experience — missy is a purer /mg
   citizen than artilab.
2. **The one REST dependency — `GET /api/v1/items/<uuid>`** (Details
   hideaway inspector, missy.ts:180-182). `/api` is in RESERVED_DEFENSIVE
   (platform.py:59) → router 404 on the platform surface; only
   `SERVED_API_PREFIXES` = artifacts/documents/chains/enrollments
   (platform.py:91-96) plus the providers-push exact shape (:103) pass.
   Options, in the pattern vocabulary the operators have already used:
   - (a) **Degrade initially** — artilab precedent: ship webapp mode with
     the inspector degraded, decide the lane after (`incidents/
     2026-12-14-artilab-webapp-cutover.md` TL;DR: seven families degraded
     pending the option-A ruling). Cheapest first slice.
   - (b) **SERVED_API_PREFIXES prefix `/api/v1/items`** — broad: the
     operator blueprint also mounts `GET /items/search` (operator.py:1570),
     which a prefix would admit too; if only the single endpoint is wanted,
     the K2 exact-shape pattern (platform.py:98-103) is the
     decision-of-record mechanism for single-endpoint subsets. Note the
     auth layer needs zero changes either way — `api/v1/__init__.py`
     routes platform-surface requests through `_authenticate_web_session`,
     and Phase 2 widened `_authenticate_jwt()` to accept the BFF cookie on
     the platform surface (`notes/artilab-webapp-pilot-slice-api-lane.md:18-20`).
   - (c) Long-term: `/mg` verb extension absorbing items-inspection
     (memogarden-api#110), which would retire the lane entirely.
   Operator call needed (see open questions).
3. **`/api/v1/triage` dead lane** — drop `listLogsViaTriage` (missy.ts:94-99)
   in the webapp build or entirely; nothing calls it.
4. **Auth swap** — port artilab's webapp-mode client: `/auth/session`
   BFF endpoints already exist (`POST`/`GET`/`DELETE` at
   `memogarden-api/api/middleware/web_session.py:346,397,429`, blueprint
   registered `api/main.py:472-474`); replace api.ts's localStorage-JWT
   layer with cookie + `X-MG-CSRF` double-submit including the csrf
   stale-token retry dance (artilab api.ts:160-161, 221-235); retire
   `Login.tsx` + `packages/web/src/lib/session.ts` Access machinery +
   `session.ts:72-73`/`sw.js:61` baked kid; session-dead detection switches
   from `/health`-redirect probing to explicit 401/`403 csrf_failed`
   classification (artilab api.ts:102-110).
5. **SW + paths rework for `/apps/missy/`** — spec §11
   (:1000-1004): SW served at `/apps/missy/sw.js` with
   `Service-Worker-Allowed: /apps/missy/`; scope, `start_url`, and all
   root-relative routes (`paths.ts:11-20`: `/log/<uuid>`, `/message/<uuid>`,
   `/search`) need base-path awareness (artilab's `paths.ts` is the
   ported reference). The Access-specific SW lanes (synthetic login
   redirect, `/cdn-cgi/` poison guards) retire; PASS_PREFIX `/api/`
   + `/health`/`/precache-manifest.json` pass-through logic carries. The
   platform's static handler must provide SPA fallback for
   `/apps/missy/log/<uuid>` deep links — artilab demonstrates the shape
   works; confirm for missy's two-level paths during the build slice.
6. **Packaging + install** — write `memogarden.app.yaml` (slug `missy`,
   `modes: [webapp]`, `capabilities: [mg_api]`, `store: false` — missy has
   no app-local state beyond sessionStorage caches, nothing to drain,
   §13.2 "state that was always Core-side does not migrate"); port
   artilab's `scripts/package-app.mjs`; install to
   `~/.local/share/memogarden/apps/missy/` (artilab manifest reference:
   `~/.local/share/memogarden/apps/artilab/memogarden.app.yaml`); build in
   an awt worktree, never the primary checkout's gitignored dist.
7. **Tunnel + host** — readly/artilab sequence: host allowlist in
   `~/.config/memogarden/config.toml` + `memogarden.service` restart;
   re-point ingress `7431 → 7400` (keep `missy.ngjunsiang.me` as alias, or
   go straight to `mg.ngjunsiang.me/apps/missy/` + add missy to the
   `mg-host-consolidation-redirect` worker — operator choice, see below);
   §13.1 gate: operator-verified replacement live BEFORE Access teardown
   (:1113-1118).
8. **Retirement** — `systemctl --user disable --now missy.service` (port
   7431 freed; ports 7427-7431 retire as apps migrate, spec §13.1 normative
   :1104-1109); delete `~/.local/bin/missy` wrapper; delete the 3 missy
   Access apps (account apps 4 → 1 = operator only; teardown token lane
   `~/.config/memogarden/agents.d/cf-teardown.env` per the billy
   incident:71-78); remove the missy ingress line from
   `~/.cloudflared/config.yml`; update sysinfo (SECURITY-INVENTORY missy
   paragraph, systemd/user row, incident file) + root AGENTS.md item 16 +
   docs/repositories.md. Installed old PWA must be removed and the new one
   installed from `/apps/missy/` (billy precedent — start_url/scope change
   forces reinstall).

**Effort shape:** this is the cheapest migration of the family — no write
lane, no flip, no store, no drain (§13.1 "no protocol change required");
the real work is the client auth/SW/paths rework (a focused port of artilab's
webapp-mode diff) plus the items-inspector lane decision.

## 7. Open questions for the operator

1. **Timing vs §15 #7** — the spec recommends after P5 (BFF session
   30d/90d) ratifies ("missy is read-only and urgent for nobody");
   P5's bake criterion is ~1-2 months of baked use, and the platform
   surface has been live since 12-13/12-14 with billy since 12-16 — the
   window matures mid-Jan to mid-Feb. Migrate now (missy is the last
   old-pattern app; finishing it retires Access for user-facing apps
   entirely and unblocks the 12-17 tunnel simplification) or honor the
   recommendation and wait for P5?
2. **Items inspector lane** — degrade Details hideaway first (artilab
   precedent), admit `/api/v1/items` as a prefix (collateral: also admits
   `/items/search`), exact-shape admission, or wait for a /mg verb
   extension (#110)? Recommend degrade-first + decide with live use.
3. **Hostname** — keep `missy.ngjunsiang.me` as a re-pointed ingress alias
   (readly/artilab path, later 301'd by the consolidation worker) or cut
   over straight to `mg.ngjunsiang.me/apps/missy/` and 301 missy
   immediately? Old deep links exist in the wild (chat messages link to
   missy as the canonical viewer — that is its whole purpose), so the
   consolidation redirect is load-bearing either way.
4. **Chips lookover + stale wording** — close the `f8c913e` chips lookover
   and refresh the stale "URL slice pending lookover" lines (AGENTS.md:38,
   repositories.md:245, predecessor_notes:97, sysinfo README row) during
   the migration slice?
5. **Search limit bug** — re-verify the `/mg` search `limit ≥ 10`
   connection-drop before the migration drive; if it reproduces on the
   platform surface it is an api-side blocker for missy's search view
   parity, not a missy fix.
