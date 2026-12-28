# Spec C v2 corrections — operator review round (2026-12-28) + roadmap additions

Status: pinned corrections brief for Spec C's v2 rewrite plus two roadmap
additions (W13, W14). Three operator review points; every quoted evidence
line is verbatim from committed sources.

## Correction 1 — schema registration does NOT exist; harness schemas go directly into memogarden for this epic

Operator: "Do we have a mechanism for schema registration? Currently we
only have app registration right? Discussion of schema registration
protocol to be tackled separately; put it on the discussion/roadmap list.
For this epic, any schemas that the harness needs, we add directly to
memogarden first."

VERIFIED: app registration exists (platform enrollment rail — client_app +
agent mint); schema registration does NOT, and the API says so in code:
`memogarden-api/api/handlers/core.py:215` and `api/handlers/soil.py:218`
both return "Custom schema registration not yet implemented."

CHANGES:
- Spec C Step 1 is REVISED: drop the "declare its own Core schema;
  register schema with MemoGarden during registration" framing. For this
  epic, harness schemas (Agent/Team/Order/Doctrine/Report, Intel/Ops
  ontology entities, relations) are added DIRECTLY to memogarden via the
  normal schema-modification workflow — the harness is a first-class
  memogarden citizen from birth, not a self-declaring external.
  Standalone mode (Q13) keeps in-memory shapes; when integrated, the
  schemas are simply already in memogarden.
- NEW ROADMAP ITEM W13 — "Schema-registration protocol design": design a
  protocol for third-party/self-declaring schema registration (what the
  notes' "declare its own Core schema; register schema with MemoGarden"
  line wanted). Design + discussion item; lands in the roadmap's
  discussion/roadmap list. Cross-ref: the API's two "not yet implemented"
  sites; the sessions-provider manifest-UPDATE precedent
  (schemas/sessions.yaml deploy note: registration has NO update path for
  derived capabilities — needed a direct manifest UPDATE).

## Correction 2 — introspection data source: Z.ai API responses, NOT ZCode's data dir

Operator: "MACH should not depend on ZCode's data dir, nor assume that
ZCode is installed on target machine or used by operator. It should
extract this info from Z.ai API responses, looking at ZCode db or source
code to see what information may be gleaned and how it is calculated or
tracked."

CHANGES:
- Spec C introspection section REVISED: the data source is the MODEL
  PROVIDER's API responses (usage payloads — token classes, context
  accounting), extracted per provider adapter (Z.ai/GLM, Anthropic,
  OpenAI, custom — matching the MACH model-config feature list). MACH is
  provider-agnostic and machine-portable: no dependency on
  `~/.zcode/cli/db/db.sqlite`, no assumption ZCode is installed or used.
- T3 recon findings are REPOSITIONED as research input: what ZCode
  tracks and how it is calculated/tracked (the `turn_usage` /
  `model_usage` / `tool_usage` ledgers' six token classes, TTFT,
  context_exceeded, truncated flags) — the field list informs what MACH
  should extract/carry, not where it reads from.
- Consistency note: this aligns with Q13 full-capability standalone
  (MACH runs without any ZCode presence) and with the per-provider
  colour/legend model in CC v4.

## Correction 3 — Open item 5 RESOLVED: ZCode-provider transitory import lane

Operator: "we'll create a ZCode-provider similar to the Claude-provider
we just worked on, to periodically import ZCode sessions into memogarden
during the transitory phase. Post-transition I expect to be using
MACH/MASH most of the time, so the ZCode and Claude providers are only to
fill small gaps."

CHANGES:
- Spec C Open item 5 moves from OPEN to RESOLVED: a ZCode sessions
  provider (Claude-provider precedent: CLI-provider + export-importer
  pattern) periodically imports ZCode sessions during the transitory
  phase; post-transition, MACH/MASH is the primary surface and the ZCode
  + Claude providers remain only as gap-fillers. Design details (which
  parts of db.sqlite import, fact shapes) are that provider lane's own
  design work — cross-ref the Claude-provider playbook (sysinfo
  `61e629c`) and the T3 recon's schema findings.
- NEW ROADMAP ITEM W14 — "ZCode sessions provider (transitory import
  lane)": Claude-provider-pattern importer for `~/.zcode/cli/db.sqlite`
  sessions (session/message/part → Session entity + event/usage facts
  per T3's mapping), periodic, gap-filler after transition. Proposed:
  transitory phase (before/as MACH lands).

## Build notes

- Rewrite Spec C (MD + HTML lockstep) incorporating 1–3; status header
  adds "v2 (2026-12-28): operator review round incorporated"; keep the
  Session-generalization line (round-1 correction 4) and all OPEN items
  except Open 5 (now resolved — move it to a "Resolved in review"
  note); keep OPEN list honest (norm fields, chief chat app,
  listeners/watches lifetime type name, Fold summary storage shape).
- Roadmap (MD + HTML lockstep): add W13 and W14 as above (both queued;
  W14 proposed for the transitory phase — before/as MACH lands; W13
  design+discussion, no month commitment); the living protocol applies
  (one commit, both formats).
