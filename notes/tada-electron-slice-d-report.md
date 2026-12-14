# tada Electron vertical — Slice D report + slice 5.1 completion (E2E ×2 green, merge `2f3bb53`)

Persisted 2026-12-14. Worktree `/home/kureshii/memogarden/.wt/tada-electron` (branch `feat/electron-vertical`), merged to tada `main` `2f3bb53` (no-ff) and pushed to `github.com/ngjunsiang/tada`. Primary checkout received the merge as a git operation only — **no build in the primary checkout**; `packages/adapters/src/serve.ts` and `scripts/sync-ticktick.mjs` are byte-identical to pre-merge (`2f276b9`), so the live `tada.service` (:7427) serves the same dist and reads the same script as before the merge.

## Deliverables (commit `8dd4d0e` + `363aa34`)

1. **`scripts/e2e-scratch/{boot.sh,api_scratch.py}`** — artilab-precedent scratch platform harness on `127.0.0.1:17400` (platform) + `127.0.0.1:18600` (legacy), busy-port refusal, colon-anchored prod-port guard (7400/8600/7427/7428/7429/7430/5000), scrubbed `env -i`, scratch root `~/.cache/memogarden-tada-e2e`, gunicorn killed only via `$SCRATCH/gunicorn.pid`.
2. **`scripts/e2e-electron.mjs`** — 13-step Playwright `_electron` E2E (`npm run e2e:electron`): S1 `electron_major` gate (exit 2 + pacman guidance) · S2 migration + Document-2 verifier + idempotent re-run · S3 security posture (`app://tada` secure context, no `require`/`process`, Appendix-A levers, spellchecker off, **0 TCP listeners**, PSS per-process) · S4 offline authoring + opId replay · S5 RFC-018 native enrollment via the real `PlatformPanel` UI + real OS keyring · S6 topological drain + `remap.json` `core_*` + Core-side `refs.tada`/`drain`/no-`app_local` verification · S7 `SIGKILL` mid-drain crash-resume (replayed 1, duplicates 1, exactly 1 Core entity) · S8 §7.2 offline drained-edit fail-closed + online Core `op:"edit"` + cache refresh · S9 `instance_id` mismatch fail-closed → confirm gesture → drain · S10 notification sweep (task + virtual `series|<uid>|<start>` fire) + retract on done · S11 in-app TickTick sync (store-direct, zero `/reload`) · S12 `destroy()`-don't-hide clean exit 0 · S13 zero pageerrors/console errors/legacy HTTP+SW requests.
3. **README.md** — "Electron desktop app (MemoGarden client platform)" section (layout, electron41 requirement + `electron_major: ">=41 <43"`, `npm run electron`, `npm run migrate` + `npm run verify-migration` with the pre-written recipe pointer, `npm run e2e:electron`, `tada serve` stays until operator cutover).
4. **Genuine bugs the E2E caught and fixed** (with regression coverage via the E2E + full unit suite):
   - `packages/electron/src/main.ts`: `REPO_ROOT` resolved one directory too shallow (manifest `electron_major` gate silently no-oped) AND an `await` before `disableHardwareAcceleration()`/`registerSchemesAsPrivileged()` hit Electron's "can only be called before app is ready" boot crash. Fix: static electron import, sync manifest read for the early gate, levers + scheme registration before any `await`, `electron_major` validated before `setPath('userData')`/single-instance lock/store open.
   - `packages/electron-shell-template/src/shell.ts`: same ready-race defended — levers + scheme registration skipped when `app.isReady()` is already true (host pre-applied).
   - `packages/electron/src/tada-store.ts`: §7.2 read-only-rollover flag was a plain instance field and **leaked across concurrent async contexts** (S8 caught a drained record's offline `edit` silently succeeding when the launch drain raced it). Fix: `AsyncLocalStorage<boolean>` scoping.

## Verification

- **E2E ×2 consecutive full green runs** (logs `/home/kureshii/.cache/tada-e2e-run{1,2}.log`, ~14.5 s each): **13/13 PASS each run**. Enrollment used the real OS keyring (`electron-safe-storage:kwallet6`; `TADA_ELECTRON_ALLOW_BASIC_TEXT_KEYRING` never set; vault ciphertext-only). Scratch torn down after each run (ports free, zero scratch processes).
- **Full unit suite after the fixes**: **698/698 PASS** (core 88, adapters 82, appkit 61, shell-template 46, electron 55, web 366).
- **Merge gate**: tests + scratch live-check both green → merged `feat/electron-vertical` (5 commits + pyc hygiene) into tada `main` with `--no-ff` (`2f3bb53`), pushed (`2f276b9..2f3bb53`, 6 commits, all from this session; `awt list` had no other claims).

## PSS measurement (honest note)

Run 2 total **281.1 MiB** across the 6-process tree under xvfb with Playwright attached (main 116.4, zygotes 10.2+10.3, gpu/network-ish 27.3+32.1, renderer 84.6) — above the Appendix A ~100–150 MB/app target as measured. The measurement includes Playwright's debug instrumentation and a virtual framebuffer; re-measure on the real desktop (smem or `/proc/<pid>/smaps_rollup`) before judging the target. Main+renderer dominate; the levers are wired and the `--js-flags` caps are applied.

## Deferred / operator-gated (documented, not executed)

- **Cutover** (Access teardown, tunnel re-point/retire, `tada.service` + wrapper + trigger-key retirement, real-store migration run, importer deregistration, zombie/mirror sweep, sysinfo record) — operator-gated; checklist delivered with the slice-5.1 completion report.
- **Shell-template + appkit extraction**: durable home proposal = `~/memogarden/memogarden-appkit` (`templates/electron-shell/` inside it) before slice 5.2 (billy); structural repo creation awaits operator lookover. Both packages currently live in tada `main` as zero-`@tada/*`-import workspace packages (`packages/appkit/`, `packages/electron-shell-template/`), extraction-ready.
- **Snapshot Soil-fact drain gap**: `/mg/drain` v0.1 is entities-only; tada's 2,341 snapshot journal rides `app_local/` 100% locally. An idempotent fact-drain lane is a platform-side follow-up (tracked in the phase memory).
- **Reminder re-enrollment gesture** for the 4 web-push devices + cross-device live-sync story — deferred per the decision memo to the cutover memo.
- **PSS target** — re-measure on real desktop (above).
