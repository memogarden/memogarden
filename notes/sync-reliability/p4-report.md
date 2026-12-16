# P4 report fragment — billy 5.2 cutover COMPLETE (2026-12-16)

## 1. Phase status

- P4 — **done and closed**: gate PASS → flip live (2b2a26da) → end-to-end
  proof → recon flip (R2) → importer retired → backend disabled → prefix
  retired → Access/ingress teardown → sysinfo records → sw.js bypass →
  success confirmed → post-success cleanup → slice closed (worktrees
  deregistered + removed, branches -d'd).
- Only open check: the recon automation's 05:00 12-17 run (first under
  the flipped prompt) — watch its digest; zero /cmd calls expected.

## 2. Commits (cutover window)

| repo | commits | pushed |
|---|---|---|
| billy | master 5fb16d6 (= origin; no new commits in P4) | yes |
| memogarden-api | a48acc5 (prefix retirement), ee11a34 (proxy module removal) — main = ee11a34 | yes (a054ce8..a48acc5..ee11a34) |
| memogarden root | 0e06894 (= origin) + 06ebe14 (sw.js canonical notes) | yes |
| sysinfo | 316b890 (cutover records) + SECURITY-INVENTORY bypass-landed follow-up | commit-only (no remote by design) |
| live config/infra | config.toml [apps.billy], flip.json marker, config.yml ingress, worker v51ca64c6, providers registry, agents.d deletions, unit file removal | n/a (live state) |

## 3. Test counts (final)

- billy 369 + 1 skip · api **1417** (1424 − 9 pass-through-era tests − 1
  interim test + 1 final-posture test + the prefix-retirement pins) ·
  importer 67.

## 4. Live-verification transcript (cutover, load-bearing)

- `flip-billy --verify` FAIL (pending=4) → forced-run drain (220 ms) →
  **GATE PASS**: 19,092 live / 0 pending / dbEpoch stable / zombies 34
  (soft-deleted class) / rules 22==22 (146 stayed) / FX 0.
- Marker `2b2a26da` 14:07:09; `/-/health` → `apps.billy.write_lane: true`
  (still true after every subsequent restart, incl. ee11a34's).
- Capture proof: Core `4dc1370f` = 1Password −78.35 USD Household/Data,
  `drain.lane session / actor admin / device billy-webapp / refs.billy
  01a27d80`, `transaction_date 2026-12-23`, fx provisional.
- Retirements: `billy.service` disabled → :7430 dead → unit file removed
  at cleanup (systemd: "could not be found"); importer `enabled:false`;
  `/api/v1/billy` → router 404 → blueprint deleted (ee11a34).
- Access: 3 apps deleted (9→6); ingress removed; hostname battery: billy
  404, mg/apps/billy 200, readly/artilab 301, missy/operator/tada 302.
- sw.js bypass: worker `51ca64c6` → `cf-cache-status REVALIDATED` +
  `cache-control no-cache` (readly-identical signature), SW-Allowed kept.
- Core spot-checks: 19,127 live billy-derived Transactions / 22 rules /
  capture resolves by refs.billy.

## 5. Decisions-of-record (P4 window)

- Forced-run bypass: `POST /api/v1/providers/<name>/run` (run_provider,
  "manual, even if not yet due") — the sanctioned path around the ~1h
  per-provider trigger throttle (which silently skips due-pokes; the
  heartbeat endpoint ignores body filters).
- Rules-gate carve-out: drained-then-expired rule remnants count, not
  fail; unknown refs.billy rule extras fail (commit 5fb16d6).
- Cleanup custody: billy-proxy.env + cf-teardown.env DELETED at success;
  stores + .bak + flip.json RETAINED (historical record); deployed unit
  file removed at cleanup (disabled since 14:33).
- Recon lane: js-xiaomi-zcode key grant-verified for /mg Transaction
  edits EARLY (P3 window); prompt flipped at cutover; 05:00 governs.

## 6. Fence status

1. Primary-checkout builds — HELD (zero, all slice).
2. Old PWA + /cmd untouched until retirement steps — HELD.
3. Suites green before every merge — HELD (369+1 / 1417 / 67 final).
4. FF merges + head re-checks — HELD (every merge; concurrent-actor
   moves verified already-pushed before proceeding).
5. Push everything — HELD (all remotes current).
6. Key material — HELD (minted piped, never displayed; both transient
   credentials deleted at cleanup).
7. Operator go gates — HELD (explicit go received before the flip;
   explicit success confirmation before cleanup; no inferred consent).
8–10 — HELD (no Electron, mg-host only, stores untouched; billy.db +
   .bak + flip.json still on disk).

## 7. Open items

- **05:00 12-17 recon digest** — the last live check (zero /cmd
  expected; utility/SimplyGo/season-parking writes must land as Core
  Transaction edits via the agent key).
- **34 zombie mirrors** (soft-deleted class) — the operator's sweep
  call (queues are sacred; bulk deletion needs them).
- recon automation prompts still reference "billy /cmd" only as
  prohibitions — natural decay with the corpus.
- Webapp follow-ups (billy#2-class, not slices): events subscription
  could gate on the write-lane flag (currently 404s harmlessly post-
  prefix-retirement until the SW catches up); cross-tab drain map is
  in-memory per tab; `/mg` refs-existence filter nicety (api#110-adjacent).
- Monefy `.bin` import: live-usable through the app; parity-pass only
  unit-covered (needs a real .bin to exercise end-to-end).
- Store disposition: `~/.local/share/billy/` + .bak + flip.json retained
  indefinitely as the historical record (readly precedent).
