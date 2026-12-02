# telegram-importer — Provider Spec

Telegram ingestion provider for MemoGarden: syncs the operator's own Telegram
account — messages, edits, deletions, service events; media in a later slice —
into Soil/Core as `Message` facts and `ConversationLog` entities, and eventually
supersedes the standalone Archivist media archiver (§6).

**Status: design decided, implementation not started.** Design calls were
settled with the operator on 2026-12-02 (§2). Implementation is deliberately
parked until the WhatsApp provider (RFC-016) has soaked — the operator has
explicitly not counted it a success yet.

**This is a provider spec, not an RFC.** The provider instantiates ratified
patterns — RFC-012 (provider accounts + HACM), RFC-013 (E3 trigger lane),
RFC-014 (`ENTITY_UPSERTS`), RFC-016 (`Message`/`ConversationLog`/tombstone/
supersedes conventions, two-half split) — and introduces **no new fact types,
no new entity types, no schema changes**. This document records the
instantiation decisions and the implementation plan; runbook mechanics will
accrue in a `HANDOVER.md` once implementation starts (doc-layering rule,
`docs/agents.md`).

---

## §1 Purpose

- Ingest the operator's own Telegram account (cloud chats only) into MemoGarden
  as first-class personal information, with the same fidelity guarantees as the
  WhatsApp provider: edits versioned via supersedes, deletions recorded as
  tombstones — Telegram's deletes are *silent* (nothing remains in chat
  history), so the tombstone path is more than cosmetic here; it is the only
  record a deletion happened.
- Keep the account safe: the listener behaves like an official multi-device
  client with explicit politeness protocols (§4). Read-only invariant (§4.6).
- Retire Archivist (the standalone Telethon media archiver for one forum topic)
  without a capability gap, once the provider's media tier is verified (§6).

## §2 Decided design (operator rulings, 2026-12-02)

Four calls settled via structured Q&A; two overrode agent recommendations:

| Call | Decision |
|---|---|
| Deletion/edit capture | **Always-on Telethon listener** — operator's words: "similar to Telegram's own client, with politeness protocols to avoid GET spam" (over the agent-recommended hourly-batch shape) |
| Archivist switchover | **Parallel run** — provider v1 ships message-only; Archivist keeps covering the household topic until the provider's media tier is built and verified |
| Media custody | **AttachmentStore custody** — provider downloads go straight into the content-addressed store; the `~/O&K Media/` directory convention ends at switchover (over the agent-recommended keep-and-reference) |
| Existing 132 archived media items | **Retroactive migration** — one-shot copy into AttachmentStore + File facts, then retire `~/O&K Media/` only after verified switchover |

Also fixed by prior rulings: reuse the existing Archivist `api_id`/`api_hash`
(Telegram allows one app per account at my.telegram.org; the operator renamed
the app in the dev UI — cosmetic only: the name surfaces as `app_name` in
`account.getAuthorizations`, credentials and sessions unaffected).

## §3 Architecture — two-half split (RFC-016 precedent)

```
[Telegram DC] ⇄ memogarden-telegram.service (always-on Telethon listener)
                   │  own MTProto session; ZERO Core credentials
                   │  writes atomic telegram.stage.v1 JSON files
                   ▼
   ~/.local/share/memogarden/telegram-staging/
                   │  poke: POST /api/v1/providers/telegram/run
                   │        (restricted provider_run key, RFC-013 E3 lane)
                   ▼
   in-server "telegram" importer (registered provider, shared api venv)
                   │  presence-as-queue + ack-after-commit
                   ▼
        Soil Message facts + Core ConversationLog entities
```

**Half 1 — listener (off-server daemon, new unit):**
- Package `telegram_importer` in this directory; entry `listen.py`.
- Telethon v1 (stable line, 1.42.x; v2 unfinished — pin the PyPI version and
  watch the upstream GitHub→Codeberg migration). Pure Python: installs into the
  shared `memogarden-api/.venv` as an editable package — **+1 systemd user
  unit, +0 venvs** (service-minimalism accounting, standing rule §2).
- Unit `memogarden-telegram.service`: always-on, `Restart=on-failure`, own
  session file (never shared with another process — SQLite + `AUTH_KEY_
  DUPLICATED`).
- Credentials: `api_id`/`api_hash` + session string in HACM (`service_account`
  type), referenced via `provider_accounts.credential_ref` (RFC-012). Migrating
  them out of Archivist's gitignored `config.toml` — where the api_hash
  currently lives alone (sysinfo incident 2026-10-08 open item) — closes a
  known credential-hygiene gap.
- `AuthKeyUnregistered` and friends → raise with `.auth_failure = True` so the
  runtime parks `provider_accounts.status = 'needs_reauth'` instead of
  retry-looping against a dead login.

**Half 2 — importer (in-server, registered provider):**
- Class `TelegramImporter`, drains staging via presence-as-queue +
  ack-after-commit (staged file deleted only on generator re-entry after the
  per-fact commit — sessions-importer precedent).
- Near-real-time drain: listener pokes `POST /api/v1/providers/telegram/run`
  with a restricted `provider_run`-capability key (the sessions-importer
  pattern); the shared hourly heartbeat remains the fallback.

## §4 Politeness protocol (operator-ruled)

The listener's license to exist is behaving like an official client:

1. **Push-first**: stay connected; consume socket updates as they arrive.
   This is what makes silent deletes capturable — `updateDeleteMessages` /
   `updateDeleteChannelMessages` arrive as updates, not as history diffs.
2. **Difference gap-fill**: `updates.getDifference` on startup and after
   connectivity gaps; per-channel `getChannelDifference` short-polls only when
   passive delivery stalls (Telegram's own docs recommend ≤10 channels). These
   difference calls replay edits *and* deletions inside the pts window, so
   brief disconnects lose nothing; a `differenceTooLong` overflow is a
   documented data-loss window to minimize, never to paper over.
3. **No `GetHistory` sweeps**: history backfill happens once per newly allowed
   chat, budgeted reverse-chronological (RFC-012 §4.10). Never scheduled.
4. **Honor FloodWait**: `flood_sleep_threshold` auto-sleep; never hammer
   through rate-limit errors.
5. **One persistent session**, fixed device metadata, no login churn.
6. **Read-only**: never send, never `readHistory` (unread badges stay intact
   across devices), never mutate account settings (RFC-016 §11 invariant).

## §5 Mapping to Soil/Core (all existing types)

- **Messages** → Soil `Message` facts (RFC-016 conventions, triage default per
  SG-7). Unlike WhatsApp v1, `data.native_id` is populated from day one
  (Telegram ids are stable and available). `data.channel` = chat id;
  `metadata.tg_chat_id`, `metadata.tg_topic_id` (forum topics; topic id =
  root message id), `metadata.tg_forwarded_from`, `metadata.tg_ttl_period`,
  `metadata.tg_reactions` (aggregate — reactions are not facts, RFC-016
  ruling; Premium Saved-tags are emoji reactions on peer=self, so they arrive
  free), `content_hash`, `kind` (`text|photo|video|voice|document|sticker|
  poll|system|tombstone|...`).
- **Edits** → new `Message` fact + full bidirectional supersedes:
  `soil.mark_superseded(old, new, now)` **and** the `SystemRelation(
  kind="supersedes", source=new, target=old)` returned from
  `create_relations()` — fixing the relation omission currently in
  `whatsapp_importer`.
- **Deletions** → system `Message` tombstone fact
  (`metadata.tombstone_of: <native_id>`); the original fact stays intact
  (immutable memory — it *was* observed). Common-box deletes
  (`updateDeleteMessages`) carry no chat id → attribute via a
  `msg_id → chat` projection queried from ingested facts (projected SQL,
  never list-everything — mbox-scale lesson). Channel deletes carry
  `channel_id` directly.
- **Conversations** → Core `ConversationLog` upserts (`ENTITY_UPSERTS = True`),
  natural key `{"source": "telegram", "chat": <chat_id>}`, gated to chats
  contributing ≥1 new fact per sync (no entity churn on dedup-only ticks).
  **Chats pinned by numeric id in config, never by title** — Archivist
  learned this the hard way ("O&K Household!" has a migrated basic-group twin
  sharing the title).
- **Service events** (title changes, joins/leaves, pins) → `message_type:
  "system"` facts; title changes also update the ConversationLog.

## §6 Media tier & Archivist switchover (parallel run)

v1 ships message-only. The media tier is a later slice of the same listener:

1. **Provider downloads** → AttachmentStore (`memogarden-utils`,
   content-addressed by sha256). `File` facts (`filename`, `mime_type`,
   `size`, `sha256`, `content_path` into store custody) linked to their
   `Message` via the bare `contained_by` `system_relation`.
2. **Retroactive migration** (one-shot tool, `tools/migrate_archivist_media.py`):
   copy the 132 files already in `~/O&K Media/` into the store; provenance
   from Archivist's `metadata.json` (date_posted, sender, msg id) + sha256 of
   the file on disk; create `File` facts + relations; idempotent by sha256.
3. **Switchover gate** — `~/O&K Media/` retirement is *not automatic*. All of:
   (a) full sha256 match on every migrated file, (b) media tier verified in
   production (new topic-396 media landing in store custody), (c) explicit
   operator lookover. These are family photos and the delete is irreversible.
   Archivist's units (`archivist.service`, `archivist-backfill.{service,timer}`,
   tracked in ~/sysinfo) and its session retire in the same gated step,
   recorded in sysinfo per its protocols.
4. Moving bytes into MG custody closes the offsite-backup coverage gap flagged
   in sysinfo incident 2026-10-08.

## §7 Scopes & chat allowlist

- Per-chat scope mapping rides provider config (SG-7 precedence: provider-set
  scopes first). O&K Household! (`-1001830194510`, topic 396) → Household
  scope. Unmapped allowed chats default fail-closed to `triage`.
- Broadcast channels **excluded by default**; opt-in via explicit numeric-id
  allowlist (config-level, reversible). Rationale: channel volume floods Soil,
  blows through the ~100k-event channel pts box, and degrades triage/search.
- The Household@sensitive question rides the labeling-ontology thread (TBD
  there), not this spec.

## §8 Out of scope

- **Secret chats** — E2EE, device-bound to the phone; cloud sync is impossible
  by design.
- **Stories, drafts, typing/presence** — ephemeral noise.
- **Scheduled messages** — skipped in v1; captured when actually sent (real
  ids arrive via `updateDeleteScheduledMessages.sent_messages`). Optional
  later opt-in for Saved-Messages scheduling (reminder use).
- **Writes** — none, ever (§4.6).
- **Contacts / Agent upserts** — deferred (easy later from `User` objects).

## §9 Implementation slices

1. **Listener skeleton** — package layout, pinned Telethon, login flow (own
   session), staging writer, systemd unit, trigger key.
2. **Importer + drain** — registered provider, staging drain, ConversationLog
   upserts, console provider form (api#106 precedent).
3. **Live verification** — push-first round-trip on the real account
   (message/edit/delete→tombstone), flood-wait behavior observed, drain
   latency measured; O&K topic history backfill last (budgeted).
4. **Media tier** — downloads → AttachmentStore; then §6.2 migration.
5. **Switchover** — §6.3 gated retirement of `~/O&K Media/` + Archivist.

### Known gotchas to encode during implementation

- Telegram strips EXIF from compressed photos (Archivist lesson) — capture
  timestamps only, be honest about `date_taken` fidelity.
- `differenceTooLong` = documented data-loss window (§4.2) — log it loudly.
- DM/basic-group message ids are unique per account; one global
  `msg_id → chat` map suffices (§5).
- Only one app per Telegram account exists — this provider *shares* the
  Archivist api_id; any api-level reputation is shared too. Months of clean
  24/7 Telethon history on this combo de-risks it empirically.

## §10 References

- RFC-012 (provider accounts/HACM) · RFC-013 (E3 trigger lane) · RFC-014
  (`ENTITY_UPSERTS`) · RFC-016 (WhatsApp provider: messaging conventions,
  two-half split, read-only invariant)
- `~/sysinfo/incidents/2026-10-08-telegram-media-archiver.md` — Archivist
  design, session discipline, offsite-backup gap
- Telegram API docs: [updates/difference](https://core.telegram.org/api/updates),
  [forum topics](https://core.telegram.org/api/forum),
  [scheduled messages](https://core.telegram.org/constructor/updateDeleteScheduledMessages),
  [API terms](https://core.telegram.org/api/terms)
- Cross-session exploration memory: `memogarden-telegram-provider-exploration`

---

**Last Updated:** 2026-12-02
**Maintained by:** project contributors
