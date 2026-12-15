# Slice report — IdP keystone + remote phone (deadline 17 Dec: GATE MET)

Slice of record: `notes/idp-keystone-remote-phone-spec.md` (root
`77f7e08`+`4ff95fe`). Executed 2026-12-15 night → 2026-12-16 night by a
fresh handoff session spawning implementer subagents; full per-half
reports + addenda live on the orchestration branch
(`agent/idpkeystone/orchestration`, pushed; dir `specs/` + `reports/`).
This file is the slice-level summary of record.

## Result

**Retreat gate MET** (operator departs 17 Dec): webapp SSO live and
field-verified on the operator's phone; the phone paired to the public
hostname and its full shelf arc (sync → emit → swipe → journal) closed
over LTE; break-glass password lane intact throughout; IdP-native
device flow (RFC 8628) live end-to-end.

## Operator rulings this slice (12-15/16)

1. IdP keystone NOW, K1+K2 by the 17th, device flow in-slice (spec
   preamble).
2. IdP prod deploy GO (mid-slice, after the IdP half landed green).
3. **Platform consolidates onto `mg.ngjunsiang.me`** — apps at
   `/apps/<name>/` on the single mg host; no per-app subdomains going
   forward; apex `ngjunsiang.me` stays GitHub Pages; no IdP client
   mutation. This dissolved the spec's K1 checkpoint (the registered
   mg callback URI serves the consolidated host; per-subdomain callback
   URIs are NOT needed). Consolidation follow-ups (edge redirects,
   PWA reinstall, IDB read-state resets, `[platform] hostnames`
   cleanup) are post-deadline items below.

## Phases

### K1 — IdP-mode login keystone (api) — LANDED + DEPLOYED + FIELD-VERIFIED

Commits: `be2bb9a` (keystone), `50e5f8e` (pyjwt[crypto]), `37e23ee`
(hotfix: JWKS fetch via named-UA helper — PyJWT's internal urllib was
403'd by the IdP's CF edge; field-caught), `04b15f6` (launcher home at
`/` — the callback's default landing; the operator's successful logins
had been ending on an unserved-root 404). api `762c8c5..04b15f6`,
tests **1379 → 1415**. `identity_mode = "accounts.memogarden.net"`
flipped live with the deploy (per spec); fail-fast config contract.
Field: full arc on-device (login → IdP → callback → launcher → apps,
operator screenshot); three successful arcs in the access log; the two
field failures were caught by exactly the live checks this slice ran
and fixed within minutes.

### K2 — mg.ngjunsiang.me public API subset (api) — LANDED + LIVE

Commit `8f4b9b7`. Push endpoint (exact-shape allowlist
`^/api/v1/providers/[^/]+/push$`) + enrollments family served on the
platform surface; everything else `/api/v1` fail-closed (tested +
live-probed); legacy `:8600` byte-identical with LAN bind surviving
every deploy. Ops steps were pre-staged 12-15 (tunnel, DNS, hostnames).

### K3 — IdP-native device flow (RFC 8628)

- **IdP half: LANDED + DEPLOYED + LIVE-VERIFIED** (`memogarden-idp`
  `752195f`, worker `b4eaa9c7`, migration 0002, device client
  `cli_device_operator`; 35 → **47 tests**). Operator-approved live E2E
  on prod: authorize → step-up approval at /link → token poll 200 →
  jose-verify vs live JWKS → refresh rotation (90d non-rolling) →
  RFC 7009 revoke → reuse/expiry/replay all rejected → audit trail.
  Report: orch `reports/idp-half-report.md` (final).
- **api half: LANDED** (`a4c86f7` — IdP access tokens as an
  operator-grade Bearer lane; accepted-aud =
  `[cli_rEo4zcVMD5TCH6MJ, cli_device_operator]`; fixture-tested). Live
  E2E of the lane pending (see open items).
- **Android half: LANDED** (`memogarden-android` FF `57d8c83..f867b23`
  pushed; **52 tests**, trellis baseline 25 green). Recovery spawn: the
  original implementer died in the operator's mid-session ZCode restart;
  its Phases 1–5 survived as six commits, the recovery session audited
  them (one fix: `f867b23` — poll loop swallowed CancellationException),
  ran Phase 6 live: app-flow E2E on the emulator (SignedIn, tokens
  sealed 0600, Bearer echo proof on `/mg` + provider push, trellis pass
  in IdP mode, **logout arc live-exercised** — revoke + clear + revert,
  pairing untouched). Pending (morning session): host-side
  refresh-rotation cross-check + full api-lane probe (three approval
  codes expired overnight); operator UI lookover of the three new
  screens before realme ship. **Host-side refresh-rotation cross-check:
  DONE 12-16 night** (operator-approved `host-rotation-check` device):
  refresh ×2 → 200 + new distinct tokens each; reuse of a spent token →
  400 `invalid_grant` "token family revoked"; the newest member dies
  post-revoke; D1 `devices.revoked_at` set — §6.3 semantics verified
  live end-to-end. Device revoked; nothing left live. (One more
  CF-edge UA sighting: python urllib blocked on /token — `error code:
  1010` — third instance of the named-UA lesson.) Decisions-of-record
  provisional (2026-12-16) in `reports/android-half-report.md`
  (orch `e47b06a`).

### Phone re-pair dance #4 — DONE (record in orch
`reports/api-half-addenda.md` §3)

Old key `1ea2b5f6` revoked; provider row renamed `mg-android-lan`;
fresh pairing claimed on `https://mg.ngjunsiang.me` (key `2dc9b6c4`);
`mg_api` re-granted in a stopped window; remote shelf arc closed on
LTE (emitted 17:53:38Z, retracted 17:53:48Z with
`dismiss_reason: "user_dismissed"`, entity withdrawn — ground-truth
verified in core.db/soil.db).

## Key decisions-of-record (provisional; details in the per-half reports)

K1 subject→operator mapping (single-admin rule, no idp_sub binding);
K3 accepted-aud set; Bearer discrimination order (local HS256 first,
unverified-iss → IdP ES256 lane); stateless signed `mg_idp_flow`
cookie; RFC 9207 deviation (IdP token body carries no iss — issuer
assurance via signed ID token); named-UA rule for IdP outbound
(PyJWT's network path banned); callback 401-shaping; launcher home at
`/`; callback default landing; K2 subset mechanism (prefix families +
exact-shape regex); CSRF-lane scoping; fail-fast identity config;
break-glass retention. All marked provisional(2026-12-15/16) and
queued for Sunday reconciliation.

## Field incidents (both fixed same-hour)

1. SSO 500 at callback — CF edge 403'd PyJWT's internal JWKS fetch UA
   → `37e23ee`.
2. Successful logins landing on an unserved root → launcher `04b15f6`.

## Open items (none retreat-gating)

- **K3-lane live E2E: DONE 12-16 night** (operator ran the approval
  in-session): fresh device flow (`parent-api-lane-check`) → approve →
  poll 200 → Bearer on `POST /mg` → **200 ok, 20 fact results**
  (operator-grade) → tampered signature → **401** → revoke → family
  verified dead (reuse-detection fired; D1 `devices.revoked_at` set).
  **FINDING FILED: memogarden-idp#1** — `/revoke` with an ACCESS token
  is a silent no-op (200 regardless, family stays live;
  `revokeTokenByValue` hashes only the `"refresh"` domain); the android
  app is unaffected (logout presents `tokens.refreshToken`
  deliberately). Staged token material shredded after use.
- **Tada cleanup record (12-16 night)**: store scanned — ZERO live
  test rows; all dev probes terminal (done/cancelled, frozen history
  by tada design). The operator's sighting = frozen history rendering;
  removal would need direct-store surgery (declined silently —
  operator call).
- **Android UI lookover**: three new screens before realme ship.
- **15-min access-TTL refresh arc**: not live-exercised (logic
  unit-tested).
  → 200; tamper → 401 (api config already accepts the device aud).
- **Consolidation follow-ups**: edge redirect rules
  (readly./artilab.ngjunsiang.me → mg paths), PWA re-adds + per-device
  IDB read-state reset (accepted class of reset, 12-13 precedent),
  tada companion Electron URL audit (its webapp IS hosted — surfaced
  in the launcher), `[platform] hostnames` cleanup (old subdomains
  stay during transition), tada test-data cleanup (operator-observed).
- **Operator lookover**: /devices UI page + revoke button (family
  revocation proven via API instead).
- IdP cosmetic: `/token` unsupported_grant_type description string
  still reads "authorization_code, refresh_token." (Phase-1-identical
  by fence).

## Verification record (operator, tonight)

Device-flow E2E approval (screenshot: "Device approved"); Phase 1
login regression via the /link sign-in; SSO launcher arc on-device
(screenshot); LTE shelf arc (sync 403→cleared, emit, swipe, journal —
ground truth above).
