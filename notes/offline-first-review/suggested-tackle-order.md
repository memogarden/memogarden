# Suggested tackle order — offline-first open threads (2026-12-26)

Default sequencing for the planning session to ratify or override (the
operator's writing-pad plans may re-order; this is the dependency-honest
default). Sequencing logic: docs before cuts; the structural split is ONE
cutover moment with strict internal order; handshake design gates the
front-door design.

## Phase 0 — groundwork (now; agent-executable, no cutover risk)

1. **OF-09** stance formalization — absorbs: ruled mode vocabulary
   (offline default / online enhancement / degraded local-absence), the
   three-tier naming scheme, the TLS cert approach (see
   `rulings-of-record.md` thread 3).
2. **OF-05** file the missing tada delta-probe issue + S–M fix.
3. **OF-23** generator hygiene (≥3 bind slots → env preservation via
   drop-ins; prerequisite for all unit surgery).
4. Quick-wins sweep (ladder §5) + the study's two sysinfo flags
   (5353 listener attribution at next root batch; SECURITY-INVENTORY
   artilab :7429 drift on next record-sync pass).

## Phase 1 — the structural split (P0; sudo-gate + restart authorization)

5. Mint CA + leaf (name-constrained CA → HACM; leaf per site → proxy).
6. Platform allowlist += `memogarden.internal` (config-only).
7. Firewall rich rule for the proxy port(s) + retire/reshape the tcp/8600
   rule (one-time root edit, sysinfo citizenship).
8. Proxy lands (TLS, wildcard bind, distinct ports) AND the core drops its
   LAN bind → loopback-only. **OF-01's failure class becomes structurally
   impossible here.**
9. mDNS `memogarden.local` advertisement (avahi enable).
10. Ride-alongs: `/-/health` posture fields (OF-02, ruled vocabulary);
    OF-21 IdP stale-cache serving.

Verification gate: phone on LAN over TLS reaches the webapp WAN-less; SW
installs on the LAN origin; WAN pulled → core unaffected.

## Phase 2 — design threads (planning-session core; docs before code)

11. **Thread A: server-identity handshake spec** — mDNS TXT advertisement
    + RFC-018/019 enrollment identity + CA pinning; RFC-level (RFC-021
    candidate). Answers OQ-2 (gate placement) and closes the OQ-4 design
    thread. **DONE 2026-12-28** — landed as the process spec
    `plan/server_identity_handshake_specification_v0_1.md` (RFC-021 NOT
    minted — the process-spec house rule supersedes the RFC candidate;
    rulings A-1..A-8).
12. **Thread C ratification**: naming layering (.local primary / .internal
    static fallback / .net internet) + the cert approach.
    **DONE 2026-12-28** — ratified as-is with role changes (.local loses
    auto-discovery-default, dead in Android browsers; .internal = the
    universal LAN tier via router DNS entry — the recommended phone
    un-park); cert approach ratified by execution; rulings C-1..C-5;
    client-platform + RFC-019 amendment blocks landed.
13. **Thread B front-door generalization design** — strictly after 11
    (inherits its identity model); multi-backend negotiation for
    user-created apps. **DONE 2026-12-28** —
    `notes/offline-first-review/phase2/front-door-design.md` (nothing
    moves; loopback-bind invariant as platform law; app.yaml `server:`
    sketch provisional+parked).

## Phase 3 — hard deadline + P1 app-layer

14. **OF-08 Takeout lane** — ONLY hard external deadline (2027-02-01
    Addendum); independent of the split; run parallel to Phase 1 or
    immediately after.
15. **OF-04 sync-perf diagnosis** (memogarden#34 orders the checks).
16. **OF-35 offline-family standardization** — deliberately before missy.
17. **OF-06 missy read replica** — first consumer of the standardized
    family.

## Phase 4 — P2s

18. Desktop Electron migration (ruled first-class: enroll + redeploy +
    half-armed-flip reconciliation).
19. Android reconnect-fast (S) + oversized-file consent gate (design + M).
20. Console server-unreachable notice (S); session-lifetime copy (S);
    dead-letter ledger (M); SSE capacity (M — pairs with OF-04 findings).
21. P3 backlog per `00-synthesis.md`; OF-10 shared-appkit refactor stays
    explicitly deferred (ruled: get offline-first working first).

## Working agreements

Each slice = fresh session + registered awt worktree (house practice).
Operator gates: sudo-gate firewall edit + restart authorization at the
Phase-1 cutover only. Everything else merges on green tests + live
verification per standing rules.
