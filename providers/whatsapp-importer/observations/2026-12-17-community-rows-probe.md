# Live node-vocabulary probe — whatsapp session pane (community-era rows)

**Date:** 2026-12-17 · **Session:** `whatsapp` (dedicated capture credential,
RFC-016 §5) · **Method:** READ-ONLY — BridgeAgent `tabs` / `content` /
`query` verbs + pane navigation only (`scroll_to_chat` + row click, the
tick's own `--real-clicks` path). No staging writes, no watermark
reads/writes, no downloads, no `scan_chat` tick, no `save_page`. Session
unparked via `scan.ensure_open`, re-parked (`terrarium close`) after the
probe; manifest verified `dehydrated` at the end.

**Chat probed:** "Luca - Gentleness 2027" (the operator's field-report
chat) — reachable in 2 interactions. Direct-chat contrast probe: "Weng
Keong Tay". Raw dumps: `observations/dumps-2026-12-17/` (census, per-row
forensics, system cards, header probes, list-row probes).

## Headline findings

1. **The stable vocabulary is `data-testid`-anchored and rich.** Message
   rows are `div[data-testid="conv-msg-<id>"]` — and **`data-id="<id>"`
   is BACK** (7/7 probed rows carry both, same id value; #32's 12-16
   "data-id removed" finding is stale — WhatsApp re-added it). Both
   anchors work; keep the existing chain order in
   `DOWNLOAD_ROW_SELECTOR_DEFAULTS`.
2. **User vs system is structural, not textual.** User bubbles live in
   `div[data-testid="msg-container"]`; system rows live in
   `div[data-testid="msg-notification-container"]` with a
   `system_message` span or a `subtype-*` node. System rows carry **no
   `msg-meta` node** (ts-less confirmed at the DOM level — 0/3).
3. **Own vs other is structural.** Own rows carry an empty
   `<span aria-label="You:">` + a ` Read ` receipt span and a
   `data-icon="tail-out"` svg; incoming rows carry only an author span
   (`aria-label="Maybe <name>"`) and `data-icon="tail-in"`.
4. **Full timestamps ride `data-pre-plain-text`.** Text bubbles carry
   `data-pre-plain-text="[HH:MM, DD/MM/YYYY] <sender>: "` on the
   `copyable-text` div — exact wall-clock date + sender, including own
   messages (`[16:30, 16/12/2026] JS Ng:`). Image rows do NOT carry it;
   their ts is the `msg-meta` text only.
5. **Emoji survive as `<img alt>` + `data-plain-text`.** The emoji img
   carries `alt="🙏" data-plain-text="🙏"`; row `innerText` (and hence
   the text dump) renders it as a double-space hole.
6. **Media rows have a stable anchor.** Image rows expose
   `div[data-testid="image-thumb"][aria-label="Open picture"]` with a
   base64/blob `<img>` inside — no alt text, no filename.
7. **Group vs direct.** The pane header carries
   `data-testid="chat-subtitle"` for groups (content ROTATES between the
   participant list and the parent-community name — treat presence, not
   content, as the signal) and the chat-LIST row of a community group
   carries a `subgroup-identity` chip. The probed direct chat had NO
   `chat-subtitle` node.
8. **Synthetic clicks cannot open panes** (re-confirming sessions#28):
   `click(..., real_click=False)` returns `ok:True` and the pane never
   appears. The production unit already runs `--real-clicks`; probe
   navigation used `real_click=True`.
9. **The web rehydration window bounds what a drain can see.** The Luca
   pane served exactly 7 mounted `conv-msg` rows (the bottom window);
   scrolling to `scrollTop=0` did not grow `scrollHeight` (1351px) — the
   "~Irene created group …" row (ground-truth row 1) is **not in the
   web window** (the phone shows it). 6 of the 7 ground-truth rows were
   probed live; row 1 must be fixture-synthesized from the vocabulary.

## Node vocabulary of record (live 2026-12-17)

### Pane chrome

| Concern | Anchor (stable) | Notes |
|---|---|---|
| pane root | `#main` — **GONE** | `#main` matched 0 with the pane open; the live root chain is `[data-testid="wa-web-main-screen"]` → … → `conversation-panel-wrapper` → `conversation-panel-body` → `conversation-panel-messages` |
| header | `[data-testid="conversation-header"]`, `[data-testid="conversation-info-header-chat-title"]` | title span carries the chat name |
| group subline | `[data-testid="chat-subtitle"]` | present for groups; content rotates: "Maomao, ~ Dias Chris, ~ HJ, ~ Irene, +65 9694 1936, You" ↔ "2027 Nursery - Gentleness". Direct chat: node ABSENT |
| message scroll region | `[data-testid="conversation-panel-messages"]` | `data-scrolltracepolicy="wa.web.conversation.messages"`; scrollHeight 1351 / clientHeight 732 |
| compose box | `[data-testid="compose-box"]`, `[data-testid="conversation-compose-box-input"]` | text ends with "Type a message" placeholder |
| day divider | **NO stable anchor** | plain `<div><span dir="auto">Yesterday</span></div>` at the head of the panel list — class soup, no testid/role. Dates must come from `data-pre-plain-text` + neighborhood carry-forward |

### Message rows

| Concern | Anchor | Live evidence |
|---|---|---|
| row wrapper | `div[data-testid^="conv-msg-"]` (+ `data-id` same id) | 7 rows: `conv-msg-3EB018B9A4531BB768C8`, `conv-msg-21613535931797403698`, `conv-msg-AC211A28A90D1C991C4C9F1B88C1849C`, `conv-msg-15679846011797408790`, `conv-msg-ACD14AE84343BA97BC64294A1E50F9C8`, `conv-msg-AC4CD96468A0D2B52794AE7E3077203E`, `conv-msg-AC7144A2119466D7E9220958DBF7D08A` |
| row inner virtualization marker | `div[data-virtualized="false"]` | first child inside each row wrapper |
| user bubble container | `[data-testid="msg-container"]` | ×4 (rows 3,5,6,7 of the ground truth) |
| system container | `[data-testid="msg-notification-container"]` | ×3 (e2e banner, community card, Dias join) |
| e2e banner | `[data-testid="system_message"]` | text "Messages and calls are end-to-end encrypted…", CTA `system-notification-cta-text` = "Learn more", ic-lock-filled svg |
| system CTA (action link) | `[data-testid="system-notification-cta-text"]` | "Learn more" / "Send message history" / "Explore the community" — chrome, strip from bodies |
| author line | `[data-testid="author"]` | TWO nodes per group bubble: `Irene` (span, `aria-label="Maybe Irene"`, role=button) then `+65 9027 1699` (plain span). Own rows: NO author nodes |
| author phone shape | `+65 9027 1699`, `+65 9694 1936`, `+65 8539 3262` | always `<+><1-4 digits> <4 digits> <4 digits>` (SG) — pin `^\+\d{1,4}[\s-]?\d{3,4}[\s-]?\d{3,4}$`. Body text can contain bare `(96941936)` WITHOUT the leading `+` — the `^` anchor is what keeps author-consumption out of bodies |
| ts | `[data-testid="msg-meta"]` | "15:38" / "16:26" / "16:30" / "16:31"; system rows: 0 nodes. Media rows render the ts in the media overlay — SAME `msg-meta` node (verified on the image row) |
| full ts + sender | `data-pre-plain-text="[HH:MM, DD/MM/YYYY] <sender>: "` | on the `copyable-text` div of text bubbles only (3/3 text rows; image row lacks it) |
| own marker | `span[aria-label="You:"]` (empty) + `span[aria-label=" Read "]` | only on the own row; plus `span[data-testid="tail-out"][data-icon="tail-out"]` vs `tail-in` |
| direction icon | `span[data-testid="tail-in"]` / `span[data-testid="tail-out"]` (with `data-icon=` twin attr) | ×3 tail-in, ×1 tail-out — corroborates the aria marker |
| body text | `span[data-testid="selectable-text"]` | emoji imgs INSIDE carry `data-testid="selectable-text"` too (odd but observed) — filter `img` by `alt`/`data-plain-text`, not by that testid |
| emoji | `img[alt][data-plain-text]` | `alt="🙏"`, `alt="😊"`; base64 gif src; class contains ` emoji ` |
| media (image) | `div[data-testid="image-thumb"][aria-label="Open picture"]` (role=button) | inner `<img>` has NO alt; `src` is base64/blob; `media-url-provider` div wraps it. No filename at the node level |
| community add card | `[data-testid="subtype-sub_group_participant_add_rich"]` inside a notification container | `h3[data-testid="community-message-card-heading"]` text = "~Irene\n added you to a group in the community: \n2027 Nursery - Gentleness"; actor + group name are `span[role="link"]`; 2 chrome bullets + CTA "Explore the community"; ic-group-filled icon |
| community join row | `[data-testid="subtype-linked_group_join"]` (span, role=link parent div) | actor link "~Dias Chris" + " joined from the community. " + CTA "Send message history" |
| secondary system subtype | `[data-testid="subtype-subgroup_admin_triggered_invite_auto_add"]` | seen ×1 in the open-pane census (dumps_step6), 0 on re-query (dumps_step13) — transient render; treat as informational |
| list-row group chip | `#pane-side … [data-testid="subgroup-identity"]` | on community-group LIST rows (parent-community name). `chat-msg-symbol` is NOT discriminative (fires on direct rows too — it is the default-avatar glyph) |

### Full-text census (pane open)

204 testid nodes without the pane (chat list + navbar only) → 274 with
the pane open (93 distinct). Without a pane open, every message-vocabulary
query returns 0 — a 0-match census means "pane closed", not "vocabulary
dead" (the step-3a false alarm in this probe). Raw: `dumps_step6.txt`.

## Ground-truth reconciliation (7 rows)

| GT | Probe | Evidence |
|---|---|---|
| 1 system "created group" | **NOT in web window** (scrollHeight never grew at scrollTop=0) | fixture-synthesize from the `system_message`/heading vocabulary |
| 2 community add card, ts-less | ✓ `conv-msg-21613535931797403698`, `subtype-sub_group_participant_add_rich` | actor rendered "~Irene" NOW vs "+65 9027 1699" in the operator's screenshot — **the flip-flop, live** |
| 3 text ~Irene (+65 9027 1699) @15:38 | ✓ `conv-msg-AC211A28A90D1C991C4C9F1B88C1849C` | author ×2, meta "15:38", `data-pre-plain-text="[15:38, 16/12/2026] +65 9027 1699: "`, 😊 emoji img |
| 4 system "joined from the community", ts-less | ✓ `conv-msg-15679846011797408790`, `subtype-linked_group_join` | NO `msg-meta`; actor "~Dias Chris" (flip-flopped from the phone form in the corpus twins) |
| 5 IMAGE ~Irene @16:26 | ✓ `conv-msg-ACD14AE84343BA97BC64294A1E50F9C8` | `image-thumb` "Open picture", NO pre-plain-text, meta "16:26" — the row the text dump never saw |
| 6 own text @16:30 | ✓ `conv-msg-AC4CD96468A0D2B52794AE7E3077203E` | `aria-label="You:"`, ` Read `, tail-out, `[16:30, 16/12/2026] JS Ng:`, 🙏 img |
| 7 text ~Irene @16:31 | ✓ `conv-msg-AC7144A2119466D7E9220958DBF7D08A` | author ×2, meta "16:31", `[16:31, 16/12/2026]` |

The e2e banner row (system_message + "Learn more") sits above the card
in the same window — it must parse as its own system row, never merged.

Per-row dumps (attrs + text + author + meta + img alts + roles + HTML
head): `dumps_step7.txt`; system cards + media deep-dive:
`dumps_step8.txt`; header/subtitle probes: `dumps_step13*.txt`;
list-row probes: `dumps_step14.txt`.

## v2 bubble-record format spec (capture contract)

The capture walk runs per scanned chat AFTER the pane settles (same
settle contract as today). It produces ONE capture envelope per chat:

```json
{
  "chat_name": "Luca - Gentleness 2027",
  "chat_type": "group",                      // "group" | "direct" | null (unknown)
  "header_subtitle": "Maomao, ~ Dias Chris, ~ HJ, ~ Irene, +65 9694 1936, You",
  "records": [ { ...one bubble record per conv-msg row, DOM order... } ]
}
```

### Bubble record

```json
{
  "wa_id": "AC4CD96468A0D2B52794AE7E3077203E",  // data-id == conv-msg testid id; null if neither attr renders
  "type": "user",                                // "user" | "system"
  "subtype": null,                               // system only: "sub_group_participant_add_rich"
                                                 //   | "linked_group_join" | "system_message" | other subtype- token
  "direction": "out",                            // user only: "out" (aria-label "You:" or tail-out) | "in" | null
  "author": null,                                // first author node text ("Irene"); null on own/system rows
  "author_phone": null,                          // second author node text when phone-shaped
  "body": "Yes, still correct  No updates",      // see body pipeline below; chrome excluded
  "emoji": ["🙏"],                                // img[data-plain-text] alts, DOM order
  "ts_text": "16:30",                            // msg-meta text as shown; null when ts-less
  "sent_at_full": "16:30 16/12/2026",            // from data-pre-plain-text; null when absent
  "media": [],                                   // [{"node": "image-thumb", "aria_label": "Open picture"}]
  "cta_texts": []                                // system-notification-cta-text strings (chrome, stripped from body)
}
```

### Body pipeline (why it is hybrid)

The query verb caps per-node `text` at **300 chars** (shell
`tabs.cjs buildQueryJs` — verified in source; the installed
`/usr/lib/terrarium` shell is byte-identical to the repo today). Irene's
~700-char body would truncate, so bodies CANNOT come from row innerText.
They come from the **content-verb pane text** (uncapped, same innerText
source) sliced by exact anchors:

1. Pane-slice the content text at the LAST occurrence of the chat name
   (existing scan_chat rule — keeps chat-list previews out).
2. Rows are in DOM order == stream order. Walk rows monotonically:
   `start_i` = position of row i's head (its first line — author name,
   or body first line, or system heading line) found via `str.find`
   from `end_{i-1}`; `end_i` = position of row i+1's head (last row:
   the "Type a message" compose marker).
3. Row body = slice minus leading author lines (exact author/phone
   strings) minus trailing ts line (exact ts_text).
4. System rows skip the stream entirely: body = the subtype's heading /
   actor+verb text, whitespace-normalized ("~Irene added you to a group
   in the community: 2027 Nursery - Gentleness"), CTA + bullets dropped.
   System bodies are short — cap-safe.
5. Emoji re-injection: `emoji[i]` replaces the i-th double-space hole in
   the body, left to right (the img renders as exactly a double space in
   innerText). Hole-count mismatch → replace min(holes, alts), never
   crash (logged).

Fallback to the legacy text parser (R9): walk returns 0 rows / raises
BridgeError / the structured module is absent (deploy skew — defensive
import) → `parse_message_pane` on the same pane text, unchanged shape.

### chat_type rule (R8)

`group` iff the pane header carries `chat-subtitle` (any content) OR the
chat's list row carries a `subgroup-identity` chip; else `direct`; walk
failure → null → v1 default "direct" (staging unchanged). Documented
residual risk: a direct chat whose presence line ever renders with the
same testid would mis-stamp — accepted; the ConversationLog upsert
self-corrects on later drains, wrong rows remain heal-lane.

### Dedup / key stability (R7 + corpus)

- `StagingMessage.native_id` = `wa_id` (data-id is live again) — fact
  identity improves for free; the dedup key STAYS heuristic (v2 key swap
  remains future work per RFC-016 §7.4).
- System rows: `kind="system"`, `sender_name="system"`, and a NEW
  `system_ts` field carries the row's OWN ts (None when ts-less) so
  `heuristic_key` can use it while `sent_at` (msg.ts) carries the R2
  neighborhood ts. Key for system rows =
  `(chat, "system", system_ts or None, actor-stripped body[:64])` —
  actor-stripped = body from the first known system-starter phrase on —
  so the ~Name ↔ +Phone flip-flop twins collapse. Documented risk:
  two DIFFERENT actors joining within one neighborhood (both ts-less)
  share the stripped body and collapse keep-latest — accepted per R7's
  letter, noted for the heal-lane review.
- User rows keep the as-shown ts form ("16:31", not date-resolved) in
  `ts` — REQUIRED for key stability against the existing corpus (old
  facts carry as-shown ts; a date-resolved form would mass-mint twins).

### Verb budget per chat

1 × rows query + 2 × per-row queries (row head; structural descendants
via one `:is(img, [aria-label], [data-testid="msg-meta"],
[data-testid="system-notification-cta-text"], [data-testid^="subtype-"],
[data-testid="system_message"], [data-testid="image-thumb"],
[data-testid="community-message-card-heading"])` query) + 1 × content
fetch + 1 × `chat-subtitle` = ~2n+3 verbs ≈ 17 for a 7-row window —
well inside the 90min tick budget at 50 chats.

## Limitations / not probed (not in the mounted window)

- Reactions, "Forwarded" labels, quoted-reply blocks, deletions of
  OTHERS' messages: legacy text-land handling stays authoritative for
  these shapes in the structured path until a live window contains them
  (reaction rows never render in the current bottom window of any
  probed chat; the parser treats a reaction-shaped record body via the
  existing REACTED_RE as a safety net).
- The `created group` row: vocabulary assumed identical to the other
  system rows (notification container + heading); fixture synthesized.
- Multi-day windows: day dividers have no anchor — dates ride
  `data-pre-plain-text` (text rows) and neighborhood carry-forward
  (media rows), so cross-day windows are correct WITHOUT dividers; a
  media row at a window head on a NEW day gets no date (renderer falls
  back to capture date) — accepted, R2-consistent.
