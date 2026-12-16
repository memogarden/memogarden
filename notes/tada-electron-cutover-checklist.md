# tada Electron cutover checklist (slice 5.1) — OPERATOR-EXECUTED

Delivered with slice 5.1 (tada `main` `2f3bb53`), **amended 2026-12-14** by
the operator rulings of record: apex overlap window
(`notes/tada-electron-companion-fact-drain-ruling.md`), webapp write lane +
Core-era flip + reminder gate (`notes/webapp-write-lane-design.md` §8–§9).
This file is the durable checklist; the flip runbook itself is built by the
5.1b+5.1c session (flip tooling, operator-executed).

**Gate stack before ANY retirement step** (all must be green):
1. 5.1b+5.1c landed + merged (fact-drain, companion viewer, write lane,
   flip tooling).
2. Reminder lane LIVE (phone reminders) — `tada.service` does not retire
   before this. Billy has no reminders and is unaffected by this gate.
3. Operator notified + gives the go (explicit notify-me gate).
4. Operator has lived in the Electron app and/or new PWA (a few days).

Normative ordering rule: **the flip and `tada.service` retirement are ONE
cutover moment** — a flip while the old backend is alive would create three
write-truths and instantly diverge the old store.

## 0. Pre-flight (do at the start of cutover day)
- [ ] BUILD TRAP: never `npm run build` in `~/ngjunsiang/tada` (the live
  unit serves `packages/web/dist` per-request, no-cache — a build ships
  prod instantly). Build in a registered worktree only.
- [ ] Mint a FRESH short-scoped Access API token (old cleanup token is past
  its window); keep local-only; delete after the Access step.
- [ ] Baseline snapshot: `systemctl --user status tada.service`,
  `curl -s http://127.0.0.1:7427/health`, Access dashboard count for the
  tada hostname (SECURITY-INVENTORY lists main + "tada pwa install assets"
  bypass; the decision memo said 3 — verify live).

## 1. Electron + migration live-verify (no prod changes)
- [ ] Worktree: `npm ci && npm run build`.
- [ ] Real-store migration (source stays read-only; recipe:
      `notes/tada-electron-migration-verification-recipe.md`):
      `npm run migrate -- --source ~/.local/share/tada --target ~/.local/share/memogarden/tada`
      then `npm run verify-migration -- …` — expect exit 0, ~12,946 files,
      0 mismatches, vapid/subscriptions excluded; idempotent re-run
      `migrated: 0`.
- [ ] Launch `npm run electron`; PlatformPanel → URL `http://127.0.0.1:7400`
      → enroll → approve in console (operator.ngjunsiang.me) → claim;
      verify `credentialBackend` = kwallet (never basic_text); drain now →
      pending 0; live-use (reminders, TickTick, offline capture).
- [ ] (Deferred-acceptable) desktop PSS re-measure on the real desktop —
      informational only.

## 2. Companion overlap (BEFORE any retirement)
- [ ] Operator stands the apex: ~~tunnel ingress `ngjunsiang.me →
      http://127.0.0.1:7400` (backup `config.yml.bak-cutover-YYYYMMDD`) +
      `cloudflared-tada` restart; `[platform] hostnames +=
      "ngjunsiang.me"` in config.toml (backup) + `memogarden.service`
      restart~~ **SUPERSEDED 12-16 (mg-host consolidation ruling): no
      apex routing needed — the companion is hosted at
      `mg.ngjunsiang.me/apps/tada/` (already live + launcher-listed).**
      **No Access app needed** (platform BFF login is the gate).
- [ ] Install the new PWA at `mg.ngjunsiang.me/apps/tada/` on devices; verify
      login + viewer reads (Core mirror is fresh — the old importer is
      still running).
- [ ] Overlap window: OLD PWA (`tada.ngjunsiang.me`) stays the capture +
      reminder surface until the flip. Do NOT uninstall it yet.

## 3. Mirror sweep + caller retirement (pre-flip)
- [ ] Zombie/stale-mirror sweep BEFORE importer retirement: last importer
      run, then reconcile Core's tada Task/Recurrence/Event mirror vs the
      store; record final importer state. (The 32 zombie Transactions + 6
      ghost edges are BILLY-side — slice 5.2's checklist.)
- [ ] Deregister `providers/tada-importer` (hourly `memogarden-ingest.timer`
      keeps running for other providers).
- [ ] Retire the TickTick→tada 21:30 automation (the lane now lives in the
      app).

## 4. FLIP + retirement (one cutover moment; notify-me gate first)
- [ ] Reminder lane LIVE and verified on the phone (gate).
- [ ] Operator gives the explicit go (notify-me gate).
- [ ] Run the flip (operator-executed, 5.1c tooling): full-drain gate green
      (pending == 0, deferred == 0, snapshot facts complete) → flip: Core
      becomes write truth; webapp write lane ON; desktop §6 demoted to
      cache; **old backend store FROZEN**; importer already retired.
- [ ] OLD PWA dies here (its backend is frozen) — uninstall old, keep new.
- [ ] `systemctl --user disable --now tada.service`; delete wrapper
      `~/.local/bin/tada` + env key
      `~/.config/memogarden/agents.d/tada-serve.env` (retires `/cmd`,
      `/reload`, `/sync/ticktick`, `/events`, `/push/*`, `/notify/stale`,
      web-push). Verify port 7427 freed. DO NOT touch
      `~/.local/share/tada/` (retained until step 6).

## 5. Access + tunnel
- [ ] Delete ALL tada Access apps by UUID (fresh token; verify count).
- [ ] Remove `tada.ngjunsiang.me → http://127.0.0.1:7427` ingress line
      (backup) + `cloudflared-tada` restart; verify siblings healthy;
      tada.ngjunsiang.me now dead (expected).

## 6. Records + retention
- [ ] Sysinfo incident `incidents/2026-12-XX-tada-electron-cutover.md`
      (readly/artilab template; include the flip outcome + reminder-lane
      notes). SECURITY-INVENTORY: 7427 retired, tunnel line removed,
      Access count updated, tada.service row → retired. systemd README:
      note the repo unit mirror was synced to canonical in tada `2f3bb53`.
- [ ] Keep `~/.local/share/tada/` on disk untouched until you confirm
      success (separate explicit deletion later).

## Rollback (any point before step 5)
- Pre-flip: nothing has changed on prod — stop.
- Post-flip pre-retirement: Core is write truth and the old store frozen —
  rollback = operator decision to resurrect Phase W (re-enable
  tada.service, re-point clients); do NOT unfreeze the store casually —
  the drain remap already maps everything to Core.
- Tunnel/Access: restore ingress line from backup + recreate Access apps
  (or defer deletion until step 5 confirms).
- Electron + new PWA run side-by-side with the old world until the flip
  (own store root / own origin; zero ports).
