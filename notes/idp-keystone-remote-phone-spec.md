# Slice spec — IdP keystone + remote phone (retreat deadline 17 Dec)

Session of record: 2026-12-15 (design decisions in `sess_4672260d`, ending
at ~424K tokens — this spec + its handoff carry everything). **Operator
rulings (12-15, latest wins):** IdP keystone NOW (against the session's
recommendation — accepted); K1 + K2 both by 17 Dec; Android IdP-native
device flow (RFC 8628) IN this slice; **phone reaches memogarden via
`mg.ngjunsiang.me`** (operator-fixed hostname). Deadline-structure: K1 and
K2 are the deadline gate; K3 is best-effort — the phone works via its
existing RFC-018 key through K2 even if K3 lands after the retreat.

Authority chain: design memo `notes/unified-notifications-design-memo.md`
(the layer context), `plan/client_platform_specification_v0_1.md`
(§10 identity modes, §11 surface), `plan/identity_provider_specification_v0_1.md`
(RATIFIED — the IdP design; Phase 1 implemented incl. full OIDC provider:
authorize+PKCE S256 / token+refresh-rotation / revoke / userinfo /
JWKS ES256 dual-slot / clients CRUD; device flow = Phase 2, NOT yet built),
api issue #111 + its fixing commit (fact-query fix — may be in flight;
see coordination note). This spec pins environment, scope, and fences;
implementers make provisional choices per house style and record
decisions-of-record.

## What "ready for the retreat" means (decomposition of record)

The phone is ALREADY PAIRED (realme, RFC-018 key `1ea2b5f6…` + `mg_api`).
Away from home it fails only because its instance URL is LAN-bound. The
retreat need = the api reachable at a public hostname + the phone re-pointed
there. The IdP keystone delivers webapp SSO (all webapps at
ngjunsiang.me/apps/* login via accounts.memogarden.net). The Android app's
own auth stays its RFC-018 key over TLS for K1/K2; the IdP-native device
flow (K3) layers on top and does NOT gate the retreat.

## K1 — IdP-mode login keystone (platform, api repo)

- Implement `identity_mode = "accounts.memogarden.net"` consumption on the
  platform surface: `POST /auth/session` (login) redirects to the IdP
  `/authorize` (PKCE S256 + state); OIDC callback validates (state, iss
  per RFC 9207, ES256 via the IdP's `/.well-known/jwks.json`) and mints the
  SAME `mg_app_session` cookie the password lane mints — apps need zero
  changes. Discovery via the IdP's `/.well-known/openid-configuration`.
- **Break-glass**: the password lane STAYS functional as fallback
  (`provisional(2026-12-15)` — operator is away 17 Dec+; lockout = retreat
  ruined). Config: `identity = "accounts.memogarden.net"` +
  IdP client id/secret custody (config/env lane, 0600).
- **OIDC client REGISTERED 12-15**: client id `cli_rEo4zcVMD5TCH6MJ` (client ids are public in OIDC — safe to commit). SECRET: if the client is confidential, the secret is still owed by the operator (custody = config/env lane, 0600); if public+PKCE, the id alone suffices (the IdP mandates PKCE S256). The implementer detects which at config time and asks if needed.
- IdP client registration for the platform instance = OPERATOR step
  (redirect URIs: `https://ngjunsiang.me/auth/callback` and
  `https://mg.ngjunsiang.me/auth/callback`; the IdP pins redirect_uri
  strictly). Hand the operator exact steps early.
- Webapp verification: readly (`https://ngjunsiang.me/apps/readly/`) login
  flows through accounts.memogarden.net → lands back in the app, session
  works; then artilab + tada companion (zero app changes expected).

## K2 — `mg.ngjunsiang.me` public API surface (platform, api repo + ops)

- **Tunnel**: ingress line `mg.ngjunsiang.me → http://127.0.0.1:7400` in
  `~/.cloudflared/config.yml` (live-only file; document in sysinfo
  SECURITY-INVENTORY per protocol) + `cloudflared tunnel route dns tada
  mg.ngjunsiang.me` (cert.pem present — CLI route, no dashboard needed) +
  restart `cloudflared-tada.service`.
- **Platform serves the phone's API subset** (extends the artilab 12-14
  ruling — "the platform surface MAY serve /api/v1 subsets" — to
  key-gated/public-by-design subsets where the phone's lane needs them):
  - `/api/v1/providers/<name>/push` — key-gated (RFC-018 provider keys),
    same handlers as the legacy surface;
  - `/api/v1/enrollments*` — public-by-design intake + JWT-authed
    review/claim (fresh pairings from anywhere; the registry has no
    delete/rename — clear-then-repair stays the maintenance dance);
  - `/mg` — already served (RFC-005).
  The legacy :8600 surface stays byte-identical and loopback-only; nothing
  else on `/api/v1` is served publicly (fail-closed on the rest).
- **Phone re-point**: fresh re-pair at `https://mg.ngjunsiang.me`
  (the dance, 4th time: revoke `1ea2b5f6`, rename provider row
  `mg-android` → `mg-android-lan` via sqlite with service stopped, fresh
  intake/approve/claim, re-grant `mg_api` server-side — fresh pairings
  never carry it). Verify the full shelf arc remotely (LTE/away-network
  if possible before departure: sync → post → swipe → journal).

## K3 — IdP-native device flow (RFC 8628) — best-effort, three sub-parts

1. **IdP side** (memogarden-idp repo, TypeScript Worker): implement RFC
   8628 — `POST /device/authorize` (client_id + scope → device_code,
   user_code, verification_uri, expires_in, interval), the approval page
   (authenticated session enters the user_code → consent), and
   `POST /token` grant `urn:ietf:params:oauth:grant-type:device_code`
   (pending/slow_down/denied states). Follow the IdP's existing flow
   patterns (`src/flows/oidc_*.ts`, rate-limit, Turnstile-if-applicable)
   + spec §device-flow (Phase 2 section) + RFC 8628.
2. **api side**: IdP-token auth lane — validate IdP access tokens
   (ES256 via JWKS, issuer = accounts.memogarden.net, audience = the
   api's client id) and map the IdP subject → operator identity
   (single-operator instance: the IdP's first-party user IS the operator;
   provisional mapping rule, record it). Capabilities = operator-grade
   for the operator subject (same as JWT lane). New lane in the auth
   middleware alongside JWT/X-API-Key/session.
3. **Android side** (memogarden-android, Kotlin): a login lane offering
   IdP device flow — request device code, show verification_uri +
   user_code, poll /token with interval + slow_down, store tokens
   (Keystore), attach as bearer on ApiClient calls (a second auth mode
   beside the RFC-018 pairing key; pairing remains available).

K3 sequencing: IdP side → api lane → app. Each sub-part independently
verifiable; if the deadline cuts, landed sub-parts stand alone (the phone
keeps working via K2 + key).

## Coordination note (in-flight work)

api issue #111 (`filters._type` on fact queries) is being fixed by a
subagent under the previous session — it touches `api/handlers/core.py`
+ tests and will move the api head from `cf79528` when it merges. The
keystone implementer: check `git -C ~/memogarden/memogarden-api log` at
start; if the #111 commit landed, branch from the new head; if it is
still in flight, coordinate by waiting for its merge (its completion
notification fires in the OLD session — check the issue state + head
instead: `gh issue view 111 -R memogarden/memogarden-api` and
`git log --oneline -3`). Do NOT build on a divergent base.

## Fences

NO cutover steps (tada flip/runbook untouched), password fallback stays,
NO DDL (IdP D1 migrations for device flow are IdP-repo-scoped and
allowed — that's the IdP's own store), legacy :8600 byte-identical and
loopback-only, the LAN bind (192.168.1.49:8600) stays, no
`tada.service` changes, shell discipline embedded (kill by pid +
separate verify; absolute-path deletes; no /tmp large copies; no
foreground sleep ≥25s), push everything, suites green before merges
(api baseline 1371+; idp + android per their suites), FF merges with
head re-checks, stop+report on foreign commits.

## Deliverables

Per phase: commits per repo (pushed), test counts, live verification
transcripts (webapp SSO; phone remote arc incl. swipe journal; device
flow E2E), decisions-of-record (provisional 2026-12-15), fence status,
and an operator checklist for anything left (IdP client registration,
DNS/route if not CLI-able, phone re-pair taps). Slice report:
`notes/idp-keystone-remote-phone-report.md` (root main, pushed).
