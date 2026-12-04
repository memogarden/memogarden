# RFC-017: Origin-First Classification Model — v0.1

**Status**: DRAFT (proposed 2026-12-05; every decision below ratified by the operator in a structured Q&A session 2026-12-04/05 — awaiting operator lookover before APPROVED). This RFC is the **model only**: it defines what classification is, what carries decisions, and how decisions propagate. Implementation and performance strategy are deliberately out of scope (§7).
**Related**: RFC-005 (Semantic API verb grammar), RFC-010 (agent identity — attribution of decisions), RFC-011 (scopes/grants — enforcement; SG-9 scope projection), RFC-014 (calendar scope ladder — provider > series > calendar > policy), RFC-015 (operator console — the surface this replaces tabs on), PRD v0.11 (beliefs/deltas philosophy).

---

## 1. Problem

Classification so far has operated on **individual items**: each File fact, Document fact, Artifact entity, Message, and Calendar is surfaced and decided separately, even though most of them are processing stages of the *same real-world document*. Consequences: one real-world document can vote multiple times in the triage decision model (near-duplicate vectors inflate confidence — the mechanism behind the SGLVGTI 193-sibling mislabel cascade); one operator Apply fans out into N sequential client-orchestrated writes scored by eval as N decisions; and every new processing stage (docling, spans, OCR remediation) multiplies classification surfaces.

With the triage queue fully drained (2026-12-04) and supersession/provenance links fleshed out, classification moves to the **provenance tree**: decide once per real-world document, propagate deterministically, pin exceptions explicitly.

## 2. Evidence: the provenance substrate as it exists (measured 2026-12-05)

Model decisions below are grounded in the live shape of the link layer, not speculation:

| Fact | Value |
|---|---|
| Soil `system_relation` kinds | `supersedes` 71,889 · `result_of` 64,707 · `contained_by` 38,100 · `replies_to` 19,133 · `triggers` 61 · (Core `explicit_link` 3) |
| `result_of` shape | every input has **exactly one** derivative; **zero midpoints** (nothing is both parent and child) — derivation is strictly one hop |
| `contained_by` shape | 15,711 containers; max fan-out 2,656 (operator's main WhatsApp chat), next 291, then ≤ ~150 |
| Core linkage | all 385 live Artifacts carry explicit `source.document_uuid`/`source.file_uuid` parent pointers; `entity.derived_from` unused |

Conclusion: provenance is **flat** today — origin → one derivative → one Artifact, depth ≤ 2 across both stores. The model must not assume more structure than exists (and must not forbid the day it grows, see §7).

## 3. Vocabulary

| Term | Meaning | Notes |
|---|---|---|
| **provenance tree** | the tree of items causally linked from one origin through derivation (`result_of`) and containment (`contained_by`) | replaces the working words "family"/"stack"; *chain* = a linear run within a tree |
| **origin** | the item a provenance tree starts from; the **decision point** | a **role, not a type** (§4.2) — replaces "root" (graph language leaking into the domain) |
| **derivative** | any item produced from another (`result_of`), or contained by an inheriting container | "derived artifacts pick up the classification of their `result_of` documents" |
| **pin** | an explicit per-derivative classification that overrides inheritance | precedence in §4.4 |
| **decision** | the assignment of **one primary scope** to an origin | an attributed Action; a belief amended via deltas (PRD philosophy) |
| **decision-ready** | an origin whose derivation has **settled** (§4.5) | gate for queue entry |
| **representative** | the highest-signal member a tree's recommendation is computed from | filename today; + Artifact content when available |

Rejected terms, for the record: *family* (kinship implies siblings-shared-parents, not causation), *root* (graph implementation leaking), *source* (overloaded: provider sources, `DOCLING_DRAIN_SOURCES`, Soil `source` fields), *anchor* (collides with kNN anchors), *lineage* (ETL jargon).

## 4. The model

### 4.1 Provenance structure

- **Trees only.** Single origin; every derivative has exactly one parent. A would-be second parent is an anomaly to escalate — or, for the real cross-tree cases (two scans of one statement, email + its attachment), a future **bundle** link that is *non-inheriting* (separate RFC; reserved, not defined here).
- **Inheritance edges**: `result_of` and `contained_by`. **Inert edges**: `replies_to` (threads never propagate scope — threads mix payloads), `triggers`, `explicit_link`.
- **Relations stay dumb.** No classification metadata on relation rows (no `inherit:` flags, no generalizing properties). Inheritance semantics live in the classification layer; relations record structure only. (Operator ruling: the mechanism is richer than plain inheritance — do not pre-generalize until it benefits implementation.)
- A multi-`contained_by` derivative (fan-out 2 observed) inherits from its own origin's tree; containers are membership context, except chats where the chat *is* the origin of its messages (§4.2).

### 4.2 Origins

- **Origin is a role, not a type.** The same item kind can be origin in one context and derivative in another: an Event under a wholly-scoped Calendar is a derivative (calendar decision covers it); the same Event under a mixed-scope calendar is an origin of its own decision. Which role applies follows the RFC-014 ladder (provider > series > calendar > policy).
- **Origin enumeration** (decision points):

| Origin | Source | Derivatives (inherit by default) |
|---|---|---|
| Email Message | gmail / mbox | attachment Files → Documents → Artifacts |
| Chat (ConversationLog) | WhatsApp | Messages → attachment Files (chat-level scopes, live since 12-02) |
| File | downloads watch | Document → Artifact → spans |
| Calendar | gcal, wholly-scoped | Events |
| Event | mixed-scope calendars; operator-occurred | — |
| Task | tada (done) | — |
| Authored Artifact / Note | artilab capture, Notes, operator surfaces | spans |

- **Authored origins decide upfront**: scope is assigned at creation (artilab capture already has scope context), so authored items rarely enter the queue. The queue mainly catches provider-sourced origins.
- A **thread is not a tree**: `replies_to` may *suggest* bundles ("same email conversation?") but never propagates classification.

### 4.3 Decisions

- A decision assigns **one primary scope** to an origin. Storage arrays remain an implementation detail.
- Deciders: **operators (console) and granted agents (same API, same rules)** — agent-first by construction; every decision is an attributed Action (RFC-010), amendable, audit-logged. A decision is a belief, corrected via deltas — never silently overwritten.
- Decisions bind to **logical items, not versions**: supersession chains (`supersedes`) are transparent to classification; a decision on an amended item stays with the item.

### 4.4 Inheritance and precedence

Resolution order for any item:

1. **Pin** — explicit per-derivative classification wins over everything.
2. **Origin decision** — the standing decision of its provenance tree's origin.
3. **Default** — no decision anywhere up the tree ⇒ **Triage scope**.

- **Triage is a scope, not a state.** Scopes determine the context for data handling; adding a state ontology would encroach on scope responsibility. Undecided *means* Triage (treat as untrusted) — exactly today's semantics. An explicit decision may conclude "no scope" (the `[]`/noise ruling) — that is a *decision whose content is nothing*, distinct from undecided.
- **Inheritance is transitive through derived knowledge**: extracted text, search index entries, embeddings, and spans inherit the classification of the item they derive from, and are never independently decided. (This generalizes the existing rule that text extracted from a triage document stays triage.)
- **Pins are invalidated by explicit unpin only.** They bind to the logical derivative: they survive origin re-decisions and member supersession (a re-derived Artifact inherits its predecessor's pin). A "re-sync all" affordance is the sanctioned bulk path for clearing pins.

### 4.5 Decision-ready gate

An origin enters the queue only when **derivation is settled** — every scope-bearing member (File → Document → Artifact) has reached a terminal state: **succeeded, permanently failed, or parked** (engine=manual, whose review stage is the route into the queue, not a holding pen outside it). Spans do not gate (not scope-bearing; they join whenever ready). Chats, calendars, events, and tasks have no derivation and are decision-ready at ingest. By gate entry the representative has full signal (filename + Artifact content), so first-shot recommendations never need re-computation mid-derivation.

### 4.6 Lifecycle

- **Re-derivation** (docling re-run, re-OCR): the tree **persists** — tree identity = origin identity. New derivatives join and inherit the standing decision (or the predecessor's pin). Queue re-entry happens only by operator action.
- **Retraction** (origin tombstoned): derivatives are **orphaned — frozen + flagged**: they keep their last inherited classification, and the orphan is an audit event (a classification without a living origin).
- **Reclassification** of an origin re-resolves all non-pinned derivatives by the §4.4 order.

### 4.7 Transactions

Transactions are **entities awaiting reconciliation** to an originating fact/entity — typically an Event or an Artifact (e.g. a statement row). Until reconciled they sit **pending classification** (default: Triage). Reconciliation is what *creates* the provenance link; from then on the transaction inherits its origin's classification like any derivative, and a pin on a transaction (e.g. a mis-categorized row the operator corrects) follows §4.4.

### 4.8 Recommendations (model side)

- The triage decision model operates on **trees, not items**: one recommendation per tree, computed from the representative; kNN gold keyed by tree so one real-world document votes once; eval counts one decision per tree.
- The model predicts **origin decisions only** — it never predicts pins (pins are exceptions by nature, human-sourced).
- Recommendations are advisory. Absence of a recommendation (tree not yet scored) resolves to the §4.4 default — safe by construction.

## 5. Consequences for existing surfaces

- **Console**: the per-category triage tabs are replaced by a **unified origin-first queue** — one card per decision-ready origin, member chips showing inherit/pin state, provenance drawer for the tree, kind filters as view-only. Chats slot in as origin cards. (UI shape is console work, not this RFC.)
- **RFC-011**: unchanged mechanically — inherited scope materializes as ordinary scope state that enforcement already reads. What changes is *authority*: member scopes derive from the origin decision unless pinned.
- **RFC-014**: the calendar ladder continues to govern; this RFC adds that the ladder's operative level is the origin role for that context.
- **RFC-015**: the queue's grouping logic (families/inspector cascade) becomes provenance-tree resolution per §4.1.
- **Triage-lane content rule**: the api rule "text extracted from a triage document stays triage" is the §4.4 transitive-knowledge clause, now stated as the general rule.

## 6. Ratification record (structured Q&A, 2026-12-04/05)

| # | Question | Ruling |
|---|---|---|
| 1 | Multi-parent provenance? | Trees only |
| 2 | Which edges inherit? | `result_of` + `contained_by`; others inert; **no relation metadata** |
| 3 | Triage ontology? | Scope, not state — undecided = Triage (untrusted) |
| 4 | Scopes per decision? | One primary |
| 5 | Pin invalidation? | Explicit unpin only |
| 6 | Re-derivation? | Same tree, decision holds |
| 7 | Origin retraction? | Freeze + flag orphans |
| 8 | Transactions? | Awaiting reconciliation; pending until reconciled |
| 9 | Deciders? | Operators + granted agents, attributed |
| 10 | Derived knowledge? | Inherits transitively |

## 7. Non-goals and open questions

**Non-goals**: implementation and performance strategy (resolver seam, caching ladder — session notes only); bundle semantics (future RFC; reserved as non-inheriting links); UI layout beyond the queue-model statement in §5.

**Open questions** (resolve before or during implementation):
1. Default scope for an authored origin when the creator assigns none — creator's active scope? explicit picker required?
2. Agent-authored origins: same decide-upfront rule with the agent as author — confirm.
3. Bundle RFC: when two scans of one statement should merge for *viewing* without merging classification.
4. Whether chat-forwarded attachments (cross-chat `contained_by` candidates) need an origin-conflict rule.
