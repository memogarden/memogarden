# CF zone prep — readly/artilab consolidation onto mg.ngjunsiang.me (12-16)

The wrangler OAuth token reads zones but cannot write rulesets (403 on
the rulesets API — no zone-rules scope). Two options: (a) operator adds
these in the dashboard (~5 min, dashboards → ngjunsiang.me zone → Rules),
or (b) hand the parent a scoped API token (Zone → Rules: Edit + Cache
Rules: Edit) and it executes + verifies. Verified prerequisites: both
apps ALREADY serve 200 under mg.ngjunsiang.me (readly/artilab, checked
12-16); installed PWAs keep working through the redirects; read-state
IDB resets per-origin (accepted 12-16).

## Rule 1 — Redirect Rule (Rules → Redirect Rules → Create rule)

- Name: `consolidate readly/artilab onto mg`
- Custom filter expression:
  ```
  (http.host eq "readly.ngjunsiang.me") or (http.host eq "artilab.ngjunsiang.me")
  ```
- Type: Dynamic. Target URL:
  ```
  concat("https://mg.ngjunsiang.me", http.request.uri.path)
  ```
- Status code: 301. Preserve query string: **On**.

Effect: installed PWAs + bookmarks on the old subdomains keep working
(301 to the mg origin, same path/query). Old-origin service workers
become orphaned; new loads install the mg-origin SW. Do NOT delete the
old ingress lines until redirects are verified live.

## Rule 2 — Cache Rule (Rules → Cache Rules → Create rule)

- Name: `bypass cache for platform sw.js` (fixes the parked readly
  gotcha "edge caches sw.js 4h" for ALL platform apps)
- Custom filter expression:
  ```
  starts_with(http.request.uri.path, "/apps/") and http.request.uri.path contains "sw.js"
  ```
- Action: **Bypass cache** (eligibility irrelevant — bypass wins).

Effect: service-worker updates propagate on next visit instead of up to
4h later. Applies to every `/apps/*/sw.js` on the zone (only the
platform serves those paths).

## Verification after applying

- `curl -sI https://readly.ngjunsiang.me/apps/readly/` → 301 →
  `https://mg.ngjunsiang.me/apps/readly/` (query preserved: append
  `?x=1` and check it survives).
- Same for artilab. `curl -sI https://mg.ngjunsiang.me/apps/readly/` →
  200 (unaffected).
- `curl -sI https://mg.ngjunsiang.me/apps/readly/sw.js` → response has
  no long edge cache (`cf-cache-status` BYPASS/MISS/DYNAMIC, not HIT
  with 4h age).
- Then sysinfo SECURITY-INVENTORY row + this file checked off.

## Explicitly NOT yet (post-redirects, operator call)

- `[platform] hostnames` cleanup: readly./artilab. stay listed during
  transition (harmless — redirects fire at the edge first); remove
  after a few days of clean logs.
- Old PWA uninstall prompts on devices (readly/artilab re-add at the mg
  origin; IDB read-state resets, accepted).
