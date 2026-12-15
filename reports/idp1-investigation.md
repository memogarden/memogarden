# Investigation — memogarden-idp#1: /revoke with an access token is a silent no-op

Report of the read-only investigator (2026-12-16 night; parent-folded).
Repo state investigated: memogarden-idp main (752195f + device flow).

## 1. Mechanism confirmed

- `revokeTokenByValue` (src/db/oidc.ts:764): pepperHash(env.SESSION_PEPPER,
  **"refresh"**, token) → lookup ONLY in `refresh_tokens`
  (WHERE token_hash = ? AND client_id = ?) → no row → silent return;
  `handleRevokePost` (src/flows/oidc_token.ts:267) returns 200
  unconditionally. Client-id binding on the refresh path rides the SQL
  `client_id = ?` predicate.
- `revokeRefreshFamily` (src/db/oidc.ts:163) idempotent
  (`WHERE revoked_at IS NULL`), kills the `devices` row when a
  `device_id` is passed — matches the live repro.
- Pepper domains (src/crypto/pepper.ts): session | mfa | auth_code |
  refresh | invite | recovery | device_code. **No "access" domain; NO
  access-token row exists anywhere** — access tokens are stateless
  RFC 9068 ES256 JWTs (typ: at+jwt, jti: at_<uuid>, TTL 900s) with
  zero DB persistence (no jti store, no deny-list). So access-token →
  family mapping CANNOT be a hash lookup; it must go through signature
  verification.
- Decisive fact: `mintTokenPair` (src/db/oidc.ts:230-243) puts
  `device_id` in device-flow access tokens but **no family identifier
  in any access token** — auth-code-flow (app) tokens carry nothing
  mapping to their family. A device_id-claim-only fix would cover
  device-bound tokens only.

## 2. Spec vs RFC 7009 — REFRAMED

- IdP spec §7.1 (/revoke row): "RFC 7009 token revocation; revokes the
  presented **refresh token** and its entire family_id." The spec never
  promises access-token handling → current behavior is NOT a spec
  violation.
- §6.3 (family rotation + reuse detection, rotated/revoked refresh
  token revokes family + bound device) — implemented + tested.
- RFC 7009 (verified verbatim): revoking the refresh family on an
  access-token presentation is a **MAY**, not a MUST; unknown/malformed
  tokens MUST get 200 → **current behavior is RFC-compliant**. This is
  a client-belief/strictness gap, not a compliance bug. RFC 7009 §2.1
  requires client-binding verification on any access-token path.
- The slice-spec reading ("kills the device + family immediately") is
  true only for refresh-token presentation.

## 3. Test coverage

test/oidc.test.ts (412+): revoke-by-refresh (family killed), unknown
token → 200, device-bound refresh revoke kills devices row (682).
test/device-flow.test.ts (296, 608): device-family reuse +
/devices/<id>/revoke. **No test presents an access token to /revoke —
the entire path is untested.**

## 4. Threat model

- Harm mode: a client holding a valid access token BELIEVES
  presentation = revocation; the persistent credential (refresh family,
  30d rolling / 90d absolute) stays live. A stolen-access-token
  attacker gains nothing (dies ≤15 min regardless).
- Real exposure today: small — the android app presents the refresh
  token deliberately; **no MemoGarden client calls /revoke at all**
  (grep: memogarden-client, memogarden-readly, mg-project-studio: zero
  refs). Prospective risk: standard OAuth libraries
  (oidc-client-ts revokeAccessToken(), AppAuth logout) commonly present
  access tokens.
- Secondary (pre-existing, follow-up only): /token and /revoke have NO
  rate limiting (checkRateLimit is used in auth/device/settings flows);
  RFC 7009 §5 warns about lookup-cost DoS. Low behind Cloudflare.

## 5. RECOMMENDATION — signature-verify-and-map (+ one mint line)

On refresh-lookup miss (or structurally: token contains "." → JWT
path; refresh tokens are 43-char opaque base64url, no dots —
collision-free dispatch):
1. Verify via the existing `verifyAccessToken` (ES256 + iss + exp +
   dual-slot kid, already implemented).
2. Enforce `claims.client_id === presented client_id` (RFC 7009 §2.1).
3. Map to family: `device_id` claim present → `revokeDevice(env,
   { accountId: claims.sub, deviceId: claims.device_id })` (existing
   function = device + all its families); app tokens → **add
   `family_id` to the access-token payload at mint** (familyId already
   in scope at all three mintTokenPair call sites; ~1-line payload
   change + extraction in verifyAccessToken/AccessTokenClaims) →
   `revokeRefreshFamily(db, claims.family_id, now, claims.device_id ??
   null)`.
4. Audit: `oidc.token.revoked` + `via_access_token: true` in detail.

Rejected: (b) jti deny-list — new D1 table + migration + cron cleanup
+ per-mint writes to achieve what a stateless family_id claim does
exactly; overkill. (c) doc-only — RFC-compliant but leaves the
false-belief trap for every future standard library; the full fix
costs less than an hour. Half-fix (device-only) knowingly leaves
app-family access tokens as silent no-ops — recommended against.

## 6. Exact tests to add (currently-untested path)

- test/oidc.test.ts: after getTokens(), decode the access-token payload
  → assert `family_id` present + matches the D1 row; POST /revoke
  {client_id, token: access_token} → 200; assert live-family count for
  that family_id = 0; refresh with the still-held refresh token → 400
  invalid_grant. Negatives: wrong client_id + access token → 200 but
  family NOT revoked (binding enforced); garbage "a.b.c" → 200, no
  changes.
- test/device-flow.test.ts: after the full-flow poll, revoke with the
  device access token → 200; assert devices.revoked_at NOT NULL + zero
  live family rows. (Encodes tonight's parent repro as a regression
  test.)

## 7. Spec/doc edits

- Spec §7.1 /revoke row: two-path contract (refresh → family + device;
  signed access token → verify client_id binding → revoke family via
  family_id/device_id claim; unknown/malformed/expired → 200 per RFC
  7009 §2.2) + note the access-token strictness is chosen (MAY in RFC).
- Spec §7.2 access-token claims: add `family_id`.
- Docstrings: handleRevokePost (flows/oidc_token.ts:262-266) two-path
  contract; AccessTokenClaims (src/types.ts:118). README line 26: no
  change needed.

## 8. Effort / deploy / urgency

One fresh-context subagent lane with a pinned spec: ~25-40 tool calls
(vitest runs dominate, ~30-90s each); ~30-45 min agent wall time incl.
tsc --noEmit + npm test + commit. Deploy: `npx wrangler deploy` (~2
min) + live curl repro (~2 min). **No D1 migration, no secret change,
no client change**; rollback = previous deploy. If 752195f is not yet
deployed when this lands, both ride one deploy. **Urgency: NOT urgent
for the 17 Dec departure** — android unaffected, no workspace client
calls /revoke, single-operator, harm mode is false belief not attacker
access. Post-retreat lane; optional pre-departure morning lane if the
operator wants #1 closed.

## 9. Risks / edge cases

- Fabricated JWTs fail ES256 (no signing key); refresh tokens never
  contain dots → never enter the JWT path; access token pepper-hashed
  as "refresh" simply finds no row. No cross-domain collisions (pepper
  domain separation).
- Zero added pepper cost — the access path never calls pepperHash; no
  new "access" domain.
- Dual-slot kid: verifyAccessToken already handles current+previous by
  kid — no extra handling.
- Legacy pre-deploy access tokens lack family_id (15-min TTL → ~15-min
  partial window): device tokens still work via device_id; app tokens
  200-no-op until they age out. Document in the docstring.
- Expired access tokens fail exp → 200 no-op — correct; the holder can
  always present the refresh token.
- Binding check MUST use claims.client_id (not just aud) per RFC 7009
  §2.1 — else a stolen client-B access token revokes client-B's family
  under any client_id.
- ECDSA verify per bogus token on a rate-limit-less endpoint —
  pre-existing posture, sub-ms, follow-up only.

## 10. Surprises

1. Current behavior is fully RFC 7009-compliant — word §7.1 as a chosen
   strictness, not a bug fix.
2. Parent's candidate (a) as written only fixed device-bound tokens;
   app-family access tokens carry no mappable claim — the family_id
   mint line is what completes the fix.
3. `revokeDevice` already implements the device+family semantics; the
   fix largely reuses existing primitives.
4. /token + /revoke are the only unauthenticated endpoints without
   checkRateLimit — follow-up line, not bundled.
5. memogarden AGENTS.md (2026-12-09) still says the IdP is "not yet
   deployed" though main carries production-flip commits — stale doc,
   one-line correction whenever the fix lands.
