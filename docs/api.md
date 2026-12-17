# MemoGarden API Documentation

**Last Updated:** 2026-12-09
**Version:** 0.1.0

Complete reference for MemoGarden APIs - Semantic API, REST API, and Authentication.

---

## Table of Contents

1. [API Overview](#api-overview)
2. [Providers API (`/api/v1/providers`)](#providers-api-apiv1providers--ingestion-registry)
3. [Provider Runs (RFC-015 §3.2)](#provider-runs-rfc-015-32)
4. [Authentication](#authentication)
5. [Scopes & Grants (RFC-011)](#scopes--grants-rfc-011)
6. [Semantic API (`/mg`)](#semantic-api-mg)
7. [REST API](#rest-api)
8. [Error Handling](#error-handling)
9. [Common Data Types](#common-data-types)
10. [System Endpoints](#system-endpoints)
11. [See Also](#see-also)

---

## API Overview

MemoGarden's HTTP surface spans the message-passing
[Semantic API (`/mg`)](#semantic-api-mg), the resource-based
[REST API](#rest-api), and the JWT-only operator read surfaces documented
in the subsections below (console reads, decision-model recommendations,
artifacts, documents).

### Operator Console Reads (RFC-015 §3.3)

JWT-only operator conveniences backing the Operator Console
(`/console/*` pages — Triage, Scopes & grants, Keys & agents, Providers,
Occurrences, Audit, Settings; no dashboard by operator decision).
Since the 2026-11-19 consolidation the console is the single web GUI:
Keys & agents does full mint/bind/revoke in-console and the standalone
login/api-keys/agents/settings pages are retired (their URLs redirect
into the console):

```bash
# Triage queue: facts + entities labeled into a scope (default: builtin triage)
curl -H "Authorization: Bearer $JWT" \
  "http://localhost:8600/api/v1/triage?limit=200&account=UOB"
# → {"scope", "facts": [...], "entities": [...], "total_facts", "total_entities"}

# Authority overview: scopes + item counts, grants per key, provider policies
curl -H "Authorization: Bearer $JWT" http://localhost:8600/api/v1/scopes/overview
# → {"enforcement", "scopes": [{uuid, label, fact_count, entity_counts}],
#     "grants": [{key_id, key_label, agent_label, grants: [...]}],
#     "provider_policies": {name: policy}}

# Occurrence review queue: past-end events, occurred_at null, no fact yet
curl -H "Authorization: Bearer $JWT" \
  "http://localhost:8600/api/v1/events/pending-review?window_days=30"
# → {"events": [...], "count", "total_unmarked", "window_days"}
```

`/api/v1/triage` accepts `scope=` (uuid, builtin alias, or label) and
`account=` (RFC-012 attribution stamp).

### Decision-model recommendations + item URLs (2026-11-22)

The triage queue attaches a per-fact `rec` object
(`{pred, confidence, runner, gate, soft?, nn_dist?}`) from the operator-owned
sidecar `~/.local/share/memogarden/triage-model/recommendations.json`
(path override: `MEMOGARDEN_TRIAGE_RECS`; mtime-cached; absence of an
entry = escalate = no badge). `gate` is the binary classification:
`pass` (confident unclassified) or `escalate`; scope routing on
escalated items is a suggestion only. Response also carries
`decision_model` metadata and `sort` (the ordering actually applied).
The console renders badges + one-tap apply; `✨` marks AI recommendations.

`GET /api/v1/triage?sort=explore` orders facts farthest-first by
`nn_dist` (cosine distance to the nearest operator-decided anchor,
written by recommend.py on every entry) so each decision populates the
least-covered region of the item space; rows without the signal (new
mail, no sidecar) sort last, ties keep canonical-time order. Falls
back to `recent` (canonical-time DESC, the default) when the sidecar
predates the signal — check the response `sort` field to know which
applied. Console toggle persists the preference (default `explore`).

```bash
# Agreement eval: operator amend decisions vs stored recommendations
# (first n=100 non-escalated; soft leans and cleared handling per spec)
curl -H "Authorization: Bearer $JWT" "http://localhost:8600/api/v1/triage/eval?n=100"
# → {"model", "generated_at", "target", "n", "correct", "agreement", "decisions": [...]}

# Triage queue, exploration order (default recent)
curl -H "Authorization: Bearer $JWT" \
  "http://localhost:8600/api/v1/triage?limit=200&sort=explore"

# Single-fact inspector (unique item URL /item/<uuid> — console shell):
# any historical uuid resolves forward through supersedes; files
# (contained family, collapsed to live versions) and parents/references
# (contained_by + replies_to, kind-tagged) included. Facts only.
curl -H "Authorization: Bearer $JWT" "http://localhost:8600/api/v1/items/soil_…"
# → {"item": {uuid, type, canonical_at, data, metadata}, "chain": [...],
#     "files": [...], "parents": [{uuid, kind, type, title, scopes}]}

# Item browse/search: scope/type filters; recent browse without q. A
# query runs hybrid — lexical (FTS5 BM25) fused with ✨ semantic (the
# model layer's embed daemon, memogarden-search) — when both planes
# answer; with only one plane up it runs that plane alone (semantic-only
# included); with neither it falls back to narrow keyword LIKE (CJK and
# substrings the tokenizer can't see). Every mode pages with limit/offset;
# a semantic-shaped page walks a candidate list capped at 50 per plane, so
# those modes end there. Daemon hits are re-checked against live rows for
# scope AND type before they are returned (api#91). mode names the plane
# that ran, with "+rerank" appended when the rerank ran on that page;
# index_lag rides along whenever a semantic plane shaped the page.
curl -H "Authorization: Bearer $JWT" \
  "http://localhost:8600/api/v1/items/search?q=lazada%20invoice&scope=Household&type=Email&limit=50"
# → {"mode": "hybrid|semantic|lexical|keyword_fallback|recent"
#     [+ "+rerank"], "results":
#     [{uuid, type, title, canonical_at, scopes, score?}],
#     "offset", "limit", "next_offset", "has_more", "index_lag"?}
```

Console pages: `/console/items` (browse/search) and `/item/<uuid>`
(item inspector; `/console/item?uuid=` redirects). Scope changes from
the inspector cascade to undecided family members (triage/never-labeled
children); decided children and parents are never rewritten.

### Artifacts — ingested documents (statement pipeline, register v2 D9)

The document-ingestion stage (docling worker + watch) creates a Core
`Artifact` entity per document — markdown content, provenance-linked to
its `File` fact (`data.source.file_uuid` — key renamed from attachment_uuid 2026-11-30), scope-labeled in
`data.scopes`. Read surface (all JWT-only, §4.5-gated — advisory while
`MEMOGARDEN_SCOPE_ENFORCEMENT` is off):

```bash
# List (newest first): ?doc_class= & ?scope= (uuid/alias/label) filters
curl -H "Authorization: Bearer $JWT" \
  "http://localhost:8600/api/v1/artifacts?limit=50"
# → {"artifacts": [{uuid, label, category, scopes, pages, seconds,
#     truncated, content_type, created_at, updated_at}],   # no content
#    "total", "offset", "limit"}

# Search: recent (no q) → keyword_fallback (LIKE) → lexical (entity_fts
# bm25 — the runtime-ensured internal index over entity content; FTS
# failures degrade down the ladder, never up). ?doc_class= filters.
# Lexical hits are re-checked against the LIVE entity row for
# existence + scope.
curl -H "Authorization: Bearer $JWT" \
  "http://localhost:8600/api/v1/artifacts/search?q=sp+services&limit=50"
# → {"mode": "lexical|keyword_fallback|recent", "q", "results":
#     [{uuid, label, doc_class, scopes, pages, seconds, updated_at,
#       score?, document, document_stale}],
#     "offset", "limit", "next_offset", "has_more"}

# Detail: full content + provenance + the source fact's summary
curl -H "Authorization: Bearer $JWT" \
  "http://localhost:8600/api/v1/artifacts/core_<uuid>"
# → {"artifact": {…, content, source, classification, derived_from},
#    "source_fact": {uuid, filename, mime_type, size, sha256, …},
#    "document": {uuid, live, superseded_by, engine, format, pages} | null,
#    "remediation": [{uuid, from, lane, reason, engine, realized_at,
#                     outcomes: [{uuid, engine, format, live,
#                                 superseded_by}]}]}
# document.live=false ⇒ the artifact was derived from a superseded
# Document (stale — a remediation engine minted a successor).
# remediation = the causation chain read-back: each flagged request
# (Message fact) with its outcome Document(s); pending = a request with
# no outcomes.

# Source file: the original PDF, streamed from the content-addressed
# store (path resolved under the store root, never trusted verbatim)
curl -OJ -H "Authorization: Bearer $JWT" \
  "http://localhost:8600/api/v1/artifacts/core_<uuid>/file"

# Flag for remediation — mint the request (Message fact + triggers
# relation; the kind's first user). Body {reason} required; the artifact
# row is untouched. The triage-lane dispatcher (timer tail over the
# change_log) routes it to the GLM-OCR handler; the superseding Document
# answers with result_of.
curl -X POST -H "Authorization: Bearer $JWT" \
  -H "Content-Type: application/json" \
  -d '{"reason": "the loan table is linearized"}' \
  "http://localhost:8600/api/v1/artifacts/core_<uuid>/flag"
# → 201 {"message": {uuid, lane, protocol, body}, "relation_uuid"}

# Fragment spans for the HEAD content version (Project Studio §15.4/§15.5 —
# the single-resolver read surface; spans are canonical state in the
# artifact_fragment/artifact_span_set tables, chunked by the Artifact
# Handler and persisted by the api bridge). status: ok (spans follow,
# ordered by document position, abs offsets into the raw markdown of
# content_version) | pending (§15.6 — producer was down at commit; sweep
# fills) | none (never chunked).
curl -H "Authorization: Bearer $JWT" \
  "http://localhost:8600/api/v1/artifacts/core_<uuid>/spans"
# → {"artifact_uuid", "content_version", "status", "spans":
#     [{fragment_id, ord, content, block_hash, block_type, start_char,
#       end_char, abs_start, abs_end}]}
```

Console page: `/console/documents` — browse/search/detail for ingested
documents (doc_class filter: statement/overview/bill/notice/policy/
document/mixed/unknown), with relabel through the existing `/mg edit`
verb (no new write surface; cascade to derived facts is register D8,
a later slice). No REST write surface: artifacts are created by the
extractor only, which stamps `doc_class` at arrival (stage-2 rules-v1,
content-only, evidence-carrying; mixed/unknown stay in Triage).

### Documents — engine payloads behind artifacts (remediation loop, read half)

`Document` facts are GENERATED engine output for one ingested file
(DoclingDocument today; a remediation engine's superseding payload
later) — hash-bound records whose bytes live in the content-addressed
store. Read-only by design: Documents are superseded by engines, never
typed into (artifacts are the CREATED layer above them). JWT-only,
§4.5-gated, same shape as the artifact surface:

```bash
# List: ?engine= & ?derived_from= (source File uuid) & ?live=
# true|false|all (default all) filters
curl -H "Authorization: Bearer $JWT" \
  "http://localhost:8600/api/v1/documents?live=true&limit=50"
# → {"documents": [{uuid, label, format, engine, engine_version,
#     content_type, pages, size, sha256, derived_from, live,
#     superseded_by, realized_at, canonical_at}],   # no payload bytes
#    "total", "offset", "limit"}

# Detail: record + supersession chain (predecessors + successors) +
# derived artifacts (live, labels only) + the remediation request(s)
# this document answers (result_of) + source_file (the derived_from
# File (ex-Attachment) — the original file the engine read)
curl -H "Authorization: Bearer $JWT" \
  "http://localhost:8600/api/v1/documents/soil_<uuid>"
# → {"document": {…}, "chain": [{uuid, label, engine, format, live,
#     superseded_by}], "derived_artifacts": [{uuid, label, doc_class}],
#    "requests": [{uuid, from, lane, protocol, body, realized_at}],
#    "source_file": {uuid, filename, size, mime_type, realized_at}|null}

# Payload: the engine's JSON bytes from the store (same containment
# guard as the artifact /file endpoint)
curl -OJ -H "Authorization: Bearer $JWT" \
  "http://localhost:8600/api/v1/documents/soil_<uuid>/payload"

# File: the ORIGINAL file's bytes — the derived_from File's store
# content (PDF inline by the same allowlist, anything else opaque)
curl -OJ -H "Authorization: Bearer $JWT" \
  "http://localhost:8600/api/v1/documents/soil_<uuid>/file"

# Chain (statement register D8): the File → Document(s) → Artifact(s)
# lineage behind ANY member uuid (File fact, Document fact, or Artifact
# entity) — what a scope decision will cascade to. Read-only; writes
# stay on /mg (the console composes amend/edit from this response,
# migrating artifact source.document_uuid to amended Document uuids).
curl -s -H "Authorization: Bearer $JWT" \
  "http://localhost:8600/api/v1/chains/soil_<uuid>"
# → {"entry": {uuid, plane: fact|entity, role: file|document|artifact},
#    "file": {uuid, label, origin_path, size, mime_type, scopes, live,
#             realized_at}|null,
#    "documents": [{uuid, label, engine, scopes, live, superseded_by,
#                   realized_at}],
#    "artifacts": [{uuid, label, doc_class, scopes, live, created_at}],
#    "uniform_scopes": bool, "live_scopes": [uuids],
#    "hidden_members": 0}
```

The remediation loop (register 2026-11-29 addendum): operator flags an
artifact in artilab → `POST /artifacts/<uuid>/flag` mints the request
(`Message` fact, protocol `remediation.request.v1`, lane `triage` +
`artifact —triggers→ message`) → the dispatcher handles it → a
superseding `Document` mints with `document —result_of→ message` → the
artifact re-derives and its staleness surface clears when the source
pointer moves to the live Document.


> Change Password and Operator CLI were deduplicated (docs#27) — both now live under
> [Authentication](#authentication).

---

> The Semantic API overview that stood here was merged into [Semantic API (`/mg`)](#semantic-api-mg);
> the REST API overview moved to [REST API](#rest-api). (docs#27 dedupe)

## Providers API (`/api/v1/providers`) — Ingestion Registry

Registered providers are executed in-process by the server when due
(heartbeat via the hourly `memogarden-ingest.timer`). Authentication for
these endpoints: `X-API-Key: mg_sk_agent_...` header (API keys are **not**
accepted as Bearer tokens — Bearer is JWT-only).

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/providers` | GET | List registered providers |
| `/api/v1/providers` | POST | Register a provider (`{name, module, class, interval, config, ...}`; `{name, transport: "push", ...}` for remote nodes — see Push providers below) |
| `/api/v1/providers/{name}` | GET | Provider manifest + last run status/detail (includes `transport`) |
| `/api/v1/providers/{name}/push` | POST | Push ingest events to a push provider (synchronous; final run state) |
| `/api/v1/providers/{name}/files` | POST | Upload file bytes to a push provider → File fact in the shared AttachmentStore |
| `/api/v1/providers/{name}/run` | POST | Trigger runs (async 202; account-backed providers run every active account; 400 for push providers) |
| `/api/v1/providers/{name}/run` | DELETE | Cancel a running run |
| `/api/v1/providers/run` | POST | Run all due work — providers plus due accounts (heartbeat endpoint) |
| `/api/v1/providers/{name}/scope-policy` | PUT | Set the provider's scope policy (`{rules, default}`, RFC-011 §4.8; JWT-only) |
| `/api/v1/providers/{name}/accounts` | GET | List the provider's accounts (RFC-012) |
| `/api/v1/providers/{name}/accounts` | POST | Bind an upstream account (`{platform, subject, label?, credential_ref?, config?}`) |
| `/api/v1/providers/{name}/accounts/{id}` | GET | Account manifest (status, last run, error) |
| `/api/v1/providers/{name}/accounts/{id}` | PATCH | Update label/status/config/scope_policy/interval (`scope_policy` PATCH is JWT-only) |
| `/api/v1/providers/{name}/accounts/{id}` | DELETE | Remove the binding (the HACM credential is untouched) |
| `/api/v1/providers/{name}/accounts/{id}/verify` | POST | Server-side credential probe (re-activates `needs_reauth` on success) |
| `/api/v1/providers/{name}/accounts/{id}/run` | POST | Trigger a run for one account (async 202) |

**Provider accounts (RFC-012).** An account binds one provider to one
verified upstream identity (e.g. a Gmail address). Each account syncs on its
own schedule with its own cursor and failure isolation; one dead account
never blocks the others. Lifecycle: `active` → `needs_reauth` (on a
credential-shaped run failure; the heartbeat skips it until re-linked) →
`active` (after `verify` following a re-consent). History ingestion order
(RFC-012 §4.10): a new account ingests its most recent mail first and
walks backward toward its oldest email, one batch per heartbeat, with no
operator action. Tokens live only in HACM
on the host — the API stores the credential *reference* (`{platform}:{subject}`)
and never sees OAuth material. Facts carry `metadata.account` (the verified
subject), which the provider scope policy can match for per-account labeling.
File facts flow through the same runtime seam (type renamed from Attachment 2026-11-30) (RFC-012 §4.9, 2026-11-20)
and are scope-stamped identically to their account's effective policy.
An account may also carry its own **scope policy override**
(`provider_accounts.scope_policy`, `{rules, default}` in the RFC-011 §4.8
shape): when set it REPLACES the provider-level policy entirely for that
account's runs (runs are per-account, so the effective policy resolves once
per run); an explicit null clears the override. PATCHing `scope_policy` is
operator-gated (JWT only — scope labels are authority boundaries, same
invariant as `PUT /providers/{name}/scope-policy`). `GET` manifests and
`list accounts` include the field (`null` = inherit the provider policy):

```bash
# Link a Gmail account end-to-end (consent + HACM + registry row in one
# command; opens a browser for Google consent):
python -m gmail_importer.ingest auth-login --account you@gmail.com \
    --label work --register

# Manage accounts via the CLI (token-free registry surface):
memogarden list accounts --provider gmail
memogarden show account --provider gmail --subject you@gmail.com
memogarden verify account --provider gmail --label work
memogarden run account --provider gmail --subject you@gmail.com
memogarden remove account --provider gmail --id <uuid>

# Per-account scope policy (JWT; REF = scope label, triage/personal alias,
# or uuid; `none` = explicitly unscoped):
memogarden edit account gmail --label nyjc --default-scope NYJC
memogarden edit account gmail --label nyjc --clear-scope-policy
```

Registration requires the provider module to be importable in the server
environment and its class to implement the Provider Protocol
(`cls(config)` + `sync(since)` yielding Facts; optional
`create_relations(fact)`). The gmail provider is published at
[memogarden/memogarden-gmail-provider](https://github.com/memogarden/memogarden-gmail-provider).

**CLI:** the `memogarden` CLI ([memogarden-client](../memogarden-client/README.md))
wraps registration — `memogarden register provider` posts to this endpoint:

```bash
export MEMOGARDEN_URL=http://localhost:8600
export MEMOGARDEN_API_KEY=mg_sk_agent_...

# Field flags (name, module, class are required)
memogarden register provider \
    --name gmail \
    --module gmail_importer.provider \
    --class GmailProvider \
    --interval 3600 \
    --config batch_limit=1000

# Or a JSON payload file / stdin ('-' reads stdin)
memogarden register provider --file payload.json
```

Optional flags: `--interval` (seconds, >= 60, default 3600),
`--description`, `--disabled`, `--config KEY=VALUE` (repeatable; VALUE is
parsed as JSON when possible). `--file` takes a JSON object with the same
fields and cannot be combined with field flags. Exit codes: 0 success,
1 error, 2 usage error.

### Push providers (remote provider nodes — `provider_push` / `artifact_write`)

A provider whose code does not live on the server registers with
`transport: "push"` (no `module`/`class` — the code lives on the remote
node; MG Android and Terrarium Android are the first). Push providers
ingest over HTTP, never run server-side (the heartbeat and the run
endpoints skip/refuse them), and flow pushed items through the exact same
runtime pipeline as in-process providers: SG-7 scope-policy labeling
(fail-closed triage default), File sha256 within-scope dedupe
(memogarden#23), `provider_runs` bookkeeping with `triggered_by='external-app'`
and the authenticating key's name (`triggered_by_key` — attribution travels
with the label).

```bash
# Register (JWT — registering providers is a trust act):
curl -X POST http://localhost:8600/api/v1/providers \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name": "mg-android", "transport": "push",
       "description": "phone provider node"}'

# Optional entity lanes are DECLARED at registration (facts need none):
#   "capabilities": ["upsert_entities", "retire_entities"]
```

**Push events** — `POST /api/v1/providers/<name>/push` (any authenticated
principal, or a restricted key with the `provider_push` capability):

```json
{
  "account_id": "",
  "events": [
    {"type": "Message", "data": {"text": "..."}, "metadata": {"lane": "bank"},
     "canonical_at": "2026-12-10T09:00:00Z"},
    {"op": "upsert_entity", "type": "App", "key": {"package": "com.x"},
     "data": {"package": "com.x", "label": "X"}}
  ]
}
```

Synchronous — the response is the FINAL run state:
`{"name", "run_id", "status": "success", "detail": {facts_inserted,
facts_deduped, entities_*, relations_created, events_deduped}, "facts":
[{"uuid", "deduped"}]}`. Semantics:

- Fact events take the provider-yield shape (`{type, data[, metadata,
  realized_at, canonical_at]}`); `metadata.scopes` set by the client wins
  over the policy (SG-7), and `metadata.parent_uuid` inherits the parent's
  current scopes plus gains a `contained_by` relation (resolved after the
  batch, so children may precede parents within one push).
- Delivery is **at-least-once**: facts commit individually; redelivery
  dedupes on File sha256 and on `Event` facts carrying a stable
  `data.event_uuid` (`events_deduped`).
- Batches are capped at 500 events; malformed events are rejected
  (400) BEFORE the run is claimed — zero writes.

**Upload files** — `POST /api/v1/providers/<name>/files?filename=...`
(any authenticated principal, or a restricted key with `artifact_write`).
Body = raw bytes; the endpoint stores them in the shared content-addressed
AttachmentStore and lands a File fact (same shape every attachment lane
produces), ready for downstream postprocessing (docling → Document +
Artifact). Query params: `filename` (required), `mime_type`,
`parent_uuid` (scope inheritance + containment), `account_id`. Response:
`{"file_uuid", "sha256", "size", "deduped", "run_id", "detail"}`. Cap:
`max_upload_bytes` (`[api]` TOML setting, default 25 MiB; 413 over) under a
global `max_content_length` (default 32 MiB) that guards every route.

## App enrollment (RFC-018)

Linking an app to the instance is an **operator-consented grant flow**
(RFC-018): the app submits a pending request describing itself and what it
wants; the operator reviews it on the console (`/console/enrollments`) and
approves or rejects; approval **atomically mints** the app's provider row
(push transport) and API key with exactly the approved access. The app then
completes the flow and learns its key **exactly once**.

Flow shape (device-flow style): the **claim token is minted at intake** and
returned to the app once; the app holds it, polls `GET /<id>` until the
status flips to `approved`, then trades the token at `/claim` for its key.
The console operator never handles credential material. The JWT-gated
registration endpoints (`POST /api/v1/providers` + `POST /api-keys/`)
remain unchanged as the break-glass manual path (RFC-018 §11).

### Verbs

| Verb | Path | Auth | Purpose |
|------|------|------|---------|
| POST | `/api/v1/enrollments` | public | Intake — create a pending request; returns `{id, status, provider_name, display_name, created_at, expires_at, claim_token}` (token shown once) |
| GET | `/api/v1/enrollments/<id>` | public | Status poll — `{id, status, provider_name, display_name, created_at, expires_at, decided_at?}`; never exposes request detail, hashes, or key ids |
| POST | `/api/v1/enrollments/<id>/claim` | public | Completion — `{claim_token}` → `{api_key, key_id, provider_name, capabilities, scope_grants}` **once**, row locks to `claimed` |
| GET | `/api/v1/enrollments` | JWT | Review queue — pending only, newest first, with `source_ip`, `device_fingerprint`, and the requested set |
| POST | `/api/v1/enrollments/<id>/approve` | JWT | Approve (optionally shrink) — atomically mints provider row + key; body fields all optional (`capabilities`, `provider_capabilities`, `scope_grants`, `provider_name`); omitted = as-requested |
| POST | `/api/v1/enrollments/<id>/reject` | JWT | Reject — decision record; a re-requesting app is a new review |

### App-side flow (curl)

```bash
# 1. Intake — the app knows only the instance URL. Save id + claim_token.
curl -s -X POST https://host.example/api/v1/enrollments \
  -H 'Content-Type: application/json' \
  -d '{"provider_name":"mg-android","display_name":"Pixel 9",
       "device_fingerprint":"andro-9f2a",
       "wants":{"capabilities":["provider_push"],
                "provider_capabilities":["upsert_entities"],
                "scope_grants":["personal"]}}'
# → 201 {"id":"…","status":"pending",…,"claim_token":"9a2b…"}

# 2. Poll until the operator approves.
curl -s https://host.example/api/v1/enrollments/<id>     # → {"status":"pending"}
curl -s https://host.example/api/v1/enrollments/<id>     # → {"status":"approved",…}

# 3. Claim — once. Store the key; discard the token.
curl -s -X POST https://host.example/api/v1/enrollments/<id>/claim \
  -H 'Content-Type: application/json' -d '{"claim_token":"9a2b…"}'
# → 200 {"api_key":"mg_sk_agent_…","key_id":"…","provider_name":"mg-android",
#        "capabilities":["provider_push"],"scope_grants":["…uuid…"]}

# 4. Live — the key authenticates like any restricted key.
curl -s -X POST https://host.example/api/v1/providers/mg-android/push \
  -H "X-API-Key: mg_sk_agent_…" -H 'Content-Type: application/json' \
  -d '{"events":[{"type":"Message","data":{"text":"hi"},"metadata":{}}]}'
```

### Operator approval (curl)

```bash
TOKEN=…  # operator JWT
curl -s https://host.example/api/v1/enrollments -H "Authorization: Bearer $TOKEN"
curl -s -X POST https://host.example/api/v1/enrollments/<id>/approve \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{}'
# shrink: {"capabilities":["artifact_write"],"scope_grants":[]}
# rename: {"provider_name":"mg-android-pixel9"}
curl -s -X POST https://host.example/api/v1/enrollments/<id>/reject \
  -H "Authorization: Bearer $TOKEN"
```

### Status semantics

`pending` → `approved` → `claimed` is the live path; `rejected` and
`expired` are terminals the verbs answer precisely:

- approve/reject on a pending request past its TTL → flips `expired`, **410**.
- claim on an expired row → **410**; claim before approval → **409**
  (`not_approved`); claim after claim → **409** (`already_claimed`);
  wrong token → **403** (`invalid_claim_token`).
- approved-unclaimed past the claim TTL → **410** on claim, and the minted
  (never-delivered) key is **revoked** — an expired approval is a decision
  record, never a live credential. Re-approval of a decided row → **409**.

### Limits and configuration (`[api]` TOML section)

| Key | Default | Meaning |
|-----|---------|---------|
| `enrollment_pending_ttl_minutes` | 60 | Pending request TTL |
| `enrollment_claim_ttl_minutes` | 60 | Approved-unclaimed TTL |
| `enrollment_max_pending` | 10 | Pending queue depth bound (429 `queue_full` over) |
| `enrollment_rate_limit_per_hour` | 20 | Intake rate per source IP (429 `rate_limited` over) |

### Security notes

- **Single-show key**: plaintext key material exists only in the claim
  response; at rest only bcrypt hashes. The minted key is derived
  (HMAC over the claim-token hash + server secret), so approval can mint
  atomically while the plaintext exists nowhere — and the claim NULLs the
  stored claim-token hash, so post-claim the key is unreconstructable
  even given the server secret (the derivation window is exactly
  approve→claim, bounded by the claim TTL and the sweep's revoke).
- **Claim token**: minted at intake, hashed at rest (bcrypt), redeemable
  once; `claimed` locks the row.
- **Nothing but approval creates authority** — RFC-010 INV-1's carve-out
  (RFC-018 §9): intake writes inert pending state only; credentials exist
  solely as the attributed consequence of a JWT-gated approval, recorded
  as an operator-attributed Action fact (`enrollment_approve`).
- Intake is unauthenticated by design and fails closed: unknown scope
  references fail the approval (row stays pending); names of registered
  providers and the reserved `run` are refused; capabilities are pinned
  vocabularies (`provider_push`/`artifact_write` for the key,
  `upsert_entities`/`retire_entities` for the provider row).
- Enrolled keys carry **no default expiry** in v1 (RFC-018 §18 rec);
  rotation/re-link is out of scope; namespacing is convention only.

## Provider Runs (RFC-015 §3.2)

Run history is readable — the verification side of delegated triggers:

```bash
# Recent runs for a provider, newest first (filters: account_id, status, limit)
curl -H "X-API-Key: $KEY" \
  "http://localhost:8600/api/v1/providers/gmail/runs?status=failed&limit=20"
# → {"runs": [{"id", "provider_name", "account_id", "status", "started_at",
#              "finished_at", "triggered_by", "triggered_by_key",
#              "external_app_id", "detail"}], "count": n}

# Single run by id (same principal class: any authenticated principal)
curl -H "X-API-Key: $KEY" http://localhost:8600/api/v1/runs/<run_id>
```

`account_id=''` selects provider-level runs only. `detail` carries the
run's counts/error JSON. Read-only and non-governed: matches provider
GET's principal class (JWT or any API key). The CLI reads these via
`memogarden list runs --provider gmail` and `memogarden show run <id>`.

---

## Authentication

All API endpoints require authentication. MemoGarden supports two methods:

### JWT Token Authentication (Recommended)

**How it works:**
1. Login with username/password to receive JWT token
2. Include token in `Authorization` header
3. Token is valid for 30 days (configurable)

**Login:**
```bash
curl -X POST http://localhost:8080/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "changeme"}'
```

**Response:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "user": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "username": "admin",
    "is_admin": true,
    "created_at": "2026-02-14T10:00:00Z"
  }
}
```

**Using the token:**
```bash
export TOKEN="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."

# Semantic API
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"op": "query", "filters": {"_type": "Transaction"}}'

# REST API
curl http://localhost:8080/api/v1/transactions \
  -H "Authorization: Bearer $TOKEN"
```

### API Key Authentication

**How it works:**
1. Create API key via API or UI
2. Include key in `X-API-Key` header
3. Keys never expire (unless revoked)

**Agent auth model:** API keys are the intended credentials for agents and
automated clients — `agent` is the only key type (every key looks like
`mg_sk_agent_<64 hex>`). The flow: the human operator logs in (JWT) and
mints **one key per agent** via `POST /api-keys/`, naming it after the agent
(e.g. `{"name": "claude-code"}`); the name shows up in key listings
(`GET /api-keys/`) so operators can tell agents apart. Agents never see a
login flow — they hold a key and send it as `X-API-Key`. Key-management
endpoints accept JWT only, so a key holder cannot list, create, or revoke
keys. **Key authority is scoped by grants (RFC-011):** a key holds a set of
scope grants — scopes it may *enter* — and starts with none (unscoped-only:
it sees the global space of unlabeled items and nothing else). JWT operator
sessions are sovereign: implicit all-grants, no filtering. See
[Scopes & Grants](#scopes--grants-rfc-011) below.

**Agent identity (RFC-010):** keys can be *bound* to an `Agent` entity —
minted by the operator via `POST /agents`. Bound keys attribute their
operations to the agent: Action facts and the `/mg` response envelope
carry `actor = core_<agent uuid>` + `actor_type = "agent"`; unbound keys
keep `actor = username` with `actor_type = "api_key"` (a queryable
attribution-gap marker); JWT sessions use `actor_type = "operator"`.
Identity issuance is explicit and operator-gated — no code path in
authentication creates identity state. Bind at key creation
(`agent_id` field) or later via `PATCH /api-keys/<id>`; rotation and
multi-machine = new keys bound to the same agent. Agents introspect
their canonical identity via `GET /auth/me` with their key. See
[RFC-010](../plan/rfc_010_agent_identity_v1.md) for the full spec.

| Auth state | `actor` | `actor_type` |
|------------|---------|--------------|
| Key bound to agent | `core_<agent uuid>` | `agent` |
| Key unbound | owning username | `api_key` |
| JWT session | username | `operator` |

**Restricted key classes (capabilities):** keys minted with a non-empty
`capabilities` list are *restricted* — the middleware allows them only on
endpoints covered by those capabilities and returns `403 capability_denied`
for everything else. Known capabilities:
`provider_run` (may request provider runs — `POST /api/v1/providers/run`,
`POST /api/v1/providers/<name>/run`,
`POST /api/v1/providers/<name>/accounts/<id>/run`);
`provider_push` (may push ingest events to push providers —
`POST /api/v1/providers/<name>/push`);
`artifact_write` (may upload file bytes to push providers —
`POST /api/v1/providers/<name>/files`).
Each covers only its endpoints; none can read or write facts, entities,
keys, or provider config. Keys minted without capabilities
are unrestricted (legacy behavior). Capability sets are set at creation or
via `PATCH /api-keys/<id> {"capabilities": [...]}` (JWT only, audited as
`set_capabilities` Action facts). Use case: infrastructure daemons that
should trigger work but hold no read/write authority (e.g. the browser
sessions daemon's post-close drain trigger — RFC-013 ingestion register E3),
and remote provider nodes whose ingest lane is scoped to exactly its two
write verbs.

**Create API key:**
```bash
curl -X POST http://localhost:8080/api-keys/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name": "my-app"}'
```

**Response (full key shown only once):**
```json
{
  "id": "key_xxx",
  "name": "my-app",
  "key": "mg_sk_agent_9a2b8c7d...",  // Save this!
  "prefix": "mg_sk_agent_",
  "created_at": "2026-02-14T10:00:00Z"
}
```

**Using the key:**
```bash
curl http://localhost:8080/api/v1/transactions \
  -H "X-API-Key: mg_sk_agent_9a2b8c7d..."
```

### Authentication Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/auth/login` | POST | Login and get JWT token |
| `/auth/logout` | POST | Logout (no-op for stateless JWT) |
| `/auth/me` | GET | Identity introspection — user info (JWT) or agent identity (key); includes `actor_type`/`actor`, `grants`, `active_scope` (RFC-011) |
| `/auth/change-password` | POST | Rotate the operator's password (JWT only; current password required; registration policy applies — RFC-015 §3.1) |
| `/admin/register` | POST | One-time admin registration (localhost only, first run) |
| `/api-keys/` | GET | List API keys (includes `agent_id`) |
| `/api-keys/` | POST | Create new API key (optional `agent_id` to bind, RFC-010) |
| `/api-keys/<id>` | PATCH | Bind / re-bind / unbind an Agent entity (RFC-010) |
| `/api-keys/<id>` | DELETE | Revoke API key |
| `/agents` | POST | Mint an Agent entity (JWT only, RFC-010) |
| `/agents` | GET | List agents with bound key prefixes (JWT only, RFC-010) |
| `/grants` | POST | Issue a scope grant to a key or agent (JWT only, RFC-011) |
| `/grants` | GET | List grants for `?key_id=` or `?agent_id=` (JWT only, RFC-011) |
| `/grants/<grant_id>` | DELETE | Revoke a grant (JWT only, RFC-011) |

### Agent Identity (RFC-010)

```bash
# Mint an agent (JWT)
curl -X POST http://localhost:8080/agents \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"label": "claude-code", "description": "ZCode sessions on the laptop"}'
# → 201 {"agent_id": "core_...", "label": "claude-code", ...}

# Bind at key creation (rotation / multi-machine: new key, same agent_id)
curl -X POST http://localhost:8080/api-keys/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name": "claude-code", "agent_id": "core_..."}'

# Bind an existing key (the migration path; null unbinds)
curl -X PATCH http://localhost:8080/api-keys/<key-id> \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"agent_id": "core_..."}'

# An agent discovers its canonical identity
curl http://localhost:8080/auth/me -H "X-API-Key: mg_sk_agent_..."
# → {"actor_type": "agent", "actor": "core_...", "label": "claude-code", ...}
```

Per-agent traceability via the Semantic API `query` verb (fact-data
equality filters):

```bash
# One agent's operations
curl -X POST http://localhost:8080/mg -H "X-API-Key: mg_sk_agent_..." \
  -d '{"op": "query", "target_type": "fact", "type": "Action",
       "filters": {"actor": "core_..."}, "count": 50}'

# Attribution gaps (key authority without agent identity)
curl -X POST http://localhost:8080/mg -H "X-API-Key: mg_sk_agent_..." \
  -d '{"op": "query", "target_type": "fact", "type": "Action",
       "filters": {"actor_type": "api_key"}, "count": 50}'
```

### Change Password (RFC-015 §3.1)

```bash
curl -X POST http://localhost:8600/auth/change-password \
  -H "Authorization: Bearer $JWT" -H "Content-Type: application/json" \
  -d '{"current_password": "...", "new_password": "..."}'
```

JWT-only; the current password must be presented; the registration
policy applies (min 8 chars, letter + digit). Writes an identity Action
fact (RFC-010 INV-2).

### Operator CLI (RFC-015 §5)

The `memogarden` CLI carries the operator role via a JWT session —
`memogarden login` stores a 0600 session file at
`~/.config/memogarden/operator-session.json` (custody-follows-issuance);
`MEMOGARDEN_JWT` overrides it. Governed verbs fail fast without a
session.

Auth resolution for the `/mg` data verbs (Tier 3 and the relation /
statement verbs): an explicitly passed `--api-key` forces the API-key
transport immediately, an explicitly passed `--jwt` forces the JWT
transport (`--api-key` wins if both are passed); flag-less calls fall
back to `MEMOGARDEN_JWT` → the login session file → `MEMOGARDEN_API_KEY`
(env var does not outrank the session). On a shared box this matters:
an agent process inherits the operator's session file, so agent-
attributed CLI work must pass `--api-key` explicitly. Tier-2 provider
verbs are key-first (`--api-key`/env beats the session).

Verb-first grammar, per tier:

```bash
# Tier 0 — session (bare verbs)
memogarden login [--username u]     # prompts for password
memogarden whoami                   # either credential
memogarden change-password          # prompts; --current/--new for scripts
memogarden logout

# Tier 1 — identity & authority (JWT-gated)
memogarden register agent --label readly
memogarden list agents
memogarden register key --label zcode --agent readly   # raw key shown once
memogarden edit key --id <uuid> --bind readly | --unbind
memogarden remove key --id <uuid>
memogarden register scope --name Finances [--description d] [--visibility private|public]
memogarden list scopes                                     # includes visibility
memogarden edit scope --name Finances --visibility public  # flip; warns on bulk effect (console parity)
memogarden remove scope --name Finances
memogarden register grant --agent <uuid> --scope triage --scope Finances [--expires ISO]
memogarden list grants --agent <uuid>
memogarden remove grant --id <grant_id>

# Tier 2 — provider operations (API-key OK)
memogarden list providers
memogarden show provider --name gmail
memogarden run provider --name gmail
memogarden run providers            # run all due (heartbeat parity)
memogarden list runs --provider gmail [--account A] [--status failed]
memogarden show run <run_id>
memogarden edit account --provider gmail --label nyjc \
    --status disabled --interval 3540 --config batch_limit=2500

# Tier 3 — review & audit flows (JWT or agent key)
memogarden enter Finances           # grant-gated (SG-4); leave Finances
memogarden list triage [--scope S] [--account A]
memogarden relabel fact --id soil_... --add Finances --remove triage
memogarden list actions [--actor core_...] [--actor-type agent] [--op amend]
memogarden query --type Action --filter actor=core_... --limit 50
memogarden track core_...
```

Scope references resolve labels, builtin aliases (`triage`, `personal`),
and uuids client-side via the scopes overview. `relabel` is client-side
sugar over `/mg amend` — D2's per-label grant gate applies unchanged.

---

## Scopes & Grants (RFC-011)

MemoGarden's access model is **attention-gated**: a scope is an intention,
entering it declares that intention, and access follows attention.

**The model in five lines:**

1. Items without a scope label are the **global space** — readable and
   writable by every authenticated principal.
2. Items carry scope labels in `metadata.scopes` (a list of Scope UUIDs; an
   item may be in several). Scopes are **restricted by default**: entering
   one requires a grant.
3. **Access = granted ∧ entered.** A scoped item is readable/writable only
   by principals whose *active scope* is one of the item's labels. A grant
   held without entering authorizes nothing.
4. **One scope at a time** — scopes do not co-activate. Entering a second
   scope is an atomic switch; the first is left.
5. JWT operator sessions are sovereign: implicit all-grants, never
   filtered. Grants partition what *keys and agents* reach, never what the
   operator reaches.

**Issuing grants (JWT only — keys cannot mint grants, even their own):**

```bash
# Grant a key (the agent holding it may then enter the scope)
curl -X POST http://localhost:8080/grants \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"key_id": "660e8400-...", "scope_uuid": "core_1c9d...", \
       "expires_at": "2026-12-31T23:59:59Z"}'
# → 201 {"grants": [{"grant_id": "...", "scope_uuid": "...", ...}], "count": 1}

# Grant an agent instead: applies to ALL keys bound to it; keys bound
# later inherit the envelope at bind time
curl -X POST http://localhost:8080/grants \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"agent_id": "core_6b0f...", "scope_uuid": "core_1c9d..."}'

# List / revoke
curl "http://localhost:8080/grants?key_id=660e8400-..." -H "Authorization: Bearer $TOKEN"
curl -X DELETE http://localhost:8080/grants/<grant_id> -H "Authorization: Bearer $TOKEN"
```

Revocation is immediate for future operations (grants are re-read per
request); an in-flight session is not retroactively ejected — revoke the
*key* itself for that.

**Labeling:** items created via `add` are labeled with the creator's
active scope — in advisory mode too, so labels are right before
enforcement turns on; explicitly supplied `metadata.scopes` require
grants for those scopes (checked under enforcement). A derived fact
inherits its source's labels two ways: amend merges metadata, so the
superseding fact carries the original's labels; and an UNLABELED fact
that declares `metadata.derived_from` (a source **Soil fact's** uuid)
copies that source's *current* labels at creation (RFC-011 §4.6, SG-9 —
the anti-side-channel default for extraction). The second rule is
default-on and applies in both fact-creation lanes: providers copy the
source's labels verbatim — the triage scope included, so text extracted
from a document still waiting in triage stays in triage — while an API
requester keeps only the labels it holds a live grant for under
enforcement, so inheritance can never file a fact into a scope the
requester cannot enter. When no label survives, the fact takes the
ordinary creation default. Nothing emits the marker yet (the statement
pipeline will be the first); Core entities are not covered as sources.
`MEMOGARDEN_DERIVE_INHERIT_SCOPE=off` is the operator's escape hatch.

**Enforcement flag:** `MEMOGARDEN_SCOPE_ENFORCEMENT` (default **off**).
While off, reads are unfiltered and the rollout is provisioning-only.
When on, every read path (fact get, entity get/query, search, explore,
events) excludes items outside the requester's active scope. Reads
honor the visibility axis: a label on a `visibility: public` scope is
readable from any frame (most permissive wins on mixed labels) —
writes stay frame-gated (visibility addendum). Search enforcement is
pre-match at the SQL level: scoped items outside the allowed set never
become matches, so scoped hits cannot displace real ones. `explore`
gates its anchor like a read and presents inaccessible nodes as
unresolved references (truthful count, edges unlisted never). Entity
edit/forget are write-gated and D2 label-grant-checked like amend. On
the event stream (`/mg/events`) this is **suppress** (§4.9(5)): an
API-key subscriber receives nothing — not even the reference — for an
event about an item it cannot read right now. Relation events are judged
on both endpoints, and one unreadable item suppresses the whole event.
Events about unlabeled items flow as before, and JWT sessions are never
suppressed.

**Current limitations (v1, tracked in
[RFC-011 implementation progress](../plan/rfc_011_implementation.md)
and the [visibility addendum](../plan/rfc_011_visibility_addendum.md)):**
- Superseded originals keep their old labels (addendum §6 item 1): `get`
  serves an unlabelled predecessor of a privately-labeled item, and the
  search verb's `fuzzy`/`lexical` strategies still match it. ~4.4k such
  rows exist today. Undecided.
- SG-9 covers facts only — entity creation lanes and Core-entity sources
  are not covered.
- `commit_artifact`, `link`, `unlink` and `edit_relation` have no write
  gate; `handle_track` is ungated.
- Query filtering happens after pagination (`total` reflects the fetched
  set, pages can be short — cardinality leak is ratified).
- `POST /grants` with `expires_at` fails with a 500.

Providers are never scope-gated — they label at creation per operator
policy (`unscoped | triage | rules`).

---

> The Operator Console Reads section that stood here was deduplicated (docs#27): the read
> surface lives once under [Operator Console Reads (RFC-015 §3.3)](#operator-console-reads-rfc-015-33)
> in the API Overview, and Change Password / Operator CLI moved to [Authentication](#authentication).

---

## Semantic API (`/mg`)

The **Semantic API** is a unified message-passing interface following RFC-005 v7. All operations use a single `/mg` endpoint with operation-based dispatch.

**Benefits:**
- Single endpoint for all operations
- Consistent request/response envelope
- Operation-based validation via Pydantic schemas
- Designed for AI agents and advanced integrations

**Use for:** AI agents, complex workflows, dynamic operations

### Endpoint

```
POST /mg
```

### Request Format

All Semantic API requests follow this structure:

```json
{
  "op": "operation_name",
  "param1": "value1",
  "param2": "value2"
}
```

### Response Format

All responses use a standard envelope:

```json
{
  "ok": true,
  "actor": "core_550e8400-e29b-41d4-a716-446655440000",
  "timestamp": "2026-02-14T10:30:00Z",
  "result": { ... }
}
```

On error:
```json
{
  "ok": false,
  "actor": "core_xxx",
  "timestamp": "2026-02-14T10:30:00Z",
  "error": {
    "type": "ValidationError",
    "message": "Missing required field: target"
  }
}
```

---

### Core Bundle Operations

#### create

Create a new entity.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "create",
    "type": "Transaction",
    "data": {
      "amount": 100.00,
      "currency": "SGD",
      "description": "Grocery shopping at NTUC"
    }
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `type` | string | Yes | Entity type (Transaction, Recurrence, Contact, Account) |
| `data` | object | Yes | Entity-specific data fields |

**Response:**
```json
{
  "ok": true,
  "actor": "admin",
  "timestamp": "2026-02-14T10:30:00Z",
  "result": {
    "uuid": "core_550e8400-e29b-41d4-a716-446655440000",
    "_type": "Transaction",
    "version": 1,
    "data": { "amount": 100.00, "currency": "SGD", "description": "..." },
    "created_at": "2026-02-14T10:30:00Z",
    "updated_at": "2026-02-14T10:30:00Z"
  }
}
```

#### get

Retrieve an entity by UUID. The dispatcher routes on the target prefix:
`soil_*` fetches a Soil fact, anything else fetches a Core entity.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "get",
    "target": "core_550e8400-e29b-41d4-a716-446655440000"
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `target` | string | Yes | Target UUID — `soil_*` fetches a Soil fact; anything else fetches a Core entity (with or without `core_` prefix). Relations are not reachable here: use `get_relation` |

#### edit

Modify an entity using set/unset semantics.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "edit",
    "target": "core_xxx",
    "set": { "description": "Updated description" },
    "unset": ["tags"]
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `target` | string | Yes | Entity UUID |
| `set` | object | No | Fields to set/update |
| `unset` | array | No | Field names to remove |

#### forget

Soft delete an entity.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "forget",
    "target": "core_xxx"
  }'
```

#### query

Query entities with filters.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "query",
    "filters": {
      "_type": "Task",
      "source_id": "01a1a5fc-52cf-768a-8261-e3b94da7972a"
    },
    "count": 10
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `filters` | object | No | `_type` narrows the entity type. Any other key is a **data-field equality** filter (#27): plain or dotted keys address `entity.data` (dotted segments become nested JSON paths), composable with `_type` and each other. Filtering runs in the WHERE clause — before pagination, and the count shares the predicate. |
| `start_index` | integer | No | Pagination start index (default: 0) |
| `count` | integer | No | Max results per page (default: 20, max 100) |
| `since_seq` | integer | No | Delta-walk sync cursor (P4 slice C). Restricts results to uuids `core.change_log` touched after this seq, composing with all filters/visibility/pagination; the response then also carries `vanished` + `next_seq` (below). Omit for a legacy full query. |

Superseded entities are excluded by default (`superseded_by IS NULL`).

**Delta pulls** (request carried `since_seq`) add two fields to the
response — `results` are the changed **live** rows; `vanished` lists
prefixed uuids in the change range whose current row is **not live**
(superseded or hard-deleted), scoped to the query's filters — the
client's drop list (upsert results, drop vanished → converge);
`next_seq` is `core.change_log` `MAX(seq)` at query time (0 for an empty
feed) — stamp it as the next pull's cursor. An empty range answers from
the watermark alone (fast path). Legacy pulls (no `since_seq`) omit both
fields entirely.

**Response:**
```json
{
  "ok": true,
  "actor": "admin",
  "timestamp": "2026-02-14T10:30:00Z",
  "result": {
    "results": [ ... ],
    "total": 42,
    "start_index": 0,
    "count": 10
  }
}
```

---

**Fact queries** (`target_type: "fact"`): `type` names the fact type;
equality filters run on the fact's `data` fields (plain or dotted keys,
e.g. `"actor"` or `"params.resource"`) — and on **metadata** via the
reserved `metadata.` dotted prefix (bare `"metadata"` is rejected as
ambiguous; api#66):

```bash
# All completed tada occurrences — verdict + provenance live in metadata
curl -X POST http://localhost:8080/mg \
  -H "X-API-Key: mg_sk_..." \
  -d '{"op": "query", "target_type": "fact", "type": "Event",
       "filters": {"metadata.source": "tada",
                   "metadata.status": "completed"},
       "count": 50}'
```

Superseded facts are excluded by default (`superseded_by IS NULL`).

Each returned fact row also carries `relations`: the fact's
`system_relation` edges as `[{relation_type, target}, …]` — one batched
query per page over `idx_sysrel_source` (P4 slice C F fold-in); `[]`
when the fact has no edges. Targets are prefixed per their
`target_type` (`item` → `soil_`, `entity` → `core_`). The same delta
pull semantics as entity queries apply to fact queries (`since_seq` →
`vanished` + `next_seq`, cursor over `soil.change_log`).

---

### Soil Bundle Operations

#### add

Add a new fact (Item) to Soil. `type` names the fact type; all other
request fields are top-level (the legacy `params`-nested form shown in older
revisions of this doc is rejected by the schema).

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "add",
    "type": "Message",
    "data": {
      "description": "Meeting notes from today",
      "fragments": ["Discussed budget", "Reviewed transactions"]
    }
  }'
```

#### amend

Amend a fact (create superseding fact). Like `add`, `data`/`canonical_at`/
`metadata` are top-level request fields — not nested under `params`.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "amend",
    "target": "soil_xxx",
    "data": {
      "description": "Updated meeting notes",
      "fragments": ["Discussed budget", "Reviewed transactions", "Action items"]
    }
  }'
```

Semantics (verified against `api/handlers/soil.py` `handle_amend`):
- `data` **replaces the original's data wholesale** — pass the complete
  corrected dict, not a diff.
- `metadata` merges over the original's metadata (scope-label inheritance
  and the RFC-011 relabel-grant rules apply to the merge).
- `canonical_at` defaults to the original's (amends do not reorder
  canonical-time-ordered views); `realized_at` is the amend time.
- The original is marked superseded (linked by a `supersedes` relation) and
  is excluded from query results by default (`superseded_by IS NULL`).
- A fact can only be amended while it is not itself already superseded —
  amend the current (superseding) fact instead.

---

### Relations Bundle Operations

#### link

Create a user relation (RFC-002) — the engagement-signal edge (time
horizon + decay machinery) stored in the Core `user_relation` table.
`kind` accepts exactly one value today, `explicit_link` (kinds are
conventions, not constraints —
[schemas/relations.md](../schemas/relations.md)); the schema rejects
anything else.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "link",
    "source": "core_xxx",
    "source_type": "entity",
    "target": "soil_yyy",
    "target_type": "item",
    "kind": "explicit_link",
    "metadata": {"purpose": "Supporting documentation"}
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `source` | string | Yes | Source UUID (with or without prefix) |
| `source_type` | string | Yes | Type of source: `item`, `entity`, or `artifact` |
| `target` | string | Yes | Target UUID (with or without prefix) |
| `target_type` | string | Yes | Type of target: `item`, `entity`, `artifact`, or `fragment` |
| `kind` | string | No | Relation kind — only `explicit_link` is accepted today (default) |
| `initial_horizon_days` | integer | No | Initial time horizon in days (default: 7) |
| `evidence` | object | No | Optional evidence for the relation |
| `metadata` | object | No | Optional metadata |

**Response:** the created relation row (same shape as `get_relation`);
a `relation_created` SSE event is published.

#### unlink

Remove a user relation by its uuid (system relations — `supersedes`,
`reconciled_by`, `triggers`, … — are immutable and cannot be unlinked).

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "unlink",
    "target": "core_relation_uuid"
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `target` | string | Yes | UUID of the relation to remove (with or without `core_` prefix) |

**Response:** `{"uuid": "core_relation_uuid", "deleted": true}`.

#### explore

Traverse relation graph from an anchor.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "explore",
    "anchor": "core_xxx",
    "direction": "outgoing",
    "max_depth": 2,
    "max_results": 50
  }'
```

**Response:**
```json
{
  "ok": true,
  "actor": "admin",
  "timestamp": "2026-02-14T10:30:00Z",
  "result": {
    "nodes": [
      {"uuid": "core_a", "kind": "entity", "distance": 0},
      {"uuid": "soil_b", "kind": "fact", "distance": 1}
    ],
    "edges": [
      {"uuid": "core_rel_xxx", "source": "core_a", "target": "soil_b", "kind": "explicit_link"}
    ]
  }
}
```

#### get_relation

Retrieve a relation by UUID — the relation-flavoured form of `get` (404
when the relation does not exist).

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "get_relation",
    "target": "core_550e8400-e29b-41d4-a716-446655440000"
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `target` | string | Yes | Relation UUID (with or without prefix) |

**Response:** the full relation row — `uuid`, `kind`, `source`,
`source_type`, `target`, `target_type`, `time_horizon`,
`last_access_at`, `created_at`, `metadata`, `evidence`. Under scope
enforcement, an edge with an endpoint you cannot read reduces to a stub
(`uuid`, `kind`, source/target + types, `unresolved`) without the
content-bearing attributes.

#### edit_relation

Edit a relation's attributes — `time_horizon`, `metadata`, `evidence` —
via `set`. Keys absent from `set` keep their current values (`unset` is
accepted by the schema but not honored for relations). Under scope
enforcement both endpoints must be writable by the requester (RFC-011
§4.5); the edit publishes a `relation_modified` SSE event.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "edit_relation",
    "target": "core_xxx",
    "set": { "time_horizon": 30 }
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `target` | string | Yes | Relation UUID (with or without prefix) |
| `set` | object | No | `{time_horizon, metadata, evidence}` — absent keys keep current values |

**Response:** the updated relation row (same shape as `get_relation`).

#### query_relation

Query relations with filters (RFC-002). All filters are optional and
compose; relations whose time horizon has lapsed are excluded by
default.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "query_relation",
    "source": "core_xxx",
    "kind": "explicit_link"
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `source` | string | No | Filter by source UUID (with or without prefix) |
| `target` | string | No | Filter by target UUID (with or without prefix) |
| `kind` | string | No | Filter by relation kind (e.g. `explicit_link`) |
| `source_type` | string | No | Filter by source type (`item`, `entity`, `artifact`) |
| `target_type` | string | No | Filter by target type (`item`, `entity`, `artifact`, `fragment`) |
| `alive_only` | boolean | No | Only relations whose `time_horizon` >= today (default: true) |
| `limit` | integer | No | Max results (default: 100, max 1000) |

**Response:**
```json
{
  "ok": true,
  "actor": "admin",
  "timestamp": "2026-02-14T10:30:00Z",
  "result": {
    "results": [
      {"uuid": "core_xxx", "kind": "explicit_link", "source": "core_a",
       "source_type": "entity", "target": "core_b", "target_type": "entity",
       "time_horizon": 19740, "last_access_at": null,
       "created_at": "2026-02-14", "metadata": {}, "evidence": null}
    ],
    "count": 1
  }
}
```

Under scope enforcement, edges with an unreadable endpoint come back as
stubs (see `get_relation`).

---

### Context Bundle Operations (RFC-003 v5 / RFC-011)

#### enter

Adopt a scope as your exclusive active scope (RFC-011 §4.4). Requires a
grant on the scope (JWT operator sessions bypass). Entering while inside
another scope is an **atomic switch** — `previous_scope` in the response
reports what you left; re-entering your active scope is an idempotent
no-op. Every transition (and every denied enter) is audited as an Action
fact.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "enter",
    "scope": "core_xxx"
  }'
```

**Response:** `{"scope": "core_xxx", "previous_scope": null | "core_prev", "active_scope": "core_xxx"}`

#### leave

Release your active scope (the named scope must be the one you are in).
Afterwards you operate unscoped — global space only.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "leave",
    "scope": "core_xxx"
  }'
```

**Response:** `{"scope": "core_xxx", "active_scope": null}`

#### focus

**Retired verb** (RFC-011): with exclusive activation there is no
primary-vs-active distinction. Kept as a no-op alias during the migration
window — responds with your current `active_scope`, changes nothing.
Migrate to `enter`.

---

### Artifact Commit Operations (Project Studio §6.2)

#### commit_artifact

Apply delta operations to an artifact's content with optimistic locking.
`ops` is a multi-line string, one op per line: `+15:^abc` (insert
fragment `abc` at line 15), `-23` (remove line 23), `~18:^b2e→^c3d`
(replace line 18), `>12@30` (move line 12 to position 30).
`based_on_hash` must match the artifact's current hash or the commit
fails with 409 Conflict. Every commit creates an ArtifactDelta Item in
Soil (audit trail) and publishes an `artifact_delta` SSE event;
`source_message` adds a `triggers` relation from the source Message.
Write-gated under scope enforcement like an entity edit (RFC-011 §4.5).

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "commit_artifact",
    "artifact": "core_xxx",
    "ops": "+15:^abc",
    "references": ["^abc"],
    "based_on_hash": "a1b2c3d4"
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `artifact` | string | Yes | Artifact UUID (with or without `core_` prefix) |
| `ops` | string | Yes | Delta operations, one per line (`+add`, `-remove`, `~replace`, `>move`) |
| `references` | array | No | Fragment/artifact UUIDs referenced in the operations |
| `based_on_hash` | string | Yes | Current artifact hash for optimistic locking (8-char SHA prefix) |
| `source_message` | string | No | Source Message UUID (writes a `triggers` relation) |

**Response:**
```json
{
  "ok": true,
  "actor": "admin",
  "timestamp": "2026-02-14T10:30:00Z",
  "result": {
    "artifact_uuid": "core_xxx",
    "previous_hash": "a1b2c3d4",
    "new_hash": "e5f6a7b8",
    "new_content": "…",
    "delta_uuid": "soil_xxx",
    "line_count": 42
  }
}
```

#### get_artifact_at_commit

Retrieve artifact content as of a commit hash (historical
reconstruction and rollback). When the target hash is the current hash
the live content is returned; reconstruction of older commits is an MVP
stub — the response carries the current state with a `note` saying so.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "get_artifact_at_commit",
    "artifact": "core_xxx",
    "commit_hash": "e5f6a7b8"
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `artifact` | string | Yes | Artifact UUID (with or without `core_` prefix) |
| `commit_hash` | string | Yes | Target commit hash (8-char SHA prefix) |

**Response:** `{"artifact_uuid", "hash", "content", "line_count",
"at_commit"}` — plus `note` when historical reconstruction is deferred.

#### diff_commits

Line-by-line diff between two commits of one artifact, structured for UI
rendering (three-way merge support). Both commits resolve through
`get_artifact_at_commit`.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "diff_commits",
    "artifact": "core_xxx",
    "commit_a": "a1b2c3d4",
    "commit_b": "e5f6a7b8"
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `artifact` | string | Yes | Artifact UUID (with or without `core_` prefix) |
| `commit_a` | string | Yes | First commit hash (8-char SHA prefix) |
| `commit_b` | string | Yes | Second commit hash (8-char SHA prefix) |

**Response:** `{"artifact_uuid", "commit_a", "commit_b", "changes":
[{"line", "old", "new", "type"}]}`.

---

### Conversation Operations (Project Studio §6.3)

#### fold

Collapse a conversation branch with a summary. Attaches a summary object
to the ConversationLog's data and sets `collapsed: true`; the branch
remains visible and can continue (messages can still be appended after a
fold).

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "fold",
    "target": "core_xxx",
    "summary_content": "Discussed budget; agreed to revisit Friday",
    "author": "agent",
    "fragment_ids": ["soil_a", "soil_b"]
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `target` | string | Yes | ConversationLog UUID (with or without `core_` prefix) |
| `summary_content` | string | Yes | Summary text for the collapsed branch |
| `author` | string | Yes | Who created the summary: `operator`, `agent`, or `system` |
| `fragment_ids` | array | No | Fragment UUIDs referenced in the summary |

**Response:** `{"log_uuid": "core_xxx", "summary": {"timestamp",
"author", "content", "fragment_ids"?}, "collapsed": true}`.

#### get_conversation

Retrieve a ConversationLog entity — the get-shaped verb for logs (404
when missing).

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "get_conversation",
    "target": "core_xxx"
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `target` | string | Yes | ConversationLog UUID (with or without `core_` prefix) |

**Response:** `{"uuid", "_type", "data" (includes `summary`/`collapsed`
when folded), "created_at", "updated_at"}`.

---

### Statement Reconciliation Operations

Statement rows live inside an Artifact entity's extracted tables
(`data.tables[*].rows[*]`, statement register v2 D9); these verbs link
them to live Transaction entities and read the link state back. The edge
is a Soil `reconciled_by` system relation — source = plain Transaction
uuid, target = the row pointer `stmt_row:<artifact
uuid>#^<table_fp>:<row_key>` (the registry's first endpoint type that is
neither item nor entity — [schemas/relations.md](../schemas/relations.md)
row 7). A row can also be **explained**: the `explained_by` system
relation (registry row 8) points a core Note at the same row pointer for
rows with no transaction behind them, and coverage is
linked-or-explained-or-superseded (see stmt.completeness). Row
identifiers (`table_fp`, `row_key`) are
exactly 3 lowercase base36 chars, never carrying the fragment `^` salt
marker.

#### reconcile

Link one extracted statement row to the Transaction it represents.
Resolves both endpoints loudly (404 for missing / non-Transaction /
non-Artifact uuids and absent rows, 400 for unextracted artifacts) and
writes the `reconciled_by` edge; its `metadata` pins the versions the
reconciler saw (content, artifact, tx) plus `match_method` and actor, so
a later re-extraction is detectable as stale evidence. Idempotent —
re-reconciling an existing (tx, row) pair returns the existing relation
with `created: false` instead of duplicating.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "reconcile",
    "tx": "core_tx_uuid",
    "artifact": "core_stmt_uuid",
    "table_fp": "a1b",
    "row_key": "c2d",
    "match_method": "manual",
    "note": "matches the 3 Dec NTUC row"
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `tx` | string | Yes | Transaction entity UUID (with or without `core_` prefix) |
| `artifact` | string | Yes | Artifact entity UUID holding the extracted tables |
| `table_fp` | string | Yes | Extracted-table fingerprint (3 base36 chars, no `^`) |
| `row_key` | string | Yes | Row key inside that table (3 base36 chars) |
| `match_method` | string | No | `manual` (default) or `candidate` (accepted match.candidates proposal) |
| `note` | string | No | Free-text note recorded on the edge metadata |

**Response:** `{"relation", "created", "source", "source_type",
"target", "target_type", "content_version", "tx_version",
"artifact_version", "match_method"}` — `target` is the full
`stmt_row:…` pointer.

#### unreconcile

Remove the reconciled_by edge for one statement row. 404 when no such
edge exists (looked up by the (tx, row) triple).

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "unreconcile",
    "tx": "core_tx_uuid",
    "artifact": "core_stmt_uuid",
    "table_fp": "a1b",
    "row_key": "c2d"
  }'
```

**Request Fields:** same row address as `reconcile` — `tx`, `artifact`,
`table_fp`, `row_key` (all required).

**Response:** `{"deleted": true, "relation": "soil_xxx"}`.

#### match.candidates

Propose candidate Transactions for statement row(s) — read-only, never
links anything, and writes no audit fact (safe to call speculatively).
Hard filters: the artifact `classification.period` month ± 1 and the
row's amount magnitude ± 0.011. Description overlap only **ranks**
(Jaccard; scores below 0.3 flag `low_confidence`) and never excludes —
a curated `meaning` (stmt.meaning) scores alongside it and the better
signal wins (`meaning_match: true` when it drove the score). Candidates
sort confident-first, then date match, exact date, score, transaction
date; a row pool over 50 keeps the best slice and reports
`truncated: true`. Default selection is every row of every table;
`table_fp`/`row_key` narrow it (a pointer to a row that no longer exists
is a loud 404). Superseded rows are excluded from the scan
(`superseded_by` — [relations.md](../schemas/relations.md) row 9) and
reported as `rows_superseded_skipped`, matcher descriptor
`supersession: row-level`. As of the row-supersession merge: the edges
land via a maintenance script, so they may not exist yet for all
corpora.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "match.candidates",
    "artifact": "core_stmt_uuid",
    "table_fp": "a1b",
    "row_key": "c2d",
    "limit": 10
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `artifact` | string | Yes | Artifact entity UUID holding the extracted tables |
| `table_fp` | string | No | Restrict to one extracted table (3 base36 chars) |
| `row_key` | string | No | Restrict to a single row (3 base36 chars) |
| `limit` | integer | No | Max candidates per row (default: 20, max 100) |
| `min_score` | number | No | Floor on candidate score 0.0–1.0 (filters the final list, not the scan) |

**Response:**
```json
{
  "ok": true,
  "actor": "admin",
  "timestamp": "2026-02-14T10:30:00Z",
  "result": {
    "artifact": "core_stmt_uuid",
    "period": "2026-11",
    "rows": [
      {"row_key": "c2d", "table_fp": "a1b", "ord": 3,
       "date": "2026-11-03", "desc": "NTUC", "meaning": null,
       "amount": "54.90", "direction": "out",
       "candidates": [
         {"uuid": "core_tx_uuid", "transaction_date": "2026-11-03",
          "amount": -54.90, "description": "NTUC Fairprice",
          "account": "UOB", "category": null, "date_match": true,
          "exact_date": true, "score": 0.33, "low_confidence": false,
          "meaning_match": false}
       ],
       "truncated": false}
    ],
    "linked": {"c2d": ["stmt_row:core_stmt_uuid#^a1b:c2d"]},
    "matcher": {"desc": "rank-only", "meaning": "rank-boost",
                "hard_filters": ["period", "amount"]}
  }
}
```

`linked` maps row_key → the row's existing reconciled_by target pointers
so the caller sees current link state.

#### stmt.completeness

Row-centric coverage rollup for one statement artifact — every
extracted row is linked (≥ 1 reconciled_by edge), explained (≥ 1
explained_by edge), superseded (≥ 1 outgoing `superseded_by` edge —
[relations.md](../schemas/relations.md) row 9), or open (none of
those), and the statement is complete when zero rows are open:
**complete = linked-or-explained-or-superseded** (explained rows are
NOT reconciled rows — operator ruling 2026-12-09). Pure read over
existing edges. `rows_explained` counts explained rows alongside
`linked_rows`; `rows_superseded` counts superseded rows; superseded
rows are excluded from the open counts — `unlinked_rows` counts open
rows only — and each row carries `superseded` alongside `explained`
and `links`. As of the row-supersession merge: the edges themselves
land via a maintenance script, so relations may not exist yet for all
corpora.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"op": "stmt.completeness", "artifact": "core_stmt_uuid"}'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `artifact` | string | Yes | Artifact entity UUID holding the extracted tables |

**Response:** `{"artifact", "period", "total_rows", "linked_rows",
"rows_explained", "rows_superseded", "unlinked_rows", "complete",
"rows": [{"table_fp", "ord", "row_key", "date", "desc", "amount",
"direction", "links": [tx uuids], "explained": bool,
"superseded": bool}]}`.

#### stmt.meaning

Set or clear one extracted row's curated meaning — the canonical
interpretation of the statement line in the source's label vocabulary.
`meaning` absent/empty clears the field (absent = uninterpreted);
everything else in the artifact data is preserved (the write bumps the
artifact version and refreshes its hash chain). Provenance lives in the
audit Action this op writes — the row itself carries only the
interpretation. match.candidates ranks with it (meaning-boost).

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "stmt.meaning",
    "artifact": "core_stmt_uuid",
    "table_fp": "a1b",
    "row_key": "c2d",
    "meaning": "Supermarket groceries"
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `artifact` | string | Yes | Artifact entity UUID holding the extracted tables |
| `table_fp` | string | Yes | Extracted-table fingerprint (3 base36 chars, no `^`) |
| `row_key` | string | Yes | Row key inside that table (3 base36 chars) |
| `meaning` | string | No | Canonical interpretation of the row; None/empty clears it |

**Response:** `{"artifact", "table_fp", "row_key", "meaning",
"content_version", "artifact_version"}`.

#### stmt.explain

Explain one extracted statement row with a free-text note — the
"explained" half of linked-or-explained, for rows with no transaction
behind them (a bank fee, an interest adjustment). Resolves the row
through the same path as `reconcile` (404 for missing/non-Artifact
uuids and absent rows, 400 for unextracted artifacts), mints a core
**Note** entity (`data: {text, scopes}` — the artifact's scope uuids
copied in) and links it to the row with an `explained_by` Soil system
relation ([schemas/relations.md](../schemas/relations.md) row 8) —
source = the Note uuid (`entity`), target = the same `stmt_row:…`
pointer `reconcile` uses (`stmt_row`). Explaining is NOT reconciling:
the edge never satisfies `reconciled_by` lookups; it only covers the
row in stmt.completeness. Idempotent per row — re-explaining a row
updates the existing Note's text instead of minting a second note+edge
pair (`created: false`). Attribution rides the op's audit Action plus
`metadata.actor` on the edge.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "stmt.explain",
    "artifact": "core_stmt_uuid",
    "table_fp": "a1b",
    "row_key": "c2d",
    "note": "bank fee — no matching transaction exists"
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `artifact` | string | Yes | Artifact entity UUID holding the extracted tables (with or without `core_` prefix) |
| `table_fp` | string | Yes | Extracted-table fingerprint (3 base36 chars, no `^`) |
| `row_key` | string | Yes | Row key inside that table (3 base36 chars) |
| `note` | string | Yes | Free-text explanation for the row; re-explaining updates the existing note |

**Response:** `{"relation", "note", "note_version", "created",
"source_type", "target", "target_type"}` — `target` is the full
`stmt_row:…` pointer; `created` is false on the re-explain update path.

#### stmt.unexplain

Remove the explained_by edge for one statement row (resolved by the
same row address as `stmt.explain`). The Note entity is deliberately
kept — it is delta-tracked history; only the link goes.
Idempotent-absent-ok: an already-absent edge reports
`{"deleted": false}` instead of 404ing (unlike `unreconcile`, whose
missing edge is a loud caller error).

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "stmt.unexplain",
    "artifact": "core_stmt_uuid",
    "table_fp": "a1b",
    "row_key": "c2d"
  }'
```

**Request Fields:** same row address as `stmt.explain` minus the note —
`artifact`, `table_fp`, `row_key` (all required).

**Response:** `{"deleted": true, "relation": "soil_xxx",
"target": "stmt_row:…"}`; absent edge → `{"deleted": false,
"relation": null, "target": …}`.

---

### Advanced Operations

#### track

Trace causal chain from entity back to originating facts.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "track",
    "target": "core_xxx"
  }'
```

#### search

Text search across entities and facts. Strategies: `fuzzy`/`auto` (LIKE
matching, default), `lexical` (BM25-ranked FTS5 full-text over fact data
— api#95 phase 1), `semantic` (embed-daemon cosine over the chunked
vector index, re-checked under current-time scope visibility — api#95
phase 2), and `hybrid` (Reciprocal Rank Fusion of lexical + semantic
fact results). Entity matches always use LIKE. The semantic and hybrid
planes degrade honestly when the embed daemon is unreachable: the
response `strategy` field echoes what actually ran, never what was
requested.

```bash
curl -X POST http://localhost:8080/mg \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "op": "search",
    "query": "grocery",
    "target_type": "entity",
    "coverage": "content",
    "limit": 10
  }'
```

**Request Fields:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `query` | string | Yes | Search query (lexical strategy hardens it: quoted prefix terms, implicit AND) |
| `target_type` | string | No | "entity", "fact", or "all" (default: "all") |
| `strategy` | string | No | "fuzzy"/"auto" (LIKE, default), "lexical" (FTS5 BM25 over fact data), "semantic" (embed-daemon cosine), or "hybrid" (RRF fusion of lexical + semantic) |
| `rerank` | boolean | No | Cross-encoder rerank of the top candidates (semantic/hybrid fact results only; response `reranked` reports whether it ran; default false) |
| `scope` | string | No | Convenience refinement — restrict results to one scope (uuid or `core_`-prefixed); access enforcement is independent of this field |
| `coverage` | string | No | "names", "content", or "full" (default: "content") |
| `limit` | integer | No | Max results (default: 20) |
| `continuation_token` | string | No | Pagination token from the previous search's response |

**Response keys:** `query`, `results` (entities first, then facts),
`count`, `continuation_token` (present when the fact plane has more),
`strategy` (what actually ran), `coverage`, `effort`, `reranked`, and
`index_lag` whenever a semantic plane shaped the page.

---

## REST API

The **REST API** provides predictable, resource-based endpoints for fixed-schema entities.

**Benefits:**
- Traditional RESTful patterns
- Predictable URL structure
- Standard HTTP methods (GET, POST, PUT, DELETE)
- Easy integration with REST clients

**Use for:** Web apps, mobile apps, simple integrations

### Endpoint Structure

```
/api/v1/{resource}/{id}
```

### Transactions

**List transactions:**
```bash
curl http://localhost:8080/api/v1/transactions \
  -H "Authorization: Bearer $TOKEN"
```

**Get single transaction:**
```bash
curl http://localhost:8080/api/v1/transactions/core_xxx \
  -H "Authorization: Bearer $TOKEN"
```

**Create transaction:**
```bash
curl -X POST http://localhost:8080/api/v1/transactions \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "amount": 100.00,
    "currency": "SGD",
    "description": "Grocery shopping"
  }'
```

**Update transaction:**
```bash
curl -X PUT http://localhost:8080/api/v1/transactions/core_xxx \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "description": "Updated description"
  }'
```

**Delete transaction:**
```bash
curl -X DELETE http://localhost:8080/api/v1/transactions/core_xxx \
  -H "Authorization: Bearer $TOKEN"
```

### Recurrences

**List recurrences:**
```bash
curl http://localhost:8080/api/v1/recurrences \
  -H "Authorization: Bearer $TOKEN"
```

**Create recurrence:**
```bash
curl -X POST http://localhost:8080/api/v1/recurrences \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "amount": 50.00,
    "currency": "SGD",
    "description": "Monthly subscription",
    "frequency": "monthly",
    "day_of_month": 1
  }'
```

---

## Error Handling

### Error Response Format

All errors follow this structure:

```json
{
  "error": {
    "type": "ErrorType",
    "message": "Human-readable error message",
    "details": { ... }  // Optional
  }
}
```

### Error Types

| Type | HTTP Code | Description |
|------|------------|-------------|
| `ValidationError` | 400 | Request validation failed |
| `AuthenticationError` | 401 | Invalid/missing credentials |
| `ResourceNotFound` | 404 | Entity/fact not found |
| `ConflictError` | 409 | Optimistic lock conflict |
| `InternalServerError` | 500 | Unexpected server error |

### Common Errors

**Missing required field:**
```json
{
  "error": {
    "type": "ValidationError",
    "message": "Missing required field: op"
  }
}
```

**Invalid credentials:**
```json
{
  "error": {
    "type": "AuthenticationError",
    "message": "Invalid username or password"
  }
}
```

**Entity not found:**
```json
{
  "error": {
    "type": "ResourceNotFound",
    "message": "Entity not found",
    "details": {"uuid": "core_abc123"}
  }
}
```

---

## Common Data Types

### UUID Format

All UUIDs use a prefix to indicate layer:

| Prefix | Layer | Example |
|--------|-------|---------|
| `core_` | Core entities | `core_550e8400-e29b-41d4-a716-446655440000` |
| `soil_` | Soil facts (Items) | `soil_550e8400-e29b-41d4-a716-446655440000` |

Those are the only two prefixes. Relations carry their **storage plane's**
prefix — there is no `rel_` prefix in the codebase: Core `user_relation`
rows (RFC-002 `explicit_link`, served by `link`/`unlink`/`get_relation`/
`edit_relation`/`query_relation`) come back `core_`-prefixed, while Soil
`system_relation` rows (`supersedes`, `reconciled_by`, `triggers`, …)
are `soil_`-prefixed. User ids are plain UUIDs (no `usr_` prefix).

### Timestamp Format

All timestamps use ISO 8601 format: `2026-02-14T10:30:00Z`

### Entity Types

| Type | Description |
|------|-------------|
| `Transaction` | Financial transaction |
| `Recurrence` | **The shared recurrence entity** — a rule + anchor; occurrences instantiate it via native `recurrence_of`. Generalizes the finance recurring-transaction type; tada series is the first conformer (schemas/recurrence.yaml) |
| `Task` | **A request** — the mutable belief while in flight (tada ontology; statuses confirmed/tentative only). Resolution is CONVERSION into an Event fact + entity retirement, never a stamp (schemas/task.yaml) |
| `Event` | Calendar-event belief (gcal; RFC-014). **Disambiguation:** the Event *fact* below is the occurrence record — same word, different layers (`core_` vs `soil_`) |
| `Artifact` | Project Studio artifact |
| `Scope` | Project Studio scope (RFC-003) |
| `Contact` / `Account` | Legacy finance-domain types — not in the `/mg` create baseline; retained for existing data |

### Fact Types (Items)

| Type | Description |
|------|-------------|
| `Event` | **The universal occurrence record** — immutable memory that something happened; verdict in `metadata.status` (source vocabulary: tada `completed`/`cancelled`, gcal `occurred` via mark-occurred). Authored by Task conversion, provider yield, or `/mg add` (baselined; schemas/event.yaml FACT section). The legacy `Task` fact type is retired — all history superseded onto Events (2026-11-19) — and `EventOccurrence` is retired with it (#31) |
| `Message` | Conversation message |
| `Email` | Imported email (gmail provider / mbox importer) |
| `Note` | User note — the content carrier: prose lives in Note facts (`contained_by`), never inline on Events/Tasks |
| `ToolCall` | Agent tool invocation |
| `Entry` / `Subscription` | RSS/Atom article + feed (rss-importer) |
| `EntityDelta` | Entity change record — every provider entity update/retirement writes one (the delta stream IS the change history) |

---

## System Endpoints

### Health Check

```bash
curl http://localhost:8080/health
```

**Response:**
```json
{"status": "ok"}
```

### System Status

```bash
curl http://localhost:8080/status
```

**Response:**
```json
{
  "status": "ok",
  "databases": {
    "soil": "connected",
    "core": "connected",
    "paths": {
      "soil": "/var/lib/memogarden/soil.db",
      "core": "/var/lib/memogarden/core.db"
    }
  },
  "consistency": {
    "status": "normal"
  }
}
```

---

## See Also

- [Quickstart Guide](quickstart.md)
- [Deployment Guide](deployment.md) — user-session mode and the ingestion heartbeat
- [Configuration Reference](configuration.md)
- [memogarden-gmail-provider](https://github.com/memogarden/memogarden-gmail-provider) — gmail ingestion provider
- RFC-005 v8: API Design
- RFC-010 v1.2: Agent Identity & Attribution
- RFC-011 v1.1: Scopes, Grants, and Attention-Gated Access
- [RFC-011 implementation progress](../plan/rfc_011_implementation.md)
