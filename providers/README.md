# Providers

Ingestion providers feed MemoGarden its facts. This file is the **map** — per-provider
detail lives in each provider's own README/HANDOVER. Agent-facing entry: the `memogarden`
skill (auth lanes) and `docs/agents.md` (operating handbook).

**Last verified:** 2026-11-30 (registry state checked against core.db; provider facts
checked against code/READMEs/HANDOVER files); 2026-12-02: whatsapp-importer
(registered 12-01) and telegram-importer (spec only, not yet registered) rows added

## The two lanes

| Lane | Providers | Invocation |
|---|---|---|
| In-server (registered) | gmail, tada, rss, gcal (interval 3600), sessions (900), whatsapp | provider runtime runs them in-process on the heartbeat; per-(provider, account) single-flight; manual trigger via `POST /api/v1/providers/run` |
| Off-server | mbox-importer (manual CLI), docling-extractor (systemd timer + socket worker), whatsapp-importer (Terrarium session + scan ticks → staging), telegram-importer (spec: always-on Telethon listener unit → staging) | outside the API process by design (bulk import; heavy document conversion; browser automation; persistent MTProto session) |

Registry state verified against the core.db `providers` table, 2026-11-30.

## Providers at a glance

| Provider | Writes | Cursor / dedup | Gotcha |
|---|---|---|---|
| gmail-importer | Email facts + content-addressed attachments (idempotency on (email, filename)) | historyId cursor, advanced only on clean run | Gmail attachment ids change between fetches; never trust `resultSizeEstimate` |
| mbox-importer | Email facts with thread reconstruction | none — dedup by (account, Message-ID) | dedup must use a projected SQL scan; the list-all approach transiently allocated ~2 GB (2026-11-20 worker-timeout incident) |
| tada-importer | Task facts + linked Note facts | `last_day` cursor + per-type done-sets | `tada serve` has no auth — keep `base_url` localhost-bound |
| rss-importer | Entry facts + raw-feed Attachments; OPML seeding via `memogarden import opml` | done-set rebuilt from Soil each sync; state = politeness cache only | the runtime has no run timeout — hence bounded 15s sockets + 20-min sweep budget |
| gcal-importer | ENTITY_UPSERTS: mutable Event entities; Soil facts only via mark-occurred review action | per-calendar syncToken + etag map; 410 GONE → inline reseed; monthly audit | shares the HACM credential entry with gmail — revoking it disconnects both |
| sessions-importer | drains terrarium staging cache → gmail-parity Attachment facts | presence-as-queue + (session, sha256) dedup | ack-after-commit: staged file deleted only on generator re-entry post-commit; partials untouched |
| docling-extractor | ~/Documents PDFs → Attachments + Document facts + markdown Artifacts + doc_class rules | remediation lane tails the Soil change_log from a checkpoint | socket-activated units receive LISTEN fd 3 — accept on it, never self-bind; nested `get_soil()` breaks the context flag; provider lanes never import api code (SG-9) |
| whatsapp-importer | Terrarium scrape → Message facts (tombstone on delete) + ConversationLog upserts | presence-as-queue staging drain; native_id + content_hash supersedes | ack-after-commit (staged file deleted only on generator re-entry post-commit); the browser scrape is the fragile half — real_click=False default post #27×#28 |
| telegram-importer | **spec only, not registered** — planned: MTProto listener → staging → Message facts (silent-delete tombstones) + ConversationLog upserts; media tier → AttachmentStore later | planned: staging presence-as-queue; native_id + content_hash supersedes; listener-side pts state | shares Archivist's api_id (one app per Telegram account); common-box deletes carry no chat id → msg→chat map; never share the session file across processes |

## The provider contract

New providers implement a class with:

- `__init__(config: dict[, account: dict])` — account support detected via signature
- `sync(since)` yielding `system.soil.Fact` instances or dicts
  `{type, data, metadata[, canonical_at]}`
- optional: `verify_account()`, a `PLATFORMS` class attr, `create_relations(fact)`
- entity upserts (RFC-014) yield `{"op": "upsert_entity", "type", "key", "data",
  "metadata"}` dicts — **the capability must be declared** or the runtime rejects the run

Register: `memogarden register provider --name --module --class --interval [--config]`,
then restart `memogarden.service`. Mechanics (origin pin `MEMOGARDEN_PROVIDER_ROOTS`,
`.pth` importability in the server venv, single-flight, auth-failure parking) live in
`memogarden-api/api/provider_registry.py` and `provider_runtime.py`.
