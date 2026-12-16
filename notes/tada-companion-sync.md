# tada companion sync — reliability plan + UX direction of record

Plan source: investigation 2026-12-16
(`/tmp/billy52-specs/reports/tada-sync-investigation.md`, findings Q1–Q6 +
failure chains). P1–P3 minimal-reliable-sync LANDED 2026-12-16 evening
(tada main `692421a`: deletion propagation, per-page resilience + chunk
persistence in the appkit walker, probe-before-walk + 60 s timer).

## Operator UX directive (2026-12-16 ~22:55, verbatim intent)

Ideal UI/UX: **show status as the walk is happening, with items populating
in batches starting from the current day** — not applying the whole journal
all at once. Deferred until the cutover is complete for all of memogarden;
works toward it then.

## UX-P8 — Progressive hydration (the shaped follow-up)

Primitives already in place after P1–P3: chunk-level persistence during
the walk (10-page chunks), the probe, deletion reconciliation. Missing
pieces:

1. **Newest-first walk order** — Task/fact queries ordered so today's and
   recent days' rows land in the first chunks (Core /mg queries support
   ordering? if not, an api-side order parameter joins P4/P5's slice).
2. **Progressive UI apply** — apply each chunk to the visible store as it
   lands (relax the atomic-at-end apply for ADDITIVE chunks; deletions
   still reconcile only at walk completion), plus a walk-progress chip
   (days-so-far / total, derived from the probe's totals).
3. **View layer** — the timeline renders chunks as they arrive (React
   query invalidation per chunk, or a stream subscription).

Pairs naturally with P4 (sync-cursor so subsequent pulls are tiny) and
P6 (entity-change SSE so convergence is push-driven). Applies to billy's
Core-era pull and every future memogarden app via the shared appkit
adapter (the platform-convergence recommendation in the investigation
report).
