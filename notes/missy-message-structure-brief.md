# Missy slice brief: message structure & system-message differentiation

**Date:** 2026-12-17 · **Repo:** `memogarden-missy` (own git repo, remote
`github.com/memogarden/memogarden-missy`) · **Branch:** `feat/message-structure`
· **Status:** approved direction, pending build

## Problem (operator, 2026-12-17)

In the transcript view it is hard to tell where one message ends and the next
begins, and system rows (WhatsApp join events etc.) are indistinguishable from
user messages. Live example: "Luca - Gentleness 2027" — `+65 … joined from the
community` rows render exactly like human messages, with `unknown` senders.

Root cause in code: `packages/web/src/components/Thread.tsx` renders every
timeline row with the same template (sender label only on sender *change*;
body as plain text; boundaries are whitespace only). Nothing reads
`data.message_type` or `metadata.kind` for styling.

## Data available per Message fact (verified against importer source
`providers/whatsapp-importer/whatsapp_importer/importer.py` `_message_fact`,
2026-12-17)

- `data.message_type` — collapsed enum `text | image | file | system | emoji`;
  importer maps parser kind→this, unmapped-without-body → `system`.
- `metadata.kind` — full parser vocab: `text image file audio sticker location
  system tombstone`.
- `data.sender` — WhatsApp display name; parser marks own messages `You`.
  Missy fallback chain (`senderOf` in `packages/web/src/lib/missy.ts`):
  `data.sender` → `metadata.wa_sender_jid` → literal `'unknown'`.
- `metadata.tombstone_of` — deletion pointer (`isTombstone` already keys on
  `metadata.kind === 'tombstone'`).
- Rows reaching Thread always carry metadata (the `wa_chat_jid` filter in
  `listMessages` excludes empty-stub facts).

## Design rulings (made 2026-12-17, thin-viable; deviate only with reason
stated in the report)

- **R1 — system detection:** `isSystemMessage(m)` = `data.message_type ===
  'system'` **or** `metadata.kind === 'system'`. Precedence: tombstone >
  system > normal (existing tombstone treatment wins over everything).
- **R2 — system rows = event lines:** centered, no bubble, no sender label,
  small muted italic body. Keep the footer (time + hover-revealed Details) —
  missy is a forensic viewer; timestamps on system rows matter.
- **R3 — user rows get bubbles:** `.msg-body` gains a theme-aware bubble
  background/border so a message's extent is visible even when the sender
  label is omitted (consecutive same-sender rows). Quote block stays inside
  the bubble. No per-sender colors, no own-message right-alignment (record
  viewer, not a chat clone; `You` is display truth, not reliable enough).
- **R4 — unknown-sender styling:** when `senderOf` falls back to `'unknown'`
  (no `data.sender` AND no `wa_sender_jid`), the label gets an
  `unknown`/muted-italic treatment signalling "identity not captured".
- **R5 — kind tags:** `metadata.kind ∈ {audio, sticker, location, image,
  file}` → one small muted tag chip near the body (lowercase kind word; no
  emoji glyphs). `text/system/tombstone` get none; attachment chips already
  exist and stay.
- **R6 — timeline reset:** in `buildTimeline`, a system row resets
  `lastSender`, so the next user row re-anchors with its sender label
  (event lines interleave; re-anchoring aids scanning).
- **R7 — harness seeds:** extend **`SERVE_ONLY_MESSAGES` only** in
  `scripts/e2e-offline.mjs` with rows covering every new treatment: a system
  join row, an unknown-sender row, a consecutive same-sender pair, an
  `audio`-kind row, a `sticker`-kind row. The recorded E2E scenario universe
  (`E2E_MESSAGES`, pinned step assertions like "2 records") stays untouched
  and must stay green as-is.
- **R8 — SW version:** read the `VERSION` comment rule in
  `packages/web/public/sw.js` (v6 precedent) and follow it; state the call in
  the report. Content-only CSS changes ride hashed-chunk re-precache — bump
  only if that file's own rule says the shell changed.

## Implementation surface (where, not how)

- `packages/web/src/components/Thread.tsx` — `buildTimeline` row model
  (system rows), row template branches (R2/R3/R4/R5), classes on `.msg`.
- `packages/web/src/lib/missy.ts` — `isSystemMessage` helper beside
  `isTombstone` (pure, unit-tested region at file bottom).
- `packages/web/src/styles.css` — `.msg` region (~line 589+). Palette is CSS
  custom properties with `prefers-color-scheme` **and** `data-theme` override
  (`:root` / dark blocks at top) — every new style must work in both themes
  via the existing variables; do not hardcode colors.
- `packages/web/test/missy.test.ts` + `packages/web/test/thread.test.tsx` —
  unit coverage for the new helpers/timeline behavior (precedence
  tombstone-vs-system, reset-after-system, system row classification).
- `scripts/e2e-offline.mjs` — serve-only seeds (R7).

## Constraints

- Do NOT touch the LogList/sidebar styles region — freshly fixed
  (`6ce22fc`), pending operator lookover.
- No new npm dependencies; no changes to API/lib query shapes; read-only app
  (no compose/origination features).
- Match house style: commented TS, React function components, plain CSS.
- **No merge to `main`, no prod deploy.** UI changes wait for operator
  lookover. Land commits on `feat/message-structure`, push the branch.
- Worktree is already created and awt-registered by the parent — work there,
  run `awt heartbeat --path <wt>` at least once mid-work, leave the worktree
  in place at the end (parent handles teardown).

## Verification gates (all must pass; report each with real output)

1. `npm test` (root — runs server + web workspaces) green.
2. `npm run build` (root) green.
3. `node scripts/e2e-offline.mjs` — full recorded scenario green, unmodified.
4. Visual repro: `node scripts/e2e-offline.mjs --serve-only` (prints URL;
   login `operator` / `secret`), then drive the app with the Playwright MCP
   tools and screenshot: desktop dark (the operator's context), desktop
   light, and one narrow (~400px) viewport. Screenshot files stay UNTRACKED
   in the worktree root, names prefixed `msgstruct-`. The dark-desktop shot
   must show: system row visually distinct from bubbles, bubble pair without
   sender labels, unknown-sender styling, kind tag on the audio row.

## Report

Commit the final report as `notes-report-message-structure.md` on the branch
(worktree root), covering: what changed (files + rulings applied), the R8
call, each gate's result, screenshot paths, and any deviations from rulings
with reasons.
