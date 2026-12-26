# A1 spec — scope enforcement: code-default ON, env gate retired (PL-3, part 1)

**Repo:** /home/kureshii/memogarden/memogarden-api · **Worktree:**
~/.wt/memogarden-api/scope-default · **Branch:** feat/scope-enforce-default

**Ruled intent (operator, 2026-12-26, PL-3 annotation):**
> "Let's switch to having scope enforcement on by default (expected
> behavior), with a run flag that can disable it. Disabling via config
> file or env var deferred for when needed (we don't want to make it easy
> to disable scope enforcement yet; this seems like a footgun for users)"

**Read first:** sysinfo `incidents/2026-11-28-scope-enforcement-flip.md`
(the flip: env var opt-in, 11-28); `grep -rn MEMOGARDEN_SCOPE_ENFORCEMENT
/home/kureshii/memogarden/memogarden-api` (every read site); the scope
tests (grep the test suite for the gate); `docs/configuration.md` env row
(in the ROOT repo docs/ — root-repo edit is NOT yours; note it for parent).

**Changes:**
1. Enforcement becomes **unconditional default ON**: remove the env-var
   gate path. If the env var is present at startup, log ONE warning line
   ("MEMOGARDEN_SCOPE_ENFORCEMENT retired 2026-12-26; enforcement is
   always on — see rulings-of-record Phase-0 PL-3") and ignore it.
2. Do NOT build the disable mechanism (launch-flag design is deferred by
   the operator). A code comment marks the intended extension point.
3. Tests: the gate's off-tests become default-on assertions (unscoped
   read/write/enter = 403 regardless of env); keep/extend the RFC-011
   verification matrix (403 read/write/enter gates, unscoped-scope 200s,
   no mutation). Any test that sets the env var to simulate "off" is
   deleted or inverted — deletion of TEST FILES in your own worktree for
   this purpose is allowed and expected; nothing outside the worktree.
4. `docs/configuration.md` lives in the ROOT repo — do not edit; list it
   in your report as a parent follow-up.

**Gates:** `./run_tests.sh` fully green (report the counts); grep proves
no code path reads the env var for behavior. **Do NOT restart the live
service** (parent handles deploy + unit-line removal AFTER this merges).
**No deletions outside the worktree. No force-push. Commit per repo
conventions; push the branch.** Shell discipline: no kill/pkill chains.

**Report:** commit hashes, test counts, every file touched, the
warn-line wording, and any surprise found in the gate's read sites.
