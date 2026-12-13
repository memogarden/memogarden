# Artilab webapp-mode pilot — Slice C report (packaging)

Subagent report, persisted on arrival 2026-12-14. Branch `feat/webapp-mode`
(worktree `~/memogarden/.wt/artilab-webapp`, awt-registered), commit
`b07c023` — `feat: memogarden.app.yaml + package-app packaging (webapp-mode
pilot)`; 3 files, +130/−1, on top of Slice A's `959046c`. Local commit only
(artilab has no remote; not pushed). Readly precedent copy-adapted in place:
`memogarden-readly/memogarden.app.yaml`, `scripts/package-app.mjs`, and the
`package:app` script entry. Ran parallel-safe to B1/B2 (no file overlap).
Primary checkout `~/memogarden/memogarden-artilab` never touched; no
servers, no dev ports.

## Per-file changes

- `memogarden.app.yaml` (repo root) — **NEW**, readly's file with artilab
  values: `slug: artilab`, `name: ArtiLab`, `version: 1.0.0`,
  `description: Artifact & document browser — the second MemoGarden app`
  (truthful: artifacts are Core entities), `modes: [webapp]`,
  `grants.request: {grants: [], capabilities: [mg_api]}`, `store: false`,
  `entry.webapp: dist/`. Comment header kept in readly's style: copied
  verbatim into the package by `scripts/package-app.mjs` alongside the built
  web bundle (`<apps root>/artilab/{memogarden.app.yaml, dist/}`); slug must
  equal the package dir; `store: false` = pure webapp client (IndexedDB
  cache only, nothing to drain); **artilab artifacts are Core-side — nothing
  migrates (spec §13.2)**, stated in place of readly's read-state note.
- `scripts/package-app.mjs` — **NEW**, readly's script copy-adapted:
  `SLUG = 'artilab'`, `APP_BASE = '/apps/artilab/'`, dist path
  `packages/web/dist`, build hint `npm run build -w @artilab/web`, output
  messages say "artilab". CLI shape byte-identical to readly's (same args
  `--out <dir>` / no-arg default `<ROOT>/build/apps`, same env — none; the
  Slice D E2E orchestrator can call it with the same flags). Preconditions
  refuse: missing build (`no web build at … — run: npm run build -w
  @artilab/web`), missing `sw.js`/`manifest.webmanifest`/
  `precache-manifest.json`, root-anchored dist, non-JSON precache manifest,
  slug mismatch, and replacing an existing `<out>/artilab` that isn't
  already an artilab package. TWO guards added beyond readly (see
  decisions): a wrong-repo-dir refusal (ROOT `package.json` name must be
  `memogarden-artilab`) and a precache-URL anchor check (every
  `precache-manifest.json` URL must start with `/apps/artilab/`).
- `package.json` (root) — `"package:app": "npm run build -w @artilab/web &&
  node scripts/package-app.mjs"` added after `web:dev`, same name/shape/
  placement as readly's entry (`@readly/web` → `@artilab/web`).

## Verification evidence

- **Build** (worktree only): `npm run build -w @artilab/web` — tsc clean,
  vite 6.4.6, 411 modules, `dist/` emitted (index.html 1.97 kB, css 17.2 kB,
  js 745 kB, precache-manifest 0.53 kB; the >500 kB chunk warning is
  pre-existing app size, not a packaging issue).
- **Staging** (`node scripts/package-app.mjs --out
  <worktree>/build/apps-slice-c-verify`, throwaway):
  `package-app: wrote …/apps-slice-c-verify/artilab` —
  `memogarden.app.yaml (slug artilab, entry.webapp dist/)` + `dist/ — 14
  files, 797 KiB`. Layout exactly matches the platform contract: manifest at
  package root, `dist/` beside it. `diff` proved the staged manifest is
  byte-identical to the repo-root one and `diff -r` proved staged `dist/` ==
  built `packages/web/dist`.
- **Anchoring** (Slice A guarantee asserted through the staged copy): every
  `index.html` asset URL is `/apps/artilab/`-anchored (module js, css,
  manifest link, apple-touch icon; only the `data:` SVG favicon exempt —
  matches build-anchors.test.ts) and all 12 `precache-manifest.json` URLs
  start with `/apps/artilab/` (shell, 2 hashed assets, 8 icons, manifest).
- **Negative guards** (on /tmp scratch copies replicating the repo layout —
  the real manifest and dist never mutated; both copies cleaned up after):
  - (a) manifest slug `readly` (sed on a scratch copy): refuses with
    `package-app: manifest slug is readly, expected artilab`, exit 1.
  - (b) root-anchored dist (`/apps/artilab/` → `/` rewritten in scratch
    index.html + precache-manifest.json): refuses with `package-app:
    dist/index.html is root-anchored (pre-webapp-mode build) — rebuild with
    base /apps/artilab/`, exit 1. With a good index.html restored but the
    root-anchored precache manifest left in place, the second-layer guard
    fires: `package-app: dist is not /apps/artilab/-anchored —
    precache-manifest.json URLs off-base: /, /assets/… (12 listed)`, exit 1.
- **Typecheck** (`npm run typecheck`, worktree root): server + web both clean,
  exit 0.
- **Web suite** (`cd packages/web && npx vitest run` per the fences' cwd
  rule): **Test Files 19 passed; Tests 152 passed (152)** — unchanged from
  Slice A's HEAD, as expected (Slice C adds no src).
- **Server suite** (sanity, untouched package): 2 files / **16 tests
  passed**.
- **Cleanup**: throwaway staging dir + empty `build/` parent deleted
  (absolute literal paths, own invocations); /tmp scratch dirs deleted;
  `git status` clean after the commit.

## Decisions / deviations / open questions

1. **Two guards added beyond readly's script**, both directly demanded by
   the Slice C scope line ("refuses: … wrong repo dir, a ROOT-anchored dist
   (any dist asset URL not starting `/apps/artilab/`) …"):
   - *Wrong repo dir*: readly implements this implicitly (its slug check
     fires in any foreign repo), but the task lists it as a distinct
     refusal, so an explicit guard checks ROOT's `package.json` `name ===
     'memogarden-artilab'` before anything else. Cheap, and it gives a
     truthful error when someone runs a copied script in a sibling checkout
     whose manifest happens to claim the right slug.
   - *Any dist asset URL off-base*: readly only marker-checks index.html;
     the parenthetical reads broader, so the script additionally parses
     `precache-manifest.json` and refuses any URL not starting
     `/apps/artilab/` (verified firing, above). index.html keeps readly's
     two marker checks verbatim.
2. **CLI shape untouched**: same `--out` arg, same default `<ROOT>/build/
   apps`, same output lines — Slice D's orchestrator calls it with readly's
   flags.
3. **Description wording** as suggested by the task ("Artifact & document
   browser — the second MemoGarden app"); the comment header's §13.2 note is
   phrased for artilab (artifacts are Core-side, nothing migrates) in place
   of readly's read-state caveat.
4. Build ran via `npm run build -w @artilab/web` (the task's "npm run build
   (web package)") rather than the root `build` script — avoids a
   needless server rebuild in the worktree; the `package:app` script itself
   chains the web build exactly like readly's.
5. No open questions. The `>500 kB chunk` vite warning is pre-existing app
   bundle size, out of Slice C scope.

## Not done here (by spec)

- BFF/session/mg transport (B1), /mg data plane (B2), scratch harness + E2E
  + README (D). Slice D will invoke this script to stage packages for the
  scratch platform; nothing here binds or probes ports.
