# Spec — memogarden#32 slice: WhatsApp download re-anchor + parse divider fix + park-race

Branch `fix/whatsapp-download-anchor-32`, worktree `~/.wt/memogarden/wa-32-anchor`.
Evidence base: memogarden/memogarden#32 comments (esp. the 14:12 probe comment — D1/D2/D3/D4), RFC-016 §7.5.
All code changes live in `providers/whatsapp-importer/` (root repo). Baseline suite: **107 passed**.

## Rulings (operator, 2026-12-16)

- **Fold all into #32**: D1 re-anchor + D2 parse fix + D3 park-race + D4 WARNING, one slice.
- **Re-anchor = chain + conv-msg fallback** (not minimal).
- **Stay doc-scoped**; image downloads stay out (roadmap for later slice).

## Environment (pinned)

- Worktree: `~/.wt/memogarden/wa-32-anchor` (branch above). All paths below worktree-relative unless absolute.
- Interpreter: `~/memogarden/memogarden-api/.venv/bin/python` (3.13).
- Test command (from `<wt>/providers/whatsapp-importer`):
  `PYTHONPATH=$HOME/.wt/memogarden/wa-32-anchor/providers/whatsapp-importer:$HOME/memogarden/memogarden-sessions ~/memogarden/memogarden-api/.venv/bin/python -m pytest tests/ -q`
  Baseline **107 passed**. Target: green + new tests for D1/D2/D3/D4.
- Fixture sources (already copied into the worktree, GITIGNORED by the root `fixtures/` policy "contains personal data" — use as ground truth during development, do NOT commit them):
  - `tests/fixtures/pane_1069_voyage_20261216.raw.txt` — REAL whole-page content dump (14:12 probe, chat `1069_Voyage` open). Ground truth for the new text order.
  - `tests/fixtures/pane_1069_voyage_20261216.txt` — the pane section trimmed from the raw (from the last exact `1069_Voyage` header line to EOF; 65 lines).
  - `tests/fixtures/stage_1069_voyage_20261216.json` — the 14:19 `--chat` staging bundle (10 messages; shows the datasheet stub parsing mid-window while the quotation card is lost).
  - **Committed fixture rule**: what goes into git is a REDACTED, structure-identical twin of the trimmed pane fixture — same line count and line shapes; keep ts lines, date divider, `Forwarded`/`PDF` label lines, card meta lines (`1 page•PDF•86 kB` shape) verbatim; redact author names/phones to same-shaped dummies (`Contact One` / `+65 9000 0001`), bodies to same-line-count neutral text, filenames to same-shape synthetics (`Lighting Quotation Redacted.pdf`). Tests assert against the redacted names.
- **Hard constraints**: no `memogarden.service` restart, no pushes, no live-session touching (parent does deploy + live verification).

## D1 — selector chain + conv-msg fallback (scan.py)

Current: `DOWNLOAD_ROW_SELECTOR_DEFAULTS` (scan.py ~136) anchors every selector on `div[data-id]`; identity = `row.attrs["data-id"]`; thumb target built from `data-id`.

Ruling: chain + conv-msg fallback. Semantics:

1. Selector chain (tried in order, first with matches wins — same loop as today):
   a. `div[data-id]:has([data-testid="document-thumb"])` (primary — verified live 14:12)
   b. `div[data-testid^="conv-msg-"]:has([data-testid="document-thumb"])` (fallback — rows carry `data-testid="conv-msg-<id>"` verified live; id extractable from the testid)
   c. keep the two legacy data-id variants (`div[data-id]:has([data-icon="download"])`, `div[data-id]:has(span[aria-label*="ownload"])`) as last resorts, unchanged shape
2. Identity: `wa_message_id` = row's `data-id` attr when present; else extract `<id>` from the row's own `data-testid="conv-msg-<id>"`; else **null** (keep the key present with null — annotation shape stable). Nothing downstream joins on the id (linking = chat + filename), so null is safe.
3. Thumb click target: currently `div[data-id="<id>"] [data-testid="document-thumb"]` — generalize to the row's own anchor: `div[data-id="<id>"] …` when the id came from the attr, `div[data-testid="css-escape(conv-msg-<id>)"] [data-testid="document-thumb"]` when extracted from the testid.
4. Comment the chain: each entry labeled with the DOM state it covers (composite / bare-hex / stripped-hypothesis), per house documentation style (see scan.py comments 127-140 for the existing pattern).

Acceptance: unit tests (extend `tests/test_download_loop.py`, fake agent) — chain order (primary wins when it matches; fallback engages when primary returns 0), identity extraction (data-id present / only conv-msg testid / neither → null), thumb target built from the right anchor per case. D4 (below) rides the same function.

## D2 — post-divider message loss (parse.py `parse_message_pane`)

Observed order (14:12 dump, ground truth = the raw fixture): each message = [author-name line, author-phone line, (Forwarded), body-or-card lines, **timestamp line last**]. The current parser treats ts lines as row OPENERS and resets context on DATE_RE — so everything between a divider ("Today") and the next ts line is dropped, and bodies/stamps shift.

Ruling: commit-on-ts semantics. Pin:

1. **A ts line CLOSES the buffered message** (the buffer carries author-name/author-phone/body/card lines since the previous commit). `sent_at` = the closing ts — verified correct on the known case (`Hi JS and Olivia!…` → 11:44; soil_ae551643).
2. **DATE_RE lines must not lose messages**: a divider neither opens nor closes a message; it does not reset the buffer (it may be recorded on the current buffer, or simply skipped — implementer's choice, semantics pinned by tests).
3. Attachment cards: `ATTACH_META_RE` line + `FILENAME_RE` previous-line; and the `ATTACH_RE` shape — attach to the CURRENT BUFFER (not `current is not None` — the current guard `if m and current is not None` is what drops post-divider cards). Cards make `kind="file"`.
4. Preserve the existing special-row behaviors where compatible: tombstones (TOMBSTONE_RE), reactions (REACTED_RE), quote blocks (the `"` open/close), sender-colon lines, NOISE_RE (`Type a message`). Under commit-on-ts these attach to the buffered message; keep their semantics (a tombstone still pops an empty row, etc.) — adapt only where the order flip forces it.
5. **Trailing buffer (after the last ts) is DISCARDED** — in practice it is the compose-box region ("Type a message" and whitespace); flushing it would create junk rows. No flush.
6. Out-of-scope: perfect sender attribution (author lines may bleed into bodies — known v1 wart, don't fix here unless the reorder makes it trivial), native_id/wa_message_id on Message facts (v1 native_id stays None), quote/reaction deep semantics.

Acceptance (fixture-first): commit the REDACTED structure-identical twin per the fixture rule above (the trimmed real file stays gitignored as development ground truth). Replay of the redacted fixture must yield, at minimum:
   - the quotation card as a `kind="file"` row with `attachments` containing the redacted quotation filename and `pages: 1` (real fixture: `{"filename": "Lighting Quotation 16122026.pdf", "pages": 1}` — assert the redacted twin's name),
   - the follow-up text (`Yes. surface mount. Sorry for the error` in the real dump — its redacted twin) as its own text row,
   - the `Hi JS and Olivia!…` text (redacted twin) as its own text row (ts 11:44),
   - mid-window cards keep parsing (datasheet card → `kind="file"` with its redacted filename),
   - and the existing suite stays green (existing parse fixtures updated to the observed order where they encode pane text; edits reflect the real dump, never invented orderings).

## D3 — capture-wait before park (scan.py `download_chat_attachments`)

Observed failure (14:19 run): the last Download click was in flight when `scan()` parked (SIGTERM kills the transfer: no capture event, no failed event, payload gone).

Pin: after each successful Download-button click, poll the session's downloads dir (`SESSIONS_ROOT/<session>/downloads/`) for a NEW file (any name; WA serves via blob: with the card filename, re-unique suffixes like `(1)` possible) for up to **15s**. Captured → proceed (keep the pace sleep). Not captured in 15s → `logger.warning` and continue (never block the tick; TimeoutStartSec is 90min). The downloads dir may not exist → missing dir = not captured yet. Implement with plain polling (mtime/new-name check), no new dependencies.

Acceptance: extend `tests/test_download_loop.py` (fake agent + tmp downloads dir): file appears after N polls → proceeds; never appears → warning + continue; missing dir → same path as never-appears.

## D4 — WARNING on 0-row download passes (scan.py)

Ruling intent: make selector-death visible. Pin: at TICK level — when the download pass ran with `download_attachments=True` and ≥1 chat scanned, and total rows matched == 0 across all scanned chats, log ONE `logger.warning` with the scanned-chat count. Per-chat 0s are normal (most chats have no docs) — no per-chat warnings.

Acceptance: caplog test — full-tick 0 across N≥1 scanned chats → one warning; ≥1 match → no warning.
