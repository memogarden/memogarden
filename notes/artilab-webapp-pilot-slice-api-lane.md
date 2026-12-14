# Artilab Webapp Pilot — Platform API Lane Slice (Option A)

**Date:** 2026-12-14
**Session of record:** Operator post-cutover AUQ 2026-12-14 (artilab option A; spec §11.1 annotation; long-term `/mg` absorption tracked as `memogarden-api#110`; decision memo `notes/artilab-webapp-pilot-decision-memo.md`).
**Ruling:** "the `/api` reservation protects the API's OWN surface, not a wall against first-party apps; `/mg` verb extensions absorb these families eventually (`memogarden-api#110`)."
**Worktree:** `/home/kureshii/memogarden/.wt/api-platform-lane`
**Branch / Commit:** `feat/platform-api-lane` @ `1b33902` (parent `7574540` on `memogarden-api` `main`)

## The Edit

Two files changed, zero auth-layer edits, zero artilab/system/utils changes:

1. **`api/middleware/platform.py`**
   - Added `SERVED_API_PREFIXES = ("/api/v1/artifacts", "/api/v1/documents", "/api/v1/chains")` immediately below `RESERVED_DEFENSIVE`, documenting the 2026-12-14 ruling, spec §11.1 annotation, and `memogarden-api#110` retirement path.
   - Updated `_platform_guard()` step 3 (reserved-path router) to pass exact matches and subpath segments (`path == prefix or path.startswith(prefix + "/")`) through to Flask routing. Using a segment-boundary check ensures sibling names like `/api/v1/artifacts-evil` or `/api/v1/documents2` never leak past the guard.
   - `RESERVED_DEFENSIVE` and `SLUG_RESERVED_NAMES` are untouched: `"api"` stays slug-blocked, and all other `/api` paths (`/api`, `/api/other`, `/api/v1/transactions`, `/api/v1/recurrences`, `/api/v1/providers`, `/api/v1/runs`, `/api/v1/operator/*`, etc.) retain the 404 `"unreserved top-level path"` response.

2. **Auth-layer verification (no changes required)**
   - `api_v1_bp.before_request` (`api/v1/__init__.py`) calls `decorators._authenticate_request()`, which routes platform-surface requests through `_authenticate_web_session()` (validating `mg_app_session`, enforcing `X-MG-CSRF` + same-origin `Origin` on `POST`/`PUT`/`PATCH`/`DELETE`, setting operator sovereignty `g.grants = None`, and flagging rolling renewal for `_platform_session_renew`).
   - Verified one subtlety: every route handler in `api/v1/{artifacts,documents,chains}.py` also explicitly calls `decorators._authenticate_jwt()` for operator-only enforcement. Phase 2 already widened `_authenticate_jwt()` to accept the BFF session cookie on the platform surface (while rejecting `X-API-Key` and never consulting the cookie off the platform surface), so all 7 gated artilab route families work end-to-end with zero auth-layer changes.

3. **`tests/test_platform_surface.py`** (5 new tests, real Flask test client + real SQLite DB, no mocks)
   - `test_served_api_prefixes_pinned`: pins `SERVED_API_PREFIXES` to the exact 3-tuple (drift guard) and confirms `"api"` remains in `RESERVED_DEFENSIVE` and `SLUG_RESERVED_NAMES`.
   - `test_served_api_artifacts_cookie_auth_and_csrf`: verifies unauth 401 `missing_auth`, API-key rejection (401), valid BFF session cookie 200 on `GET /api/v1/artifacts`, 403 `csrf_failed` on `POST /api/v1/artifacts/<uuid>/flag` with missing or wrong `X-MG-CSRF` (raised in auth before route body), and 404 `ResourceNotFound` when valid CSRF reaches the handler.
   - `test_served_api_documents_and_chains_prefixes`: verifies unauth 401 `missing_auth` and authenticated 200 / handler `ResourceNotFound` 404 (never router 404) across `/api/v1/documents`, `/api/v1/documents/<uuid>`, `/api/v1/chains/<uuid>`, `/api/v1/artifacts/<uuid>/spans`, and `/api/v1/artifacts/<uuid>/file`.
   - `test_unadmitted_api_paths_remain_404_on_platform`: verifies defensive 404 `"unreserved top-level path"` (both unauth and with a valid session cookie) for `/api`, `/api/other`, `/api/v1/transactions`, `/api/v1/recurrences`, `/api/v1/providers`, `/api/v1/runs`, `/api/v1/operator/triage`, and prefix-boundary probes (`/api/v1/artifacts-evil`, `/api/v1/documents2`, `/api/v1/chains_extra`).
   - `test_served_api_surface_isolation_port_and_host`: exercises `PLATFORM_SURFACE=None` auto-detection across `:7400` (SERVER_PORT), configured `platform_hostnames` Host header, and legacy `:8600` (proving legacy never consults `mg_app_session`, keeps Bearer JWT working on `/api/v1/artifacts`, and keeps `/api/v1/transactions` live).

## Test Evidence

Executed via the standardized worktree-aware runner `/home/kureshii/memogarden/.wt/api-platform-lane/run_tests.sh`:

### Full API suite (post-edit)
```
1211 passed in 132.81s (0:02:12)

### Test Summary

**Status:** PASSED
**Tests:** 1211 passed
**Duration:** 132.81s
**Test Run ID:** 20261214-093041
```

### Targeted platform-surface suite (post-whitespace trim, pre-commit)
```
tests/test_platform_surface.py ...................                       [100%]
============================== 19 passed in 1.44s ==============================

### Test Summary

**Status:** PASSED
**Tests:** 19 passed
**Duration:** 1.44s
**Test Run ID:** 20261214-093451
```

`ruff check` on both modified files and `git diff --check` both passed cleanly. Primary checkout `/home/kureshii/memogarden/memogarden-api` untouched.
