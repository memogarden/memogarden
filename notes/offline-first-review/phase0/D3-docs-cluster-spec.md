# D3 spec — docs/sysinfo cluster (OF-37, OF-15, SYS-1)

**Repos:** artilab (/home/kureshii/memogarden/memogarden-artilab), root
(/home/kureshii/memogarden), sysinfo (/home/kureshii/sysinfo). **Worktrees:**
artilab `~/.wt/artilab/phase0-docs` (branch
`docs/phase0-docs`), root `~/.wt/memogarden/phase0-docs` (branch
`docs/phase0-docs`), sysinfo direct commit (no worktree — sysinfo has no
concurrent writers; commit on main).

**Read first:** 00-synthesis.md rows OF-37/OF-15; sysinfo
SECURITY-INVENTORY.md §2 Listeners table (the artilab :7429 drift row);
sysinfo `agent-observations/localhost-reverse-proxy-caddy-recipe.md` (the
5353 flag lives in the follow-up study §1.7 — cite it, don't duplicate).

**Items:**

1. **OF-37 (XS)** — artilab README.md + HANDOVER (if present) still say
   "until cutover, the live deployment runs the old shape" — false since
   the 12-14 platform cutover. Refresh to: platform webapp at
   `/apps/artilab/` (BFF session, path-scoped SW v4+, cold deep links 404
   until SW installed — the known gotcha), `artilab.service` retired
   12-14. Also strike/annotate any stale artilab.service references in
   the repo docs. (One artilab worktree, one commit.)
2. **OF-15 (XS)** — first-visit ritual docs: a short section in
   `docs/deployment.md` (root repo) — "pre-trip load-once ritual": before
   any trip where the phone will rely on offline MemoGarden, load each
   webapp ONCE on the network you'll travel with (and once on the LAN
   hostname you'll use offline) so each origin caches its shell; SW caches
   are per-origin (the travel-audit lesson). Cross-link from
   `docs/agents.md`? No — keep to deployment.md. Plus a
   `provisional(2026-12-26):` candidate line in sysinfo PROTOCOLS.md
   (travel/load-once ritual as a standing protocol candidate — unratified
   marker per house convention).
3. **SYS-1 (XS)** — sysinfo record-sync: SECURITY-INVENTORY §2 Listeners
   — tombstone the artilab :7429 row (retired 12-14; strike-through +
   date, matching the 7427/7428 tombstone style) and add a watch-line for
   the unattributed `0.0.0.0:5353` UDP listener (cite the follow-up study
   §1.7; attribution queued for the next root batch — do NOT probe with
   root yourself; root work is sudo-gate territory).

**Constraints:** worktree-only writes (artilab + root); sysinfo direct
commit; **no deletions**; no pushes (parent reviews + pushes). Shell
discipline: no kill/pkill chains.

**Report:** per-item commit hashes, files touched, the PROTOCOLS candidate
line text, and anything you found stale beyond the named items.