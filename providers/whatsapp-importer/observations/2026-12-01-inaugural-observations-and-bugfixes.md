# Inaugural observations and bugfixes — first 12 hours of live ingestion

Provider live since 2026-12-01 ~00:59 (registered, heartbeat 900s).
This file records the first drain cycle's observations, the bugs they
exposed, the fixes, and the pending backfill. Timeline timestamps are
+08 unless marked UTC.

## Run history (the whole story)

| ~time (+08) | trigger | status | detail |
|---|---|---|---|
| 01:01 | manual | success | 0 facts (staging empty — pipeline proof) |
| 01:02 | manual | failed | natural-key fields missing from upsert data → fixed (`5d60f43`) |
| 01:03 | manual | success | 0 facts (dedup working) |
| 02:00 | heartbeat | **failed** | `OperationalError: database is locked` — **after inserting ~50 facts** (partial drain of the 101-row first multi-chat batch) |
| 09:5x+ | heartbeat | pending | resumption drain: dedup skips the committed 50, inserts the remainder |

## Observations (2026-12-01 ~09:20 hourly watch, run 1/12)

1. **Database-locked mid-drain** — the fail-and-retry backstop fired;
   ~50 facts committed before the lock killed the run. The staging file
   survived (ack-on-advance) → self-healing resumption. Watch: whether
   the resumption drain completes clean on the next successful
   heartbeat, and whether the lock recurs (the system#15 write-semantics
   retry did not prevent this one).
2. **Heartbeat gap 01:03 → 02:00** — no runs despite the 900s cadence;
   the ~01:0x service restarts rescheduled the registry cadence
   (unconfirmed whether failure backoff contributed). Watch next hour.
3. **Data quality of the drained ~50 facts** (permanent, hash-chained,
   triage lane — `canonical_at` 2026-12-01T02:00:38Z):
   - **33 empty-body rows** staged — scan_chat's noise skip included
     `ts` in its truthiness test, so timestamp-only rows (chat-list
     timestamps parsed as rows) passed as "messages". Root cause: the
     flat content stream's chat-list region; the pane-slicing fix
     (below) removes the region, the skip tighten removes the class.
   - **Preview contamination**: `thanks @Joshua Sebastian…` ×4 and
     `Okay but please align living room lights…` ×4 attributed across
     chats — the chat LIST's preview rows parse as messages for
     whatever chat is open. Fixed by pane slicing (rfind the open
     chat's name, parse from the pane header).
   - **"Edited" artifacts**: bodies like `Edited13:47 Su Min Toh You
     I'll need…` — WhatsApp's Edited marker + edit-time + sender
     mashed into the body. Fix: normalize to `edited: true` + strip
     the prefix.
   - Clean content confirmed in the same batch: tombstones ✓, real
     conversations ✓ (bathworld scheduling, revac training, vehicle
     plate), the operator's morning messages ✓.

## Fixes (this pass)

| # | Fix | File | Timestamp (fix merged to main) |
|---|---|---|---|
| F1 | Pane slicing — parse from the open chat's pane header | scan.py | 2026-12-01 (see git log; landed pre-0a99f4d) |
| F2 | `--real-clicks` opt-in gate (the #27×#28 mapping conflict) | scan.py | 2026-12-01 `0a99f4d` |
| F3 | Empty-row skip tightened (ts-only rows are noise) | scan.py | this pass — timestamp below |
| F4 | "Edited" prefix normalization (`edited: true` + strip) | parse.py | this pass — timestamp below |

## Pending backfill (AFTER the fixes verify in the next hourly run)

The ~50 junk facts (empty bodies, preview dupes) are permanent
hash-chained facts in the triage lane. Backfill plan once F1–F4 verify:

1. Fresh ticks stage clean rows (correct chat attribution, no empties).
2. Junk rows with a clean counterpart (same message, correct chat):
   supersede junk → clean (the sanctioned `mark_superseded` path).
3. Junk rows with NO counterpart (pure noise, e.g. empty bodies):
   supersede with no successor is not supported by the fact model —
   options: leave as collapsed-by-triage history, or an operator-ruled
   retirement pass. **Operator call** — do not backfill unilaterally.

## Verification protocol

The next hourly watch (run 2/12) + an explicit verification pass:
staging re-ticked with F1–F4 → drain → the new rows must show NO empty
bodies, NO cross-chat preview dupes, `edited` flags on Edited rows.
Fix timestamps recorded above are the correlation boundary: facts with
`canonical_at` before the F3/F4 merge are the affected population.

## Verification results (2026-12-01 ~10:30–10:35 +08)

- **F3/F4 merged 10:30:23+08** (root `ce7f862`), service restarted.
  Verification tick: 3 rows / 3 chats — **0 empty bodies, 0 cross-chat
  dupes** ✓ (was 33 empties + 4× preview dupes in the affected batch).
  Drain run: success, 11 facts + 3 ConversationLog entities (gated
  upserts firing on real new content ✓).
- **F5 added 10:32:47+08** (root `3576bc5`): the first post-F3/F4 drain
  surfaced 2 more noise classes (e2e banner as body; bare
  `reacted to:` fragments) — 2 of 11 facts. Noise gate extended;
  verified by test; live demonstration rides the next natural content
  (the follow-up tick re-scraped known rows → 0 inserted = dedup ✓).
- **Fix boundary for the backfill**: affected rows = whatsapp facts
  with `canonical_at` < 2026-12-01T02:31:48Z (the pre-F3/F4 drain).
  Post-fix batch (>=02:31:48Z): 11 facts, 2 noise (pre-F5), 0 after.
- **Backfill EXECUTED (2026-12-01 ~09:10 +08, operator-authorized after
  run 2/12 green)**: 63 facts retired via the retraction successor
  `soil_6263aec4` (61 classified + 2 post-batch empties for a clean end
  state) — tool: `tools/backfill_retire_junk.py` (dry-run default,
  committed for audit). End state: 105 whatsapp facts → 42 live /
  63 superseded (collapsed from views, history preserved); 0 empty-
  bodied live; the 32 provisional single-copy attributions stand until
  a --real-clicks re-capture supersedes them with correct chat
  attribution.
