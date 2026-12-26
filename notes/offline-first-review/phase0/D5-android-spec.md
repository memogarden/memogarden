# D5 spec — android reconnect-fast (OF-39)

**Repo:** /home/kureshii/memogarden/memogarden-android · **Worktree:**
~/.wt/android/phase0-sweep (branch `feat/offline-reconnect-fast`)

**OF-39 (S):** today no `NetworkType` constraints on WorkManager requests
and failures return `Result.success()` (`NotificationSyncWorker.kt:154`)
— reconnect catch-up waits up to 15 min (or longer under OEM battery
management). Fix:
1. Add `Constraints(NetworkType.CONNECTED)` to MediaSyncWorker +
   NotificationSyncWorker (keep single-flight; do NOT tighten to
   UNMETERED — the operator travels and opportunistic sync on mobile
   data is the ruled posture).
2. `Result.retry()` + backoff on transport-class failures (keep
   `Result.success()` semantics for content-level skips — those are
   recorded, not retried; distinguish the two classes).
3. A connectivity-regained one-shot flush: enqueue a one-shot expedited
   work request when connectivity regained — OR document why the 15-min
   cadence makes it redundant; either outcome fine, report which.
4. Device E2E: **flagged to the operator** — code + unit tests only in
   this slice; on-device verification (airplane-mode → reconnect →
   catch-up latency) needs the operator's phone.

**Read first:** 00-synthesis.md row OF-39; the two workers; existing
WorkManager setup (Application class / enqueue sites).

**Gates:** gradle unit tests green (`./gradlew testDebugUnitTest` or the
repo's runner); build assembles. Push branch. **No deletions outside the
worktree.** No device/adb interaction (operator's phone is theirs —
flagged, not touched). Shell discipline: build may be heavy; keep
parallelism modest.

**Report:** commit hash, files, test counts, whether the one-shot flush
was implemented or documented-redundant, and what the device E2E needs
from the operator.