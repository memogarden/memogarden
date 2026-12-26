# C spec — offline-stance delta sweep (PL-1 redirected)

**Repo:** /home/kureshii/memogarden (root) · **Worktree:**
~/.wt/memogarden/stance-sweep · **Branch:** docs/offline-stance-rfc-sweep

**Ruling of record (PL-1, operator 2026-12-26):** no new RFC — "it simply
imposes constraints on the solution, for reasons that are already well
understood. Since implementation details don't belong in an RFC, consider
which existing RFCs need updating to reflect this stance."

**Read first:**
1. `notes/offline-first-review/rulings-of-record.md` — the stance, every
   ruling, the three new threads (handshake, front door, naming+TLS).
2. `notes/offline-first-stance.md` — the statement of record.
3. `plan/` — the sweep universe: `plan/rfc_00X_*.md` (all of them),
   `plan/identity_provider_specification_v0_1.md`,
   `plan/client_platform_specification_v0_1.md`,
   `plan/memogarden_prd_v0_11_0.md`. AGENTS.md already carries the stance
   (principle #6) — not in the sweep universe (already done).

**Mission:** compile `notes/offline-first-review/of09-stance-delta-sweep.md`
— per document in the universe: needs-update? (what offline-assumption it
carries, or what constraint the stance adds), and a proposed note-style
amendment (RFC-019 delta-review style: short dated note, bodies preserved,
no section renumbering, no rewrite of intent — the stance adds a
constraint LAYER, it doesn't rewrite design). Then **apply** the
uncontroversial amendments in the same worktree commit; leave
judgment-heavy ones listed-only (with the question for the planning
session).

What counts as needing an amendment: mechanisms that (a) assume
connectivity (discovery/enrollment/discovery cadences, tunnel-only
reachability, online-only flows), (design) (b) now have a ruled
offline-first constraint layered on (server posture, LAN tier, naming,
certs, handshake direction), or (c) explicitly contradict the stance (dead
ends, must-be-online flows without a degraded path).

**PRD:** gets a principle block ("offline-first is a platform constraint;
see AGENTS.md #6 + the stance memo") + the ruled mode vocabulary, placed
near its principles section — one block, not a rewrite.

**Constraints:** worktree-only writes + the ONE sweep doc in
notes/offline-first-review/ (both land via the worktree? The sweep doc is
in the root repo — write it INSIDE the worktree at the same relative path;
parent merges everything together). No commits pushed by you; parent
reviews the diff, merges, pushes. **No deletions.** Shell discipline: no
kill/pkill chains.

**Report:** the sweep doc's summary table (doc → needs-update verdict),
amendments applied count, amendments listed-only count, and the planning
session questions you parked.