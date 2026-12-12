# Wiring fix list — RFC-019 landed; apply ALL, nothing else

RFC-019 merged to main 2026-12-13 (`65b138f`, amendment pass `49215c2`).
Apply these edits to `plan/client_platform_specification_v0_1.md`, in the
doc's voice, then report one line. NO other changes, NO commits.

1. **Status header Related line**: "RFC-019 (authn/authz architecture — in
   review; referenced by name only)" → "RFC-019 (authn/authz architecture —
   landed 2026-12-13; §-references wired)".
2. **§1.3 RFC-019 row**: replace "References by name only (in review at
   drafting time — no §-numbers; see §1.4)." with "**References** (wired
   post-merge 2026-12-13, §1.4): the two-plane model (RFC-019 §2), the
   credential-format ⊥ actor-type ruling and G4 retirement (RFC-019 §1.2),
   the cookie Domain rule (RFC-019 §8), the reserved-names lists
   (RFC-019 §11), migration phasing and its live-verification gate
   (RFC-019 §12.3)." Keep the "Carries:" sentence that follows, drop its
   now-redundant by-name framing if any.
3. **§1.4 Cross-references paragraph**: rewrite to past tense — RFC-019
   landed 2026-12-13; the wiring pass replaced name-level references with
   exact §-references the same day; the overlap was swept with no
   contradictions found; RFC-019's text remains authoritative where the two
   overlap.
4. **§1.3 IdP-spec row** ("this spec references RFC-019's phasing by name
   (§13)"): → "references RFC-019's phasing (RFC-019 §12.3)".
5. **§3.1 item 3** end: "...MUST NOT gate on IdP Phase 2 devices (not yet
   built) or on RFC-019's merge." → "...MUST NOT gate on IdP Phase 2 devices
   (not yet built — RFC-019 §12.3 phase 7 prerequisite)." (the merge has
   landed; drop that clause).
6. **§4.1 normative bullet on grants.request**: append "(the client-app
   capability vocabulary is defined in §10.2)" after "the shape above is
   the contract".
7. **§4.2 reserved bullet**: "MUST NOT be in RFC-019's reserved-names lists
   (paths/subdomains/usernames), incorporated here by name" → add the §-ref:
   "(RFC-019 §11)". Keep the deferral sentence, now with the §-ref.
8. **§2.1**: in the class-3 DCR controls text, add "(RFC-019 §9.2)" after
   the controls list; in the intro line "MemoGarden has exactly three
   OAuth/OIDC client classes", add "(RFC-019 §4)".
9. **§9.1**: "(R9/R10; future offline-first mitigation out of scope here)"
   → "(R9/R10; RFC-019 §1.3; future offline-first mitigation out of scope
   here)".
10. **§9.2 mDNS advertiser**: RFC-019 §10.1 pins advertisement via
    python-zeroconf — align: python-zeroconf embedded in the memogarden
    process is the ruled default; Avahi becomes "an implementation may
    propose Avahi instead" (not ruled). Keep the no-new-daemon note and the
    degrade-to-typed-IP fallback. Add: the box is reachable as `<box>.local`
    and cite "(RFC-019 §10.1)".
11. **§10.2** "per RFC-019's landing resolution" → "(RFC-019 §6.0)".
12. **§10.4**: cite RFC-019 §9.4 for the bootstrap wizard (tentatively
    accepted, try-it-to-know).
13. **§10.6** "RFC-019 owns the design" → "RFC-019 owns the design
    (RFC-019 §6.5)".
14. **§11.1**: reconcile with RFC-019 §11.1 as the CANONICAL reserved-path
    registry. Add one normative bullet: RFC-019 §11.1 owns the registry —
    served set `/mg /auth /mcp /operator /apps /docs /events /_assets /-` +
    `/.well-known/`, `/favicon.ico`, `/robots.txt` (`/-` is the
    platform-plumbing prefix, e.g. `/-/health`); defensively reserved
    unserved: `/api /admin /settings /account /help`; any unreserved
    top-level path → 404. The table above annotates the platform-relevant
    subset with purposes; the registry's authority is RFC-019 §11.1.
15. **§11.4 Domain rule bullet**: add "(RFC-019 §8)" after "binding".
16. **§13 sequencing bullet**: "Sequencing = RFC-019's phasing, by name."
    → "Sequencing = RFC-019's phasing (RFC-019 §12.3)." and "...RFC-019's
    migration gate is honored" → "...the migration gate stated in
    RFC-019 §12.3 is honored".
17. **§14 intro**: add one sentence before the table: cross-cutting
    defaults (BFF lifetime, MCP scopes, bootstrap wizard, console
    relocation, enrollment shape, break-glass reset, LAN outage posture)
    are registered in RFC-019 §13 — that register owns them; §14 covers
    client-platform-specific mechanics, cross-referenced where they
    overlap.
18. **References**: RFC-019 entry → "authn/authz architecture — landed
    2026-12-13 (`65b138f` + amendment `49215c2`): §1–§3 rulings, §4 client
    inventory, §6 enrollment, §7 BFF, §8 cookies, §9 MCP+DCR, §10 LAN, §11
    reserved names, §12 app anatomy & phasing, §13 ratification register."
19. **Revision history**: add bullet: "- v0.1.1 DRAFT — 2026-12-13. RFC-019
    landed; §-references wired (§1.4), reserved-path registry reconciled
    with RFC-019 §11.1, ratification registers cross-linked (§14), mDNS
    advertiser aligned to RFC-019 §10.1."
