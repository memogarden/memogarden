# Synthesis spec — 00-synthesis.md (offline-first adequacy review)

**Mission:** write `00-synthesis.md` in this directory (`notes/offline-first-review/`)
— the parent-facing merge of the four review reports into ONE deduplicated,
priority-ordered worklist for the upcoming offline-first planning session.

**Genre:** parent-review input + planning-session entry doc. Not a report —
a synthesis. Every claim cites a report row or a primary source; you add NO
new research beyond opening files to verify citations.

## Inputs (all in this directory; if any is missing at run time, STOP and
report — do not fabricate its content)

1. `core-platform.md` — server-side adequacy (W1–W10 items, 7 unverified claims)
2. `apps-finance-task.md` — billy, tada webapp + desktop, readly
3. `apps-other-surfaces.md` — artilab, missy, project studio, console, android
4. `docs-issues-dedupe.md` — OF-01…OF-20 deduped worklist + 19 DONE rows (the
   dedupe backbone)
Stance of record: `notes/offline-first-stance.md` (main, `ae46d61`).

## Required structure of 00-synthesis.md

1. **Verdict dashboard** — one line per surface: server (bind posture),
   billy, tada webapp, tada desktop, readly, artilab, missy, project studio,
   operator console, android. Emoji verdict + the single most important gap.
2. **Priority ladder** — merged work items P0→P3. Use the OF-ids as the
   backbone; map each report's items (W*, B2 items 1–8, B1's items) onto OF
   rows or extend the list as OF-21+ with full columns (title, layer, what/
   why, sources incl. report + OF id, stance-req, blocked-by, priority,
   effort, ruling-need). When merging changes a report's suggested priority,
   show `report → final` and one line why.
3. **Blockers (escalated)** — the stance blockers first (expected: the
   re-armed bind crash-loop class = OF-01/W1; anything B1 adds). For each:
   what breaks, evidence, candidate fixes already on disk.
4. **Operator rulings owed** — consolidated decision list (mechanism for
   OF-01; online/degraded mode model; console online-only ratification;
   project-studio disposition; tada desktop enroll-or-retire; Takeout scope;
   Caddy recipe; offline-edit lanes disposition from client-platform spec
   §14; anything B1 adds). One line each: options + reviewer recommendation.
5. **Agent-executable quick wins** — items with no ruling dependency (XS/S).
6. **Discrepancies & carry-forwards** — memory-staleness corrections found
   (readly sw.js edge-cache gotcha killed by the consolidation worker;
   instance_id churn fixed in api `91928ca`; tada delta-probe defect has NO
   GitHub issue — tracked only in the delta-report addendum + memory);
   the unverified claims from each report carried forward verbatim; any
   report-vs-report conflicts.
7. **Planning-session entry paths** — which docs/specs the session opens
   first (client-platform spec §14, webapp-write-lane memo, crash-loop
   incident, travel-audit reports, the three per-surface regression rails).

## Rules

- Read-only analysis; your ONLY write is `00-synthesis.md`. No commits.
- Cite as `report-id → row` (e.g. `dedupe OF-01`, `core W1`) plus primary
  paths where the synthesis restates evidence.
- Do not re-litigate report verdicts; merge and flag conflicts instead.
- Carry every "Unverified claims" item into §6 verbatim-enough (source +
  claim).
- After writing: self-verify (grep section headers, spot-check row counts,
  confirm all four reports are cited), then report done with a 10-line
  summary of the ladder shape.
