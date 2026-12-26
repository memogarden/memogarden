# A2 spec — generator env-preservation via drop-ins (PL-3, part 2)

**Repo:** /home/kureshii/memogarden (root) · **Worktree:**
~/.wt/memogarden/generator-env · **Branch:** feat/generator-dropin-preservation

**Ruled intent (operator, PL-3 approved):** a reinstall must never again
silently drop operator env (the 12-23 hand-edit trap: the generator emits
two `MEMOGARDEN_BINDS` slots at ~:85 and no `MEMOGARDEN_SCOPE_ENFORCEMENT`
line, so reinstall reverted scope enforcement + dropped the LAN bind).

**Read first:** `/home/kureshii/memogarden/scripts/install-user-service.sh`
(fully); the live unit `~/.config/systemd/user/memogarden.service` (its
header + env lines — READ ONLY for reference); sysinfo
`systemd/user/memogarden.service` (tracked copy — READ ONLY, parent owns
sysinfo edits); `systemd/user/README.md` (sysinfo — read for conventions).

**Changes (all inside the worktree):**
1. Generator gains env-preservation: before writing the unit, read the
   EXISTING live unit (if any) + existing
   `~/.config/systemd/user/memogarden.service.d/*.conf` drop-ins; collect
   env lines the generator does not itself own (today that would be
   `MEMOGARDEN_SCOPE_ENFORCEMENT=1` and the third bind slot inside
   `MEMOGARDEN_BINDS` — preserve the OPERATOR-ADDED bind entries by
   keeping the operator's full `MEMOGARDEN_BINDS` value as-is in a
   drop-in when it differs from what the generator would emit); write
   them to `memogarden.service.d/local-overrides.conf` with a header
   comment ("operator overrides — preserved by install-user-service.sh
   <date>; delete lines here to drop them").
2. Do NOT emit `MEMOGARDEN_SCOPE_ENFORCEMENT` (the flag is retired by the
   A1 code-default slice — the api ignores it now).
3. Bind slots stay as they are (loopback+platform+LAN handling flips in
   Phase 1, NOT here — this slice is behavior-neutral on binds).
4. Add a `--print-only` flag: generate everything to stdout / a temp dir
   without touching the live unit, for safe verification.
5. Update the script's header comment documenting the drop-in convention.

**Verification (no live changes):** run with `--print-only` against the
current live state and show that (a) the generated unit matches the
generator's owned lines, (b) `local-overrides.conf` captures the
operator-added env (SCOPE_ENFORCEMENT + the full operator MEMOGARDEN_BINDS
if it differs), (c) idempotence — second run changes nothing. Paste the
diff of generated output in the report. Do NOT edit the live unit,
sysinfo, or anything outside the worktree. **No deletions outside the
worktree.** Push the branch.

**Report:** commit hash, the --print-only output (trimmed), files touched,
and any live-unit lines you were unsure about preserving.
