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

## Drain selection (per-chat watermarks, ruling 2026-12-09)

Default policy: **open and drain the first `--max-chats` chats in list
order that have undrained messages** — never drained, or a new message
since the last drain. Each discovery pass also captures every row's
latest-message preview (the chat-list text provably carries it); the
preview's whitespace-normalized hash is the watermark. Chats whose
preview is unchanged since their last drain are skipped entirely —
no click — and a fully-quiet tick stages discovery only.

**Row mounting — the real shape of the old coverage ceiling (probe
2026-12-10)**: the virtualized chat list only has rows near the current
scroll position in the DOM. After discovery resets to top, a CSS click
on a deeper chat's row finds no element (`ok: False`) and the pane can
never switch — the old positional policy's chats ~14–50 mostly no-op'd
silently, which is why only 55/395 chats were ever drained even inside
the top-50 slices. The drain path now walks the list forward (monotonic,
targets arrive in list order — ~one list pass per tick) until the
chat's row span is mounted, then clicks; a `no element matches` click
fails the chat fast (no 6s pane wait) and it retries next tick.

- Watermark file: `~/.local/share/memogarden/whatsapp-staging/watermarks.v1.json`
  (`{chat: {preview_hash, drained_at}}`). **Importer-written only**,
  advanced at the staging ack (a drain counts only once its facts
  committed); the scraper just reads it. A chat whose scrape failed
  this tick (pane never switched, header miss — `scan_chat` returns
  `ok=False`) stays a candidate for the next tick.
- Bootstrap accepts a one-time re-drain of the already-drained chats
  (no watermarks seeded; heuristic-key dedup absorbs it — wasted clicks
  only). At ~50 opens/tick over ~395 chats the first full pass takes
  ~8–10 clean ticks.
- Missing/empty preview with no watermark → candidate (conservative);
  drained-while-empty stays stable (`hash("")` matches itself). A stale
  pane can momentarily yield an old preview — worst case one harmless
  re-drain; dedup absorbs it. Someone typing flips the preview — one
  re-drain per typing episode.
- `--positional-slice` reverts to the legacy policy (first N names in
  list order regardless of drain state; no preview capture, no drain
  records — mirroring the triage model's `--rho 1.0` revert).
- `--chat NAME` stays a manual bypass: it never reads or advances
  watermarks (a force-drain stays forced on the next tick too).
- The last staging file acks on the NEXT sync (ack-on-advance), so the
  freshest bundle's watermarks lag one drain behind — worst case a
  harmless re-drain, never a lost drain.
- Renamed chats get a fresh (empty) watermark → re-drained once under
  the new name; the old name's watermark lingers inert (no GC on
  purpose — single-writer beats pruning; entries are ~60 bytes).

The session itself is provider-owned: the tick keeps its manifest
labelled ("WhatsApp ingestion provider (RFC-016) — login lives here;
provider-only, never cull or grab") and warns if `keep` is lost —
the WhatsApp login lives in that profile and it holds 1 of 4
linked-device slots (operator request 2026-12-09).

## Runtime surface (live-verified 2026-12-01)

| Verb/path | Role |
|---|---|
| `terrarium open <s> --background` | unpark; never maps the window (#3 v3) |
| query `#pane-side span[title]` + `CHAT_NAME_CLASS_SIG` | structural chat discovery (name spans carry `title`; signature re-verify on DOM shift) |
| `content` | message-pane text → `parse_message_pane` (v1 heuristics; fixtures pin the patterns) |
| pane-switch wait | click → poll content until the text changes (synthetic clicks can't activate WhatsApp rows — sessions#28) |
| staging `whatsapp.stage.v1` | atomic tmp+rename; the importer drains + acks |

## Known limits (v1, by design)

- **History depth — WhatsApp's own cutoffs (operator clarification
  2026-12-04)**: a cold (dehydrated→rehydrated) session only serves recent
  messages per chat. Clicking "Click here to get older messages from your
  phone" IS permitted when a deeper backfill is wanted, but WhatsApp then
  still bounds history behind a "browse older messages on your phone"
  cutoff, and phone-side content will NOT be imported. For hourly ingest
  the click is usually unnecessary — quiet chats need no click; the
  current scraper does not click it. The ingest set is bounded by these
  source cutoffs, accepted. **Interplay with watermarks (12-10)**: a
  watermark records what the rehydration window served — first-opening a
  never-drained deep chat yields only that window; deeper history stays
  out of reach by design.
- **chat_jid = display name**; the real JID needs row-level attrs.
- **native_id = null**; content-keyed dedup `(chat, sender, ts, prefix)`
  + `content_hash`. The schema carries `native_id` for the v2 swap
  (sessions#2 query verb is live — data-id reachable, wiring pending).
- **Multi-chat scraping (`--real-clicks`)**: sessions#28 landed
  real-input dispatch (0.1.0-15). Pre-0.1.0-25 it mapped the never-mapped
  window (one popup per click, #27×#28) — quiet ticks scraped the
  already-open chat only. On **0.1.0-25+ background sessions the tab
  views are offscreen**, so trusted dispatch never touches the compositor
  and multi-chat ticks are believed quiet (behaviorally verified 12-04:
  177 msgs / 39+ chats across 3 ticks, all delivered; offscreen views
  cannot composite; the FSP Medium belt contains any accidental map).
  Operator visual confirmation pending (operator was remote). Pane
  slicing (rfind the open chat's name) keeps chat-list previews out of
  the parse. Transient UI vocabulary ("Loading…" mid-render rows) is
  blocklisted — the inaugural 12-01 backfill retired all 61 v1 parse-noise
  facts via sanctioned supersede (42 live / 63 superseded).
- Reactions are a metadata aggregate (operator ruling); edits supersede.

## Tests

```bash
PYTHONPATH=providers/whatsapp-importer \
  ~/memogarden/memogarden-api/.venv/bin/python -m \
  pytest providers/whatsapp-importer/tests/ -q
```

Fixtures pin the DOM patterns — when WhatsApp shifts, these fail first.
