# Phase 3/4 phone-E2E runbook (parent-owned)

Target: the Done-means phone pass — the readly PWA at
`https://mg.ngjunsiang.me/apps/readly/` recognizes the live phone
satellite end-to-end on-device (recognition + capability mint +
outbox enqueue + drain-state read). Desktop half = Slice D + parent
Playwright run against the mock rig (impl-spec §5).

## Preconditions

1. Readly integration deployed to the platform
   (`/apps/readly/` serving the vendored satellite surface) — gated
   on op lookover + deploy (UI change → lookover gate). The deploy
   = build `packages/web` + `scripts/package-app.mjs` + copy
   `build/apps/readly` into the platform apps dir (same flow as the
   12-14 artilab cutover; exact destination dir confirmed at deploy
   time).
2. Phone: satellite app installed + listener RUNNING on 127.0.0.1:7401
   (left LISTENING at the Phase-2 smoke; the phone-side UI shows
   LISTENING). USB debugging authorized (ColorOS auto-revokes:
   `lsusb` must show `22d9:2769` before any adb step; op confirms
   installs only — no installs needed here).
3. Phone Chrome: internal CA installed as a user CA (Phase-0
   preinstalled; Chrome-Android honors it for `127.0.0.1` — Phase-0
   results.md (a) PASS; Chrome-Android ignores user-CA name
   constraints, which the CA doesn't need).
4. Op's BFF session on the phone Chrome (login at
   mg.ngjunsiang.me — likely existing).

## Desktop probes (agent-run, over `adb forward tcp:7401 tcp:7401`)

Run only when the phone is plugged in (lsusb check first). CA cert:
`~/.config/memogarden/tls/ca.crt` (absolute path — curl wants
absolute CA paths on this box).

| # | Probe | Expect |
|---|---|---|
| 1 | `OPTIONS /mg-satellite/identity` + `Origin: https://mg.ngjunsiang.me` | 204 + ACAM/ACAH/ACAO/Vary (allowlist accepts the platform origin) |
| 1b | OPTIONS with foreign origin | 404 |
| 2 | GET identity: `Origin` + `nonce=<fresh 48hex>` + `key_id=0155282d105cf53d` | 200 + identity doc; verify offline with the lib (`verifyIdentityDocument`, pin = minted-capability-derived pin; alternatively record the doc + verify later against the minted pin) |
| 3 | `GET identity` with correct `Origin` but `key_id=001115f622565cc8` (a wrong well-formed key_id); then `nonce` in UPPERCASE + wrong key_id | wrong key_id → 404; uppercase+wrong → 404 (gate order O8: 404 never preceded by a nonce 400); then uppercase nonce + the CORRECT key_id `0155282d105cf53d` → 400 |

## Phone steps (op hands-on)

1. Op plugs the phone in (verify `lsusb` shows `22d9:2769` first —
   ColorOS auto-revokes USB debugging).
2. Agent runs `adb forward tcp:7401 tcp:7401` + the Desktop probes
   above (listener alive + allowlist accepts the platform origin).
3. Op opens `https://mg.ngjunsiang.me/apps/readly/` in phone Chrome,
   logged in (BFF session).
4. First handshake attempt = the LNA prompt (foreground document;
   grant it — grant-first-drain-later).
5. In the satellite panel: "Recognize now" → expect RECOGNIZED
   (fresh phone-browser IDB = first contact: mint + pin happen via
   the core lane first, so the pin exists before the handshake).
6. "Mint capability" → expect a capability document (participant
   `readly`).
7. "Enqueue test record" → expect `202 {accepted: 1}`.
8. "Refresh drain-state" → expect pending 1, then after the
   satellite's drain worker ticks (impl:1381-1434 D15 interval)
   pending 0 + fresh `last_successful_drain_at` + `error_state` null.
9. Satellite app UI checks: LISTENING state, no EADDRINUSE,
   foreground-service notification present.

## Server-side confirmation

- The 202-acked record drains to core under participant provenance:
  drain-state `pending_count` → 0 + `error_state` null is the
  lib-visible proof; an op-authorized core read can additionally
  confirm the `app_id=readly` provenance if wanted.
- Desktop-half evidence lands under
  `~/ngjunsiang/satellite-phase3-e2e-<date>/` (screenshots + probe
  captures).

## Failure handling (no rollback needed — additive surface)

- wrong-instance at recognition → the phone browser's fresh IDB does
  first-contact mint+pin from the core lane (no manual pin step); if
  it recurs, check the satellite app's instance identity in its UI.
- mint 401/403 → BFF session expired → re-login; 403
  `satellite_capability_origin_binding` would mean a Referer-path
  problem — should not occur from `/apps/readly/` (same-origin
  fetch); investigate only if it does.
- recognition absent/not-a-satellite → listener dead or LNA denied →
  satellite app UI first, then the desktop probes.
- ALARM (bad signature under right instance) → STOP, capture
  evidence, surface to the operator immediately — never auto-recover
  (§7: ALARM is never auto-recovered; once-per-(port,key_id) per
  session).

Records: docs branch, this file + slice-records.md; Phase 5 folds
the amendment + the four Phase-0 PASSes (spec v0.3 remains FINAL
FOR RATIFICATION).
