# Readly webapp-mode pilot — pre-implementation survey (2026-12-13, Explore agent)

Facts of record for the pilot. Line refs verified on the f2335a0-era api main + readly main 9ef921f.

## Readly architecture (packages/server + packages/web)

- **Frontend never calls /mg.** `packages/web/src/lib/api.ts` targets readly's own :7428 JSON API (root-relative): /api/feeds, /api/entries, /api/entries/<uuid>, /api/read, /api/unread, /api/search?q=, /api/sync (GET pull + POST force). /mg is called SERVER-side only: `packages/server/src/memo.ts` MemoClient POSTs ${MEMOGARDEN_URL:-8600}/mg with X-API-Key (ops query/search).
- **Server routes** (`packages/server/src/serve.ts`): /health, /api/feeds, /api/entries, /api/entries/<uuid>, POST /api/read|unread, GET /api/search, GET+POST /api/sync, then SPA static host w/ index.html fallback for extension-less paths; /api/* 503 'booting' until first sync.
- **Read state is TWO stores**: server-authoritative `~/.local/share/readly/state.json` (`packages/server/src/state.ts`, {version:1, entries:{"<xml_url>\n<entry_id>": {read, at}}}) + browser replica `packages/web/src/lib/offline-db.ts` (IndexedDB `readly-offline` v1: stores feeds[key xml_url], entries[key entry uuid], meta[lastSyncAt], outbox[seq autoIncrement, opId index, kind read|unread]; memory fallback). Cross-device sync TODAY = server state.json via /api/sync readChanges. **Webapp mode: browser IDB becomes authoritative → per-device read state until a Core schema home exists (spec §13.2 anticipated; cross-device sync regression accepted-by-spec, flag to operator).**
- **SW** (`packages/web/public/sw.js`, registered root '/sw.js' scope / in main.tsx:44-48): VERSION v3, caches readly-shell-v3/readly-runtime-v3, SHELL_URL='/', PASS_EXACT {'/health','/precache-manifest.json'}, PASS_PREFIX ['/api/','/cdn-cgi/'], cacheFirst /assets/ /icons/ /manifest.webmanifest, FALLBACK_SHELL root set. **CF Access recovery baked in: ACCESS_LOGIN hardcoded sw.js:60 (readly.ngjunsiang.me kid=43866c67…) + session.ts:37-38 ACCESS_LOGIN_URL; authSessionDead() probes fetch('/health',{redirect:'manual'})**; offline.ts Layers 2-5 (replica / IDB outbox under 'readly-outbox' Web Lock / pull coordination / auth-expired pause w/ 5s throttled /health re-probes). Durable SW invariants documented in sw.js header comment (pass-through never cached; install precache allSettled; non-OK never wins nav race; login-page poison guard; only GET cache.put; build-hash stamp; bump VERSION on strategy change).
- **Vite** (`packages/web/vite.config.ts`): NO base setting (default /); custom precache-plugin.ts emits ROOT-RELATIVE precache-manifest.json URLs + stamps sw.js build hash. dist/index.html hardcodes absolute /assets/* /manifest.webmanifest /icons/*.
- **PWA manifest**: start_url "/" scope "/" id "/" — must re-anchor.
- **Backend secrets** (die with :7428): MEMOGARDEN_API_KEY in ~/.local/share/memogarden/agents/readly/env (0600 Tier-1), MEMOGARDEN_URL. Deployment = the git checkout itself (~/.local/bin/readly wrapper → packages/server/dist; static from packages/web/dist; state dir ~/.local/share/readly/).

## Platform contract (api main 7574540)

- **/apps/<slug>/ hosting** (api/apps.py): manifest memogarden.app.yaml at app-dir root REQUIRES slug(==dirname, ^[a-z][a-z0-9]*(-[a-z0-9]+)*$, SLUG_RESERVED_NAMES block), name, version, modes (⊆{webapp,electron}), grants.request{grants:[],capabilities:[]}, entry.webapp (inside app_dir, must exist); store optional default True. apps_dir: MEMOGARDEN_APPS_DIR env > TOML [platform] apps_dir > <data_dir>/apps (prod default ~/.local/share/memogarden/apps — NOT YET EXISTING). Serving: /apps/<slug> 308 → /apps/<slug>/ → index.html; <path:filename> send_from_directory; NO SPA fallback; **Service-Worker-Allowed: /apps/<slug>/ on sw.js; Cache-Control no-cache on html+sw.js**; static hosting UNAUTHENTICATED (public); hello example manifest = api/examples/hello/memogarden.app.yaml (slug hello, modes [webapp], caps [mg_api,sse], store false, entry dist/).
- **BFF auth**: POST /auth/session {username,password} (JSON or form; Origin same-origin checked) → 200 {message,user,csrf_token} + Set-Cookie mg_app_session (HttpOnly, Lax, Secure-on-TLS, 30d, host-only) + mg_app_csrf (HttpOnly=FALSE JS-readable, 90d). GET /auth/session (introspect) = {"user":{...},"csrf_token"} — 401 codes missing_auth/session_expired/invalid_session. **POST /mg cookie lane CONFIRMED (decorators.py:164-247): cookie + platform surface → validates, enforces CSRF on POST/PUT/PATCH/DELETE (X-MG-CSRF header == mg_app_csrf cookie, plus same-origin Origin check), g.grants=None operator sovereignty.** Rolling renewal <15d re-mints preserving anchor+csrf (after_request hook). /mg/drain stays app-key-only.
- **No base-path helper exists** — app derives /apps/readly/ from location.pathname or build-time constant.

## Cutover topology (sysinfo)

- readly.ngjunsiang.me → 127.0.0.1:7428 ingress on tada tunnel (ed2e1782) + CF Access gate; readly.service (ExecStart ~/.local/bin/readly serve --port 7428, EnvironmentFile agents/readly/env). **Same-hostname re-point (→ :7400) preserves the origin → IndexedDB replica/outbox/read state carry over; old root-scoped SW (scope /) intercepts /apps/readly/* too → MUST unregister on first load of the new build.**
- memogarden.service MEMOGARDEN_BINDS=127.0.0.1:8600,127.0.0.1:7400; live config.toml has only [security] (platform_hostnames empty, port 7400 default).

## Gotchas ranked

1. Origin-rooted assets (no vite base) → 404 "unreserved top-level path" on the platform router (assets/ is NOT reserved; only _assets is). Fix: base '/apps/readly/' + precache plugin URL adaptation.
2. SW constants all root-anchored (SHELL_URL, PASS_*, cacheFirst prefixes, FALLBACK_SHELL, registration, precache manifest). Access probes = dead weight w/ wrong targets (/health probe; hardcoded kid).
3. Frontend API surface doesn't exist on the platform — /api and /settings are DEFENSIVELY RESERVED (404 by design). Frontend must speak POST /mg directly (query/search verbs); sync cursor + boot-gating logic moves client-side (offline.ts already holds replica+outbox architecture — the pull loop moves in).
4. CSRF wiring new: every unsafe fetch needs X-MG-CSRF (from mg_app_csrf cookie or GET /auth/session); 403 csrf_failed otherwise. Login view is NEW (Access did that job; 401/session_expired → login form → POST /auth/session).
5. PWA identity: start_url/scope/id re-anchor or install behavior breaks. Old-root-SW unregister migration on same-origin cutover.
6. authSessionDead() semantics change: probe GET /auth/session (401 = session dead → login; network TypeError = outage → keep offline pause). Current /health probe target won't exist.
7. No SPA fallback on /apps hosting — fine for readly (single index.html, no client routes).
8. Read-state migration: pre-cutover open of old readly → replica current → cutover (IDB carries). Server state.json retired with :7428; agent key deleted at retirement.
