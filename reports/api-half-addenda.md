# api half — addenda (parent-recorded 2026-12-16 night)

Complements `api-half-report.md` (same directory). Facts below were
verified live by the parent during the operator's field checks.

## Addendum 1 — field hotfix `37e23ee` (K1 callback JWKS fetch)

- FIELD FAILURE: the operator's real SSO check 500'd at /auth/callback.
  Root cause (prod traceback): PyJWT's PyJWKClient performs its OWN
  internal JWKS fetch with bare urllib (UA `Python-urllib/3.14`) → the
  IdP's Cloudflare edge 403s it → PyJWKClientConnectionError → 500. The
  implementer's decision-11 named-UA fix covered its own fetches
  (discovery + code exchange succeeded in the same request) but not
  PyJWT's network path.
- FIX (`37e23ee fix(idp): JWKS fetch through the named-UA helper —
  PyJWKClient network path removed`, FF `3b9bb60..37e23ee`, pushed):
  JWKS fetched via the module's own UA'd `_fetch_json` + parsed with
  `jwt.PyJWKSet.from_dict` (PyJWT's network path banned); 300s TTL
  cache; kid selection across dual-slot set; refresh-once-on-kid-miss;
  callback-side ID-token failures now map to 401 `idp_token_invalid`
  (a failed login, never a raw 500). Tests 1407 → **1410**.
- Live proof: UA discriminator repro (Python-urllib → 403, named UA →
  200); new path resolves the live kid `mg-2026-12` (ES256);
  HS256-forged token rejected (alg-confusion defense); live worker
  smoke 401-not-500.
- Decisions-of-record additions, `provisional(2026-12-16)`: (14) JWKS
  fetches ride the module's UA'd helper — PyJWT's network path banned;
  (15) callback-side validation failures are 401 login failures.
- Process note (parent-ratified): both hotfixes applied directly in the
  primary checkout without awt worktrees — disclosed by the implementer,
  single-commit windows, `awt list` clean each time. Accepted for the
  deadline window; normal worktree flow resumes after the slice.

## Addendum 2 — launcher landing `04b15f6`

- The operator's SSO logins were SUCCEEDING (three complete arcs in the
  access log) but the callback's default landing was `/` — unserved on
  the platform ("unreserved top-level path" 404), so success ended on
  an error page and read as a login failure.
- FIX (`04b15f6 feat(platform): launcher home page at GET / (platform
  surface)`, FF `37e23ee..04b15f6`, pushed): `GET /` joins the served
  paths via `RESERVED_TOP_LEVEL_EXACT`; surface-branched root handler —
  platform → launcher (inline HTML, no templating; app list from the
  same registry `/apps/<slug>/` serves: ArtiLab, Readly, tada;
  "Signed in as <username>" via read-only validate_session, Sign in
  link when unauthenticated), legacy → `redirect("/console")` untouched
  (byte-identity). Callback default landing = `/`; app-initiated `next`
  honored as before. Tests 1410 → **1415**.
- Decisions-of-record additions, `provisional(2026-12-16)`: (16)
  platform home page at `/` (launcher, unauth HTML by design — app
  names/slugs + the visitor's own signed-in username only); (17)
  callback default landing `/`.
- FIELD-VERIFIED: operator's phone screenshot — launcher rendering,
  "Signed in as admin" (the subject→operator mapping resolving the IdP
  identity to the local admin row; local username is what sessions
  carry, per decision 4).

## Addendum 3 — phone re-pair dance #4 + remote shelf arc (record)

Executed 2026-12-16 ~01:40–01:55 +0000+8 local, parent-executed with
operator taps. Spec dance (slice spec §K2, 4th iteration):

1. Pre-state recorded: key `1ea2b5f6-…` (caps
   `["provider_push","artifact_write","mg_api"]`, live), provider row
   `mg-android` (push).
2. `systemctl --user stop memogarden` → sqlite window: old key
   revoked_at set (1 row); provider row renamed `mg-android` →
   `mg-android-lan` (1 row) → verified → `start` → active.
3. Operator: cleared app data (no unpair verb exists in-app, v0.2.1),
   fresh pair at `https://mg.ngjunsiang.me`, console approval, claim.
   New key `2dc9b6c4-b08b-4539-94b2-ac6eb1947e63` minted caps
   `["provider_push","artifact_write"]` (fresh pairings never carry
   mg_api — observed on-device and in-DB).
4. Notifications sync 403 `capability_denied` (expected) → parent
   re-grant: stopped window, capabilities →
   `["provider_push","artifact_write","mg_api"]` (verified in-DB) →
   restart → all binds 200 (loopback :7400/:8600, LAN :8600, edge mg;
   first probe raced gunicorn boot with a transient 502 — resolved on
   settle).
5. Operator: sync → 403 cleared. Parent fired a test notification via
   the control lane (POST :8600/api/v1/notifications, creator `control`,
   source_key `zcode-parent-test|lte-shelf-arc-1`) → minted
   `core_4c8ffe5f-4471-49c5-b8bc-c7a1f5926ec2`.
6. REMOTE SHELF ARC (LTE, ground truth):
   - emitted fact 17:53:38Z (trellis-android, device andro-79648ec25b67fc00)
   - retracted fact 17:53:48Z, metadata `dismiss_reason: "user_dismissed"`
   - entity terminal: `status: withdrawn`, `withdrawn_at` set
   - exact 12-15 gate arc, now over LTE through mg.ngjunsiang.me.

## SSO field verification record

- Operator's first real attempt hit the JWKS 500 (addendum 1); after
  the hotfix, three complete successful arcs (access log 01:22–01:24);
  after the launcher fix, the full arc on-device: /auth/login → IdP →
  callback → launcher ("Signed in as admin") → apps (screenshot in
  session record).
- Break-glass: POST /auth/session live (401-shape verified); app-owned
  password forms remain the default UI in apps (no platform login page
  exists — apps render their own; SSO entry is /auth/login, linked from
  the launcher).
