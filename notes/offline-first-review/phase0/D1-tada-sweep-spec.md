# D1 spec — tada sweep (OF-31 + OF-29)

**Repo:** /home/kureshii/ngjunsiang/tada · **Worktree:**
~/.wt/tada/phase0-sweep · **Branch:** fix/phase0-sweep (base = current main
`62512b7`, incl. the per-TYPE probes merge)

**OF-31 (XS):** `packages/web/public/webapp/sw.js:20-26` still claims
"read-only viewer (§5.3)" — contradicted by the live write lane + SSE.
Reword the header prose to state: offline shell + write lane + drain +
SSE-as-trigger; keep all functional code identical. Deploy note: SW header
is comment text — the precache manifest changes only if the sw.js hash
enters it; follow the bundle-identity procedure (build → package-app.mjs →
install → verify served hash) if and only if the build output changes.

**OF-29 (S):** persist "lane seen active" so an offline cold boot never
lands in ReadOnlyViewerError. `packages/web/src/lib/write-lane.ts:14-24`
(`writeLaneActive()` defaults false) + `sync-engine.ts:161` throws
ReadOnlyViewerError when a used device cold-boots offline before the
first probe settles. Fix: when a probe confirms the lane active, persist a
`laneSeenActive` marker (localStorage `tada.laneSeenActive=1` — judge
key/casing per repo conventions, NOT in IDB); `writeLaneActive()` returns
true if live-probe OR marker; the error path checks the marker and
degrades gracefully (read-only with a "sync pending" banner) instead of
throwing when the marker exists. Tests: marker set → offline cold boot
does not throw; no marker → current behavior preserved.

**Read first:** 00-synthesis.md rows OF-31/OF-29; the two files above.

**Gates:** tada full suite green (`npm test`; pretest ensure-built). NO
deploy (parent deploys per the bundle-identity procedure after review).
**No deletions outside the worktree.** No force-push. Shell discipline: no
kill/pkill chains.

**Report:** commit hash, files, test counts, the marker key chosen, and
whether OF-31 changed build output (→ deploy needed).