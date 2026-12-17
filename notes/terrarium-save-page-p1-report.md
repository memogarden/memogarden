# Terrarium save-page — P1 phase report (of record)

Executed 2026-12-17. Sessions worktree branch `feat/save-page`, commit **59e2676**
(on e6c15ff, pushed). Implementation via fresh-context subagent; parent review +
tests + commit.

## Gate
- JS suite: baseline 268/268 → **289/289** (+21; 17 in new save-page-capture.test.mjs).
- Pre-existing flake (lifecycle.test.mjs:270-282 same-second collision pin) now
  fires ~2/9 full runs under the +1-file parallel schedule (was ~1/4; clean tree
  under CPU load flakes too — NOT a P1 regression; agent quantified both trees).
  Hardening = separate slice suggestion for the P5 record.

## Delivered
`tabs.savePage({tab?,name,mode,annotations?})` = the single three-mode
orchestration: planner pre-pick (R3), ONE actor resolver via `controlOf`
(R4/#31), custody-shape events + `capture:'save_page'`/`mode`/annotations,
`note` RETIRED; html+assets enumerates `<picked-stem>_files` recursively after
the promise (`listResourceFiles`, ENOENT/ENOTDIR = legit zero-resource); main-
first-then-resources order; prep-before-emit so enumeration failure leaves no
partial event set; failure = `save_page_failed` + cleanup (partial main
unlinked, file-free resources dir removed) + reject. `onSaveCaptured` hook →
main wires `tracker.done` + custody-shape broadcast mirror (drain trigger).
Resolves `{ok, mode, filename, filenames, resources}` for the P2 verb.
Smoke e2e updated (instant-path block → `{mode:'html+assets'}` + capture/mode
contract + no-`note` assert).

## Decisions of record (parent-ratified)
1. Enumeration BEFORE first emit; on enumeration failure the written main file
   is also unlinked (presence-as-queue would drain event-less files as junk).
2. Failure event named `save_page_failed` (load_failed-grade, retagged).
3. Cleanup: resources dir removed only when it holds zero regular files;
   real resource bytes never destroyed (documented residue; retry re-picks).
4. Failed captures feed the tracker nothing (not even failed rows).
5. **provisional(2026-12-17) RESOLVED**: saves do NOT auto-open the downloads
   pane — auto-open stays will-download-only; the modal is the operator's
   feedback surface. Implemented + source-scan pinned.
6. Planner gained exports `modeFor` (throw-on-unknown contract) +
   `listResourceFiles` (recursive walk, deterministic order, symlinks
   unfollowed) — beyond P0's four, both P1-spec'd.

## Anchor drift
All re-verified at 59e2676; none blocking (scaffold was :1300 post-P0;
controlOf :460-463; main.cjs +12 further).
