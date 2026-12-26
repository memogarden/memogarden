# Spec A — `/-/health` posture fields (binds/mode), offline-first Phase-1 ride-along

**Repo:** memogarden-api · **Worktree:** `~/.wt/api/phase1-health` ·
**Branch:** `feat/offline-health-posture` (already created + registered)

**Read first (ground truth on disk):**
1. `notes/offline-first-review/rulings-of-record.md` §R2 — the ruled mode
   vocabulary: **offline is the default stance** (fully functional, no
   internet assumed); **online is an enhancement** (tunnel/multi-device);
   **degraded = local server impaired, temporary operation only**.
2. `notes/offline-first-review/of09-stance-delta-sweep.md` amendment A8 —
   RFC-007 §3.2 health gains the connectivity-mode axis beside the
   data-health axis; field shape = this worklist item (W4).
3. `api/middleware/platform.py:554-593` — the current `instance_health()`
   handler (route `/-/health`, blueprint `platform_bp`).
4. `tests/test_platform_surface.py:74-97` (`test_health_advertisement` pins
   the exact key set), `tests/test_platform_health_apps.py` (apps
   advertisement tests), `tests/test_health_status.py` (legacy `/health`).
5. `gunicorn.conf.py:28-42` — the ONLY place `MEMOGARDEN_BINDS` is parsed
   today (comma-split; fallback `MEMOGARDEN_BIND`; default `127.0.0.1:5000`).

**Mission:** extend the `/-/health` response (platform.py handler) with two
posture fields:

- `"binds"` — list of `"host:port"` strings reporting the server's
  configured binds. Semantics: mirror `gunicorn.conf.py` parsing exactly —
  split `MEMOGARDEN_BINDS` on commas (strip empties/whitespace); fall back
  to `MEMOGARDEN_BIND`; fall back to the single default
  `127.0.0.1:5000`. This must agree with what gunicorn actually binds in
  production (same env, same parsing). Mechanics your choice; suggested:
  parse in `api/config.py` Settings (one attribute) so the handler stays
  thin.
- `"mode"` — one of `"online" | "offline" | "degraded"` (exactly this
  vocabulary, per R2):
  - `"degraded"` when the server's data-health impairment flag is active
    (the runtime state that puts the api in safe/consistency mode — grep
    `safe_mode` under `api/` to find the in-process accessor; if it is not
    reachable from the handler's context, say so in your report rather
    than inventing a new flag).
  - otherwise `"online"` when an internet-reachability probe succeeds,
    `"offline"` when it fails. Probe semantics: TCP connect (socket) to
    `1.1.1.1:443`, on failure retry `9.9.9.9:443`; 2 s timeout per
    attempt; **never raises**; result cached in a module-level
    `{ts, online}` cache with a 60 s TTL (single gthread worker ⇒
    per-process global is correct). Failure of the probe must not affect
    the rest of the response.
- Keep every existing key (`status`, `instance_id`, `identity_mode`,
  `api_version`, `instance_name`, optional `apps`) byte-identical in
  meaning; add the two new keys. Legacy `/health` (`api/main.py:350-356`)
  stays untouched.

**Tests:** update the pinned key-set assertion in
`test_platform_surface.py::test_health_advertisement` for the two new
keys; add tests covering: binds parsed from `MEMOGARDEN_BINDS` (multi +
single fallback + default), each mode value (monkeypatch the probe; force
and un-force safe-mode/degraded if the accessor permits), probe-failure
never raises, and cache behavior (two calls within TTL hit the probe once).
Extend, do not delete, existing tests.

**Constraints:** worktree-only writes (`~/.wt/api/phase1-health`). Run the
FULL suite: `./run_tests.sh --format=md --tb=no -q` from the worktree root
(script uses the primary checkout's venv + puts the worktree on
PYTHONPATH — plain `poetry run pytest` will NOT; use the script). **No
deletions anywhere; no `rm -rf`; no kill/pkill; no git push (parent
merges); no memory-file writes.** Shell discipline per house rules. If
anything forces a change outside memogarden-api, STOP and report.

**Report:** files changed, response-shape before/after, safe_mode finding
(accessor or "not reachable"), test counts before/after, full-suite
verdict (paste the summary block), and any deviations from this spec with
reasons.
