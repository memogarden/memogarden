# Operator console — architecture recon for the platform migration (RFC-015 → client-platform spec §13.1)

**Date**: 2026-12-17 · **Task**: recon the RFC-015 Operator Console to prepare its migration onto the MemoGarden platform webapp pattern (§13.1: platform at 127.0.0.1:7400 / mg.ngjunsiang.me, platform BFF session replaces Cloudflare Access, old surface retires).
**Read-only recon; nothing on disk changed except this note.**

---

## 1. What it is and where it lives

The console is **not a separate service or repo** — it is Flask blueprints + templates INSIDE `memogarden-api`, served by the same gunicorn process as the entire API (this matches spec §13.1's inventory row: "console (operator) | inside memogarden-api :8600").

| Piece | Location | Registration |
|---|---|---|
| HTML page shells (`console_bp`) | `memogarden-api/api/middleware/console.py` (152 lines) | `api/main.py:461` |
| JSON backing reads (`operator_bp`) | `memogarden-api/api/v1/operator.py` (2024 lines) | `api/v1/__init__.py:62`, under `api_v1_bp` (`url_prefix="/api/v1"`, `api/v1/__init__.py:25`) |
| Reconciliation reads (`reconciliation_bp`) | `memogarden-api/api/v1/reconciliation.py` (462 lines) | `api/v1/__init__.py:104` |
| Run-history reads (RFC-015 §3.2) | `memogarden-api/api/v1/runs.py` | `api/v1/__init__.py:57` |
| Enrollment endpoints (RFC-018) | `memogarden-api/api/v1/enrollments.py` + platform twin `memogarden-api/api/platform_enrollments.py` (`/auth/enrollments`) | registered DIRECTLY, not under api_v1: `api/main.py:441,452` |
| Templates (14 files) | `memogarden-api/api/templates/console_*.html` + `login.html` + `base.html` | — |
| Login/auth pages | `memogarden-api/api/middleware/ui.py` (`auth_views_bp`), auth JSON in `api/middleware/api.py` (`auth_bp`) | `api/main.py:455,458` |

Design of record: `plan/rfc_015_operator_console_v1.md` (APPROVED 2026-11-18/19; §4 console, §8 same-day consolidation addendum: seven screens, legacy pages retired with 302s). Since then the surface grew (items 2026-11-22, reconciliation, enrollments RFC-018) — see §2.

## 2. Routes + features (file:line)

### Page routes — `api/middleware/console.py`

| Route | Handler | Screen |
|---|---|---|
| `/console` | `console_index` (:37) | 302 → `/console/triage` |
| `/console/triage` | `console_triage` (:64) | Triage review — default screen |
| `/console/items` | `console_items` (:93) | Item browse + keyword/semantic search (2026-11-22) |
| `/item/<uuid>` | `console_item` (:76) | Item inspector (unique per-item URL; `/console/item` query-string form redirects :86) |
| `/console/scopes` | `console_scopes` (:70) | Scopes & grants |
| `/console/identity` | `console_identity` (:106) | Keys & agents (full management since consolidation) |
| `/console/providers` | `console_providers` (:118) | Providers / accounts / run history |
| `/console/enrollments` | `console_enrollments` (:124) | **Enrollments tab** (RFC-018 §8: pending requests, approve/reject) |
| `/console/occurrences` | `console_occurrences` (:133) | Occurrence review |
| `/console/reconciliation` | `console_reconciliation` (:139) | Statement coverage + row-link state; deep link `?artifact=<uuid>` |
| `/console/audit` | `console_audit` (:149) | Action audit |
| `/console/settings` | `console_settings` (:112) | Operator profile + change-password |
| `/console/documents` | (:99) | **retired 2026-11-30** (operator ruling) — 302 → `/console/triage`; the docs surface lives on as a tab inside triage |
| `/api-keys`, `/api-keys/new`, `/agents/`, `/settings` | (:49–60) | consolidation 302s |

Nav (`console_base.html:41–57`): Triage review (badge) · Items · Scopes & grants · Keys & agents · Providers · Enrollments (badge) · Occurrences (badge) · Reconciliation · Audit; Settings link top-right (:32). That is 9 tabs + settings — grown past RFC-015's seven screens.

### The triage screen's internals ("triage cards", "docs tab", "member collapse")

`console_triage.html` (1367 lines) hosts three tabs (`:42–44`): **Calendars / Documents / Provenance** (the Facts/Entities/Chats tabs retired 2026-12-07, RFC-017 P2 item-5, `:37–40,146–150`).

- **Docs tab** = the Documents tab: "Artifact identification review" panel `#docsPanel` (`:73–103`) — the former standalone `/console/documents` page folded in (operator ruling 2026-11-30, `console.py:99–103`).
- **Member collapse** = calendar family cards render member rows past 5 behind a toggle: `MEMBER_PREVIEW_N = 5`, `toggleMembers()` (`:283–288`).
- **Triage cards** = provenance cards with select-many checkboxes (`:171–173`), family grouping with "→ with parent", and **recommendation badges** from the triage-model batch: `~/memogarden/triage-model` precomputes per-item recommendations into a JSON sidecar the API reads via `MEMOGARDEN_TRIAGE_RECS` (env override), cached with mtime invalidation (`operator.py:47–62`), plus `GET /triage/eval` scoring (`operator.py:1257`). Absence = escalate; sidecar is operator-owned, never a store of record (`operator.py:44–48`).
- Scope edits cascade: chain-granular re-scope (one decision per chain; `fetchChain()` → `GET /api/v1/chains/<uuid>`, `console_base.html:218–236`; `cascade_members` on calendar decisions, `console_triage.html:327–337`).

### JSON routes — all under `/api/v1`, JWT-gated by the blueprint before_request

`api/v1/__init__.py:27–44` authenticates EVERY `/api/v1/*` request via the shared `_authenticate_request`.

`operator_bp` (all JWT-only operator reads, RFC-015 §3.3 + extensions; `operator.py:1–8`):
- `GET /api/v1/triage` — `operator.py:206` (the queue: facts+entities labeled into Triage, family pull-in, rec badges)
- `GET /api/v1/triage/provenance` — :635 · `POST .../reclassify` — :724 · `POST .../decide` — :788 · `POST .../pin` — :1182 (RFC-017 origin-first review; writes ride `/mg` handlers with audit — imports `:30–34`)
- `GET /api/v1/triage/eval` — :1257
- `GET /api/v1/items/<uuid>` — :1377 · `GET /api/v1/items/search` — :1570 (keyword FTS + semantic via `search_daemon`, imports `:35–37`)
- `GET /api/v1/calendars/<uuid>/member-stats` — :1537 (member collapse + cascade UI)
- `GET /api/v1/scopes/overview` — :1914 (scopes + labeled counts + grants + provider policies)

`reconciliation_bp` (JWT-only reads; writes stay on the `/mg reconciliation` verbs): `GET /api/v1/reconciliation` — `reconciliation.py:204` · `GET /api/v1/reconciliation/<uuid>` — :283.

Plus `api/v1/runs.py` run-history reads (any-principal, RFC-015 §3.2), the occurrences queue (`GET /api/v1/events/pending-review`), identity management (`/agents`, `/api-keys`, `/grants`), `/auth/me` + `POST /auth/change-password`, and enrollments review (`POST /api/v1/enrollments/<id>/{approve,reject}`, self-gating `_authenticate_jwt`, `api/main.py:434–438`).

## 3. Auth today → behind the platform BFF

### Today (two layers)

1. **Perimeter — Cloudflare Access**: `operator.ngjunsiang.me` → tunnel `ed2e1782` ingress → `127.0.0.1:8600`; Access app `operator` (id `72900575-2ecb-4ce9-b787-e5764dc4a131`, aud `d21e89c9…`), 168h session, policy Allow / Emails / ngjunsiang@gmail.com, created BEFORE the DNS route; **no bypass apps** (nothing credentialless is served). Source: `~/sysinfo/incidents/2026-11-19-operator-console-exposure.md`; current state `~/sysinfo/SECURITY-INVENTORY.md` §1 (operator is now one of the last 4 account Access apps: missy 3 + operator 1 — tada's deleted 2026-12-17, billy's 2026-12-16).
2. **App gate — localStorage JWT**: `/login` posts to `/auth/login`; pages hold `access_token` in localStorage and send `Authorization: Bearer` on every fetch (`console_base.html:71–77`); a 401 with `invalid_token`/`token_expired` clears storage and bounces to `/login` (`:186–196`). "Access is the perimeter, not the app gate." JWT secret was repo-default until 2026-11-28 when `~/.config/memogarden/config.toml` (0600, random 64-hex) pinned it (`~/sysinfo/INDEX.md:13`).

### What changes behind the BFF (mostly already built)

- BFF session = Core-signed JWT in HttpOnly `mg_app_session` + readable `mg_app_csrf` double-submit cookie (`web_session.py:54–56`), typ=`web_session` lane-sealed from API Bearer tokens both ways (`:13–31`), 30d rolling / 90d absolute anchor (`:63–66`), CSRF = double-submit + same-Origin on unsafe methods (`:283–295`). Login = `POST /auth/session` (`:346`); IdP-mode entries exist (`idp_bp`, `main.py:476–483`) but `identity_mode` is `none` today (`config.toml [platform]` comments; `config.py:163–172`).
- Lane order in `_authenticate_jwt` (`decorators.py:63–172`): **Bearer → X-API-Key → BFF cookie LAST**; the cookie lane engages only on the platform surface (`:167–172`). A valid web session resolves as the operator credential (`actor_type="operator"` class, sovereignty `grants=None`) — "a password-minted session is an operator credential" (`decorators.py:41–43,243–249`); RFC-019 §2 re-anchors "JWT-only" to "operator-role credential, any format" (RFC-015 amendment block, `plan/rfc_015_operator_console_v1.md:8–20`).
- **Console-side gaps that make the pages NOT yet BFF-ready** (all small, all in `console_base.html` + `console.py`):
  1. `api()` ALWAYS sends `'Bearer ' + getAuthToken()` (`:174–178`) — tokenless that is a garbage Bearer which 401s in the Bearer lane BEFORE the cookie lane is consulted; the helper must omit the header when no local token exists.
  2. Writes would then need `X-MG-CSRF` (double-submit) — not sent today.
  3. Page shell hard-redirects to `/login` when tokenless (`:75–77`) — `/login` is not served/reserved on the platform surface (would 404 via the reserved-path router); landing must become the launcher/session entry.
  4. (Fetch-only paths like `fetchChain` `:226` share the same always-Bearer pattern.)

## 4. Data access — in-process, NOT over HTTP

`operator.py` imports `system.core.get_core`, `system.soil.get_soil/resolve_chain/resolve_live` directly (`:22–25`); `reconciliation.py` likewise (`:36–38`) plus in-process `handlers.reconcile` and `candidates_cache` (`:41–43`); writes go through the same in-process `/mg` verb handlers (`handle_amend`/`handle_edit` + `write_verb_audit`, `operator.py:30–34`). Side inputs: the triage-model JSON sidecar (§2) and the socket-activated embed daemon via `search_daemon` (query-time inference stays out of-process by design).

**Migration-shape consequence**: the console is nothing like the tada/billy/readly/artilab PWA backends (§13.1 "four PWA backends retire"). There is **no backend to retire, no data to migrate, no port to free** — the console already runs inside the platform process. Migration is pure **surface re-homing**: make the pages + their JSON families reachable under the platform origin with the BFF session, then retire the Access app + the operator.ngjunsiang.me ingress line.

## 5. Deployment facts

- **Unit**: `systemctl --user` unit `memogarden.service` — tracked at `~/sysinfo/systemd/user/memogarden.service` (generated by `scripts/install-user-service.sh`). `ExecStart=~/.venv/bin/gunicorn --config gunicorn.conf.py --chdir ~/memogarden/memogarden-api api.main:app` (:6–7). (The `memogarden.service` at the workspace root is an unused generic template — `User=memogarden`, `/opt/memogarden` — not the live unit.)
- **Worker class gthread**: `MEMOGARDEN_WORKER_CLASS=gthread`, `WORKERS=1`, `THREADS=12` (unit env; rationale in `gunicorn.conf.py:74–93` — one worker keeps the HACM `_KDF_LOCK`, `SSEManager`, `RotatingFileHandler`, `cleanup_orphaned_runs` single-process-safe; rollback `sync`). Landed 2026-12-03: merge `b76fd35` (memogarden-api), prep `78867f5` + concurrency hardening `0c8d037` + `tests/test_gthread_concurrency.py`. **The task brief's "6.65× smoke test, 0 errors" is ASSUMPTION** — not found in the repo, commit bodies, or ~/sysinfo; plausibly from the 12-03 feat-branch verification but unsourced here.
- **Binds**: `MEMOGARDEN_BINDS=127.0.0.1:8600,192.168.1.49:8600,127.0.0.1:7400` (unit) — legacy surface :8600 (where the console lives today; operator.ngjunsiang.me ingress target), platform surface :7400. Conf-file binds, not CLI `-b` (CLI would replace the conf bind — 2026-12-13 deploy lesson, unit comment).
- **Memory cap**: drop-in `memogarden.service.d/memory-cap.conf` — MemoryHigh=2.5G / MemoryMax=3G / MemorySwapMax=512M (Argon2id unlock spikes).
- **Other env**: `MEMOGARDEN_SCOPE_ENFORCEMENT=1` (RFC-011 §8 flip, 2026-11-28), `MEMOGARDEN_DATA_DIR=~/.local/share/memogarden` (split-brain fix 2026-11-05).
- **Edge**: `mg.ngjunsiang.me` → 127.0.0.1:7400 since 2026-12-15, **NO Access app by design** (BFF login is the perimeter; hostnames allowlist entry added same day) — `SECURITY-INVENTORY.md` §1. `config.toml [platform] hostnames = ["readly.ngjunsiang.me","artilab.ngjunsiang.me","mg.ngjunsiang.me"]`, port defaults 7400 (`config.py:221–222`).
- **Platform guards on the 7400 surface** (`api/middleware/platform.py:209–273`): Host allowlist fail-closed (:230–238); **`/console/*` → `/operator/*` 302 with query preserved (:240–253)**; reserved-path router — `/operator` IS reserved (`RESERVED_TOP_LEVEL`, :44–47) but **no `/operator/*` routes exist anywhere** (grep: the only `/operator` strings in the API are the redirect target) → today `/console/triage` on mg.ngjunsiang.me 302s to `/operator/triage` → **Flask 404**. The console is effectively unreachable on the platform surface until the aliases land.

## 6. Migration-fit analysis

### Disposition (already decided upstream)

Spec §13.1 inventory row: "console (operator) … Becomes **`/operator` path + BFF cookie (§10.6)**; legacy pages already 302; enrollments review card carries (§10.5)." §10.6: RFC-015's IA + no-dashboard decision carry; localStorage-JWT is superseded by the BFF cookie. §11.1 normative: "`/console/*` MUST 302 to `/operator/*` during migration" — that redirect is LIVE (`platform.py:240–253`); the landing routes are not.

### Reserved path, not an app slug

`/apps/console` is **not an option**: `PLATFORM_PATH_NAMES` forbids both `console` and `operator` as app slugs (`platform.py:113–118`; spec §4.2), and §11.1 assigns the console the dedicated reserved path `/operator` (sibling of `/auth`, `/mg` — platform-owned surface, no manifest, no `apps_bp` involvement). The launcher home lists only installed `/apps` entries (`platform.py:335–424`), so `/operator` needs an explicit home-page link if the operator wants it there (open question).

### Work items (in dependency order)

1. **`/operator` aliases for the page shells** — the spec's landed-code touchpoint list names exactly this ("console routes gain `/operator` aliases", §13.1): either a second registration of `console_bp` with `url_prefix="/operator"` or per-route aliases in `console.py`. Legacy `/console/*` keeps working untouched on :8600; on the platform surface it 302s (already live).
2. **JSON reachability on the platform surface** — the reserved-path router serves only `SERVED_API_PREFIXES` = `/api/v1/{artifacts,documents,chains,enrollments}` + the provider-push exact shape (`platform.py:88–99`); `api` is otherwise defensively-unserved (`RESERVED_DEFENSIVE`, :55–57), so `/api/v1/triage`, `/items*`, `/scopes/overview`, `/reconciliation*`, `/events/pending-review`, `/calendars/*`, `/providers*`, runs and `/auth/me` would 404. Precedent of record: the 2026-12-14 artilab ruling — "the platform surface MAY serve session-gated `/api/v1` subsets (BFF cookie lane, CSRF on unsafe methods) where `/mg` has no equivalent verb" (`platform.py:61–70`, spec §11.1 annotation). Widening `SERVED_API_PREFIXES` with the operator families is the consistent move; long-term `/mg` verbs absorb them (`memogarden-api#110`).
3. **Auth swap in the shared page helpers** (`console_base.html`): tokenless fetch omits the Authorization header (so the cookie lane engages); add `X-MG-CSRF` from the `mg_app_csrf` cookie on unsafe methods (CSRF is enforced for cookie-authed unsafe requests — a cookie with no token is rejected, `web_session.py:283–295`); landing/`/login` redirects → launcher/session entry; `userDisplay` can fall back to the session's `username`. Do NOT reorder the decorator lanes — cookie-last is deliberate so the legacy surface stays byte-identical (`decorators.py:167–172`).
4. **Verify, then tear down Access** — §13.1 gate: never remove an app's CF Access policy before its replacement is live-verified (extends to the console; the missy/operator Access apps are the last two non-tada leftovers). Teardown = delete the `operator` Access app + remove the operator.ngjunsiang.me ingress line (tombstone comment), keep tunnel `ed2e1782` (it carries mg/readly/artilab/missy).

### How operator-only authorization stays tight behind the BFF

- Every console endpoint authenticates through `_authenticate_jwt`/`_authenticate_request`; a valid `mg_app_session` is the operator credential — minted only after password login (or IdP callback), `typ=web_session`-sealed from API lanes both ways (`web_session.py:13–31`), sovereignty `grants=None` exactly like the JWT lane (`decorators.py:85–86`).
- Unsafe methods on the platform surface additionally pass CSRF double-submit + same-Origin (`web_session.py:283–295`).
- Surface bounding: host allowlist fail-closed + reserved-path router (only listed families pass) + `MEMOGARDEN_SCOPE_ENFORCEMENT=1` is irrelevant here (operator reads are sovereign by design, RFC-015 §3.3).
- Net: authorization shape is unchanged — the operator perimeter moves from "CF Access email policy + localStorage JWT" to "BFF password login (+ IdP later) + HttpOnly cookie".

### Risks / blast radius

- One-origin model: the console exposes operator sovereignty on the same origin+cookie as hosted apps — the accepted R5 trade (spec §11.2), but the console raises the stakes of any future app-surface compromise. Compensating controls are cookie rules + per-app keys/stores; consider whether the operator surface warrants an extra confirmation step on destructive verbs (open question).
- Cookie Domain: `mg.ngjunsiang.me` is a custom-domain instance, so §11.4 permits a shared `Domain=ngjunsiang.me` cookie — **keep host-only** unless a concrete need appears (open question to confirm).
- Badge churn: `console_base.html` `loadChromeData()` hits `/api/v1/triage` + `/events/pending-review` on EVERY console page (`:348–357`) — those families must be in the served set or every tab shows error chrome.
- Transitional dualism: localStorage JWT (:8600/operator.ngjunsiang.me) and BFF cookie (mg.ngjunsiang.me/operator) coexist during migration; lanes are sealed so they cannot blur, but the two logins are separate sessions by design.

### Open questions for the operator

1. Alias mechanics preference: blueprint re-registration (`url_prefix="/operator"`) vs per-route aliases (byte-stability of legacy routes matters — RFC-019 keeps the legacy surface untouched as break-glass).
2. Link `/operator` from the launcher home, or leave it unlisted (direct URL only)?
3. Session lifetime for the operator surface: accept the provisional 30d rolling / 90d absolute?
4. Keep `operator.ngjunsiang.me` as a `platform_hostnames` alias during transition (302ing into the platform) or hard-cut at cutover?
5. Any destructive-verb confirmation step wanted on the shared-origin console (R5 mitigation), given enrollments approve/revoke and key mint/revoke live here?

## Sources

- `plan/rfc_015_operator_console_v1.md` (console design of record + RFC-019 amendment block)
- `plan/client_platform_specification_v0_1.md` §10.3/§10.5/§10.6, §11.1–11.4, §13.1–13.2
- `memogarden-api/api/main.py`, `api/middleware/{console,platform,web_session,decorators,ui}.py`, `api/apps.py`, `api/config.py`, `api/v1/{__init__,operator,reconciliation}.py`, `api/templates/console_*.html`
- `~/sysinfo/systemd/user/memogarden.service` + `memogarden.service.d/memory-cap.conf`, `~/sysinfo/SECURITY-INVENTORY.md` §1, `~/sysinfo/incidents/2026-11-19-operator-console-exposure.md`, `~/sysinfo/INDEX.md`
- memogarden-api git: `b76fd35` (gthread merge, 2026-12-03), `78867f5`, `0c8d037`
