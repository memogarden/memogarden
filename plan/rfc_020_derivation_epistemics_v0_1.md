# RFC-020: Derivation Epistemics — Custody Facts, Faithful Records, Subjective Derivations — v0.1

**Status**: DRAFT — provisional (parked per the provisional-marker protocol; reconciliation at closure). The modeling below was **applied live 2026-12-17** (the muse.ai save-page chain) and the metadata convention is stamped in the provenanceProfile with the same provisional marker (`schemas/types/facts/file.schema.json`, DERIVATION variant); this RFC records the design rationale for ratification.
**Related**: `schemas/relations.md` (`originated_from` — first live pairings File→PageView and File→File, 2026-12-17), `schemas/types/facts/file.schema.json` provenanceProfile (DERIVATION variant, provisional), RFC-005 (amend semantics used by the refresh), RFC-010 (agent attribution), RFC-013 (save-page lane), RFC-017 (origin-first classification — disjoint axis; see §7).

---

## 1. Problem

One real-world page — a muse.ai share — produced a chain of three bundles:

1. a faithful byte-level bundling of the viewed page (JP);
2. an agent translation of that bundle (EN, produced by Claude);
3. an agent repair of that translation (EN-fixed).

The first was modeled naturally as a File fact — bytes in the content-addressed store, hash-bound record, save-page provenance metadata. The two agent-generated ones exposed a missing **epistemic vocabulary**: the fact model has no way to say what kind of claim a File fact makes about its bytes, so nothing distinguished "bytes faithful to the viewed content" from "bytes an agent subjectively produced". Modeling the translations as plain Files over-claims — a File fact whose bytes are a translation implicitly asserts a fidelity to the source page that a translation does not have and cannot have.

The operator's instinct points the other way: strictly, a subjective derivation is a *belief about* the source content and belongs in the belief layer (an Artifact entity). That is not representable today (§2a) — artifacts hold inline content only and cannot faithfully carry multi-megabyte bundles. The gap: the tiering forces agent-generated bundles into the byte-custody tier, but the tier's vocabulary gave them no way to avoid over-claiming once there.

This RFC carries design/intent only — the claim vocabulary, the ruling, and the rationale. The applied mechanics (amend-and-retarget recipe, one-shot scripts) are referenced by path (§5), never inlined.

## 2. Evidence (measured 2026-12-17)

Decisions below are grounded in the live schema shape and the applied chain, not speculation:

| Fact | Value |
|---|---|
| Artifact entity schema | `content` is an inline string; `content_type` is free MIME (`text/html` listed as an example); **no** store-reference/sha256 property exists, and `snapshots` is explicitly "deferred for MVP, always null" — artifacts cannot faithfully hold multi-megabyte bytes; the docling lane additionally caps artifact content at 400k chars with a truncated flag |
| Byte custody | the content-addressed store + hash-bound record exists **only** on File and Document facts |
| Document fact schema | "GENERATED, never hand-edited … the structured output of a document-understanding engine" — engine-produced planes are already modeled as facts whose claim is engine-output custody, not truth |
| Registry pairings | `originated_from` gained its first File→PageView and File→File pairings 2026-12-17 (previously File→Session only, sessions-importer) — the edge layer was already open (item/entity → item/entity) and non-inheriting |
| The applied chain | JP `93ae3c4f…` → EN `f6400a8f…` → EN-fixed `070975e5…`; extraction richness 268/288 → 4608/11302 chars after the `srcdoc_flatten` refresh (`scripts/refresh_savepage_chains_20261217.py`); provenance edges retargeted to the amended fact uuids |

Two conclusions follow. Byte custody has exactly one schema home — File/Document facts — so large agent-generated content lands there *regardless of its epistemic status*. And the fact layer already separates custody-claims from truth-claims for engine output (the Document precedent); what was missing was only the vocabulary for the *agent-generated* case — closed by convention, not schema change (§4).

## 3. The distinction — three claim types a File fact can carry

| Claim type | Statement | Fidelity asserted? |
|---|---|---|
| **Custody** | "these bytes exist, sha256 X, acquired via path P" | — tier-native, origin-independent |
| **Faithful record** | the bytes capture the viewed/origin content — byte-level page saves, the Firefox save itself | **yes, by construction** — the acquisition path *is* the assertion; a save of the viewed page needs no further attestation |
| **Subjective derivation** | agent-generated content (translation, repair) — an agent's rendering of source content is a belief about it, not a capture of it | **no, and cannot be** — the fact records custody + provenance only |

Every File fact carries custody, whatever else it carries. Faithful bundles carry custody + faithful record; agent-generated derivations carry custody + subjective derivation. Repair shares the nature of translation: it acts on content toward an intent, it does not capture. The claim set — not the storage tier — is what the epistemics vocabulary makes explicit.

Rejected alternatives, for the record: *plain File with no marking* (over-claims fidelity — the original defect); *modeling derivations as Artifacts* (the operator's strict instinct — epistemically correct, unrepresentable today, §2a/§6); *fidelity vocabulary in metadata or labels* (ruled out, §4 — the stamp discloses subjectivity, it must not assert faithfulness).

## 4. The ruling (operator, 2026-12-17)

Agent-generated subjective derivations of external content **stay modeled as File facts** — byte custody is the only schema mechanism for large content — with subjectivity carried explicitly by:

- **a. The derivation stamp**: `metadata.derivation = {producer, subjectivity: "agent-generated derivation", source_file: <origin File uuid>}` on the File fact (the provenanceProfile DERIVATION variant, stamped provisional). Producer is RFC-010 agent attribution.
- **b. `originated_from` edges** (registry pairings File→PageView and File→File, first live 2026-12-17) recording the derivation chain structurally — the edge layer carries the chain, the metadata layer carries the honesty about it.

Faithful bundles carry **no** derivation stamp — absence is meaningful: a stamp-less File fact claims fidelity by construction, a stamped one does not. That makes the convention load-bearing in both directions: a writer that skips the stamp on an agent-generated file passes subjective bytes off as faithful (stamping is mandatory for the class), and a reader may trust absence only while the convention holds.

No fidelity language anywhere in the fact's metadata or labels — the stamp discloses what the bytes ARE (agent-generated), never claims what they are not (faithful). The Document/Artifact planes above such files are ordinary engine-output records (the docling lane's `preprocess: srcdoc_flatten` marker already discloses lane-side processing — the same pattern: processing disclosed in metadata, fidelity never claimed).

## 5. Applied instance: the muse.ai save-page chain

Live in memogarden: **PageVisit ← JP ← EN ← EN-fixed**, via `originated_from` — File→PageView for the faithful bundle, File→File for each subjective derivation. The derivation stamps sit on EN (producer `claude`) and EN-fixed (producer `js-xiaomi-zcode`), each `source_file` pointing at its amended upstream fact. The faithful bundle carries no derivation stamp; its only refresh-era extra metadata is the amendment-why.

The chain was refreshed by amending the File facts (RFC-005 amend semantics), which minted new uuids and required the three `originated_from` edges to be retargeted in place. Retarget-on-amend mechanics and the minted-once guard that forced the amend route are HANDOVER mechanics: `providers/docling-extractor/HANDOVER.md` step 9 (chain refresh recipe), applied by the two committed one-shot scripts (`scripts/refresh_savepage_chains_20261217.py`, `scripts/mint_savepage_provenance_20261217.py`). Not repeated here — this RFC carries design/intent only.

## 6. Future extension (reserved, NOT designed here)

An **artifact store-reference** — a sha-bound external-payload property on the Artifact entity, natural hook = the deferred `snapshots` field — would enable strict belief-layer modeling of agent-generated bundles: the artifact would carry its bytes by reference instead of inline, and the operator's "strictly they should be artifacts" instinct becomes representable without a new storage tier. A separate design effort; nothing today depends on it. Reserved here so the derivation stamp (§4a) is read as the *interim* honest encoding, not a permanent verdict.

## 7. Impact on existing RFCs

None invalidated.

- **RFC-017**: its inheritance edges are `result_of`/`contained_by` only; `originated_from` is "Inheritance: inert" in the registry (`schemas/relations.md`), so provenance trees are unaffected — the derivation chain rides a deliberately non-inheriting edge and propagates no classification.
- **RFC-013**: the save-page lane is unchanged — faithful bundles mint exactly as before, with no stamp.
- **RFC-005 / RFC-010**: used as-is (amend semantics for the refresh; agent attribution in the stamp's producer field); no changes required.

Open interplay: whether faithful-vs-subjective should ever **gate queue surfaces** — a subjective derivation arguably deserves different triage handling than a faithful capture of the same page — deferred to ratification (§8).

## 8. Open questions for ratification

1. Ratify the three-claim vocabulary (§3) as stated?
2. Should Document facts produced by agents **outside** the docling lane carry the same derivation stamp? (Today only the lane's `preprocess` marker exists.)
3. Prioritize the artifact store-reference extension (§6)?
