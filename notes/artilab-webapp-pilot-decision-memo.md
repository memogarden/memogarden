# Operator decision memo — artilab's seven gated route families (webapp-mode pilot)

**From**: the artilab webapp-mode pilot session (2026-12-14) · **RULING
LANDED 2026-12-14 (operator, post-cutover AUQ)**: Option A NOW — the `/api`
reservation protects the API's own surface, not a wall against first-party
apps; the platform surface serves the gated reads + flag under the BFF
cookie lane. Option C tracked as the long-term direction (`/mg` verb
extensions absorb the families "as long as they're still required") —
filed in memogarden-api (see the issue link in the implementation notes
once landed). Spec §11.1 annotated accordingly.
Companion artifacts: `notes/artilab-webapp-survey.md` (call-by-call census),
`notes/artilab-webapp-pilot-spec.md` (decision gate), slice reports.

## The question

The platform surface (:7400) serves `/mg` + `/auth` and **defensively
reserves `/api`** (404 by design — client-platform spec §11.1). Artilab's
client carries **11 REST call sites over 8 route families** against
`/api/v1/...` (survey §9 census); the decision-independent ones (artifacts
list, artifacts search, documents list, `/auth/login`) re-platformed to
`/mg` + the BFF in the landed pilot. **Seven route families have no /mg
equivalent** and are
therefore GATED — their client call sites still point at the reserved REST
paths and degrade gracefully until you pick an option:

| # | Family | Call | What artilab loses while gated |
|---|--------|------|-------------------------------|
| 1 | spans | `GET /api/v1/artifacts/<uuid>/spans` | §15 fragment-span overlay + Debug-inspector span tooltips (markdown still renders; statement-row tooltips from `data.tables[]` survive via `/mg get`) |
| 2 | artifact file lane | `GET /api/v1/artifacts/<uuid>/file` | **Open PDF** on artifact detail |
| 3 | document payload | `GET /api/v1/documents/<uuid>/payload` | DoclingDocument tables view on document detail |
| 4 | document file lane | `GET /api/v1/documents/<uuid>/file` | **Open source file** on document detail |
| 5 | detail projections | `GET /api/v1/artifacts/<uuid>` + `GET /api/v1/documents/<uuid>` | provenance/document blocks + remediation status (artifact content/tags/notes/tables still render via `/mg get`) |
| 6 | chains | `GET /api/v1/chains/<uuid>` | chain-wide scope cascade (falls back to a visible single-artifact scope edit; chain view on document detail) |
| 7 | flag | `POST /api/v1/artifacts/<uuid>/flag` | **the manual-review escalation button** (ladder `docling → glm-ocr → manual`) |

**Operational stake**: family 7 (+2, via the 09:00 procedure) touches the
**daily 09:00 manual-review automation** (`automation-142314f8`). Queueing
stays machine-side (reads soil.db directly — migration-safe), but the
procedure's review step deep-links `/a/<uuid>` + Open PDF; while family 2 is
gated the reviewer loses the in-app PDF. The legacy :8600 console lane
remains live for direct PDF access as a stopgap.

## Options

### A — Serve the gated reads+flag on the platform surface under the cookie lane *(recommended)*
Un-reserve a strict subset: the EXISTING `/api/v1/artifacts|documents|chains`
read routes + the flag POST, served on :7400 behind the BFF session
(`mg_app_session` + `X-MG-CSRF` on the POST). No new routes, no client
re-pointing (the landed call sites light up as-is). These handlers already do
their own RFC-011 visibility gating (`api/v1/artifacts.py:214-236`).
- **Effect**: full restoration, including the documents live/superseded
  filter (inexpressible on `/mg` — fact queries are hard-coded live-only)
  and the flag's server-side dispatcher contract (zero client-composition
  risk).
- **Cost**: weakens the `/api` defensive reservation — needs a spec §11.1
  registry amendment (served set gains the scoped subset; rationale: the
  reservation exists to catch misdirected legacy clients, and a
  session-gated, capability-scoped subset honors that intent). missy's
  minimal-change lane (§13.1) could reuse the same lane later.
- **Effort**: ~1 api slice (auth lane + CSRF + tests) + ~½ artilab slice
  (re-verify the lit-up call sites) + E2E extension ≈ **2 agent slices**
  (a slice ≈ one focused subagent run + review, as in this pilot). No RFC
  needed; spec annotation.

### B — App-scoped REST lane under `/apps/<slug>/`
Serve app API lanes in the app's own prefix (e.g. `/apps/artilab/-/api/...`),
keeping `/api` reserved. Spec-cleanest (apps own their prefix; the platform
registry untouched) and sets a reusable precedent for every future app with
non-verb surfaces.
- **Cost**: a NEW normative surface family (§11.2 is static-only today):
  routing precedence over static hosting, capability wiring, spec
  amendment + client re-point (the landed call sites move to the new
  prefix).
- **Effort**: ~2 api slices + 1 artilab slice + E2E ≈ **3.5 agent slices**.

### C — `/mg` verb extensions for the non-binary families; binaries wait for phase-6 `/operator`
New/extended verbs for spans/projections/chains/flag; file/payload lanes
deferred to the operator-console re-homing.
- **Cost**: RFC-005 semantic-plane change (new verbs = RFC review); split
  surface (verbs + a future operator lane); the two binary lanes stay
  unresolved for the webapp — the heaviest design lift for the least
  coverage.
- **Effort**: ≈ **4–5 agent slices + an RFC amendment**.

### D — Degraded v1 (the landed default; zero incremental work)
Ship as merged: browse/search/capture/edit/scope-single/settings/debug/offline
all live on `/mg`; the seven families degrade (inventory above). The offline
IDB layer keeps cached reads working throughout; the 09:00 procedure's PDF
step moves to the legacy :8600 console lane until an option lands.
- **Effort**: **0** (restoration later = whichever of A/B/C).

## Recommendation

**A**, falling back to **D** if you want zero api-repo work now (D is
already live and safe; A can land any time before or after cutover — the
client call sites need nothing). A restores everything including the
manual-review ladder with the smallest diff; B is the better long-term
precedent if you'd rather not amend the reservation, at ~1.75× the cost.
C is not worth it for this surface. Whichever option lands, the spec
amendment should ride the next §13/§11 revision.

## Notes

- Estimates use agent-time norms (this machine's pilot-slice calibration),
  not human engineering norms (operator directive 2026-12-07).
- The landed client keeps every gated call site in place with
  `GATED(<family>)` markers — no option requires client rework except B
  (prefix re-point). Per-call-site detail (9 sites over the 7 families,
  with the exact landed degradation behavior of each):
  `notes/artilab-webapp-pilot-slice-b2.md` §"GATED call-site inventory".
- memogarden-api/memogarden-system were NOT modified in the pilot; options
  A/B/C all begin with an api-repo session needing your sign-off.
