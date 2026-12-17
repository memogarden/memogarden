# WhatsApp ingester robustness slice — build report (2026-12-17)

**Branches:** `feat/wa-structured-capture` (root, pushed) ·
`feat/wa-bubble-records` (memogarden-sessions, pushed) ·
**Brief:** `notes/wa-robustness-brief.md` (9f4a9fe) · **Probe doc (W1,
takeover seam):** `providers/whatsapp-importer/observations/
2026-12-17-community-rows-probe.md` (c5ea7ca) + raw dumps in
`observations/dumps-2026-12-17/`.

## Probe findings headline (the stable vocabulary)

The message pane anchors on `data-testid`, not text:

- **Rows:** `div[data-testid^="conv-msg-<id>"]` — and **`data-id` is
  BACK** (7/7 probed rows carry both, same id). #32's 12-16 "data-id
  removed" finding is stale. `#main` is GONE; the live chain is
  `wa-web-main-screen` → `conversation-panel-wrapper` →
  `conversation-panel-body` → `conversation-panel-messages`.
- **System rows are structural:** `msg-notification-container` +
  `system_message` / `subtype-*` nodes; **no `msg-meta` node**
  (ts-less confirmed at the DOM level). Subtypes probed:
  `sub_group_participant_add_rich` (community add card, heading h3 =
  community-message-card-heading), `linked_group_join` ("joined from
  the community" + CTA), `system_message` (e2e banner + "Learn more").
- **Own vs other:** `span[aria-label="You:"]` + ` Read ` receipt +
  `tail-out` icon on own rows; author spans (`aria-label="Maybe
  <name>"`) + `tail-in` on incoming.
- **Full ts + sender:** `data-pre-plain-text="[HH:MM, DD/MM/YYYY]
  <sender>: "` on text bubbles only (media rows: `msg-meta` text only —
  the media-overlay ts is the same node).
- **Emoji:** `img[alt][data-plain-text]`; innerText renders the img as
  a double-space hole.
- **Media:** `div[data-testid="image-thumb"][aria-label="Open picture"]`.
- **chat_type:** `chat-subtitle` node present ⇔ group (content ROTATES:
  participant list ↔ community name); absent on the probed direct chat.
  List-row `subgroup-identity` chip marks community groups;
  `chat-msg-symbol` is NOT discriminative (default-avatar glyph).
- **Day dividers have NO stable anchor** (plain div, class soup) —
  dates ride `data-pre-plain-text` + neighborhood carry-forward.
- **Actor flip-flop reproduced live:** the community-add card rendered
  "~Irene" now vs "+65 9027 1699" in the operator's screenshot — the
  R7 twins' mechanism, in the flesh.
- **Synthetic clicks cannot open panes** (sessions#28 re-confirmed):
  the probe navigated with `real_click=True`, the systemd unit's own
  `--real-clicks` mode. Read-only verbs were otherwise untouched.

Ground truth: **6 of 7 rows probed live** in the Luca window; row 1
("~Irene created group …") is NOT served by the web rehydration window
(scrollHeight never grew at scrollTop=0) — fixture-synthesized.

## v2 bubble-record format

Spec in the probe doc §"v2 bubble-record format spec" (record schema,
hybrid body pipeline, chat_type rule, key-stability, verb budget ≈
2n+3 per chat). Implementation: `memogarden_sessions/bubble_records.py`
(the walk) + `whatsapp_importer/parse.py rows_from_bubble_records`
(the mapper). Bodies slice from the raw pane text by exact, prefix-
verified head anchors because the shell query verb caps innerText at
300 chars (Irene's ~700-char body would truncate); system bodies
assemble structurally and skip the stream.

## Files × rulings

| File | Rulings |
|---|---|
| `memogarden_sessions/bubble_records.py` (sessions) | R1 system flag/subtype, R3 author block, R4 direction, R5 media nodes, R6 emoji alts, R8 chat_type probe, R9 walk half |
| `memogarden_sessions/tests/test_bubble_records.py` | gate 3 walk tests (fixture-driven, no live session) |
| `providers/.../parse.py` | R1 phrase list + `is_system_text` + `actor_stripped`; `rows_from_bubble_records` (R1/R2/R4/R5 mapping, neighborhood ts); text-land fixes: system-line detection (held actor consumed), structural commits (author block anywhere w/ strict-plus guard, divider, banner, system line) with neighborhood ts, standalone CTA strip |
| `providers/.../staging.py` | `system_ts` field; R7 `heuristic_key` system form `(chat, "system", system_ts or None, actor-stripped body[:64])` |
| `providers/.../scan.py` | R9 wiring (defensive import, walk → mapper, legacy fallback on absence/error/empty/churn), raw pane slice, `_pane_header_idx` whole-line header rule, chat_type flow to staged messages + chat entities |
| `providers/.../tests/test_structured_capture.py` + `fixtures/luca_bubble_records_20261217_redacted.json` | gates 2 + 4: structured path (REDACTED twin of the real Luca transcript → 7-row expected set), legacy regression, R7 twins (key equality + importer supersedes), author-block mid-buffer, ts-less commit, chrome-strip, strict-phone guard, fallback proofs |
| `providers/.../importer.py` | **UNCHANGED** — heuristic_key, KIND_MAP and direct→group chat_type promotion already flow through |

## Verification gates (real output)

1. **W1 probe doc committed before build code:** c5ea7ca (obs) precedes
   19d9fcc (build) on `feat/wa-structured-capture`. ✓
2. **Importer suite green incl. new fixtures** (sessions worktree on
   PYTHONPATH — the runtime recipe):
   `161 passed in 0.85s` (was 124; +37 new). Structured path: 8 walk
   records → 7 staged facts (banner dropped as staging noise) = the
   7-row ground truth modulo chrome-strip; legacy path pinned. ✓
3. **Sessions suite green:** `87 passed in 4.50s` (was 78; +9 walk
   tests incl. the fixture-driven capture-walk E2E replaying the probe
   canned responses — no live session needed). ✓
4. **Fallback path proven:** `test_walk_empty_falls_back_to_legacy_gate4`
   asserts byte-equal legacy output under a forced-empty walk; deploy
   skew (sessions checkout WITHOUT bubble_records on PYTHONPATH):
   `141 passed, 20 skipped in 0.92s` — the scraper degrades to the
   legacy parser exactly as before this slice. ✓

## Heal-lane counts (R10 — listed only, OUT of scope)

- This chat ("Luca - Gentleness 2027"): **5 live facts**, 4 defective
  (`soil_2d778a6f` over-merged card+chrome w/ sender unknown;
  `soil_1f3addcc` + `soil_7185ad68` system-row twins from the actor
  flip-flop; `soil_c380b896` own text w/ sender unknown + emoji lost),
  1 correct (`soil_7aa04437`). 2 rows ABSENT entirely (the created-
  group system row; the 16:26 allergy-form IMAGE — no fact, no
  attachment stub). Post-deploy the R7 key collapses FUTURE twins; the
  existing twins need a dry-run-default heal script (operator-
  authorized, post-soak).
- Corpus scale: **~1.2k `sender: unknown` Message facts** (v1
  group-sender wart, sysinfo incident 2026-12-05). The structured path
  attributes group senders going forward; existing rows unchanged.
- `chat_type: "direct"` on this chat's ConversationLog self-corrects
  on the first post-deploy drain via the normal upsert (not heal-lane).

## Deviations / noted limits

1. **R8 chip rule unimplemented:** the probe doc's "subgroup-identity
   chip OR subtitle" became subtitle-presence only (chip capture at
   discovery would cost extra queries per viewport). Subtitle presence
   was stable across three probe reads of the group; residual risk
   (a direct chat rendering a presence line with the same testid)
   documented in the probe doc.
2. **R6 partial:** emoji whose render leaves no double-space hole (the
   15:38 😊 — positionless in innerText) rides the record's `emoji`
   list but cannot be re-injected positionally; inline holes recover
   exactly (the 16:30 🙏). Pinned in tests; HTML-based body extraction
   is the future hardening if the operator wants position-exact emoji.
3. **R7 multi-joiner over-collapse:** two DIFFERENT actors whose system
   rows strip to the same body within one neighborhood share a key
   (keep-latest collapses them). Accepted per R7's letter; documented
   on `heuristic_key` and in the probe doc for the heal-lane review.
4. **Legacy (fallback) fidelity:** text land keeps v1's back-stamp
   (window-head system rows take the FIRST ts line after them; the
   structured path keeps R2's neighborhood/None), inline CTA text stays
   in text-land bodies (standalone lines strip), an OWN message directly
   after a system row merges in text land (no author-line boundary) —
   the structured path handles all three; each is pinned as a test with
   a comment.
5. **Fixture redaction:** the committed Luca fixture is a REDACTED
   structure-identical twin (repo rule; the 1069 precedent) — real
   names/phones/bodies dummied, all structural shapes preserved, row
   heads capped at 300 chars exactly as the shell does. The real
   transcript stays development ground truth.
6. **Probe hygiene:** no staging writes, no watermark reads/writes, no
   `scan_chat` ticks, no downloads, no `save_page`; the session was
   re-parked (manifest verified `dehydrated`). Both awt claims
   heartbeated during the work.

## ADDENDUM — live-verification findings (2026-12-17, post-merge tick)

The targeted tick ran the merged code end-to-end but produced a
DEGRADED bundle (`scan-2026-12-17T095547.097766+0000.json`: 7 junk
messages under Luca's jid, senders empty, chat_type direct). Root
causes — **both environmental, both now guarded**:

1. **The pane never opened.** The manual `--chat` tick used this
   report's original command, which LACKED `--real-clicks`. A synthetic
   click returns `ok:True` but cannot activate a WhatsApp row
   (sessions#28), so the pane never rendered; the chat list alone
   "named" the chat, the whole-line header rule found the name in its
   LIST ROW, and the slice became the LIST TAIL — neighbor chats'
   previews parsed as messages wearing the clicked chat's jid (the
   pre-slice 12-01 mis-scrape shape). The bundle's bodies are list
   previews ('KN\nKelvin Ng', 'This message was deleted\nPin Yang Lee',
   'Photo"\nTeresa Chee', …).
2. **The walk was absent at tick time.** The systemd unit's PYTHONPATH
   points at the PRIMARY sessions checkout, which did not carry
   `bubble_records` until the sessions merge — `collect_bubble_records`
   was None and the tick degraded to the legacy parser SILENTLY (the
   "structured walk: …" line logs at INFO, invisible under systemd's
   no-logging-config default). The v2-looking fields in the bundle
   (system/tombstone kinds) are the text-land R1 fixes, not the walk.
3. **Junk facts minted:** the parent reports the drain succeeded — 7
   junk Message facts now exist under `Luca - Gentleness 2027`
   (senders unknown, list-preview bodies). HEAL-LANE: retire them via
   the sanctioned junk-retire flow (cf. `tools/backfill_retire_junk.py`,
   the 12-01 precedent) once the corrected tick has re-drained the chat.

### Fixes on the branch (follow-up commit)

- **Pane-open gate** (`scan_chat`): after the click+settle, one
  `query('[data-testid="conversation-panel-body"]')` — absent pane →
  skip-and-retry at WARNING, in every mode (gate is a plain
  BridgeAgent.query, independent of the walk module). A pane body with
  ZERO conv-msg rows (walk `ok=False "no conv-msg rows mounted"`) also
  skips — never parse chrome.
- **Visibility:** walk-unavailable (skew) logs at WARNING once per
  tick; the legacy-fallback reasons stay INFO (correct-path noise).
  `--chat` help now states the `--real-clicks` requirement.
- **Legacy hardening found by the fixture:** date dividers (and
  banner/system/author-block boundaries) now reset `in_quote` — an
  unclosed quote used to swallow the rest of the window into quote
  fields (pre-existing v1 wart, exposed by the fixture).
- **Fixture 2** (`tests/fixtures/listtail_window_20261217_redacted.json`,
  REDACTED shape-twin of the live bundle): pins (a) the gate — the
  list-tail window stages NOTHING with the walk present AND absent;
  (b) the belt — walk zero-rows skips with the pane gate passed;
  (c) characterization — the same text through the legacy parser
  reproduces the bundle's exact 7 junk shapes (kinds system/text/text/
  file/tombstone/text/text, all senders empty), documenting what a
  gate regression would mint.

Per-gap verdicts on the reported hypotheses: pre-plain-text absence on
quote/deleted/photo rows is by-design and load-bearing NOWHERE in the
walk (bodies come from the pane stream; only `sent_at_full` uses it) —
not a cause; head-anchor slicing is window-generic (it anchors whatever
is mounted) — not a cause; the chat-subtitle race did not occur (the
pane was CLOSED, so `chat_type: "direct"` was the walk-absent default,
not a stale subtitle read); the window difference was the pane never
opening, not a scroll-position delta.

### CORRECTED targeted-tick command (replaces deploy step 3 below)

```bash
cd ~/memogarden/providers/whatsapp-importer
PYTHONPATH=".:$HOME/memogarden/memogarden-sessions" \
  ~/memogarden/memogarden-api/.venv/bin/python -m whatsapp_importer.scan \
  --chat "Luca - Gentleness 2027" --session whatsapp --real-clicks
```

`--real-clicks` is REQUIRED (the hourly unit runs it; without it the
new pane gate skip-and-retries every chat — visible as `pane never
opened … skipping chat this tick` warnings). Suites after the fixes:
importer `166 passed in 0.93s`, sessions `87 passed in 4.57s`.

## Expected post-merge deploy steps (parent-gated; NOT executed here)

1. Merge `feat/wa-bubble-records` → `main` (memogarden-sessions) and
   `feat/wa-structured-capture` → `main` (root). No submodule pointer
   moves involved.
2. **Restart `memogarden.service`** (operator-authorized — the importer
   half runs in-gunicorn). The scraper half is spawned per tick by
   `memogarden-whatsapp-scan.timer` from `~/memogarden` — it self-picks
   up the new code at the next tick; **no unit edits and no sessions
   daemon/shell restart are needed** (the walk is shell-cap-agnostic).
3. Targeted verification tick (the `--chat` bypass never reads/advances
   watermarks; its staging bundle drains on the next importer sync):

   ```bash
   cd ~/memogarden/providers/whatsapp-importer
   PYTHONPATH=".:$HOME/memogarden/memogarden-sessions" \
     ~/memogarden/memogarden-api/.venv/bin/python -m whatsapp_importer.scan \
     --chat "Luca - Gentleness 2027" --session whatsapp
   ```

   then trigger the drain: `POST /api/v1/providers/whatsapp/run`
   (or let the service sync). Expect in the log: `structured walk: 8
   record(s) for 'Luca - Gentleness 2027' (chat_type=group)`.
4. Verify: Luca's ConversationLog `chat_type` → `group`; new facts with
   `sender` Irene / You / system (7-row set); the twin facts remain
   until the heal lane runs. Then re-enable the hourly tick as-is.
