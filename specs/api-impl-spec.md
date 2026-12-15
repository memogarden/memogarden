# Implementer spec — api half: K1 (IdP-mode login keystone) + K2 (mg.ngjunsiang.me public API subset) + K3 api-side lane

Repo: `~/memogarden/memogarden-api` (Python 3.13 / Flask / raw SQLite; Poetry
via `run_tests.sh`). Slice context: IdP keystone + remote phone, retreat
deadline 17 Dec (today is 2026-12-15). Your half covers three phases of the
slice spec — K1, K2, and the api-side sub-part of K3. The IdP half (RFC 8628
device flow) and the Android half are OTHER executors' specs; the phone
re-pair dance is operator+parent territory (see FENCES). Read this spec
top to bottom before touching anything; it is self-contained — everything
cites committed artifacts or files verified to exist on 2026-12-15.

Deadline structure (from the slice spec, operator ruling 2026-12-15): K1 and
K2 are the deadline gate; K3 is best-effort. K2 is fully unblocked; K1's
callback wiring is gated on the CHECKPOINT below. Recommended order:
checkpoint investigation → K2 → K1 (per checkpoint outcome) → K3 lane.

## READ FIRST

1. `/home/kureshii/memogarden/notes/idp-keystone-remote-phone-spec.md` — the
   slice spec (primary source; K1/K2/K3 definitions, fences, deliverables).
2. `/home/kureshii/memogarden/plan/client_platform_specification_v0_1.md`
   — §10 (identity modes, §10.1; enrollment, §10.2–§10.5) and §11 (path map,
   host allowlist §11.3, cookies §11.4). §10–§11 are the design K1/K2 build
   against.
3. `/home/kureshii/memogarden/plan/identity_provider_specification_v0_1.md`
   — §7 (OIDC surface + token claims), §8 (device flow — context for the K3
   lane's token shape), §9.2 (redirect URI security anchor).
4. `~/memogarden/docs/agents.md` — the operating handbook: three credential
   lanes (§2: never print/copy key material; agents authenticate with API
   keys, never operator JWTs), verification (§3), citizenship rules (§5:
   verify-then-write, commit per repo).
5. Coordination note, RESOLVED at spec-authoring time: api issue #111 (the
   `filters._type` fact-query fix) has ALREADY landed — api main HEAD
   `762c8c5` IS that fix. Still re-verify at start (`git log --oneline -3`
   + `gh issue view 111 -R memogarden/memogarden-api`) and do not build on
   a divergent base.
6. Key code (all paths verified to exist at api main `762c8c5`):
   - `api/config.py` — `identity_mode` is ALREADY consumed and validated
     (lines ~155–172: values `{"none", "accounts.memogarden.net"}`, env
     override `MEMOGARDEN_IDENTITY_MODE`, fail-fast at settings load);
     `platform_hostnames` (line ~178); `platform_port` (7400). NOTE:
     `identity_client_id` is NOT yet read by any code — reading it is
     yours to add.
   - `api/middleware/platform.py` — platform-surface guard:
     `RESERVED_TOP_LEVEL` (includes `auth` and `mg`), `SERVED_API_PREFIXES`
     (line 63, currently `("/api/v1/artifacts", "/api/v1/documents",
     "/api/v1/chains")` — the BFF-cookie session subsets), Host allowlist
     (`hostname_allowed`), reserved-path router (404 fail-closed),
     `/-/health` instance advertisement.
   - `api/middleware/web_session.py` — the BFF session: `SESSION_COOKIE =
     "mg_app_session"`, `mint_session(user)`, `set_session_cookies`,
     `POST /auth/session` password login (line 346), `GET /auth/session`
     introspect, `DELETE /auth/session` logout, `enforce_session_csrf`.
     K1 must mint the SAME cookie shape.
   - `api/middleware/decorators.py` — auth lanes:
     `_authenticate_request` (JWT or API key), `_authenticate_jwt`,
     `_authenticate_web_session`. The K3 lane slots in here.
   - `api/middleware/token.py` — local JWT lane (PyJWT, `import jwt`).
   - `api/middleware/capabilities.py` — `KNOWN_CAPABILITIES` already
     includes `mg_api`/`sse`/`app_drain` (client-app) and
     `provider_push`/`artifact_write` (provider); `CAPABILITY_ROUTES` maps
     capabilities to endpoint names.
   - `api/v1/providers.py` — `POST /providers/<name>/push`
     (`push_events`, line 219): auth = any authenticated principal
     (operator JWT or unrestricted API key) or a restricted key carrying
     `provider_push`; processes synchronously, at-least-once delivery.
   - `api/v1/enrollments.py` — blueprint `enrollments_bp`, url_prefix
     `/api/v1/enrollments`: intake `POST ""` (public by design,
     rate-limited, TTL-bounded), `GET /<id>` status (public),
     `POST /<id>/claim` (claim-token single-show, public),
     `GET ""` + `POST /<id>/approve` + `POST /<id>/reject`
     (`_authenticate_jwt()` gated).
   - `api/platform_enrollments.py` — the client-app twin at
     `/auth/enrollments` (already served on the platform surface).
   - `gunicorn.conf.py` — `MEMOGARDEN_BINDS` (comma-separated bind list;
     `MEMOGARDEN_BIND` single-address fallback). Comment at lines 28–35:
     CLI `--bind` REPLACES the conf-file bind (2026-12-13 deploy incident:
     a CLI `-b` silently dropped a production bind). Never use CLI
     `--bind`; never edit the systemd unit.

## ENVIRONMENT

- Repo `/home/kureshii/memogarden/memogarden-api`, branch `main`, HEAD
  `762c8c5` at spec-authoring time (includes the #111 fix). Clean except
  two untracked files `.python-version` and `start-dev.sh` — these are
  FOREIGN: never add, commit, or remove them.
- Test baseline: 1379 tests green via `./memogarden-api/run_tests.sh`
  (parent-verified 2026-12-15). Run it at start; record the actual number
  as YOUR before-count (it may have moved).
- Deploy = FF-merge to `main` + `git push` + `systemctl --user restart
  memogarden` (user unit; gunicorn runs from the primary checkout). Never
  edit the unit; never CLI `--bind`.
- LIVE instance config: `/home/kureshii/.config/memogarden/config.toml`
  (custody lane, 0600 — NEVER commit it). `[platform]` section as staged:
  - `hostnames = ["readly.ngjunsiang.me", "artilab.ngjunsiang.me",
    "mg.ngjunsiang.me"]`
  - `identity_client_id = "cli_rEo4zcVMD5TCH6MJ"` (pre-staged)
  - `identity_mode` deliberately UNSET (defaults to `"none"`) — it flips
    ONLY with the K1 deploy. Setting it early would activate an
    unimplemented mode at restart.
- IdP production `accounts.memogarden.net`: Phase 1 OIDC complete. The
  registered client `cli_rEo4zcVMD5TCH6MJ` is PUBLIC + PKCE S256, NO
  secret (IdP is public-clients-only per IdP spec §7.2 — the id alone
  suffices; no secret custody needed; client ids are public in OIDC and
  safe to commit). Redirect allowlist is EXACTLY:
  `https://ngjunsiang.me/auth/callback` and
  `https://mg.ngjunsiang.me/auth/callback`. The IdP pins redirect_uri
  byte-for-byte on both `/authorize` and `/token`; any other redirect_uri
  is rejected.
- IdP discovery + keys: `GET
  https://accounts.memogarden.net/.well-known/openid-configuration` and
  `GET https://accounts.memogarden.net/.well-known/jwks.json`
  (`Cache-Control: public, max-age=300`; ES256; dual-slot keys during
  rotation; issuer `https://accounts.memogarden.net`).
- `mg.ngjunsiang.me` is LIVE via tunnel → `127.0.0.1:7400` (ingress + DNS
  done; health 200, `/mg` 401 unauthenticated). All K2 ops steps (tunnel
  config, DNS route, cloudflared restart) are DONE — K2 is CODE ONLY.
- IdP repo (read-only for you): `~/memogarden/memogarden-idp`, branch
  `main`, HEAD `8941e87` at spec-authoring time (clean). You READ its
  token-minting code for the K3 lane (see K3 WORK); its device-flow
  build is the IdP half executor's spec, not yours.
- Android (`~/memogarden/memogarden-android` main `57d8c83`) is a LATER
  phase owned by the parent — NOT in this spec.
- Legacy production surface: gunicorn binds ride `MEMOGARDEN_BINDS` in the
  unit's Environment (legacy `:8600` + platform `:7400`); the LAN bind
  `192.168.1.49:8600` must survive every deploy.

## WORK

Do the checkpoint investigation first (Phase 0), then K2 (unblocked,
deadline-critical), then K1, then the K3 lane. Work in a registered awt
worktree (see SHELL DISCIPLINE + AWT); commit per phase, suites green
before every merge, FF-merge with a head re-check, push everything.

### Phase 0 — CHECKPOINT investigation (before any K1 callback code)

Resolve the seam described in CHECKPOINT below: compare client-platform
§10–§11 (redirect_uri = instance canonical remote origin + `/auth/callback`,
host allowlist §11.3, cookie Domain rule §11.4) against the live
`[platform] hostnames` and the IdP client's exactly-two registered redirect
URIs. Concretely check: which allowlisted redirect_uri can actually
complete on a routed, allowlisted hostname; which hostnames the
`mg_app_session` cookie would authenticate (host-only per §11.4 unless the
custom-domain `Domain=` sharing applies); whether the per-subdomain webapp
flow (readly at `readly.ngjunsiang.me`, artilab at `artilab.ngjunsiang.me`)
can obtain a working session through EITHER allowlisted URI without
mutating the IdP client registration or routing a new hostname. If (and
only if) you find a reconcilable flow, record it as a decision-of-record
and wire K1 to it. If not, STOP K1-callback work and report the mismatch +
your recommendation (see CHECKPOINT for the shape of that report).
Checkpoint-independent K1 work (config consumption, discovery fetch, JWKS
validation helpers, fixture-tested callback validation logic with the
redirect_uri as a config value) MAY proceed in parallel.

### Phase K2 — `mg.ngjunsiang.me` public API subset (code only)

Goal: the phone's API subset is reachable on the platform surface at
`https://mg.ngjunsiang.me` while the legacy `:8600` surface stays
byte-identical and nothing else on `/api/v1` is served publicly
(fail-closed on the rest). This extends the operator ruling 2026-12-14
(artilab webapp-mode decision memo, annotated at `SERVED_API_PREFIXES` in
`api/middleware/platform.py`: "the platform surface MAY serve /api/v1
subsets") to key-gated/public-by-design subsets.

1. Extend the platform reserved-path router so the platform surface passes
   through EXACTLY:
   - `/api/v1/providers/<name>/push` (the push endpoint; key-gated —
     RFC-018 provider keys, the `provider_push` capability; same handlers
     as the legacy surface via the `api_v1.providers.push_events`
     endpoint);
   - `/api/v1/enrollments` + its family (`GET /api/v1/enrollments/<id>`,
     `POST /api/v1/enrollments/<id>/claim` public-by-design;
     `GET /api/v1/enrollments`, `POST .../approve`,
     `POST .../reject` JWT-gated) — fresh pairings from anywhere;
     the registry has no delete/rename (clear-then-repair stays the
     maintenance dance — operator territory, not yours).
   Prefer the NARROWEST pass-through mechanism: `SERVED_API_PREFIXES` is
   prefix-based, so a bare `"/api/v1/providers"` prefix would also pass
   `/providers/run`, `/files`, etc. If the existing mechanism cannot
   express "push only", implement an exact-path(+method) allowlist or
   predicate rather than widening to the whole providers blueprint, and
   record the mechanism as a decision-of-record.
2. Auth lanes must match legacy semantics exactly: push accepts any
   authenticated principal or a restricted key carrying `provider_push`
   (the endpoint's existing auth — do not fork handler code); enrollment
   intake stays unauthenticated-by-design (rate-limited, TTL-bounded);
   approve/reject/list stay `_authenticate_jwt()`-gated. Note the
   artifacts/documents/chains subsets ride the BFF cookie session lane
   with CSRF on unsafe methods; the phone subset is key/public lanes —
   record how `enforce_session_csrf` does (not) apply here.
3. `/mg` is already served (RFC-005) — verify, change nothing.
4. Fail-closed check: any OTHER `/api/v1/...` path through the platform
   surface must 404 exactly as today, authenticated or not.
5. Tests: platform-surface routing (Host `mg.ngjunsiang.me` → pass; Host
   not on the allowlist → 403 InvalidHost; non-allowed `/api/v1` path →
   404; push auth semantics 401/403; enrollment intake happy path +
   rate-limit; legacy lane regressions green — the full matrix must stay
   green, proving `:8600` is byte-identical in behavior).
6. Deploy + live verify (transcript for the report):
   - `curl -s -o /dev/null -w "%{http_code}"
     https://mg.ngjunsiang.me/-/health` → expect `200`.
   - `curl -s -o /dev/null -w "%{http_code}" -X POST
     https://mg.ngjunsiang.me/api/v1/enrollments -H "Content-Type:
     application/json" -d '{}'` → expect a validation/4xx response from
     the intake handler (NOT 404) — proving pass-through.
   - `curl -s -o /dev/null -w "%{http_code}"
     https://mg.ngjunsiang.me/api/v1/facts` → expect `404` (fail-closed).
   - `curl -s -o /dev/null -w "%{http_code}" -X POST
     https://mg.ngjunsiang.me/api/v1/providers/x/push -d '{}'` → expect
     401/400 (auth/validation, NOT 404).
   Do NOT exercise authenticated push with the phone's live key (its
   re-pair is operator+parent territory); a throwaway test provider
   minted through a NORMAL enrollment intake is acceptable if needed, and
   must be cleaned up through the API (never direct DB).

### Phase K1 — IdP-mode login keystone (callback wiring gated on Phase 0)

Goal: with `identity_mode = "accounts.memogarden.net"`, platform login
redirects to the IdP `/authorize` (authorization-code + PKCE S256 +
state), and the OIDC callback validates and mints the SAME `mg_app_session`
cookie the password lane mints — apps need zero changes.

1. Config: consume `[platform] identity_client_id` (currently unread).
   `identity_mode` is already validated in `api/config.py`. If Phase 0
   resolved to a specific redirect_uri, add its config key (executor
   names it per house style); if blocked, leave redirect wiring
   parameterized and skip to K2/K3.
2. Login entry: in IdP mode the platform login becomes a 302 to
   `https://accounts.memogarden.net/authorize` with `response_type=code`,
   `client_id=cli_rEo4zcVMD5TCH6MJ`, `redirect_uri=<per Phase 0>`,
   `code_challenge_method=S256`, `code_challenge`, `state` (REQUIRED for
   browser clients per IdP spec §7.1), optional `nonce`. Resolve endpoints
   from `/.well-known/openid-configuration` (cache it; do not hardcode
   beyond the issuer). Store the PKCE verifier + state server-side
   one-time, short-TTL (mechanism: executor's provisional choice —
   record it).
3. Callback (`GET /auth/callback` — the `/auth` prefix is already in
   `RESERVED_TOP_LEVEL`, so the platform router passes it through):
   validate `state` (one-time), exchange the code at the IdP `/token`
   with the exact registered `redirect_uri` + `code_verifier`, check
   `iss` (RFC 9207 — the token response carries `iss`; it must equal
   `https://accounts.memogarden.net`), validate the ID token (ES256 via
   `/.well-known/jwks.json`, `aud` == `cli_rEo4zcVMD5TCH6MJ`, `exp`),
   then map the IdP subject to the Core operator user and call
   `web_session.mint_session(user)` + `set_session_cookies` — the SAME
   cookie the password lane mints — and 302 to the app entry.
4. Subject→operator mapping (decision-of-record,
   `provisional(2026-12-15)`): single-operator instance — the IdP's
   first-party user IS the operator. Implement the simplest correct rule
   (e.g. resolve the local operator/admin user and bind/compare
   `idp_sub` per client-platform §10.1) and record exactly what you did
   and when it must be revisited (any second IdP user / multi-operator).
5. Break-glass (from the slice spec, `provisional(2026-12-15)`): the
   password lane STAYS fully functional as fallback — the operator is
   away 17 Dec+ and lockout = retreat ruined. Do not disable, hide behind
   a flag default-off, or de-scope `POST /auth/session`; both lanes
   coexist while `identity_mode` is set.
6. Tests: fixture-tested callback validation (mock IdP: jwks fixture,
   token endpoint stub — PyJWT supports ES256/JWKS; keep the dependency
   footprint minimal per house style), state one-time consumption,
   cross-user `aud`/`iss` rejection, session-mint equivalence with the
   password lane, break-glass lane still green, `identity_mode="none"`
   behavior byte-identical (default mode untouched).
7. Deploy + live verify only if Phase 0 resolved the seam AND the IdP
   callback URI is genuinely reachable (per the checkpoint). Then:
   flip `identity_mode = "accounts.memogarden.net"` in
   `/home/kureshii/.config/memogarden/config.toml` WITH the deploy,
   restart, and transcript: browser login through
   `accounts.memogarden.net` lands back in a webapp with a working
   session; password lane still logs in (break-glass check);
   `identity_mode` unset behavior restored if you roll back. If blocked:
   land the code behind the unset flag (inert at runtime), do NOT flip
   the config, and say so in the report.

### Phase K3-lane — IdP-token auth lane (best-effort; independent)

Goal: the api accepts IdP access tokens as an operator-grade auth lane —
a new lane in the auth middleware alongside JWT / X-API-Key / session.

1. READ the IdP's actual token-minting code and align to reality
   (mandated): `~/memogarden/memogarden-idp/src/db/oidc.ts`,
   `mintTokenPair` (lines ~206–259 at HEAD `8941e87`): access tokens are
   ES256 JWTs `typ: at+jwt` with `iss` = `env.ISSUER`
   (`https://accounts.memogarden.net`, see `wrangler.jsonc` vars),
   `sub` = `acc_<uuid>`, `username`, `aud` = the MINTING client's id
   (a string — the client_id of whichever client ran the flow), `exp`
   (15 min), `iat`, `jti`, `client_id`, `scope`, plus `device_id` on
   device-flow tokens. Consequence: `aud` is NOT a fixed platform value
   — web-flow tokens for `cli_rEo4zcVMD5TCH6MJ` carry
   `aud = "cli_rEo4zcVMD5TCH6MJ"`; device-flow tokens (the IdP half of
   this slice) carry the device client's id. Configure the lane's
   accepted-`aud` set (start with `cli_rEo4zcVMD5TCH6MJ`; extend for the
   device client once the IdP half names it — coordinate via the slice
   report), re-verify the minting code at implementation time (the IdP
   half may have landed by then), and record the allowlist as a
   decision-of-record.
2. Validation: ES256 signatures via the IdP JWKS
   (`/.well-known/jwks.json`, `max-age=300` cache, kid selection across
   the dual-slot rotation), `iss` strict-equal
   `https://accounts.memogarden.net`, `exp`, `typ at+jwt`.
3. Subject→operator mapping: same single-operator rule as K1 (the IdP
   first-party user IS the operator) — `provisional(2026-12-15)`,
   record as decision-of-record. The mapped principal gets
   operator-grade capabilities (same as the JWT lane) — never a wider
   grant than the operator lane itself holds.
4. Lane placement: `api/middleware/decorators.py` — extend the Bearer
   resolution so a presented token that fails local-JWT validation but
   validates as an IdP token (discriminate on `iss`) authenticates as
   the operator lane. Local JWTs must remain first; a token that is
   neither must 401 with unchanged error shapes. Record the
   discrimination order as a decision.
5. Tests: fixture-JWKS unit tests (valid token, wrong issuer, expired,
   wrong aud, local-JWT precedence, restricted-key lanes unaffected).
   Sequencing: the IdP device-flow half may not be deployed yet — unit
   tests against fixtures are sufficient to land; mark live E2E pending
   and complete it if the IdP half is live (transcript: obtain a token
   from the IdP, call an operator endpoint on the platform surface with
   it as Bearer → 200; tamper → 401).

## CHECKPOINT (K1 seam — STOP-and-report if unreconcilable)

Reconcile THREE facts before writing K1 callback code:

a. Client-platform spec §10–§11 SSO/hostname design: instance web client
   `redirect_uri` = instance canonical remote origin + `/auth/callback`
   (§10.4); Host allowlist §11.3; `mg_app_session` cookies host-only
   UNLESS a custom-domain instance shares one cookie via
   `Domain=<their-domain>` (§11.4, R6).
b. The live deployment: `[platform] hostnames =
   ["readly.ngjunsiang.me", "artilab.ngjunsiang.me",
   "mg.ngjunsiang.me"]` (verified in
   `/home/kureshii/.config/memogarden/config.toml`, 2026-12-15); the
   apex `ngjunsiang.me` is NOT routed (absent from the allowlist — its
   Host header fails closed with 403 InvalidHost; no tunnel ingress
   exists for it).
c. The IdP client `cli_rEo4zcVMD5TCH6MJ` allows EXACTLY
   `https://ngjunsiang.me/auth/callback` (apex — unrouted, so the
   callback cannot complete there) and
   `https://mg.ngjunsiang.me/auth/callback` (routed — but a session
   minted at that origin is host-only and does NOT authenticate
   `readly.ngjunsiang.me` or `artilab.ngjunsiang.me` webapps).

Tension: the per-subdomain webapp SSO flow (readly, artilab) needs either
redirect URIs not on the allowlist (e.g.
`https://readly.ngjunsiang.me/auth/callback`), or a shared-cookie apex
hostname that is not routed. The IdP rejects any other redirect_uri.

Rules: mutating the IdP client registration is NOT yours to do. If the
per-subdomain webapp flow needs URIs not on the allowlist, or needs a
hostname that is not routed, STOP K1-callback work and report the
mismatch + recommendation. K2 does not depend on this checkpoint —
proceed with K2 if blocked (K3-lane likewise).

If blocked, your report should state the mismatch (a/b/c above with
today's verified strings) and carry this candidate recommendation for
the operator to weigh: add
`https://readly.ngjunsiang.me/auth/callback` and
`https://artilab.ngjunsiang.me/auth/callback` to the client's
`redirect_uris` via the IdP's own `/clients/update` (step-up-gated,
operator act) — valid URIs under IdP spec §9.2 (host = `<sub.><domain>`
of the bound `ngjunsiang.me` verified-domain row) — keeping per-subdomain
host-only cookies, with cross-app SSO arriving silently from the IdP
session (IdP spec §6.3) on each app's own login redirect. Do NOT
implement anything against the IdP admin surface yourself.

## FENCES

- NO cutover steps: the tada flip and runbook are untouched; no
  `tada.service` changes.
- Password break-glass stays functional in BOTH identity modes
  (`provisional(2026-12-15)`; operator away 17 Dec+).
- NO DDL on the api's SQLite. (Device-flow D1 migrations are
  IdP-repo-scoped and belong to the IdP half — not yours.)
- Legacy `:8600` surface stays byte-identical; its full test matrix and
  the LAN bind `192.168.1.49:8600` must survive every deploy. Binds ride
  `MEMOGARDEN_BINDS` (gunicorn.conf.py) — never edit the systemd unit,
  never CLI `--bind`.
- The phone re-pair dance is OPERATOR+parent territory: do NOT revoke,
  rename, or pair anything; do NOT touch provider rows; do NOT do
  direct-DB maintenance (no sqlite writes against the live DB).
- Untracked `.python-version` and `start-dev.sh` in the api repo are
  foreign — never add, commit, or remove them.
- `/home/kureshii/.config/memogarden/config.toml` is the LIVE config:
  touch only the keys a phase requires (`identity_mode` flip rides the
  K1 deploy only), never commit it, keep 0600.
- Never print or copy key material into code, docs, logs, or replies
  (docs/agents.md §2). Client ids are public in OIDC —
  `cli_rEo4zcVMD5TCH6MJ` is safe to commit.
- Push everything; suites green before every merge; FF merges with a
  head re-check immediately before each; stop+report on foreign commits
  in your push range.

## SHELL DISCIPLINE + AWT

Ratified shell rules (from `~/.zcode/AGENTS.md` §"Shell discipline";
hooks are parent-session-scoped, so your shell may NOT be covered by the
bash-guard — these rules are the only guard, follow them exactly):

- Run kill/pkill in their OWN invocation — nothing after them in the
  same command. A mid-chain kill can silently void the entire remainder
  of the chain (exit 0, no output — reproduced 4×, 2026-11-30→12-04).
- Kill by explicit pid captured in a prior command. Scope `-f` patterns
  to unique identifiers (e.g. a scratch root path), never a module or
  binary name shared with live services — a broad `pkill -f` has killed
  a LIVE production daemon alongside a scratch one.
- Verify kills in a SEPARATE follow-up command using
  `ps -eo pid,cmd | grep "[p]attern"` — `pgrep -f` matches its own
  wrapper shell, so pgrep-based liveness checks lie.
- Recursive deletes (`rm -r*`, `git worktree remove`) use ABSOLUTE
  literal paths; never end a compound command inside a directory a
  later step deletes — `cd` out (or `git -C <abs>`) first; remove
  worktrees from outside the tree, after echoing `pwd`.
- No foreground `sleep` ≥25s; wait on conditions with bounded polling
  loops in background tasks.

awt — the four obligations (from the `awt` skill; full protocol
`~/sysinfo/PROTOCOLS.md` §"Agent worktrees"):

1. Register every worktree you create, immediately: `git -C
   ~/memogarden/memogarden-api worktree add <path> -b <branch>` then
   `awt register --path <path> --task "<task>" --agent zcode`. Branch
   naming follows the project's conventions (`feat/…`, `fix/…`); fall
   back to `agent/<session-slug>/<task-slug>` only if it has none.
2. Heartbeat long work: `awt heartbeat --path <path>` before ending any
   turn where you made progress, if the work may outlive the claim TTL.
3. Check for in-flight work BEFORE starting on the repo:
   `awt list --repo ~/memogarden/memogarden-api` — another agent may
   hold claims (the #111 subagent may still be registered).
4. Deregister when done, whatever its fate: `awt deregister --path
   <path> --unlock`, then `git worktree remove <path>` ONLY if you
   created it and it is no longer needed. NEVER delete or `rm -rf` a
   worktree you did not create — stale ones go through the sweep flow
   (`awt sweep` → `awt ui` → user-approved `awt remove`).

## REPORT FORMAT

End with a structured report containing, in order:

1. Phase status — each of K1 / K2 / K3-lane (and Phase 0): landed /
   blocked / not-started, one line why.
2. Commits — per repo: branch, each sha, one-line message, pushed yes/no.
3. Test counts — before / after (via `./memogarden-api/run_tests.sh`;
   record the numbers).
4. Live-verification transcript — one line per check:
   `command → expected → actual`. Include the K2 curl transcript and,
   if landed, the K1 webapp SSO and K3-lane token checks.
5. Decisions-of-record — each marked `provisional(2026-12-15)`: the
   Phase-0 seam resolution (or the STOP report itself), the SERVED
   subset mechanism + CSRF-lane ruling, the K1 subject→operator mapping,
   the K3 `aud` allowlist, the Bearer discrimination order, the break-
   glass retention, plus any others you made.
6. Fence status — each fence: held / violated (NEVER silent about a
   violation).
7. Open items — anything left for the operator or the parent (IdP client
   mutation, `identity_mode` flip pending checkpoint, live E2E pending
   IdP half, phone re-pair taps, …).
