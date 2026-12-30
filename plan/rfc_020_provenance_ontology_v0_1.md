# RFC-020: Provenance Ontology — the relations design system and derivation epistemics — v0.1

**Status**: three-part. **Part I** consolidates RATIFIED rulings (the relations principles + causal-distance design, operator ruling 2026-12-10 — previously the registry preamble in schemas/relations.md; consolidated here 2026-12-17, status unchanged: APPROVED). **Part II** (derivation epistemics, applied live 2026-12-17) is DRAFT-provisional pending ratification. **Part III** (grant revocation: provenance roots vs derived artifacts; operator ruling 2026-12-17, moved here from `notes/google-api-compliance-roadmap.md`) — the rule is RATIFIED as direction; its vocabulary reading is PROVISIONAL; implementation is open. The kind LEDGER — registry table, per-kind notes, first-live-pairings, maintenance rules — remains `schemas/relations.md`; this RFC is its design home.
**Related**: `schemas/relations.md` (the kind ledger — registry table, per-kind notes, first-live-pairings, maintenance rules; `originated_from` first live pairings File→PageView and File→File, 2026-12-17), `schemas/types/facts/file.schema.json` provenanceProfile (DERIVATION variant, provisional), RFC-005 (amend semantics used by the refresh), RFC-010 (agent attribution), RFC-013 (save-page lane), RFC-017 (origin-first classification — the model that rides on this ontology; its inheritance edges ride only `result_of`/`contained_by`; see §10), `notes/google-api-compliance-roadmap.md` (Ruling 2 — the grant-revocation rule whose design home is Part III below), memogarden/memogarden#33 (Takeout-only backfill; its "Provenance marking" open question lives in §14).

---

## Part I — The ontology

*Ratified 2026-12-10 (operator ruling); consolidated here 2026-12-17.*

### 1. Scope and reading order

The provenance ontology lives in two files, split by role:

- **`schemas/relations.md` is the kind LEDGER** — the registry table, the per-kind notes, the first-live-pairings, and the maintenance rules. Read it to look up what a kind is and how it behaves.
- **This RFC is the design home** — the principles behind the kinds, their rationale, and the Part II derivation-epistemics ruling.
- **RFC-017** (origin-first classification) is the classification model that rides on this ontology — its inheritance edges ride only `result_of`/`contained_by`; `originated_from` is registry-inert, so the derivation chain propagates no classification.

### 2. Principles (ruling 2026-12-10 — moved verbatim from the registry preamble)

Consolidated 2026-12-17 from schemas/relations.md's preamble so the ontology design and its ledger are cleanly split; content is unchanged.

- **Backward-looking SVO.** Relations exist to trace provenance — "where did
  this item come from?" Verbs read subject-verb-object and point backward,
  toward the origin (`file originated_from session`).
- **Kinds are operators, not nouns.** Keep the table small; each kind carries
  one specific semantic meaning and is overloadable across endpoint types —
  the same kind may join File→Session today and File→PageView later; the
  meaning is the operator, the operands vary. Endpoint types stay an open
  vocabulary.
- **`ref` vs relation.** An item's `ref` means "directly follows from": the
  two items are incontrovertibly linked with no context-passing between apps
  — a PageView reached by clicking a link in a prior PageView refs it; a Tada
  task created as another task's follow-on refs it. Refs may carry app-local
  meaning within an item type or a related-item set. Use a relation when the
  link needs more specific semantics than plain sequence, or when
  establishing it requires context-passing between apps.
- **Causal distance in the provenance family.** Containment (`contained_by`)
  is the strongest tie: contained items always display with their container
  (a WhatsApp-shared File and an email attachment can be `duplicate_of` the
  same blob while `contained_by` different facts). `originated_from` records
  direct-action distance (obtained through actions that originated directly
  from the target); `with_context` records context-mediated distance
  (obtained through activity that merely occurred while the target was in
  context).

### 3. Storage split

The ontology spans two storage planes by design: **core `user_relation`** holds the engagement-signal kinds (RFC-002 time horizons, decay), while **soil `system_relation`** holds the structural-provenance kinds — immutable, idempotent on `UNIQUE(kind, source, target)`. Which kinds live in which plane is ledger-reading guidance and stays in `schemas/relations.md` (its Storage split section), next to the registry table it interprets.

## Part II — Derivation epistemics (2026-12-17; provisional)

### 4. Problem

One real-world page — a muse.ai share — produced a chain of three bundles:

1. a faithful byte-level bundling of the viewed page (JP);
2. an agent translation of that bundle (EN, produced by Claude);
3. an agent repair of that translation (EN-fixed).

The first was modeled naturally as a File fact — bytes in the content-addressed store, hash-bound record, save-page provenance metadata. The two agent-generated ones exposed a missing **epistemic vocabulary**: the fact model has no way to say what kind of claim a File fact makes about its bytes, so nothing distinguished "bytes faithful to the viewed content" from "bytes an agent subjectively produced". Modeling the translations as plain Files over-claims — a File fact whose bytes are a translation implicitly asserts a fidelity to the source page that a translation does not have and cannot have.

The operator's instinct points the other way: strictly, a subjective derivation is a *belief about* the source content and belongs in the belief layer (an Artifact entity). That is not representable today (§5a) — artifacts hold inline content only and cannot faithfully carry multi-megabyte bundles. The gap: the tiering forces agent-generated bundles into the byte-custody tier, but the tier's vocabulary gave them no way to avoid over-claiming once there.

This RFC carries design/intent only — the claim vocabulary, the ruling, and the rationale. The applied mechanics (amend-and-retarget recipe, one-shot scripts) are referenced by path (§8), never inlined.

### 5. Evidence (measured 2026-12-17)

Decisions below are grounded in the live schema shape and the applied chain, not speculation:

| Fact | Value |
|---|---|
| Artifact entity schema | `content` is an inline string; `content_type` is free MIME (`text/html` listed as an example); **no** store-reference/sha256 property exists, and `snapshots` is explicitly "deferred for MVP, always null" — artifacts cannot faithfully hold multi-megabyte bytes; the docling lane additionally caps artifact content at 400k chars with a truncated flag |
| Byte custody | the content-addressed store + hash-bound record exists **only** on File and Document facts |
| Document fact schema | "GENERATED, never hand-edited … the structured output of a document-understanding engine" — engine-produced planes are already modeled as facts whose claim is engine-output custody, not truth |
| Registry pairings | `originated_from` gained its first File→PageView and File→File pairings 2026-12-17 (previously File→Session only, sessions-importer) — the edge layer was already open (item/entity → item/entity) and non-inheriting |
| The applied chain | JP `93ae3c4f…` → EN `f6400a8f…` → EN-fixed `070975e5…`; extraction richness 268/288 → 4608/11302 chars after the `srcdoc_flatten` refresh (`scripts/refresh_savepage_chains_20261217.py`); provenance edges retargeted to the amended fact uuids |

Two conclusions follow. Byte custody has exactly one schema home — File/Document facts — so large agent-generated content lands there *regardless of its epistemic status*. And the fact layer already separates custody-claims from truth-claims for engine output (the Document precedent); what was missing was only the vocabulary for the *agent-generated* case — closed by convention, not schema change (§7).

### 6. The distinction — three claim types a File fact can carry

| Claim type | Statement | Fidelity asserted? |
|---|---|---|
| **Custody** | "these bytes exist, sha256 X, acquired via path P" | — tier-native, origin-independent |
| **Faithful record** | the bytes capture the viewed/origin content — byte-level page saves, the Firefox save itself | **yes, by construction** — the acquisition path *is* the assertion; a save of the viewed page needs no further attestation |
| **Subjective derivation** | agent-generated content (translation, repair) — an agent's rendering of source content is a belief about it, not a capture of it | **no, and cannot be** — the fact records custody + provenance only |

Every File fact carries custody, whatever else it carries. Faithful bundles carry custody + faithful record; agent-generated derivations carry custody + subjective derivation. Repair shares the nature of translation: it acts on content toward an intent, it does not capture. The claim set — not the storage tier — is what the epistemics vocabulary makes explicit.

Rejected alternatives, for the record: *plain File with no marking* (over-claims fidelity — the original defect); *modeling derivations as Artifacts* (the operator's strict instinct — epistemically correct, unrepresentable today, §5a/§9); *fidelity vocabulary in metadata or labels* (ruled out, §7 — the stamp discloses subjectivity, it must not assert faithfulness).

### 7. The ruling (operator, 2026-12-17)

Agent-generated subjective derivations of external content **stay modeled as File facts** — byte custody is the only schema mechanism for large content — with subjectivity carried explicitly by:

- **a. The derivation stamp**: `metadata.derivation = {producer, subjectivity: "agent-generated derivation", source_file: <origin File uuid>}` on the File fact (the provenanceProfile DERIVATION variant, stamped provisional). Producer is RFC-010 agent attribution.
- **b. `originated_from` edges** (registry pairings File→PageView and File→File, first live 2026-12-17) recording the derivation chain structurally — the edge layer carries the chain, the metadata layer carries the honesty about it.

Faithful bundles carry **no** derivation stamp — absence is meaningful: a stamp-less File fact claims fidelity by construction, a stamped one does not. That makes the convention load-bearing in both directions: a writer that skips the stamp on an agent-generated file passes subjective bytes off as faithful (stamping is mandatory for the class), and a reader may trust absence only while the convention holds.

No fidelity language anywhere in the fact's metadata or labels — the stamp discloses what the bytes ARE (agent-generated), never claims what they are not (faithful). The Document/Artifact planes above such files are ordinary engine-output records (the docling lane's `preprocess: srcdoc_flatten` marker already discloses lane-side processing — the same pattern: processing disclosed in metadata, fidelity never claimed).

### 8. Applied instance: the muse.ai save-page chain

Live in memogarden: **PageVisit ← JP ← EN ← EN-fixed**, via `originated_from` — File→PageView for the faithful bundle, File→File for each subjective derivation. The derivation stamps sit on EN (producer `claude`) and EN-fixed (producer `js-xiaomi-zcode`), each `source_file` pointing at its amended upstream fact. The faithful bundle carries no derivation stamp; its only refresh-era extra metadata is the amendment-why.

The chain was refreshed by amending the File facts (RFC-005 amend semantics), which minted new uuids and required the three `originated_from` edges to be retargeted in place. Retarget-on-amend mechanics and the minted-once guard that forced the amend route are HANDOVER mechanics: `providers/docling-extractor/HANDOVER.md` step 9 (chain refresh recipe), applied by the two committed one-shot scripts (`scripts/refresh_savepage_chains_20261217.py`, `scripts/mint_savepage_provenance_20261217.py`). Not repeated here — this RFC carries design/intent only.

### 9. Future extension (reserved, NOT designed here)

An **artifact store-reference** — a sha-bound external-payload property on the Artifact entity, natural hook = the deferred `snapshots` field — would enable strict belief-layer modeling of agent-generated bundles: the artifact would carry its bytes by reference instead of inline, and the operator's "strictly they should be artifacts" instinct becomes representable without a new storage tier. A separate design effort; nothing today depends on it. Reserved here so the derivation stamp (§7a) is read as the *interim* honest encoding, not a permanent verdict.

### 10. Impact on existing RFCs

None invalidated.

- **RFC-017**: its inheritance edges are `result_of`/`contained_by` only; `originated_from` is "Inheritance: inert" in the registry (`schemas/relations.md`), so provenance trees are unaffected — the derivation chain rides a deliberately non-inheriting edge and propagates no classification.
- **RFC-013**: the save-page lane is unchanged — faithful bundles mint exactly as before, with no stamp.
- **RFC-005 / RFC-010**: used as-is (amend semantics for the refresh; agent attribution in the stamp's producer field); no changes required.

Open interplay: whether faithful-vs-subjective should ever **gate queue surfaces** — a subjective derivation arguably deserves different triage handling than a faithful capture of the same page — deferred to ratification (§11).

### 11. Open questions for ratification

1. Ratify the three-claim vocabulary (§6) as stated?
2. Should Document facts produced by agents **outside** the docling lane carry the same derivation stamp? (Today only the lane's `preprocess` marker exists.)
3. Prioritize the artifact store-reference extension (§9)?

## Part III — Grant revocation: provenance roots vs derived artifacts (operator ruling 2026-12-17; implementation open)

*Moved here 2026-12-17 from `notes/google-api-compliance-roadmap.md` (Ruling 2) — this RFC is the provenance design home, so the rule and its open design questions live here. The rule is RATIFIED as direction; nothing implements it yet.*

### 12. The rule (operator, 2026-12-17)

When a source grant is revoked (e.g. a Gmail or Calendar authorization), data marked as coming from that source is to be **deleted**, unless the user gives explicit consent to retain it. It applies to **provenance roots** — the material as provided by the source (e.g. emails from Gmail). It does **not** apply to **derived artifacts** — those are rightfully the user's own, not having been provided by the source.

Why it exists: Google's [Workspace AI Tools Addendum](https://workspace.google.com/terms/ai-tools/) (effective 2027-02-01), clause 2(d) — no retention of user data obtained via a Workspace access tool after the grant is revoked.

Status today: nothing implements it — revoking an account only parks it in `needs_reauth`; nothing ingested is deleted.

### 13. Reading in this ontology's vocabulary (amended to the v0.2 claim terms, 2026-12-30)

Amended at the 2026-12-30 Sunday reconciliation from the v0.1 faithful-record/subjective-derivation framing to the v0.2 three-term claim system (**custody / derived / created** — operator-ratified 2026-12-23; terms of record = the RFC-020 v0.2 draft held for pre-implementation review). The mapping:

- A **provenance root** ≈ an item under a **custody** claim of content acquired from the source — Email facts, attachment File facts, calendar event records — where the acquisition path is the assertion and the custody claim carries its referent (source/provider link or original-item metadata).
- A **derived artifact** ≈ everything downstream — **derived** items (subjective derivations, engine outputs (Document facts), extracted facts, notes, classifications) and a fortiori **created** items (born-inside original work). Neither is touched by the revocation rule.

**Open carve-out (owned by §14 / the v0.2 pre-implementation review):** v0.2 makes absence of a claim mean UNCLASSIFIED, retiring v0.1's absence-is-faithful reading. Under v0.1 an un-stamped source-provided item was a root by default; under v0.2 it is unclassified, and the revocation rule must decide whether unclassified source-provided material counts as a root (safe default: treat as root for deletion — the rule exists to over-delete rather than retain). Classification state is currently mixed (v0.1-era derivation stamps on agent-generated bundles; no custody/created stamps anywhere) — the mapping cannot mechanically execute until the v0.2 claim-stamping lands; recorded as a §14 delivery prerequisite.

The mechanisms it would build on already exist in this ontology: acquisition provenance in fact metadata (source / provider / account) and `originated_from` edges (§7b) — the edge layer carrying "what was this derived from", the metadata layer "under which grant was the root obtained". (Under v0.2/RFC-017, classification rides `result_of`/`contained_by` only; derivation claims propagate nothing.)

### 14. Open design questions (moved here 2026-12-17; nothing designed)

- **Origin representation.** How a provenance root records the grant it was obtained under (provider + account), and how derived artifacts point back to their roots — metadata, `originated_from`, or both. Includes the cross-lane question from memogarden/memogarden#33: Takeout-acquired and API-acquired facts of the same source are today distinguished only by ad-hoc metadata (`source_file` vs `source: gmail_api`), so dedup, audits, and this rule cannot yet reason across lanes.
- **Trigger key.** Whether the rule keys on the grant (the OAuth authorization) or on the source (e.g. Gmail regardless of acquisition lane — Takeout-acquired mail).
- **Consent UX.** What the "explicit consent to retain" flow looks like and when it is offered (at revoke time; per scope; per account).
- **Deletion mechanics for immutable facts.** Roots are immutable Soil facts and content-addressed bytes: tombstone/supersede semantics for the fact, and byte removal when the same blob is shared across grants or sources (`duplicate_of` / `contained_by`) or lanes.
- **Edge cases.** Multi-source attribution (one item under two grants); amended/superseded chains (older versions of a root); relations from retained derivations to deleted roots (dangling `originated_from` targets); lossless or near-copy derivations (is OCR text of a revoked attachment still "the user's own"?); index remnants (FTS / embedding rows of deleted roots); backups; calendar entities (Core, mutable) vs facts.
- **Delivery.** Not scheduled; to be specced as its own slice. Interacts with #33 (acquisition-channel marker).
