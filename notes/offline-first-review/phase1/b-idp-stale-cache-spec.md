# Spec B — OF-21 IdP discovery/JWKS bounded-stale cache (Phase-1 ride-along)

**Repo:** memogarden-api · **Worktree:** `~/.wt/api/phase1-idp-stale` ·
**Branch:** `feat/offline-idp-stale-cache` (already created + registered)

**Read first (ground truth on disk):**
1. `notes/offline-first-review/PHASE1-BRIEF.md` — step 6 ride-along: "OF-21
   (IdP lane stale-cache serving: serve discovery/JWKS from bounded-stale
   cache on fetch failure; offline-friendly K1 failure surface)".
2. `notes/offline-first-review/rulings-of-record.md` §R2 + the OF-09 sweep
   amendment A9 — the IdP is the **online-enhancement plane**: its
   unreachability must never degrade localhost/LAN operation.
3. `api/middleware/idp.py` — the entire lane lives here:
   `_fetch_json` (~113-117, stdlib urlopen, named UA, 10 s timeout),
   `get_discovery` (~123-170, module cache `_DISCOVERY_CACHE` with
   `fetched_at`, TTL 300 s, failure → `ServiceUnavailable`
   `idp_unavailable`), `get_jwks_set` (~176-212, module cache
   `_JWKS_CACHE` with `fetched_at`, TTL 300 s, one cache-bypassing refresh
   on unknown-kid via `_signing_key_for` ~262-282, failure → normalized
   `jwt.InvalidTokenError("IdP JWKS unavailable: …")`).
4. `tests/test_identity_idp.py` — the lane's test file (fixtures
   monkeypatch the discovery/exchange boundary; see
   `test_jwks_fetch_uses_own_ua_no_pyjwkclient_network`,
   `test_signing_key_refreshes_on_kid_miss`,
   `test_signing_key_unknown_kid_normalized`).

**Mission:** on IdP fetch failure, serve the cached discovery document /
JWKS set when it is **bounded-stale**, instead of failing:

- Add a module-level constant in `idp.py`:
  `_IDP_STALE_CACHE_SECONDS = 7 * 86400` with a short comment: own IdP,
  rotation under our control and rare; covers multi-day WAN loss;
  beyond the bound the existing error surfaces apply unchanged.
- `get_discovery`: wrap the fetch — on failure (any exception escaping
  `_fetch_json` for this call), if a cached doc exists **for the same
  issuer key** and `fetched_at` is within the stale bound, log (info:
  serving stale discovery, age seconds) and return it with semantics
  identical to a fresh doc; otherwise raise the existing
  `ServiceUnavailable` surface unchanged. Success path, TTL, keying and
  issuer-mismatch checks all unchanged.
- `get_jwks_set`: same pattern — on failure, serve the cached
  `jwk_set` if within the bound (info log), else the existing normalized
  error unchanged. This includes the `refresh=True` unknown-kid refetch
  path: a failed refetch with a within-bound cache serves the stale set
  (token validation then proceeds exactly as with a fresh set).
- Do NOT touch `exchange_code` (interactive token exchange — offline
  login already fails at the IdP redirect; out of scope) and do NOT
  change any HTTP status codes, error codes, or the named-UA fetch
  helper.

**Tests:** extend `tests/test_identity_idp.py` (monkeypatch `_fetch_json`):
- discovery fetch fails, cache within bound → stale doc served, no raise;
- discovery fetch fails, cache beyond bound → existing
  `idp_unavailable` 503-mapped surface unchanged;
- JWKS fetch fails, cache within bound → token validation succeeds with
  the cached key (end the assertion at `get_jwks_set`/signing-key level
  or a token verify — your choice, keep it hermetic);
- JWKS fetch fails, cache beyond bound → "IdP JWKS unavailable" surface
  unchanged;
- a successful fetch resets `fetched_at` (stale clock starts fresh);
- unknown-kid refetch failing with a within-bound cache → stale set
  served.
Extend, do not delete, existing tests; keep fixtures hermetic (no real
network).

**Constraints:** worktree-only writes (`~/.wt/api/phase1-idp-stale`). Run
the FULL suite: `./run_tests.sh --format=md --tb=no -q` from the worktree
root (script uses the primary checkout's venv + puts the worktree on
PYTHONPATH — plain `poetry run pytest` will NOT; use the script). **No
deletions anywhere; no `rm -rf`; no kill/pkill; no git push (parent
merges); no memory-file writes.** Shell discipline per house rules. If
anything forces a change outside memogarden-api, STOP and report.

**Report:** files changed, the exact stale-bound semantics implemented
(including what happens on the kid-miss path), test counts before/after,
full-suite verdict (paste the summary block), and any deviations from
this spec with reasons.
