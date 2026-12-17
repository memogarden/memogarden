# Terrarium save-page — P2 phase report (of record)

Executed 2026-12-17. Sessions worktree branch `feat/save-page`, commit **7d1a23f**
(on 59e2676, pushed). Implementation via fresh-context subagent; parent review +
both suites + commit.

## Gates
- Python: 71 → **78 passed** (api venv, pytest from worktree ROOT).
- JS: 289/289 → **290/290** (stable ×3).

## Delivered
`save_page` agent verb end-to-end: daemon `DISPATCH_VERBS` + `VERB_TIMEOUTS
60.0`; shell route (gate(params.tab) → withTimeout → `tabs.savePage({tab,
name, mode||'mhtml', annotations: params.annotation})`, result passthrough);
`BridgeAgent.save_page(session, tab, *, mode='mhtml', name=None,
annotation=None)` + usage + `_scan_flags` (JSON annotation parse-error →
usage); actor NEVER a verb param (P1 shared seam).

## Decisions of record (parent-ratified micro-choices)
(a) shell-side `VERB_TIMEOUT_MS.save_page = 60000` — the async route-case
idiom needs a per-verb budget; spec named only the daemon table.
(b) CLI `_timeout=70.0` pads the daemon's 60s (screenshot +10 pad class).
(c) Mode validation = planner `modeFor` throw surfaced by handleReq's
non-refused error shape — no router-side duplicate check.
(d) CLI does no client-side `--mode`/dict-ness validation (sibling-flag
precedent; shell is the authority).

## Anchor drift
None material (line shifts only). Noted pre-existing imprecision left
untouched: bridge.cjs header comment lists an incomplete dispatch-verb set
(missing scroll/annotate_next_download).
