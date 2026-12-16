# CF zone prep — readly/artilab consolidation onto mg.ngjunsiang.me (12-16)

**STATUS: APPLIED 12-16 night — via a Workers route layer, NOT zone
rules.** Zone-ruleset writes turned out to be unreachable via the API on
this account: HTTP 405 `10405 "Method not allowed for this
authentication scheme"` for ALL key classes (wrangler OAuth scope-limited
to reads; the new `cfut_` user tokens; even the Global API Key in both
X-Auth-Key and Bearer form). The dashboard's rule editor is the manual
alternative — but the deployed worker (below) made it unnecessary.

**Deployed**: account worker `mg-host-consolidation-redirect`
(version `51ca64c6-b392-438f-944d-b6835792a97b`, 2026-12-16 — adds billy),
routes:
- `readly.ngjunsiang.me/*` → 301 `https://mg.ngjunsiang.me{path}{query}`
- `artilab.ngjunsiang.me/*` → 301 (same)
- `mg.ngjunsiang.me/apps/{readly,artilab,tada,billy}/sw.js` → origin
  passthrough with edge-cache bypass (`cf cacheTtl 0` +
  `Cache-Control: no-cache`)

Live-verified 12-16: readly 301 with `?x=1` query preserved; artilab 301;
sw.js served 200 with `cache-control: no-cache` + `cf-cache-status:
REVALIDATED` (no 4h HIT); launcher on mg untouched (worker route is
sw.js-path-scoped). Billy's sw.js bypass landed 2026-12-16 ~14:50 with
the same REVALIDATED signature (re-verified against readly's headers).
Rollback: `npx wrangler delete` in
`~/.local/state/cf-consolidation/worker/` (deploy dir; source below is
canonical). Note: worker route patterns allow wildcards only at the
START of the hostname and END of the path — per-app exact sw.js routes,
not mid-path wildcards.

---

# Original zone-rules plan (kept for reference — blocked by 10405)

The wrangler OAuth token reads zones but cannot write rulesets (403 on
the rulesets API — no zone-rules scope). Two options: (a) operator adds
these in the dashboard (~5 min, dashboards → ngjunsiang.me zone → Rules),
or (b) hand the parent a scoped API token (Zone → Rules: Edit + Cache
Rules: Edit) and it executes + verifies. Verified prerequisites: both
apps ALREADY serve 200 under mg.ngjunsiang.me (readly/artilab, checked
12-16); installed PWAs keep working through the redirects; read-state
IDB resets per-origin (accepted 12-16).

## Deployed worker source (canonical)

```js
// mg-host consolidation (12-16 ruling):
// 1. readly/artilab old hosts -> 301 to mg (path + query preserved)
// 2. mg /apps/*/sw.js -> origin passthrough with edge-cache bypass
//    (kills the parked "edge caches sw.js 4h" gotcha for all platform apps)
// Full rollback: npx wrangler delete (in this directory).
export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (url.hostname === "mg.ngjunsiang.me") {
      // sw.js passthrough: bypass edge cache so SW updates land immediately.
      const resp = await fetch(request, { cf: { cacheTtl: 0, cacheEverything: false } });
      const headers = new Headers(resp.headers);
      headers.set("Cache-Control", "no-cache");
      return new Response(resp.body, { status: resp.status, headers });
    }
    const target = "https://mg.ngjunsiang.me" + url.pathname + url.search;
    return Response.redirect(target, 301);
  },
};
```

wrangler.toml `routes`: the six patterns listed under **Deployed** above
(wildcards only at hostname start / path end — hence exact per-app sw.js
routes).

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
