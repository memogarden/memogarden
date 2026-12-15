# tada → Core-era flip — OPERATOR RUNBOOK (slice 5.1c)

Cutover-day document for the §7.2 Core-era flip of tada. Evidence base:
`notes/tada-electron-slice-5.1c-report.md` (slice report, E2E ×2 green),
`notes/webapp-write-lane-design.md` §8–§9 (rulings), `plan/
client_platform_specification_v0_1.md` §7.2/§7.3/§13.1 (as amended, root
`8997bf0`). The tooling is `scripts/flip-tada.mjs` in the tada repo (slice
5.1c C4; S18 of the E2E exercises the exact sequence below against scratch
fixtures — never run it in `--flip` mode against anything but the real store
on cutover day).

**Read the ONE-MOMENT RULE first (bottom of this file). The flip is ONE-WAY.**

---

## 0. Preconditions — ALL must hold before step 1

1. **Reminder lane live** (its own slice — NOT solved by 5.1c): a working
   phone-reminder replacement verified ON THE PHONE — `provisional(2026-12-15)`
   amended wording (design memo `notes/unified-notifications-design-memo.md`
   §12.2): reminders live through the unified notification layer
   (memogarden-control + a phone trellis); the earlier "platform web-push +
   subscription entities + sweep" phrasing is superseded by the memo's
   ruling 5 (subscriptions out-of-band, never entities). Until this is live,
   DO NOT FLIP — `tada.service` retirement is gated on it and the old backend
   is the only reminder surface today (write-lane memo §8 ruling 4). Billy is
   unaffected either way.
2. **5.1c deployed to prod** — two halves, both required:
   - **api**: `feat/session-drain` merged to api main and the platform
     RESTARTED (`systemctl --user restart memogarden.service`). Nothing is
     live until the restart: the session lane (`POST /mg/drain` on the
     platform surface), the `data.drain.lane`/`actor` stamps, the
     `[apps.<slug>]` config, and the `/-/health` apps advertisement all ride
     this deploy.
   - **tada**: `feat/session-adapter` merged to tada main, then the two
     client halves installed:
       - desktop: the Electron app rebuilt/launched from the merged main
         (`npm run build && npm run electron` — or the operator's usual
         launch path);
       - companion: `npm run build:webapp -w @tada/web && node
         scripts/package-app.mjs` → copy `build/apps/tada/` into the platform
         apps root (or point `[platform] apps_dir` at it) and reload the api.
3. **New PWA installed on the operator's devices**: the companion at
   `ngjunsiang.me/apps/tada/` opened and logged into (BFF password lane) on
   every device that will capture. During the overlap the OLD PWA
   (tada.ngjunsiang.me) remains the capture + reminder surface — do not skip
   this install; capture moves at the flip.
4. **Desktop app QUIT** (not minimized): the flip gate refuses on unacked
   drain batches, but quitting removes all doubt — no §6 writes can race the
   flip file.
5. **No reminders pending**: the last reminder sweep done; nothing expected
   to fire into the old backend during the cutover window.

---

## 1. Verify the flip gate (read-only — safe to re-run)

From the tada repo checkout (merged main), against the REAL §6 store root:

```sh
cd ~/ngjunsiang/tada   # or wherever the merged tada main is checked out

MG_API_KEY=<an operator API key with /mg read> \
node scripts/flip-tada.mjs --verify \
  --store ~/.local/share/memogarden/tada \
  --core-url http://127.0.0.1:7400
```

- `--api-key` / `MG_API_KEY` is REQUIRED — without it the gate refuses to
  pass (no silent partial gates). Any operator key works (mint one via
  `POST /api-keys/` on the legacy lane or the console; the check is a
  read-only `POST /mg` fact query).
- `--core-url` may be omitted if `~/.config/memogarden/instances.json` holds
  the instance URL for `tada` (pass `--instances-path` for a non-default
  registry).
- Expected PASS evidence (all five lines green):
  - `store` — the §6 root reads (app_slug tada, schema_version);
  - `pending==0` — every stored entity uuid is in `remap.json` (nothing
    undrained);
  - `deferred==0` — the last acked drain batch carried no deferrals;
  - `cursor` — the fact-feeder frontier is strictly past the newest snapshot
    day;
  - `core facts` — Core's `metadata.refs.tada` fact set EQUALS the
    deterministic set derived from `app_local/snapshots/*.json` (both
    directions).

### Reading a FAIL

- **pending>0** — something was authored and never drained: launch the
  desktop, let it drain, re-verify.
- **deferred>0** — the last drain had deferrals: drain again until clean.
- **cursor not past the final day** — the feeder has not caught up: launch +
  drain, re-verify.
- **core facts MISSING `<uid>::<day>`** — the journal claims a completion
  whose Core fact carries no `metadata.refs.tada`. One known benign shape:
  an importer-era ADOPTED fact (adopt never stamps refs — the E2E's S15
  exercises exactly this and the report documents the caveat). If Core
  actually holds the fact (query `data.source_id` + `metadata.day` on
  `:7400`), the completion is not lost — but the gate as shipped cannot pass
  it; surface it before flipping rather than editing the journal by hand.
  For anything else MISSING: drain and re-verify; investigate before flip.
- **core facts EXTRA** — Core holds tada facts the journal does not claim
  (another device's post-flip writes, or the webapp wrote pre-flip — which
  should be impossible: the write lane activates only at step 3). Investigate
  before flipping.
- **REFUSED: flip.json already exists** — the store is ALREADY flipped. Stop;
  go to step 3.
- **REFUSED: unacked drain batch(es)** — a drain is plausibly in flight.
  Quit the desktop, re-run (a crash resume drains them first).

## 2. FLIP (one-way)

```sh
node scripts/flip-tada.mjs --flip \
  --store ~/.local/share/memogarden/tada \
  --core-url http://127.0.0.1:7400
```

- Re-verifies the gate INSIDE the same run and refuses unless it passes.
- Writes `~/.local/share/memogarden/tada/app_local/flip.json` (tmp+rename)
  and prints the manual steps (the same as steps 3–4 below).
- There is NO code path that removes or edits flip.json. Un-flipping is a
  manual operator action (delete the file + remove the config line) and is
  NOT a supported rollback — see Rollback at the bottom.

## 3. Enable the webapp write lane (platform config)

Add to the platform `config.toml` (the live instance's config —
`~/.config/memogarden/config.toml` on this machine):

```toml
[apps.tada]
write_lane = true
```

Then restart the platform:

```sh
systemctl --user restart memogarden.service
```

The webapp's write lane activates on its next probe (boot + every
focus/visibility/online comeback). This config line is the ONLY thing that
arms webapp capture — absent it, the companion stays the 5.1b read-only
viewer bit-for-bit, no matter the flip.

## 4. Post-flip verification checklist (in order)

1. **Health advertises the flip**
   `curl -s http://127.0.0.1:7400/-/health | grep -A2 '"apps"'` →
   `"tada": {"write_lane": true}`.
2. **Webapp writes reach Core**: open `ngjunsiang.me/apps/tada/` (logged in),
   quick-add a task — the timeline shows it immediately (optimistic) and a
   `POST /mg/drain` lands in the network panel (NOT `/cmd`). Verify in Core:
   the Task row carries `data.refs.tada`, `data.drain.lane: "session"`,
   `data.drain.actor: <you>`.
3. **Webapp completion → fact pair**: done the task → Core gains the
   Event (+Note if notes) with `metadata.refs.tada = <uid>::<today>` and the
   `contained_by` relation.
4. **Desktop is POST-FLIP**: launch the Electron app — its log shows
   `POST-FLIP MODE (flipped_at …)`. Edit a completed-era item: the edit
   applies locally AT ONCE (optimistic) and queues a redrain amend
   (`app_local/redrain-amends.json`); the next drain (launch/periodic/manual)
   amends Core (`data.drain.lane: "app_key"`); `app_local/redrain-amends.json`
   is consumed on success. A Core-side edit converges DOWN into the desktop
   at next launch via the cache-refresh re-pull.
5. **Old PWA is read-from-frozen**: the old backend store is FROZEN — do not
   author there. Reads keep working until the backend retires.
6. **Desktop cache-refresh posture (KNOWN GAP, accepted by ruling 3)**: the
   post-flip cache-refresh adopts ONLY records in the desktop's remap —
   phone-created items are invisible to the DESKTOP cache v1 (they live in
   Core and in the webapp). Reminder sweeps for phone-created items are
   likewise a gap until the §15 multi-device design lands. Do not expect
   desktop parity for phone-authored records yet.

## 5. Retirement — the ONE-MOMENT RULE (fixed order, no reordering)

The flip and the backend retirement are ONE cutover moment, in this order:

1. **FLIP** (steps 2–3 above; importer retires AT the flip — do not run the
   tada importer again after flipping).
2. **Backend + Access + tunnel retirement** — only AFTER the flip is green
   (old checklist steps: tear down the old tada backend, its CF Access app,
   and the tunnel ingress).
3. **`tada.service` retirement** is ADDITIONALLY gated on the reminder lane
   being live and verified on the phone (precondition 1). Until then the old
   backend, Access, and tunnel stay up in read-from-frozen posture even after
   the flip — the flip itself does not retire them.

## Rollback

There is NO un-flip. `flip.json` + the config line are one-way by design;
the webapp lane never de-arms itself. If the flip window goes wrong, the
recovery is to RE-RUN A BACKEND ERA: keep the old backend + old PWA live
(read-from-frozen becomes read-write again only if you also remove
`app_local/flip.json` AND the config line by hand — an unsupported, manual
path; the desktop returns to pre-flip behavior only without flip.json).
Otherwise: fix forward (the gate evidence tells you what is missing).

---

*Tool: `scripts/flip-tada.mjs` (flip-tada/1.0.x). Never contacts the old
backend — only the MemoGarden instance for read-only `/mg` queries. Scratch
fixture proof of the full sequence: E2E S17→S18→S19, slice 5.1c report.*
