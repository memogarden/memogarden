# Readly webapp-mode pilot — spec-alignment review (2026-12-13, read-only subagent)

Verdict: **ALIGNED WITH ADVISORIES** — branch `feat/webapp-mode` @ HEAD vs
client-platform spec §4.1/§11.2/§11.4/§13.1/§13.2. Zero blockers.

## Per-claim (all ALIGNED, file:line evidence in the subagent's report)

1. Manifest §4.1 — all required fields; `[mg_api]` covers every network call
   site (POST /mg + /auth/session only; zero SSE); store:false consistent
   (no drain, no local JSON store); slug passes §4.2.
2. SW discipline §11.2 — registered `/apps/readly/sw.js` scope `/apps/readly/`
   (base.ts + sw-register.ts, tested); broader legacy workers unregistered
   first; Access/health artifacts absent (source-guard + greps); plain-cache +
   re-auth posture.
3. One-origin cache hygiene — only `readly-*` caches; explicit `cacheName` on
   every match; enforced by sw.test.ts.
4. Auth/probe/CSRF §11.4 — 401⇒login vs TypeError⇒outage probe semantics;
   login panel non-blocking, never auto-redirects; X-MG-CSRF double-submit +
   one-shot retry; only the csrf token cached in JS; zero
   localStorage/sessionStorage.
5. Read-state disposition §13.2 — IDB-authoritative per device, flagged in
   landed code (offline.ts header, manifest comment, commit subject);
   subscriptions/entries ride Core live.
6. Scope fence — 35 changed files all in-repo; no api-side changes (the E2E
   harness boots the api app but adds none); no drain/appkit/Electron.
7. Packaging — `<out>/readly/{memogarden.app.yaml, dist/}` exactly matches
   entry.webapp; guards verified.
Extra: no app-scoped credential reintroduced (zero x-api-key in web src; the
browser holds only the operator BFF session).

## Advisories

- **A1** (doc-lag, known-in-flight): the committed README still documents the
  pre-cutover design; the Slice D rewrite must land WITH the §13.2 per-device
  read-state flag. → check on Slice D landing.
- **A2** (wording): offline.ts:9 "cross-device sync **pauses**" — nothing
  pauses; per-device read state is simply not synced. → fixed parent-side.
