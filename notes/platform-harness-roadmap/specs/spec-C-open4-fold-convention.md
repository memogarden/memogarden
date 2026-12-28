# Spec C — Open item 4 RESOLVED: Fold storage convention (operator ruling 2026-12-28)

Status: pinned convention brief. Operator requirements (verbatim intent):
UI-wise the summary is clearly marked as a separate section; the original
messages/toolcalls are KEPT but not inserted into agent context; the agent
sees "Summary: <contents>"; summaries are treated as system messages while
metadata accurately tracks WHO triggered (operator | agent; system if a
future mechanism provides it) and the MESSAGE SPAN covered; metadata
exposes enough for the agent to RETRIEVE the original span for
investigation.

## The convention (overlay model — originals untouched)

1. **Fold = a SessionEvent fact (kind `fold`), an overlay on the session
   stream.** Original events/messages are never deleted or reordered —
   facts stay immutable (soil philosophy). The fold FACT is the record;
   the "system message" treatment happens at CONTEXT-ASSEMBLY and UI
   render time, not in storage:
   - Context assembler: covered span refs are EXCLUDED from agent
     context; a single synthetic system-role message is rendered in
     their place: `Summary: <summary text>`.
   - UI: the summary renders as a clearly-marked separate section with
     expand-to-original (the originals are one query away).
2. **Fact shape** (SessionEvent, kind `fold`):
   - `kind`: "fold"
   - `start_ref`, `end_ref`: span boundaries in the session stream —
     NATIVE message/event ids where the source provides them, ordinal
     positions otherwise (native preferred; default chosen by parent)
   - `start_snippet`, `end_snippet`: boundary content snippets captured
     at fold time (drift verification per the T4 anchor contract)
   - `span_count`: number of covered events (sanity check)
   - `span_sha256`: hash of the covered span content at fold time (drift
     detection — facts are immutable, but harness-side streams can be
     revised; the overlay mapping is what the hash protects)
   - `summary`: the summary TEXT, inline (thinnest-viable; the fact IS
     the summary record — no separate artifact; if summaries ever grow
     large, an optional content_path spill can be added later without
     schema change)
   - `triggered_by`: `operator` | `agent` | `system` (system RESERVED for
     a future auto-compaction mechanism — e.g. mirrored ZCode auto-
     summarisation would record triggered_by=system so the timeline shows
     it; MASH v1 makes folds deliberate, so mostly operator/agent)
   - `summary_model`: optional — the model that authored the summary
   - `absorbs`: optional — refs of earlier fold facts subsumed by a
     RE-FOLD (see 4)
   - standard session-event provenance: contained_by the Session entity;
     metadata source/session/machine + actor fields.
3. **Agent retrieval path**: the fold fact exposes start_ref/end_ref +
   span_count; the agent investigates by querying the session's event
   stream over that ref range (contained_by the Session entity). The
   summary block rendered to the agent also carries the refs (sufficient
   metadata per the requirement). Humans: UI expand = the same query.
4. **Re-folds**: a new fold may cover a span that includes an earlier
   summary's span (re-summarise as context ages). The earlier fold fact
   STAYS (immutable history); the new fold lists absorbed folds in
   `absorbs`; the context assembler applies the NEWEST covering fold per
   span (older overlapping folds are superseded in view only).
5. **New Chat(start=<frag>)** composes with the same machinery: new
   Session entity; the old session gains a fold covering everything up to
   the split point ("new session = fold entire session" margin note); the
   summary is mirrored into the new session's initial context.
6. **Plane note**: ConversationLog's existing fold/summary ops remain the
   CHAT-LOG lane (different plane, per recon A's discipline finding) —
   no conflict; the convention above is for session streams (Session
   entity + SessionEvent facts), per T6 option (a).
7. **Generalization**: applies to ANY stateful app's session stream
   (correction 4): refs are that app's stream identifiers; the
   convention is app-agnostic by construction.

## Changes

- Spec C: Open item 4 → RESOLVED (move to the Resolved-in-review note
  with the convention); add a "Fold storage convention (Open 4)" design
  subsection carrying items 1–7; status header "v2.1 (2026-12-28):
  Open 4 resolved — Fold storage convention pinned". OPEN list drops to:
  norm-field shapes, chief chat app, listeners/watches lifetime type
  name (+ the interim-handoff and sequencing-boundary notes when W3
  launches).
- Roadmap W5 (Studio/MASH) and W3 (schema rail): the convention is the
  Fold design input — no roadmap text change needed beyond what exists
  (W5 already cites the T4 anchor proposal; the convention completes it).
- Feeds the W3 schema pass: the `fold` SessionEvent kind declaration.
