# Google API compliance — roadmap notes

Operator directives (2026-12-17, roadmap note): three rulings on how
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

Implementation to be discussed separately: formalising the schema for
origin tracing, user consent UX, edge cases, etc. Open discussion
topics only (no decisions here): how origin/provenance is represented
on facts; what the consent flow looks like and when it is offered;
edge cases such as multi-source attribution, amended/superseded fact
chains, relations between a deleted root and retained derived
artifacts, and attachment binaries on each ingestion lane.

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

## Related

- memogarden/memogarden#33 — Takeout-only backfill gap (Ruling 1's
  work item).
- `providers/mbox-importer/` (Takeout MBOX lane, local-only),
  `providers/gmail-importer/`, `providers/gcal-importer/` (API lanes,
  incremental).
