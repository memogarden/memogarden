# Slice spec — api#114: bcrypt 72-byte truncation → sha256-pre-hash + legacy dual-verify

Status: **LANDED + DEPLOYED 2026-12-30** (api merge `3a48508` on main; branch
`fix/api114-bcrypt-prehash` `11f9842`+`4151076`; suites 1695 api + 404 system;
scratch live check ALL PROBES PASS; op-authorized restart shipped it bundled
with W2 — post-restart live auth check 200 legacy loopback / 200 platform
loopback / 200 public front; api#114 CLOSED). Authored 2026-12-30, parent session:
memogarden-f40cb8d6f24299e1.
Worktree (removed post-merge): `/home/kureshii/.wt/api114-bcrypt-prehash`
(memogarden-api, branch `fix/api114-bcrypt-prehash`, base = `2ad7002` = api main).
Repo lanes: **memogarden-api ONLY** — memogarden-system has no bcrypt; no system-side change, no joint-PYTHONPATH recipe needed.

## Problem (api#114, verified against repo)

bcrypt truncates its input at 72 bytes. In the 109-char key format
`mg_sk_agent_<32-hex id>_<64-hex secret>` (45-char prefix incl. separator, 64-char secret),
the bcrypt window covers prefix + first 27 secret chars; the **last 37 secret chars are
hash-invisible**. Legacy 76-char keys already had 4 invisible chars. Demonstration
(api#114): tampering a beyond-window secret char still authenticates.

## Ruling of record

Ruled approach = **sha256-pre-hash before bcrypt + legacy dual-verify on auth**
(new mints pre-hashed; verification tries pre-hash then legacy direct).
Source: operator STATE handoff 2026-12-30 + memory `memogarden-w2-delta-integrity.md`
("plan = sha256-pre-hash + legacy dual-verify …"). Schema-compatible, invalidates
nothing at rest.

## Design (pinned decisions)

All changes in `api/middleware/service.py` — the bcrypt choke point (module header:
"Confines bcrypt dependency to this module only"). All callers delegate and inherit:
`api_keys.py` (`hash_api_key`/`verify_api_key`/id-routed fast path), `enrollments.py`
(claim tokens, line 509/921/1147), `api.py` password change (lines 283/290),
`verify_credentials` (login).

1. `hash_password`: pre-hash = `hashlib.sha256(password.encode("utf-8")).hexdigest()`
   (64 ASCII chars), bcrypt the **hexdigest UTF-8 bytes**.
2. `verify_password`: dual-verify — try `bcrypt.checkpw(sha256 hexdigest bytes, hash)`
   first (new mints); if False, fall back to `bcrypt.checkpw(raw password bytes, hash)`
   (legacy hashes at rest). Sequential, no exception handling needed (checkpw returns bool).
3. Work factor: unchanged (12 / config; tests override to 4 via conftest).

### Encoding ruling: hexdigest, not raw digest bytes

Raw 32-byte digests can contain 0x00; bcrypt's 72-byte window + cross-implementation
NUL-handling makes raw-digest bcrypt fragile. hexdigest = 64 ASCII bytes, no NULs,
deterministic, fits the 72-byte window with margin. All bytes of any input length now
feed the hash — the demonstration tamper is closed.

### Ordering + cost note

Pre-hash try FIRST. New mints: single checkpw. Legacy-hash keys: 2× checkpw per verify
until rotated; api#113 id-routed fast path pays this per request for legacy-hash keys —
acceptable at operator scale, disappears at rotation (re-mint). No forced rotation.

## Scope

- TOUCH: `api/middleware/service.py` (two functions + module docstring), tests.
- NO schema change, NO migration, NO rotation forced. Stored hashes keep the `$2b$…` shape.
- DO NOT touch `api_keys.py` / `enrollments.py` / `api.py` (they delegate and inherit).
- DO NOT add bcrypt import anywhere outside service.py; hashlib is new in service.py.

## Test matrix

New file `tests/test_bcrypt_prehash.py`:
1. Round-trip: hash_password → verify_password True (short + >72-byte inputs).
2. >72-byte input: change any byte beyond 72 → verify False (pre-fix this authenticated
   as the original — the bug shape).
3. Legacy compat: hash constructed by raw `bcrypt.hashpw(input_bytes, gensalt)` DIRECTLY
   (bypassing the module) → verify_password(input, h) True via fallback; wrong input
   (differing WITHIN the first 72 bytes) False. NOTE: an input differing only beyond
   byte 72 still authenticates against a LEGACY hash — that information is not in the
   legacy hash; the property closes only for new mints. Do NOT write a test expecting
   legacy-hash beyond-window rejection.
   Also an api-key-shaped legacy row: verify_api_key(plain, legacy_hash) True.
   Also users-table password flow: verify_credentials True for a legacy-hash user row.
4. api#114 demonstration flipped: mint new-format key via `generate_api_key(key_id=...)`,
   hash via hash_api_key, tamper the LAST secret char (secret index 63) → verify fails;
   in-window tamper (secret index 0) → also fails (sanity).
5. Wrong credential fails on both mint vintages.

Extend `tests/test_api_key_embedded_id.py`:
6. Out-of-window tamper (secret index 63) → 401 (the issue's demonstration, flipped).
   Existing `bcrypt_calls` fixture counts verify_api_key wrapper calls — dual-verify
   happens inside verify_password, so wrapper-call counts are unaffected; run the whole
   file to confirm counts hold (new-mint fixtures hash via module → single checkpw).

## Bans (hooks absent in subagents — embed discipline)

- **NO deletions** of any file or directory (rm / rmdir / unlink / shutil.rmtree /
  os.remove / git clean — ban outright, not merely out-of-scope). Ban outliving the task.
- NO git push, NO merge, NO rebase, NO reset, NO checkout of other branches.
- Touch ONLY: api/middleware/service.py, tests/test_bcrypt_prehash.py (new),
  tests/test_api_key_embedded_id.py (extend). Nothing else in the repo.
- No shell recursion/globs into deletion; commands short and explicit.

## Environment pins

- run tests from the worktree: `./run_tests.sh tests/test_bcrypt_prehash.py tests/test_api_key_embedded_id.py`
  (run_tests.sh uses the primary checkout's venv — deliberate recipe, works because
  memogarden-system is unmodified; plain `poetry run pytest` would use the worktree venv — avoid).
- House style: match service.py's existing docstring style (module docstring + Google-style
  per-function docs with Example blocks).
- Parent runs the FULL suites after review; subagent runs the named files + any file it touches.

## Subagent report (persist + commit on the branch)

Write `<worktree>/notes/api114-impl-report.md` (files changed, test ids + results, any
existing-test updates + why, commit hash), commit both the code and the report on
`fix/api114-bcrypt-prehash`, and return the commit hash + summary in the final message.

## Parent-only steps after subagent (in this session)

1. Parent line-by-line review of the service.py diff + test diff.
2. Full suites: worktree `./run_tests.sh` (api), primary-checkout system suite (untouched
   repo, gate letter). 
3. Scratch live check at `~/ngjunsiang/api114-livecheck-20261230/` (file-backed DBs + real
   Flask app): new mint authenticates; planted LEGACY raw-bcrypt hash authenticates via
   fallback; tampered NEW-vintage key → 401; tampered LEGACY-vintage key → 200 (historical
   property — legacy hashes don't cover bytes 73+; closes at rotation); stored-hash shape
   verified by recomputing hexdigest + raw checkpw both ways. W2 precedent rig is
   referenced for shape; build fresh for this lane.
4. Merge `fix/api114-bcrypt-prehash` → main (api repo), push.
5. Docs rider: roadmap.md + roadmap.html line; issue comment on api#114 (outcome, hexdigest
   ruling, perf note, demonstration flipped).
6. Op-authorized restart bundles W2 + api#114 (ONE restart authorization covering both);
   pre-restart: authenticate an existing prod key; post-restart: same key must still
   authenticate (legacy fallback live in prod).
