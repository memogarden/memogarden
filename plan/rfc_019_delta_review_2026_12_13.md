# DELTAS-rfc019 — cross-document delta sweep for RFC-019

**Date:** 2026-12-13
**Scope:** every auth/enrollment/identity-relevant statement in `plan/` that RFC-019 (`plan/rfc_019_authn_authz_v0_1.md`) supersedes, amends, or extends.
**Method:** amendment note-style blocks near the top of each affected doc (exact marker `provisional(2026-12-13):` where content is unratified) + pointer at each specific section. Original body text was NEVER rewritten except the two explicitly mandated in-place extensions (IdP spec §9.3 reserved list, RFC-019's own Task-1 edits).
**Convention:** every item lists doc, section, what changed, and **applied** / **flagged**.

---

## A. Mandated deltas (from the RFC-019 directive) — APPLIED

| # | Doc | Section | Change | Status |
|---|-----|---------|--------|--------|
| A1 | `plan/rfc_010_agent_identity_v1.md` | §1.3 G4; §8 INV-1/INV-2; (§6, §12 covered by top note) | G4 retires; INV-1/INV-2 "JWT-gated" gate language re-anchors to "operator-role credential, any format"; §2 issuance principle + INV-2–7 explicitly preserved. Top amendment block + pointers at G4 and §8 heading. §6 "All endpoints JWT-only" and §12 "§6 all JWT-only" remain in body as implementation descriptions, covered by the top note ("today's endpoints remain JWT-implemented; the format is not the rule"). | applied |
| A2 | `plan/rfc_015_operator_console_v1.md` | top note + §5.1 pointer | Password = DAILY path in localhost mode (`identity = none`) ONLY; IdP mode = offline-pairing + break-glass only. Revises the IdP spec's "Core password path retires last" sequencing. RFC-015's "JWT-only" gating language (§2.1, §3.1, §3.3, §5.2, §6 #4) re-anchors per RFC-019 §2. | applied |
| A3 | `plan/identity_provider_specification_v0_1.md` | §8.3 | Device→Agent binding = THE app-enrollment path in IdP mode (RFC-019 §6): shared builtin device client, step-up-protected `/link` approval as the consent gesture, Core `enroll-app` atomic three-part mint. Additive bullet at §8.3 + top-note item 1. | applied |
| A4 | `plan/identity_provider_specification_v0_1.md` | §9.2 | Cookie Domain invariant pinned: `Domain` only ≤ the user's own registrable domain; NEVER `Domain=memogarden.net`; host-only on managed subdomains and `*.localhost` / `*.memogarden.localhost`. Additive bullet at §9.2 + top-note item 2 (RFC-019 §8 is **Ruled**, so the invariant itself is not provisional). | applied |
| A5 | `plan/identity_provider_specification_v0_1.md` | §9.3 | Reserved-subdomain list extended IN PLACE (mandated), attributed: RFC-019 additions `wpad webmail ftp sftp ssh ntp time oauth oidc token static assets cache db sql ci build gw gateway home lan cloud remote monitor ns rss feed` (`provisional(2026-12-13):`). Shadow rule unchanged. | applied |
| A6 | `plan/identity_provider_specification_v0_1.md` | Related header + §1.2 ruling #5 + §5.4 | "RFC-015 Core password path retires last" revised (password = localhost-mode daily only; IdP mode = offline-pairing + break-glass only) — pointer added at §1.2 #5; header line left untouched, revised via top note. §5.4's "Core `Agent` and `ApiKey` issuance remain strictly operator-JWT-gated" re-anchors to "operator-role credential, any format, or operator-approved enrollment" (top-note item 4; body untouched). | applied |
| A7 | `plan/rfc_018_app_enrollment_v1.md` | top amendment block (before §1) | Consent surface split by mode: IdP mode — the JWT-gated call is the protocol interface (operator consent = step-up-protected device-flow approval; R6's manual-friction rationale dissolved there); localhost mode — RFC-018's console review-card flow remains the enrollment surface. R1/R3/R4 carry forward unchanged; R6 break-glass framing recast. Body text otherwise untouched (verified by eye; no git used). | applied |

## B. Found-in-sweep deltas — APPLIED (unambiguous: same re-anchoring RFC-019 §14 already prescribes for RFC-010)

All of these hard-coded "JWT-gated"/"JWT only" language on identity/authority writes or operator-role policy. RFC-019 §2 (**Ruled**: credential format ⊥ actor type; the presented credential's format never appears in an authorization decision) supersedes the format wording; the invariant substance is unchanged in every case. Pattern: top amendment block + one pointer.

| # | Doc | Section | Change | Status |
|---|-----|---------|--------|--------|
| B1 | `plan/rfc_001_security_operations_v5.md` | §4.1 `grants` field, §4.3 | "Operator-issued via JWT-gated endpoints" re-anchors to operator-role credential, any format. Pointer at §4.3. | applied |
| B2 | `plan/rfc_003_context_mechanism_v5.md` | INV-11b | "(operator-issued, JWT-gated; RFC-011 §4.3)" re-anchors. Top note + inline pointer at INV-11b. | applied |
| B3 | `plan/rfc_005_memogarden_api_design_v8.md` | Grants Management ("Auth: JWT only — API keys cannot mint…") | Re-anchors to operator-role credential, any format; agent-bound keys still manage nothing. Top note + inline pointer. (§Open-question 8.0's "authentication = JWT + X-API-Key" is a descriptive statement of implemented transports — covered by the top note, no body edit.) | applied |
| B4 | `plan/rfc_011_scopes_grants_access_v1.md` | §4.3, §6, SG-4 phrasing, SG-11 wording | Grant-issuance gate language re-anchors; SG-11 "JWT sees/bypasses" wording re-anchors likewise. Top note (names §6 explicitly) + inline pointer at §4.3. | applied |
| B5 | `plan/rfc_011_visibility_addendum.md` | §2 predicate comment, §6 items 5–6 | "JWT sees everything" / "non-sovereign JWT" re-anchor to operator-role credential (any format). Top note (body untouched — statements are scattered short phrases). | applied |
| B6 | `plan/rfc_014_gcal_provider_v1.md` | §6.2 authz table | "Operator JWT — always allowed" row re-anchors to operator-role credential, any format; the policy (operator + agent-bound keys may mark; unbound 403) unchanged. Top note + inline pointer. | applied |
| B7 | `plan/memogarden_prd_v0_11_0.md` | Access Control | "Grants are operator-issued, JWT-gated" re-anchors. Top note + inline pointer. | applied |

## C. RFC-019 itself (Task-1 edits + mid-flight operator directive) — APPLIED

| # | Doc | Section | Change |
|---|-----|---------|--------|
| C1 | `plan/rfc_019_authn_authz_v0_1.md` | §0 | Durability preamble added after status bullets: normative vs. *suggested* framing; "successor specifications (notably the client-platform proposal)". |
| C2 | same | §6.1 | `POST /enroll-app` payload recast as one workable shape (*suggested*); normative contract = the atomic three-part mint. |
| C3 | same | §7 | CSRF: "protection is required; same-origin + token is one sufficient shape (*suggested*)". |
| C4 | same | §9.2 | DCR implementation surface recast as *suggested* (one registration endpoint + client-provenance mark; storage belongs to the IdP spec). |
| C5 | same | §12.1 | SDK adapter list recast: "expected to expose roughly these seams (*suggested*; naming/packaging is the client-platform proposal's)". |
| C6 | same | §5 lane 3 + §9.3 | Harness "Attributes to": operator user by default; pre-minted Agent via opt-in binding (IdP spec §8.3 shape). Mirrored as a bullet in §9.3. |
| C7 | same | §6.0 (new) | Relationship to RFC-018: consent surface split by mode; R6 friction dissolved in IdP mode; RFC-018 console flow = localhost-mode surface; R1/R3/R4 preserved. |
| C8 | same | header, §14, References | RFC-018 marked "amended: consent surface split by mode; R6 break-glass recast; principles preserved". §14 gains the RFC-018 row. |
| C9 | same | header, §0 preamble, §12.1, §12.2, §12.3, §13, §14, References | RFC-020 genre correction (operator directive, mid-flight): "RFC-020" retired as an RFC → "client-platform architecture + implementation proposal" in all 8 mandated spots. One judgment call beyond the letter of the directive: §13 row 4's evidence cell "RFC-020 implemented" → "Client-platform proposal implemented" (the directive said keep the rest of the row, but leaving the retired name in the evidence cell would have reintroduced the reference). Disclosure only — no decision needed. |

No doc outside RFC-019 referenced "RFC-020" (grep across `plan/` returned zero hits), so no other doc needed the genre correction.

## D. Reviewed — NO CHANGE NEEDED

| Doc | Why clean |
|-----|-----------|
| `rfc_002`, `rfc_006`, `rfc_007`, `rfc_008` | No auth/enrollment/identity-relevant content (keyword sweep empty). |
| `rfc_004` | `auth.py` / "existing JWT / API-key middleware" mentions describe shipped structure, not the revoked normative split; X-API-Key transport note unaffected by RFC-019. |
| `rfc_009` | See flag F1 — content review deferred to the operator ruling. |
| `rfc_011_implementation.md` | Historical implementation tracker (shipped commits, dated); "JWT-only" entries record what shipped, not forward-looking rules. |
| `rfc_012` | HACM/upstream credential custody — orthogonal to the split. §"accounts are not principals, so no JWT gate" is a statement about a specific endpoint class, not the operator/agent credential rule. |
| `rfc_013` (both docs) | E3 restricted-key capabilities are per-key restrictions, not format rules; D-2 trigger-only credential unaffected. The register's "issuance stays operator-gated JWT (RFC-010 invariant intact)" records a shipped slice and points at RFC-010's invariant, which now carries RFC-019's amendment note — covered by reference. |
| `rfc_017` | References RFC-010 for attribution only; no format assertions. |
| `span_chunking_specification_v0_1.md`, `transaction_reconciliation_specification_v0_1.md`, other plan/ specs | Outside the RFC series per the task scope; keyword sweep found no auth-split assertions. |
| `rfc_018` §13 ("uncoupled for now") | Consistent as-is: enrollment must work regardless of IdP deployment — exactly the localhost-mode surface RFC-019 §6.0 preserves. RFC-019 §6.0 is the anticipated cross-reference. |
| `rfc_010` §6/§12 residual "JWT-only" phrasing | Implementation descriptions of shipped endpoints; covered by RFC-010's top amendment note (which explicitly preserves the §2 principle). Listed for Task-3 audit transparency. |
| `memogarden-implementation-plan.md` | RETIRED 2026-10-08 per AGENTS.md — historical record, explicitly "not a source of current state". Its "JWT + API key auth complete" rows are past status. |
| `budget_prd.md`, `budget_implementation.md` | Paused Budget app (submodule-adjacent docs): JWT here is the app's OWN device-client token service, not MemoGarden platform operator authn; `budget_implementation.md` is a completed-work log (✅ marks). When the app resumes it inherits platform authn from the PRD/RFCs. |
| `project_studio_implementation_plan.md` | Per-project implementation log: describes the studio client's own login form handling both transports (JWT/API-key modes) — client UI description, not the platform split rule. |
| `statement_ingestion_decision_register.md` | Historical decision register; its one "(JWT, §4.5-gated, read-only)" parenthetical describes a shipped console read's transport. |

## E. FLAGGED FOR OPERATOR (not applied)

| # | Doc | Section | Issue | Suggested one-line amendment |
|---|-----|---------|-------|------------------------------|
| F1 | `plan/rfc_009_memogarden_apps_v1.md` | whole doc vs RFC-019 §12 | RFC-009 specifies the supervised-app model (IPC child processes, two-port standalone mode, app profiles) as "roadmap" gated on an undesigned agent runtime; RFC-019 §12 defines a different shared app architecture (static bundle + manifest + platform SDK + one Electron shell template; PWA backends retire; local naming `*.memogarden.localhost`). The relationship (supersede? coexist as agent-hosted apps? partial carry-over of the manifest concept?) is NOT stated in either doc. RFC-019's §14 doc-impact table does not list RFC-009. | Needs an operator ruling before amending: does RFC-019 §12 supersede RFC-009's supervised-IPC roadmap, or do the two models address different generations of apps? Once ruled: add an amendment block to RFC-009 and an RFC-009 row to RFC-019 §14. |

No other flagged items: every contradiction found in the sweep was a member of the same unambiguous re-anchoring family (applied, section B) or a mandated delta (section A).

## G. F1 resolution (2026-12-13)

**Operator ruling (12-13):** RFC-009's supervised-IPC mechanism is superseded by RFC-019 §12 + the client-platform proposal — rationale: process isolation (apps must survive a MemoGarden crash and work offline); AUI concept NOT retired — future work gated on MCP + CLI foundations; manifest concept carried (item-type handles, mechanism open); MCP = third-party boundary only, agents ride `/mg` CLI (context-compact). Applied: RFC-009 amendment block; RFC-019 §9.3 sentence + §12.1 clause + §13 open-question row + §14 row; client-platform spec RFC-009 row extension + open-question entry; HACM PRD scope note. Body text preserved everywhere; `provisional(2026-12-13):` markers on unratified additions.
