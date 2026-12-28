# Phase-0 spike results — satellite handshake (phone feasibility)

**Status:** results of executing `protocol.md` on the real device, 2026-12-28
(realme X11 5G, Android 15/API 35, device `EMMRVOWWWCBABYJV`). One section
per test, committed as each test completes (protocol §10). Session-local
pins recorded here per protocol: the `:spike` applicationId is
`me.memogarden.spike` (from the app subagent's report, `e89bde2`); the
(c) public origin is `https://memogarden-sat-spike.ngjunsiang.workers.dev`
(temporary Cloudflare Worker, operator-approved 12-28, deleted after the
spike).

## Test (a) — Chrome accepts the user-CA leaf on https://127.0.0.1

**Verdict: PASS.**

- **Negative control** (before any CA installed): Chrome (pinned
  `com.android.chrome`) on `https://127.0.0.1:7401/spike/fg-probe` →
  full "Your connection is not private" interstitial.
  Evidence: `shots/a1-negative-interstitial.png`. NOT clicked through
  (protocol §2 7401 rule).
- **CA install**: `memospike-ca.pem` pushed to `/sdcard/Download/`,
  installed via Settings → Security and privacy → More security and
  privacy → Credential storage → Install certificates from storage →
  CA certificate → "Install anyway" → biometric gate (operator) →
  SAF picker (folders-only listing — the picker-search gotcha applied;
  search found the file) → toast **"CA certificate installed"**.
- **Positive**: reload → probe JSON rendered with NO interstitial —
  `{"ok": true, "endpoint": "/spike/fg-probe", "ts":
  "2026-12-28T14:56:35.158+00:00"}` — and Chrome's current trusted-site
  indicator in the address bar. **No Chrome restart was needed** for
  user-CA pickup. Evidence: `shots/a3-positive-loaded.png`.
- **Host-side sanity**: `curl --cacert kit/out/ca.pem
  https://127.0.0.1:7401/spike/fg-probe` → green (same JSON shape;
  chain valid independent of Chrome).

Interpretation: the A2 channel binding's browser leg holds on this
device — Chrome honors a user-installed CA whose nameConstraints permit
`IP:127.0.0.1` only, for a leaf carrying the IP SAN, on
`https://127.0.0.1:<port>`. (Tested under the REAL CA policy:
constrained CA + opaque subject, which phase-1's 12-27 IP-SAN proof did
not exercise.)
