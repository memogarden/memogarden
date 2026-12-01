# whatsapp-importer

WhatsApp Web → MemoGarden ingestion provider (RFC-016,
`plan/rfc_016_whatsapp_provider_v1.md`). Two halves, one shared runtime:

- **`scan.py` — the off-server scraper** (this half drives a browser):
  deterministic, no LLM. Unparks the dedicated `whatsapp` Terrarium
  session in the background (`terrarium open --background` — issue #3 v3:
  the window never maps, so ticks never overlay the operator), verifies
  the DOM state (live-verified signatures), discovers chats structurally,
  scrapes each pane, writes a staging file (atomic), parks the session.
  Zero Core credentials (artifact-handler precedent) — the WhatsApp login
  lives in the session's Terrarium profile (`--keep`: never culled).
- **`importer.py` — the in-server registered provider**: drains staging
  → Message facts (first-seen frozen; supersede on detected
  `(native_id, content_hash)` change), ConversationLog upsert per chat,
  Agent upserts per contact. Scope: `triage` (SG-7).

## Run one tick

```bash
cd providers/whatsapp-importer
PYTHONPATH=".:$HOME/memogarden/memogarden-sessions" \
  ~/memogarden/memogarden-api/.venv/bin/python -m whatsapp_importer.scan \
  --session whatsapp --max-chats 8
```

Exit 0 = staging written; exit 1 = skip-and-flag (cursor untouched —
the gmail-importer rule: advance only on clean runs). Every tick is
opportunistic: phone offline → skip; QR screen → skip + login flow
(RFC-016 §6); session gone → flag.

## Runtime surface (live-verified 2026-12-01)

| Verb/path | Role |
|---|---|
| `terrarium open <s> --background` | unpark; never maps the window (#3 v3) |
| query `#pane-side span[title]` + `CHAT_NAME_CLASS_SIG` | structural chat discovery (name spans carry `title`; signature re-verify on DOM shift) |
| `content` | message-pane text → `parse_message_pane` (v1 heuristics; fixtures pin the patterns) |
| pane-switch wait | click → poll content until the text changes (synthetic clicks can't activate WhatsApp rows — sessions#28) |
| staging `whatsapp.stage.v1` | atomic tmp+rename; the importer drains + acks |

## Known limits (v1, by design)

- **chat_jid = display name**; the real JID needs row-level attrs.
- **native_id = null**; content-keyed dedup `(chat, sender, ts, prefix)`
  + `content_hash`. The schema carries `native_id` for the v2 swap
  (sessions#2 query verb is live — data-id reachable, wiring pending).
- **Multi-chat scraping = opt-in (`--real-clicks`)**: sessions#28 landed
  real-input dispatch (0.1.0-15), but trusted input on a never-mapped
  window makes the compositor MAP it — one popup per click (#27×#28
  conflict, documented on #28). Default OFF: quiet ticks scrape the
  already-open chat only. Pane slicing (rfind the open chat's name)
  keeps chat-list previews out of the parse. Transient UI vocabulary
  ("Loading…" mid-render rows) is blocklisted — the inaugural 12-01
  backfill retired all 61 v1 parse-noise facts via sanctioned supersede
  (42 live / 63 superseded).
- Reactions are a metadata aggregate (operator ruling); edits supersede.

## Tests

```bash
PYTHONPATH=providers/whatsapp-importer \
  ~/memogarden/memogarden-api/.venv/bin/python -m \
  pytest providers/whatsapp-importer/tests/ -q
```

Fixtures pin the DOM patterns — when WhatsApp shifts, these fail first.
