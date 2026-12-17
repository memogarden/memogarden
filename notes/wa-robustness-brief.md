# WhatsApp ingester robustness slice: community-era rows + structured capture

**Date:** 2026-12-17 · **Repos:** root (`providers/whatsapp-importer`) +
`memogarden-sessions` · **Branches:** `feat/wa-structured-capture` (root) /
`feat/wa-bubble-records` (sessions) · **Trigger:** operator field report
("Luca - Gentleness 2027" mis-parse) + directive to harden the ingester.

## Ground truth vs ingested (operator's phone screenshot, 2026-12-17)

The original chat contains SEVEN logical rows; the corpus has FIVE facts, two
of them wrong, one missing entirely:

| # | Original | Ingested | Defect |
|---|---|---|---|
| 1 | system: `~ Irene created group "Luca - Gentleness 2027".` | **absent** | dropped (no fact carries it) |
| 2 | community add CARD: `+65 9027 1699 added you to a group in the community: 2027 Nursery - Gentleness` + 2 bullets + `Explore the community` button, no ts | merged into fact #3's body | ts-less card has no commit boundary |
| 3 | text from `~Irene (+65 9027 1699)` @15:38: "Dear Parents, … Teacher Irene Santhou" (🙂 inline, linkified numbers) | fact `soil_2d778a6f`, sender `unknown`, kind `text`, body = card + author chrome + message | over-merge + sender loss |
| 4 | system: `~ Dias Chris joined from the community. Send message history` (action link), no ts | TWO facts `soil_1f3addcc`/`soil_7185ad68` @16:26, sender `unknown` — actor text flip-flopped between hourly scans (`+65 9654 7668` → `~Dias Chris`) + next bubble's author chrome (`Irene +65 9027 1699`) bled in | ts-less system row only commits when the NEXT bubble's ts closes the buffer; dedup misses (content_hash differs) |
| 5 | IMAGE from `~Irene` @16:26 (allergy form photo) | **absent** — no fact, no attachment stub | media bubble invisible to the text dump |
| 6 | own text @16:30: `Yes, still correct 🙏 No updates` (blue ticks) | fact `soil_c380b896`, sender `unknown`, emoji lost (double space) | own-direction not detectable in text; emoji is an `<img>` whose alt never reaches the dump |
| 7 | text from `~Irene` @16:31: "Thank you for replying." | fact `soil_7aa04437`, sender `Irene` ✓ | only perfectly-parsed row |

Also: the ConversationLog says `chat_type: "direct"` — it is a group.
Known corpus scale: ~1.2k `sender: unknown` facts (v1 group-sender wart,
sysinfo incident 2026-12-05 postmortem) — this slice shrinks the future rate,
it does NOT heal existing rows.

## Root cause (one sentence per failure class)

Everything traces to the **text-dump boundary**: the capture flattens WhatsApp
Web DOM to text lines (`agent.snapshot` → `parse.py` line heuristics), losing
alignment (own vs other), card/system styling, media nodes, emoji `<img>` alt,
and ts-less rows' commit boundaries. Verified in code 2026-12-17: `parse.py`
has NO system-row detector — `"system"` exists only in the KINDS vocab,
nothing produces it. `data-id` is dead (removed from WhatsApp Web DOM between
12-15 and 12-16, #31/#32 forensics) — capture must anchor on the STABLE
attribute vocabulary (`data-testid` / `role` / `aria-label`), the same
re-anchor direction #32 took for downloads.

## Rulings

- **R1 — system rows:** `kind: "system"` / `message_type: "system"`, never
  merged into user bubbles. Detection: structured record flag when available;
  phrase-list fallback curated from the probe (known starters: `created group`,
  `joined from the community`, `added you to a group in the community`,
  `joined this group`, `left`, `changed the subject`, `changed this group's
  icon`, `Messages and calls are end-to-end encrypted`).
- **R2 — ts-less commit:** a buffer closes on STRUCTURAL boundaries, not only
  ts lines: author-line start, system-line start, day separator, pane switch.
  System rows commit immediately. `sent_at` = the neighborhood's last-seen ts
  if any, else null (renderer already falls back to capture date).
- **R3 — author-block consumption anywhere:** name+phone pairs (phone matches
  `^\+\d{1,4}[\s-]?\d{3,4}[\s-]?\d{3,4}$` roughly — pin from probe) adjacent
  to a name line are consumed as sender chrome WHEREVER they sit in a buffer,
  not just at the first line.
- **R4 — own messages:** structured direction flag → `sender: "You"`.
  Text-land fallback stays `unknown` (accepted limit; recovery needs the
  structured path).
- **R5 — media rows:** mint the Message fact with the right kind + an
  attachment stub from the node anchor even when bytes aren't captured
  (structure over silence). Image BYTE downloads stay PARKED (12-02 doc-scope
  ruling, operator call tracked in #32 notes) — do not pull them into scope.
- **R6 — emoji:** recover from `<img alt>` in structured records. Text-land
  loss accepted.
- **R7 — system-row dedup:** `heuristic_key = (chat, "system", ts,
  actor-stripped normalized body)` so the actor flip-flop twins collapse via
  the supersedes chain (keep-latest).
- **R8 — chat_type:** derive group-ness from the header subline vocabulary
  (pin exact strings from the probe); fixing existing wrong rows is heal-lane,
  out of scope.
- **R9 — dual-path parser:** structured bubble records are the primary path;
  the legacy text-dump parser STAYS as fallback (chain+fallback, #32 D1
  pattern). Fixtures pin both paths; fallback behavior must not regress.
- **R10 — stale-row healing:** OUT of scope. The report lists affected counts
  (this chat's 5 facts; the ~1.2k unknown-sender corpus) for a
  dry-run-default heal script run, operator-authorized, post-soak.
- Button/action-link chrome (`Explore the community`, `Send message history`,
  `Learn more`) is stripped from bodies (noted in the report, not a ruling
  number).

## Plan — ONE subagent, two gated stages, commit-as-you-go

**Stage W1 — live probe (READ-ONLY, prod session):** warm the whatsapp
session via the daemon, navigate to a pane with system rows (the Luca chat if
reachable via the session's own navigation paths), then dump per-message node
vocabulary with `BridgeAgent.query` (selectors on `data-testid` / `role` /
`aria-label`; capture: message-row wrapper, author line, phone, ts position
incl. media-overlay ts, system-row markers, community card shape, media/img
nodes + alt, emoji-img alt, own-vs-other alignment marker, header subline for
chat_type). **NO staging writes, NO scan_chat ticks, NO watermark touches.**
Write `providers/whatsapp-importer/observations/2026-12-17-community-rows-probe.md`
(node vocabulary of record + real dumps + the v2 bubble-record format spec)
and COMMIT IT BEFORE any build code (takeover seam).

**Stage W2 — build:** capture-side structured bubble records
(memogarden-sessions + `scan.py` walk, fallback to the legacy text dump on
empty/churn) → parser structured path + R1–R9 → fixtures BOTH paths (the
real Luca transcript from W1 pins the structured path end-to-end; expected
fact set = the 7-row ground truth above, modulo chrome-strip) → suites green
→ report. NO merge, NO service restart, NO post-fix live re-capture tick —
parent-gated (operator authorizes the restart; the targeted `--chat
"Luca - Gentleness 2027"` verification tick runs after deploy).

## Environment facts (pinned)

- Importer: `/home/kureshii/memogarden/providers/whatsapp-importer`
  (root repo). Runtime venv = shared memogarden-api venv; sessions checkout
  importable (scan.py docstring). Tests = pytest, suite ≈124
  (`providers/whatsapp-importer/tests/`; check README for the run command).
- Sessions dev repo: `/home/kureshii/memogarden/memogarden-sessions`
  (main `dc70412`). BridgeAgent: `memogarden_sessions/bridge_agent.py` —
  verbs: `tabs`, `snapshot`, `content`, `query(session, tab, selector, …)`,
  `click`, `wait_for`, `navigate`, … Runtime daemon root:
  `~/.local/share/memogarden/sessions` (daemon.sock, session `whatsapp`).
- The `whatsapp` session IS the dedicated capture credential (RFC-016 §5);
  driving it through read-only BridgeAgent verbs and the provider's own
  navigation paths is the designed mechanism — the terrarium-hygiene rule
  (never grab operator personal sessions) is not violated by it.
- Manual targeted tick (post-deploy verification, NOT in this slice):
  `scan.py --chat "Luca - Gentleness 2027" --session whatsapp` — the `--chat`
  bypass never reads/advances watermarks; its staging bundle DOES drain on
  next importer sync (minting corrected facts is the point).
- Provider registers as `whatsapp` (targeted ack:
  `POST /api/v1/providers/whatsapp/run`).
- Deploy shape post-merge: memogarden.service restart (importer half runs
  in-gunicorn — operator-authorized); scraper self-pickup per tick.
- Session-hygiene gotcha: daemon probes need a warm tab; a cold open times
  out (#31/#32 lesson) — reuse scan.py's precondition path.

## Verification gates (report each with real output)

1. W1 probe doc committed before build code (takeover seam).
2. Importer pytest suite green INCLUDING new fixtures: structured-path
   (real Luca transcript → 7-row expected set), legacy-path regression,
   system-dedup twin collapse, author-block mid-buffer, ts-less commit,
   chrome-strip.
3. Sessions suite green if its packages changed; scratch-instance E2E for the
   capture walk if feasible without the live session (fixture-driven).
4. Fallback path proven: force the structured walk to return empty on a
   fixture → legacy parser output unchanged.
5. Report committed on the branch: probe vocabulary, format spec, files ×
   rulings, gate outputs, heal-lane counts, deviations.
