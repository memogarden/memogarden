# RFC-016: WhatsApp Ingestion Provider (whatsapp) — v1 DRAFT

**Status**: DRAFT — all blocking decisions ratified by the operator
2026-11-30 (direct conversation; research session `sess_9e62a351`). No
implementation started. Research findings: agent memory
`memogarden-whatsapp-provider-research`.
**Related**: RFC-012 (provider accounts — the widening this RFC exercises),
RFC-013 (browser session host — the Terrarium substrate), RFC-014 (provider
contract + entity-upsert extension; triage-scope and cadence precedents),
RFC-011 (scopes/grants). Enabling shell features: memogarden-sessions
issues #2 (query verb), #3 (background open), #18 (screenshot verb), plus a
new tiny `keep` cull-exemption flag (§5).

---

## 1. Summary

A WhatsApp ingestion provider that reads the operator's WhatsApp through a
**WhatsApp Web tab in a dedicated Terrarium session** — the first provider
whose substrate is a browser window rather than an API. Ingestion is
messages IN only: text, tombstones, reactions (as aggregate metadata),
attachments (M4, opt-in). Sending is explicitly out of scope until the
operator asks.

The design is **two halves**:

1. an **off-server scraper** — a deterministic Python script (the bridge's
   `BridgeAgent` import surface; NO LLM in the loop) that unparks the
   dedicated session, scrapes what the WhatsApp DOM shows, writes a staging
   file, and parks the session; and
2. an **in-server importer** — a registered provider that drains staging
   into Message facts, ConversationLog and Agent upserts.

The split reuses the proven sessions-importer shape ("drains terrarium
staging cache", presence-as-queue, ack-after-commit): browser automation
stays out of the API process (worker timeouts, restart churn), fact-writing
stays in it (provider contract, scope inheritance, change_log triggers).

## 2. Ratified decisions (operator, 2026-11-30)

| Decision | Ruling |
|---|---|
| Scope | `triage` — where provider items land first in most cases |
| Session | dedicated `whatsapp` Terrarium session, own WhatsApp linked device, never culled |
| Park strategy | **Variant B**: dehydrated between syncs, rehydrated to run (polite + feasible) |
| Cadence | 15 min, adaptive (§7.3) |
| Message edits | first-seen frozen; **superseded when change is detected** — detection best-effort, update mandatory once detected |
| Reactions | **NOT facts** — metadata aggregate on the Message (churn + poll-rate + no meaning outside referent) |
| Native ids | WhatsApp Web exposes stable per-message ids (`data-id`) → `native_id` in Message **data** |
| Tombstones | Message facts (`message_type: system`, `metadata.tombstone_of`) — no delta type |
| Entity types | **no new ones** — ConversationLog upsert per chat, Agent upsert per contact |
| Replies | `Message.in_reply_to` (existing data field, Email precedent) — no new relation kind; native-id resolution in the importer with a pending queue for out-of-order referents |
| Driver | deterministic script; an agent only for one-time research and exception triage |

## 3. Why a dedicated session (the login-per-profile fact)

`shell/src/main.cjs:44` points each session's Electron userData at its own
`profile/` dir — **every Terrarium session is a separate WhatsApp linked
device**, and a culled session's profile destruction = QR re-pair. Combined
with session-per-task (operator sessions are born and culled per task), the
provider cannot ride the operator's live sessions. A dedicated,
never-culled `whatsapp` session is required for login persistence. (Two
tabs in one session DO share one login — but only within one profile, so
dual-tab solves nothing here. It remains a probe only if spending one
linked-device slot ever matters.)

## 4. Architecture

```
systemd timer (adaptive, §7.3)
  └─ whatsapp-scan  (off-server script; zero secrets)
       preconditions → unpark session → verify DOM state
       → scrape chats → staging JSON (atomic write) → park session
  └─ whatsapp-importer  (in-server, registered provider)
       drains staging → Message facts + ConversationLog/Agent upserts
       (supersedes on detected change) → triage lane
```

- **Scraper holds zero Core credentials** (artifact-handler precedent): it
  writes staging only; the bridge sockets are 0600 unix sockets owned by
  the same user. The WhatsApp session credential IS the Terrarium session
  profile — no HACM entry exists or is needed (RFC-012 widening: account =
  Terrarium session).
- **Importer** registers via the normal contract (`memogarden register
  provider`), drains staging each tick, acks after commit. Provider-run
  tagging and SG-9 (provider lanes never import api code) apply as
  anywhere.
- Staging dir: `~/.local/share/memogarden/whatsapp-staging/` (open item:
  confirm placement against sessions-importer's cache conventions).

## 5. Session lifecycle (Variant B) — and its two shell dependencies

Created once (`terrarium begin --name whatsapp --url web.whatsapp.com
--scope triage`), QR-linked once, then:

```
parked (dehydrated, ~0 RAM) → timer fires → rehydrate → scrape → park
```

- Rehydrate restores the profile + tab set; the stored WhatsApp session
  reconnects without QR (~seconds).
- **Dependency 1 — `keep` cull-exemption (new, tiny)**: `cull --expired`
  sweeps dehydrated sessions; a parked provider session swept = login
  destroyed. The sweep must skip sessions whose manifest carries
  `keep: true` (and `terrarium create` gains the flag). Nothing schedules
  `--expired` today (auto-cull policy unruled), but manual runs are a
  standing risk — the flag is cheap insurance. Cull of this session stays
  operator-owned and simply never happens short of deliberate
  decommissioning.
- **Dependency 2 — issue #3 background open (CORRECTION to the Variant B
  table as originally proposed)**: every `open`/`rehydrate` runs
  `reveal()` — `win.show(); win.focus()` (main.cjs:208) — so today a
  15-min cadence would steal focus on every tick. Variant B is only polite
  WITH #3: background/no-focus open, presence signaled by
  demands-attention/taskbar-flash, not focus theft (operator refinement on
  the issue: "never a silent background tab" stands; only focus theft is
  banned). **#3 is REQUIRED for Variant B**, not optional.
- Focus exception: §6 login flow — there the window SHOULD surface
  normally, because the operator must physically scan it.

## 6. Initial login flow (operator-in-the-loop)

First run, or any tick that finds the QR screen (logged out):

1. Scraper ensures the session exists and rehydrates it (normal reveal —
   focus welcome here).
2. Detect the QR screen (DOM signal), `notify-send`: "WhatsApp login ready
   — scan the QR in the Terrarium window".
3. The operator scans with the phone. WhatsApp **auto-refreshes the QR
   in-page** on expiry — the script never re-renders it; it only re-notifies
   once if login hasn't completed after ~2 min.
4. Poll `snapshot`/`content` for the logged-in DOM signature; on success
   notify and proceed (or park if invoked outside a sync tick).
5. Timeout (~5 min) → park + flag for retry.

Upgrade path (issue #18): a `screenshot` verb lets the notification carry
the QR image itself, making the flow window-independent. Re-login on a
supposedly-logged-in session (WhatsApp server-side logout) re-enters this
flow automatically on any tick.

## 7. Sync algorithm

### 7.1 Tick preconditions (all skip silently → retry next tick)

- bridge daemon reachable; `whatsapp` session known and not culled;
- session not operator-held (control-state check; takeover mid-scrape →
  skip, the refusal fact records why);
- parked → unpark; already open (leftover or operator use) → use as found
  if a WhatsApp tab exists, else skip.

### 7.2 DOM-state gate

After unpark: verify the tab shows the **logged-in** DOM (chat list
present), not the QR screen (→ §6) and not "connecting…" (phone offline →
skip; WhatsApp relays through the phone, so this is inherent opportunism,
not a failure).

### 7.3 Adaptive cadence

- Base interval: **15 min**.
- Two consecutive zero-update ticks → next scan at **60 min**; stays at 60
  while zero-update; any update → back to 15.
- Night window (00:00–07:00 local): floor of 60 min.
- Hysteresis state (`consecutive_zero`, `current_interval`) lives in the
  scraper state file; cap 60 min, both knobs configurable.

### 7.4 Scrape + cursor

- Enumerate the visible chat list (snapshot entries carry unread counts;
  content carries previews). v1 bounds history: N scroll-screens per chat
  per tick, deepening across ticks (WhatsApp lazy-loads history).
- Per chat: click → settle (manual re-snapshot until #4) → parse message
  rows from `content` text (v1 heuristics below) → next chat.
- **Cursor rule (gmail precedent): advance only on clean runs.** Per-chat
  cursor = ordered `native_id`s first-seen; v1 matches rows by
  (chat, sender, timestamp, body-prefix) + `content_hash`; v2 (post-#2)
  enumerates rows via the query verb and keys on `data-id` directly —
  the staging schema and cursor are designed around `native_id` NOW so v2
  is a drop-in.
- Staging write is atomic (tmp + rename); importer drains, then acks by
  removing.

### 7.5 Drain selection — per-chat watermarks (amendment 2026-12-09, ruling)

The original §7.4 selection was positional (first N discovered names in
list order). Three weeks of live ticks exposed the coverage ceiling:
discovery collects all ~395 chats, but the slice always took the same
recency-ordered top-50 — only 55 chats ever had a message drained, and
quiet chats (e.g. Valerie Chua) never cracked the top-50, so their pane
history never rendered and was never captured. Superseded by:

- **Policy**: each tick, open and drain the first `--max-chats` chats in
  list order that are **undrained** (never opened) or whose
  latest-message **preview changed** since the last drain. Chats with
  no updates since their last drain are skipped entirely; a fully-quiet
  tick stages discovery only (zero clicks).
- **Row mounting (amendment 2026-12-10, live probe)**: the virtualized
  list keeps only rows near the scroll position in the DOM — after the
  discovery reset, clicks on deeper chats report `ok: False` (no
  element) and the pane never switches. This no-op, not just the
  positional slice, was the historical 55/395 ceiling. The drain path
  walks the list forward per target (monotonic; ~one list pass per
  tick) until the row span is mounted, then clicks; unmountable rows
  fast-fail the chat (retry next tick).
- **Signal (amendment 2026-12-16, memogarden#31)**: three signals, any
  one re-candidating the chat. (1) Hash — SHA-256 over whitespace-
  normalized preview + the row's ts label canonicalized by
  `resolve_ts_label` (time/am-pm → today@HH:MM; `Today`/`Yesterday` →
  00:00; weekday → most recent strictly-before; `dd/mm/yyyy` → that
  date; unparsable → empty): form drift across midnight hashes equal
  (the original exclusion rationale, preserved), a new message's label
  advance flips the hash. Live dumps (2026-12-16, 397 chats): tiles
  yield junk-or-empty previews that stay stable across a same-sender
  bare doc, but the row's ts label DOES render for time-labeled rows
  (live 13:01 tick: `11:44` on the tile row itself) — (1) fires
  whenever the label renders; (2) recency-rank covers rows where no
  label extracts. (2) Recency rank — the PRIMARY live signal: the list
  is recency-ranked, so any new message strictly improves the chat's
  position; an observed position better than the stored `list_pos`
  re-candidates the chat. Pinned chats (fixed top slots) never improve
  rank → they ride (1)/(3). False candidates accepted, cheap (dedup
  absorbs): own outgoing messages, chats above deleted/archived. (3)
  Unread badge — selection override, not hash-input: a non-zero badge
  candidates the chat even on hash-equality (our own drain clears the
  badge; hash-input would double-drain each cycle). The badge digit
  line trailing a row now parses (the old unread regex sliced the raw
  string with line indices — 0/397 live). Edit/reaction preview flips
  remain harmless re-drains.
- **State (amendment 2026-12-16, memogarden#31)**: `watermarks.v1.json`
  in the staging dir — `{chat: {preview_hash, drained_at[, preview,
  ts_label, unread, list_pos]}}` (forensic row state observed at
  selection time; absent fields omitted, never null).
  **Importer-written only**, advanced at the staging ack (single writer;
  ack-on-advance semantics — a drain counts only once its facts
  committed; a scrape that failed this tick stays a candidate). The
  scraper reads it for selection and never writes it. Migration: the
  hash-format change mismatches all stored preview-only hashes → a
  one-time full pass (≈8–10 ticks at 50/tick) whose drains seed
  `list_pos` for every chat; dedup absorbs the re-drains.
- **Bootstrap**: no watermark seeding — the ~55 already-drained chats
  re-drain once (dedup absorbs; wasted clicks only). Full pass over
  ~395 chats ≈ 8–10 clean ticks at 50/tick.
- **Reverts**: `--positional-slice` restores the legacy §7.4 slice
  exactly (no preview capture, no drain records); `--chat` stays a
  manual bypass that never reads or advances watermarks.
- **Failure semantics unchanged** (§8): QR/offline/DOM-unknown remain
  skip-and-flag with everything untouched; watermark writes are atomic.

## 8. Failure taxonomy — skip-and-flag

| Condition | Detection | Action |
|---|---|---|
| Daemon down | socket connect fails | silent skip |
| Session culled/missing | `terrarium list` | flag (should be impossible with `keep`) |
| QR screen (logged out) | DOM gate | §6 flow |
| Phone offline / connecting | DOM gate | silent skip |
| Operator holds the tab | control refusal fact | silent skip |
| Parse yield collapses | messages extracted ≪ expected vs cursor heuristics | flag for agent triage (WhatsApp DOM changed) |
| Staging write fails | local FS error | flag |

Flags = desktop notification + a line in the scraper log; never provider
failures inside the API process.

## 9. Extraction model (v1 → v2)

- **v1 (content parsing)**: research-verified signals — sender names per
  message, timestamps ("21:14" / "Yesterday" / "17/11/2026"), attachment
  lines ("file.pdf • 1 page"), reactions ("X reacted to:" + quoted
  original), tombstone rows ("This message was deleted"), system rows
  (group renames), **reply rows** (quoted-preview block above the reply
  body — the quoted snippet + the DOM's replied-to id; v1 parses the
  preview pair, v2 reads the referent id attribute directly). Heuristic
  matching against per-chat cursors.
- **v2 (issue #2)**: query verb enumerates `[data-id]` rows with
  attributes → exact id-keyed diffing, no heuristics. The primary
  design target; v1 exists because #2 is unmerged.
- Attachments (M4): download clicks land in Terrarium custody → File
  facts (gmail-parity, provenance-on-file-fact convention), opt-in
  per-file.

## 10. Data model

### 10.1 Staging record (per message)

```text
{"chat_jid": "...@s.whatsapp.net | ...@g.us",
 "chat_name": "...", "chat_type": "direct|group",
 "native_id": "<data-id>", "sender_jid": "...", "sender_name": "...",
 "ts": "<iso>", "kind": "text|image|file|audio|sticker|location|system|tombstone",
 "body": "...", "tombstone_of": null|"<native_id>",
 "reply_to_native_id": null|"<native_id>",
 "quote_preview": null|"...", "edited": false,
 "reactions": [{"emoji": "...", "actors": ["..."], "count": 1}],
 "attachments": [{"filename": "...", "pages": null}],
 "content_hash": "<sha256 of canonical body>"}
```

### 10.2 Fact mapping

| WhatsApp concept | memogarden shape |
|---|---|
| Message | Message fact (`_type: Message`): data `native_id` (dedup key, Email.rfc_message_id precedent), `sent_at`, body→title/description; metadata `source: whatsapp`, `lane: web`, `wa_chat_jid`, `wa_sender_jid`, `kind`, `reactions`, `tombstone_of`, `quote_preview` |
| Existing enum | `message_type`: text/image/file/system as today; kinds beyond the enum (sticker/voice/location) ride `metadata.kind` until the enum extends (descriptive schemas — no runtime change needed) |
| Tombstone | Message fact, `message_type: system`, body "This message was deleted", `metadata.tombstone_of` — 1:1 with the DOM row |
| Edit detected | new Message fact (same `native_id`, new `content_hash`) + **supersedes** relation to the prior fact — via the sanctioned coherence path; the superseded original persists (immutable memory) |
| Reply | Message fact with `in_reply_to` = the referent Message's soil UUID (existing data field; no new relation kind — `system_relation`'s `replies_to` kind exists but would duplicate the same edge). Resolution: WhatsApp reply rows carry the referent's native id (`reply_to_native_id` in staging) → importer resolves native_id → soil UUID; the `quote_preview` cache rides metadata. Out-of-order referents (reply ingested before its referent, bounded scroll): pending map keyed by native_id; when the referent arrives, the reply fact is **superseded** with `in_reply_to` filled — the supersede mechanism already ratified for edits handles this uniformly |
| Chat | ConversationLog upsert, key = `chat_jid`: data `{chat_type, title}`; metadata `{archived, pinned, muted}`. Group renames arrive as system rows → title update + system Message fact. `items` array maintenance deferred (association rides `channel`/`wa_chat_jid` for v1) |
| Contact | Agent upsert, phone number as identifier (Message.sender examples already anticipate `+<number>`) |
| Scope | `triage` (SG-7 provider-wins), session begun `--scope triage` |

## 11. Privacy & invariants

- The scraper sees exactly what the operator's own browser sees (E2E ends
  at the Web client); consent is the operator-driven design itself, and
  `triage` scope routes content through the normal classification flow.
- **Provider invariants (carried from the research, hard constraints)**:
  never type into the compose box, never change account settings, never
  send. Any future sending feature requires an explicit operator ask and
  its own design.
- The provider session is the operator's WhatsApp too — two-verb control
  gives them take-over at any moment; the scraper always yields.

## 12. Alternatives considered

- **Dual-tab in the operator's session** — rejected: login is
  per-profile and task sessions are culled (§3); also etiquette (no
  standing permission into operator sessions).
- **Variant A: standing open, background** — rejected for now: ~170–200
  MiB PSS standing is real on this host (boot-loop incident history);
  revisit if #3 lands and RAM allows.
- **In-server browser driving** — rejected: worker-timeout exposure,
  restarts kill mid-sync work; the staging decoupling already exists in
  sessions-importer.

## 13. Dependencies & milestones

Shell (memogarden-sessions): **#3 required** (Variant B politeness);
**`keep` flag new** (cull-sweep exemption); #2 upgrades extraction to
id-keyed (v2); #4/#5 improve scrape ergonomics; #18 upgrades login UX.

- **M0** — probe (scratch session, per live-verification hygiene):
  rehydrate-login timing, QR/connecting DOM signatures, per-chat scrape
  timing, bounded-scroll behavior.
- **M1** — scraper v1 + staging schema + per-chat cursors.
- **M2** — in-server importer (facts, upserts, supersedes, triage).
- **M3** — lifecycle: keep-flag + background unpark + adaptive timer +
  login flow.
- **M4** — attachments via custody downloads (opt-in); sending: not
  designed.

Open items: staging dir placement vs sessions-importer conventions;
`keep` flag exact surface (manifest key + `create --keep`); night-window
hours; scroll-depth budget per tick.
