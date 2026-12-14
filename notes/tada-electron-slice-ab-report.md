# tada Electron vertical — Slice A & Slice B report (shell template + @memogarden/appkit)

Persisted on arrival 2026-12-14. Worktree `/home/kureshii/memogarden/.wt/tada-electron`, branch `feat/electron-vertical` off tada `main` `2f276b9`. Primary checkout `~/ngjunsiang/tada`, `~/.local/share/tada`, and `memogarden-api` untouched.

## Slice A — commit `b02355e`

- **Files (16)**: `memogarden.app.yaml` (§4.1 manifest: `slug: tada`, `modes: [electron]`, `electron_major: ">=41 <43"`, `local_origin: app://tada`, `store: true`, `grants.request.capabilities: [mg_api, sse, app_drain]`, `entry.webapp` populated) + `packages/electron-shell-template/` (`@memogarden/electron-shell-template`, zero npm runtime deps, zero `@tada/*` imports).
- **Capabilities implemented**: §12.3 hard-pinned `webPreferences` (`contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, `webSecurity: true`, `allowRunningInsecureContent: false`), single-file sandboxed CommonJS preload (`src/preload.cjs`) exposing only `window.memogardenAppkit` (no raw `ipcRenderer`/`require`/`process`/`Buffer`), `destroy()`-don't-hide window lifecycle, minimal menu, Appendix-A memory levers (`--js-flags="--max-old-space-size=192 --max-semi-space-size=4"`, `disable-features=BFCache,Translate,Autofill,MediaRouter`, `disableHardwareAcceleration()`, `setSpellCheckerEnabled(false)`), `app://<slug>` privileged scheme handler with containment + MIME + SPA fallback, external navigation guard, `electron_major` range gate refusing launch with exit code 2 on mismatch.
- **Verification**:
  - `tsc -p packages/electron-shell-template/tsconfig.json`: clean.
  - `xvfb-run -a npm run test -w packages/electron-shell-template`: **46/46 PASS** (44 unit + 2 real `/usr/lib/electron41/electron` 41.10.7 smoke tests: secure context `app://smoke/`, sandboxed preload bridge, `closeAndDestroyWindow` → `isDestroyed() === true`, major-mismatch exit code 2).
  - Manifest independently validated via `memogarden-api/api/apps.py` `load_manifest()` in a scratch directory: VALID.
- **Key runtime findings carried to Slice C**:
  1. Electron 41 ESM main entries MUST NOT top-level-await `bootElectronShell`/`app.whenReady()` (Electron emits `ready` only after main module evaluation finishes; TLA deadlocks).
  2. Sandboxed preloads cannot `require` relative files — `preload.cjs` stays self-contained.

## Slice B — commit `49fad31`

- **Files (21)**: `packages/appkit/` (`@memogarden/appkit`, zero npm runtime deps, zero `@tada/*` imports).
- **Modules**: `store.ts` (§6.1 layout, atomic `tmp/` → `fh.writeFile` + `fsync` → rename writes, journal crash-recovery replay + torn-tail truncation + rotation, ledger-gated deterministic offline migrations, fail-closed on corrupt store / future `schema_version`, §7.2 `DrainedRecordReadOnlyError` + `refreshDrainedCache`, `app_local/` + `blobs/` containment), `drain.ts` (§7.2–§7.5 launch/periodic/manual triggers, Kahn topological ordering with deterministic cycle break, `app_local` stripping, `drain`/`refs.<app_id>` collision guard, relation remapping with orphan omission, batch cap 1000, write-before-POST `drain_log.ndjson`, remap-first ack persistence, crash-resume replay, §7.4 remap-loss reconciliation / fail-closed, `op:"amend"`), `connection.ts` (§8.1 shared `~/.config/memogarden/instances.json`, override > default, lockfile writes mode `0600`, `instance_id` pinning + fail-closed mismatch), `credential.ts` (§2.2 `ElectronSafeStorageCredentialAdapter` fail-closed on `basic_text` + ciphertext-only vault, `SecretToolCredentialAdapter`, `MemoryCredentialAdapter`), `auth.ts` (§10.3 RFC-018 native enrollment against `/auth/enrollments` + `/-/health` `identity_mode` discovery), `core.ts` (`POST /mg` `get`/`query`/`edit`), `discovery.ts` (§9.2 typed URL/IP + injectable mDNS hook), `electron-major.ts`, `canonical-json.ts`, `http.ts`, `errors.ts`, `types.ts`.
- **Parent review hardening**: upgraded `atomicWriteFile` in `packages/appkit/src/store.ts` from `fh.write` to `fh.writeFile` before `fh.sync()` to eliminate short-write risk on large files (e.g. 1 MB `ticktick-map.json`).
- **Verification**:
  - `tsc -p packages/appkit/tsconfig.json`: clean.
  - `npm run test -w packages/appkit`: **61/61 PASS** (store 26, drain 21 incl. simulated `kill -9` replay + remap-loss fail-closed + 1001-record chunking, adapters 11 incl. `basic_text` refusal, isolation 3 proving zero `@tada/*` imports with canary).
  - Offline workspace link (`npm install --offline --ignore-scripts`) wired `node_modules/@memogarden/{appkit,electron-shell-template}`.
