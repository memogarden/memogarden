# Google API compliance — roadmap notes

Operator directives (2026-12-17, roadmap note): four rulings on how
MemoGarden positions itself against Google's developer regime as the
Workspace AI Tools Addendum takes effect. They set direction only —
implementation design is deliberately not done here.

## Context

Google's [Workspace AI Tools Addendum](https://workspace.google.com/terms/ai-tools/)
takes effect **2027-02-01**: AI agents and "similar access tools" must
reach Google Workspace through Google's MCP servers or CLI rather than
the REST APIs, and clause 2(e) bars scraping or systematic probing
"beyond what is required for a user-authorized task" (rollout tiers:
[quota-usage-tiers](https://developers.google.com/workspace/guides/quota-usage-tiers)).
The [Workspace user data developer policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy)
approves "applications that automatically backup email" but does NOT
allow "applications that export email on a one-time or manual basis".

## Ruling 1 — API lane is continuous sync only; backfill via Takeout only (operator ruling, 2026-12-17)

MemoGarden's Google API lane (`gmail-importer` with readonly Gmail
scope, `gcal-importer` with readonly Calendar scope) is for
CONTINUOUS / incremental sync only. The initial download / backfill of
a newly linked mailbox or calendar goes through **Google Takeout**:
one-time archive or every-2-months-for-a-year schedule, archives
expiring after ~7 days with 5 downloads each ([Takeout
help](https://support.google.com/accounts/answer/3024190)); mail
exports as MBOX, Calendar as iCalendar. This keeps the API lane inside
the approved "automatically backup" use case and out of the disallowed
"one-time or manual basis" export case.

Tracked as memogarden/memogarden#33 — the current providers' first
sync still pulls full history over the APIs, the Takeout MBOX lane
stores attachment metadata only, and there is no iCalendar importer
(all verified and cited in the issue).

## Ruling 2 — Grant revocation deletes source-provenance data unless the user explicitly consents to retain (operator ruling, 2026-12-17)

When a grant is revoked, data marked as coming from the source is to
be **deleted** unless the user gives explicit consent to retain it.
Scope, exactly as ruled:

- Applies to **provenance roots** — the material as provided by the
  source (e.g. emails from Gmail).
- Does NOT apply to **derived artifacts** — those are rightfully the
  user's own, not having been provided by Google.

Implementation to be discussed separately. Design home: RFC-020 Part
III (`plan/rfc_020_provenance_ontology_v0_1.md`, §§12–14) — the rule, a
provisional reading in the provenance ontology's vocabulary, and the
open questions (origin representation, trigger key, consent UX,
deletion mechanics, edge cases) live there.

## Ruling 3 — Cloud service liability (operator ruling, 2026-12-17)

A hosted MemoGarden service that processes Google data through
Google's APIs on users' behalf falls under the full Google developer
regime: verification, the annual third-party security assessment for
restricted scopes, Limited Use, the Addendum (including its
"similar to a GWS Service" prohibition), and MCP servers/CLI for agent
access.

Current state: `memogarden.net` is only an identity provider (IdP) and
does not link to Google, so the API restrictions do not apply today.

Implication, in the operator's words: users must **BYOD** — bring
their own device — since processing on any device owned by MemoGarden
becomes a data liability.

## Ruling 4 — Agents reach Google Workspace via MemoGarden only (operator ruling, 2026-12-17)

Chosen option, verbatim: **"via Memogarden only"**. AI agents never call
Google for Workspace data themselves: no scoped REST scripts, and no
Google MCP or CLI for agents. The REST importers (`gmail-importer`,
`gcal-importer`) run only from the timer-driven provider runtime, and
provider-run triggers are to be closed to agent keys (not built yet).

This supersedes, for Google Workspace data, the 2026-10-27 interim
fallback ("a scoped script") in the operator's system-info inventory
(`~/sysinfo/GOOGLE-API-CLIENTS.md`, "Agent access policy"). Effective
from the Addendum date, 2027-02-01.

Enabling requirement, in the operator's words: **"By 1 Feb deadline we
must have near-realtime sync with providers (within 30s)"** —
near-real-time provider sync within 30 s by 2027-02-01. Status: NOT met
today — the importers run on an hourly timer (`memogarden-ingest.timer`);
direction not yet decided (fast polling vs Google push notifications).
Tracked in this note only (operator's choice 2026-12-17: no separate
issue).

## Sequencing for #33 — guard first, then build (operator ruling, 2026-12-17)

The operator chose to build the guard as its own slice, later:

1. **Guard slice (step 1, its own session — not built yet):** make it
   impossible for a newly linked mailbox or calendar to start an API
   backfill; existing accounts untouched. Mechanism to be specced when
   the slice is scheduled (candidate: new links start from link time
   instead of walking history).
2. **Takeout lane:** MBOX with attachment binaries and an iCalendar
   importer, with a simple acquisition-channel marker for cross-lane
   dedup, to be folded into the origin representation designed in
   RFC-020 Part III later.

## Related

- RFC-020 Part III (`plan/rfc_020_provenance_ontology_v0_1.md`,
  §§12–14) — design home for Ruling 2: the grant-revocation rule, its
  reading in the provenance ontology, and its open questions.
- memogarden/memogarden#33 — Takeout-only backfill gap (Ruling 1's
  work item; sequencing recorded in the issue, 2026-12-17).
- `~/sysinfo/GOOGLE-API-CLIENTS.md` ("Agent access policy") — Ruling 4
  supersedes its 2026-10-27 "scoped script" fallback for Google
  Workspace data from 2027-02-01.
- `providers/mbox-importer/` (Takeout MBOX lane, local-only),
  `providers/gmail-importer/`, `providers/gcal-importer/` (API lanes,
  incremental).

## Addendum — "Technical Information" 30-day cap reading (2026-12-30)

Sunday-reconciliation ruling on the Workspace AI addendum clause: the 30-day
"Google Technical Information" cap explicitly names "vector embeddings,
memory indexes", but the same clause excludes "user data". Operator-accepted
reading (2026-12-30): embeddings of the operator's own mail/documents are
**user data** — derived from and pointing back to the operator's content —
so the cap does NOT reach the MemoGarden semantic index for Google-sourced
content. Unconfirmed by Google; no clarification route exists for consumer
accounts. Revisit if Google publishes a clarification or enforcement
guidance that contradicts this reading.
