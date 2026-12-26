# Social layer — idea-maturity triage (thread ⑤, retreat 2026-12-23)

Provenance: source = interpreted retreat artifact "social-layer" (`core_be8f2e4d`,
Personal scope; pages 18–19; verbatim chain `core_5b7f5194` → retreat-2026-12).
Source text: `~/ngjunsiang/retreat-scan-20261223/work/artifacts/social-layer.md`.
This memo is this thread's triage. Status 2026-12-27: **reviewed by operator —
parked** ("archiving this idea for now"); no design spikes scheduled. Ingested
into memogarden as a Personal-scope artifact for future search.

## Reading the sheet

Two surfaces: "Memogarden as Social Network" (per-user: homes, letters, gifts,
NPCs, meetups) and "Memogarden Town" (shared spaces, orgs, monetisation). The
margin states the writer's own evaluation filter: *what makes the network richer
while still encouraging IRL connection*. The filter recurs inside the ideas
themselves (letters = real mail; call-time limits pushing IRL calls; IRL events
granting e-tickets). Adopt it as the layer's design principle:

> **Every social mechanic must route value toward real life, not toward
> in-app engagement.** Anti-stickiness by construction.

The source's implicit structure is a **consent ladder** — the design spine:

```
stranger → town acquaintance (shared public space)
         → invited guest (home visit)
         → gift-capable friend (gift requires prior invitation — settled in source)
         → address-trusted (letters need a real delivery address — separate consent, added by this memo)
```

## Maturity triage

Key reframing: MemoGarden today is a trusted-circles system (IdP accounts at
accounts.memogarden.net, RFC-011 scopes/grants, no open registration). The
retreat ideas split cleanly by which social world they assume:

### Band A — trusted-circle social (near-term; substrate exists)

| Idea | Note | Substrate already present |
|---|---|---|
| Home from real objects | thin core = curated artifact display page; AI-rendered-home photo garnish is Band B | Artilab artifacts, platform `/apps/` + BFF, android provider app capture lane |
| Publishing + reader responses | so near-term it is a backlog feature, not a spike | Artifacts + scopes + Notification entity |
| Letters → real mail | strongest IRL-routing mechanic on the sheet | — (needs external print/mail API + address consent) |
| Gifts for major events | gated on prior invitation per source | — |
| Companion NPC | orientation, memory, recommendations, bounded proactivity | MARS/agent harnesses, semantic search, ConversationLogs (Missy-viewable) |
| Badges for projects | blocked on project-completion semantics | roadmap thread owns that |
| Storage-tier housing | "rent a VPS (house) vs rent usage (apartment)" maps infra reality onto the metaphor — genuinely MemoGarden-native | subscription/storage tiers already exist conceptually |

### Band B — the living world (moonshot)

Persistent town + rentable event/creation spaces; NPC society with jobs
(welcoming, cleaning, maintaining order), NPC own interests, matchmaking;
realtime voice meetups + Vtuber webcam avatars; in-game phone with metered
calls; co-op games / crafting collab; distance-as-travel (requires location);
credits economy + town growth; partnering cafes/bookshops; IRL selfie meetups;
themes/renoves; paid storage for undisplayed items. None of these are wrong —
they need scale, realtime infra, and an economy the project deliberately
doesn't have yet. Revisit only after Band A proves trusted-circle social.

### Band C — explicitly iffy / policy-gated

- **NFT minted provenance** — writer-marked "(iffy)". Park indefinitely:
  RFC-020 v0.2 (claim system: custody/derived/created) already covers
  provenance internally; no blockchain need is visible.
- **Corporate Memogarden** — the writer's own doubt ("values at odds? scale too
  large?"). Recommendation: keep personal-only; if orgs ever, events-only
  hosted tier under a different name; needs a standing-policy memo first.
- **Creator monetisation via credits** — contradicts "credits cannot be
  gifted" (see rulings below).
- **Location-required features** (distance-analog travel, geolocation-verified
  photos) — privacy-heavy for a personal info system; Band A should not
  require location at all.

## Design constraints (guardrails)

Settled in source — carry into any design:

1. **No anonymous/stranger gifts** — gifting gated on prior invitation.
2. **Credits non-transferable** — tier representation, not currency; no
   secondary market.
3. **Biometrics on-device only** — webcam avatar capture never uploads raw
   biometric data (source-stated for laptop; generalize).

Open guardrail questions — must be answered *inside* a design, not after:

4. **Struggles/problems conversations** (NPC or user — the source's literal
   "(guardrails)" note): role boundary (no therapy roleplay), crisis pathway,
   logging transparency, human escalation.
5. **Proactive NPC contact** (drop-ins, "haven't seen in a while" pings):
   consent bounds, frequency caps, hard off switch.
6. **Address exposure via letters** — invitation does *not* imply address
   consent; letters need an explicit, revocable address grant. (The source
   doesn't notice this; added by this memo.)
7. **Minors** — the NYJC circle is a school community; any IRL-coordination
   feature (selfie meetups, events) is minor-safety-sensitive and should
   exclude or minimise for school-scope circles.
8. **Location minimisation** — if photo-geolocation verification ever lands,
   retention + consent must be designed first; never a prerequisite for Band A.

## Contradictions needing an operator ruling

1. "Credits cannot be gifted" vs margin line "let users charge credits for
   creations" — direct conflict. Recommendation: keep credits
   non-transferable; park monetisation with the Band-C economy.
2. House size = subscription tier vs "pay to store items you no longer want to
   display" — small tension (does rent grow past the tier?). Recommendation:
   storage = the tier's real constraint; display = free choice within it.
3. NPC "develop their own interests" vs traceability values — recommendation:
   NPC interests are a presented persona, always attributed to configured
   sources; never a second autonomous account.

## Design spikes (3 picks)

Spike = written design exploration, not a build. Picks optimise for
MemoGarden-nativeness, constraint-forcing (each must answer at least one open
guardrail question), and IRL-connection alignment.

### Spike 1 — Object-twin home (the identity core)

Thin core: home = a platform page rendering a user's chosen Artifacts as
"displayed objects"; visiting = an authenticated, ladder-gated view by another
account. Photo→AI-rendered-home and renoves/themes explicitly parked as
garnish.

Spike questions:
- Display-state representation: entity + relations vs artifact metadata?
- **Visibility elevation** — the sharp one: a displayed object can be seen by
  guests whose artifact scope is Private. Reveal metadata only, or a derived
  per-visitor read grant? Touches RFC-011 directly.
- House-size ↔ storage-tier mapping; rent(VPS)-vs-own(device) as subscription
  copy rather than game mechanic.
- Capture UX on the existing android provider lane (photo → File → Artifact).

### Spike 2 — Letters + the consent graph (transfer primitives done right)

Compose a letter in-platform → physical delivery to the recipient's real
mailbox. Small, bounded, the clearest IRL-routing mechanic on the sheet — and
it forces the consent design (address grant + revocation) on a tiny surface
before gifts or town scale it up.

Spike questions:
- Address custody: where does a recipient's address live in a personal info
  system, who sees it, how is it revoked?
- Payment rail for postage (sender-pays? subscription-included stamp quota?).
- Delivery provider; what returns (physical letter + QR back to platform?).
- Entity shape: Letter entity vs ConversationLog entry; offline compose queue.

### Spike 3 — Companion NPC with the guardrail spec

One NPC on the platform: orients new users, remembers conversations,
recommends reads/artifacts, may reach out — within user-set bounds. Runtime
mechanics defer to the agent-harnesses thread; this spike owns the *social*
semantics and the guardrails answer (constraint questions 4–5 above).

Spike questions:
- Memory storage: conversations as ConversationLogs (canonical Missy surface);
  what the NPC may retain across users.
- Recommendations = semantic search over the asking user's permitted scopes
  only.
- Proactivity bounds: channels, frequency caps, off switch (Notification
  entity exists as the delivery surface).
- Struggles/problems role boundary + crisis pathway (constraint 4).

### Deliberately not spiked

Publishing+responses (backlog feature increment), badges (blocked on roadmap
thread), town/spaces (Band B; revisit after trusted-circle proof), voice
meetups + webcam avatar + in-game phone + co-op crafting (Band B realtime
infra), credits economy (Band C), corporate (standing-policy memo only).

## Scope of this thread

No building. Band A presumes trusted circles only. Harness mechanics live in
the agent-harnesses thread. Nothing here overrides the offline-first stance
(`notes/offline-first-stance.md`) — letters are the one inherently-online
mechanic; compose must queue offline like everything else.
