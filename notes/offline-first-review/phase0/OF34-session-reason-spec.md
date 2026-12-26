# OF-34 spec — session-expiry machine-readable reason (api)

**Repo:** /home/kureshii/memogarden/memogarden-api · **Worktree:**
~/.wt/memogarden-api/session-reason (branch `feat/session-expiry-reason`)

**OF-34 (S):** BFF session = 30-day rolling / 90-day absolute cap
(`api/middleware/web_session.py:53-55`) — after a travel-length offline
absence the session has expired and apps currently surface a bare 401.
Give apps a machine-readable reason so they can show "offline since X —
sign in to resume sync" instead of a dead-end 401.

**Read first:** `api/middleware/web_session.py` (the expiry paths);
how each app's fetch wrapper treats a 401 (billy/tada/artilab read-only —
no edits there; this slice is api-only); existing error-body conventions
(`{ok: false, error: ...}` shapes).

**Changes:**
1. Session-expiry/auth-failure responses on the BFF/auth lanes gain a
   machine-readable discriminator: expiry vs invalid vs missing — e.g.
   401 body `{ok:false, error:"session_expired", detail:…}` vs
   `{ok:false, error:"session_invalid"}` vs 401 `{ok:false,
   error:"session_missing"}`. Keep existing `error` string values
   backward-compatible where clients match on them (grep the apps'
   fetch wrappers read-only to check what they match on; do not break
   billy/tada/artilab).
   If the apps already key on specific strings, extend — do not rename.
2. Include `sessionExpiresAt` / `sessionLastRefreshedAt` fields when the
   discriminator is expiry (enables the "offline since X" copy).
3. Tests: the three discriminators + backward-compat proof (the strings
   the apps key on unchanged).
4. App-side banners are NOT in this slice (api-only; the apps consume the
   discriminator in a later slice).

**Gates:** api suite green; push branch; no deploy (parent). **No
deletions outside the worktree.** Shell discipline: no kill/pkill chains.

**Report:** commit hash, the exact response shapes, which strings were
already matched by apps (backward-compat proof), test counts.