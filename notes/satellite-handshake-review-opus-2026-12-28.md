# External review round 2 — satellite handshake spec v0.2 (Opus, 2026-12-28)

**Status:** verbatim external review of
`plan/satellite_handshake_specification_v0_2.md`, relayed by the operator
2026-12-28 (model: Opus — reviewed the v0.2 draft + reproduced the
published vectors; did not have full MemoGarden context). **Triage
+ v0.3 drafting = the follow-up session's job** (operator directive:
match against MemoGarden requirements/intents, no wholesale acceptance).
Every claim below was a CLAIM at triage time; dispositions live in the
v0.3 change log.

---

Spec reviewed by Opus with the following comments:

The recognition core is sound. The key chain, rebuild-not-split, port-in-proof and the "never re-pin from satellite evidence" rule all hold, and your published signatures reproduce from the seeds. The problems sit around that core: who may call the satellite, what a browser can observe, and how Android treats a background listener.

Settle before coding

1. The A5 deferral rests on a gap. Enrollment controls who can become a satellite, not who can call one.

Loopback is open to anything on the phone holding the ordinary INTERNET permission, and native apps can forge Origin. Any of them could read the cache or write to the outbox. cpomagazine
Those writes then drain to Core under the satellite's API key. Soil is append-only, so you would permanently record the wrong actor, which breaks your auditability commitment.
You don't need the IdP to fix this. Core can sign a per-app capability (participant, scopes, ext) when the app acquires its pin, and the satellite verifies it offline against the instance key.
Sent as an Authorization header, it also satisfies your preflight-forcing write rule.

2. The registration payload omits the TLS key. §4 sends only the Ed25519 pubkey, yet approval mints a P-256 leaf. Send a CSR, and put the TLS key's SPKI hash in the mint string so the identity key vouches for it. Core should set the SANs itself and ignore any requested in the CSR.

3. A browser can't implement the failure taxonomy. Connection refused, TLS failure, missing CORS headers and LNA denial all surface from fetch() as the same opaque error.

§5's "MUST NOT conflate" is therefore untestable, and a port squatter looks like absence.
Collapse these into one "unreachable" state. Use the permissions query to separate LNA denial, and keep distinct outcomes only once an HTTP response arrives.

4. The satellite's process lifecycle is unspecified.

Without a foreground service, you have about ten seconds after the app becomes cached before the freezer stops it. source.android.com
I approximated this on Linux with a suspended listener: connect() succeeded, then the read hung. Your taxonomy has no hang case, so add a normative client timeout.
Avoid the dataSync service type, which has a six-hour daily budget. specialUse looks like the better fit. developer.android.com

5. ext doesn't deliver forward compatibility.

Step 1 requires ext = {}, so any future field fails every v1 verifier. I confirmed this with a correctly signed one.
"Canonical ext JSON" is never defined, and the mint string has no ext_hash despite §3 saying every signed string does.
Carry ext as an exact string and hash those bytes. Ignore unknown keys unless they are marked critical.

6. Native apps are in your scope but not in the spec. They send no Origin by default, and §10 doesn't say what happens when it is absent. They will also fail TLS, because apps built for API 24+ ignore user-installed CAs unless they opt in. Add a native client profile or exclude them explicitly. android-developers.googleblog.com

Claims that don't hold as written
"404, indistinguishable from absence" (§6). By then the satellite has completed TLS and shown its leaf, a stable identifier available to any caller. Keep the certificate subject and issuer opaque, and claim only "indistinguishable from an unknown path".
Gate order. If the nonce is checked first, a bad nonce returns 400 without a key_id, which reveals the satellite. Specify Host → Origin → key_id → nonce.
"Recognition survives indefinite offline" (§4). The TLS leaf still hard-expires, and a wrong device clock also breaks it. RFC-001 v4 also defaults API keys to 30-day expiry. Unless RFC-018 changed that, a long-offline satellite is recognized but can't drain.
"The same certificate holder keeps answering" (§7). The browser accepts any leaf from your CA with that SAN. Make it CA policy that only satellites get 127.0.0.1.
"Real revocation = refusing the drain" (§4). PWAs would keep writing into a retired satellite's outbox, and those writes never reach Core. Expose drain state and last successful drain to clients.
Changed key = ALARM (§6). A reinstall creates a new key, so routine use triggers it. If the new key passes steps 1–5, show a notice instead.
Strict Ed25519 (§6). Python's cryptography 50.0.1 and Node 22's WebCrypto both accepted a small-order key with a forged signature. Chromium's WebCrypto wrapper shows no explicit check either, though I didn't test Chrome. The severity is low: have Core reject such keys at mint, and drop the PWA requirement. chromium.googlesource.com
The vectors miss the central attack

I broke a verifier in 15 single-check ways and ran your published document vectors against each. Nine passed the whole suite, even when I compared step numbers.

The serious one verifies the attestation against the document's own instance_pubkey instead of the pinned key. It accepts a rogue instance outright, which is exactly the MITM this spec exists to stop. Add these vectors:

anchor mismatch with a fully self-consistent rogue document (step 2)
validly attested but wrong instance_id (step 4)
wrong proto and wrong role
malformed timestamp and malformed port
non-empty ext
Smaller clarifications
Storage: say IndexedDB, not "local storage". Service workers can't read localStorage, so a background drain couldn't reach the pin.
Responses: 400 and 404 need CORS headers, or the PWA can't read them. Specify OPTIONS handling and Vary: Origin.
Fetch options: pin credentials: "omit", redirect: "error" and cache: "no-store". Cookies on 127.0.0.1 are shared across ports.
Ports: state the range 1–65535, whether the satellite may fall back within 7401–7409, and where the fragment port ranks. Dev and prod satellites on one phone will collide.
"Session start": define it for service workers, which restart constantly.
CSP: the PWA's connect-src must allow https://127.0.0.1:*.
CA scope: a user-installed CA can vouch for any site, so name-constrain it. Check that Chrome on Android enforces the constraint.
LNA: §10's "currently unenforced" looks stale. Chrome's guidance now puts LAN→loopback behind the loopback-network prompt. developer.chrome.com
Platform risks
Android 17 loopback: Vivo's developer notes from the beta period said both apps must declare USE_LOOPBACK_INTERFACE. Google's current page blocks only cross-profile traffic. I couldn't establish which applies when targeting SDK 37, so test it before raising the target. developer.vivo.com developer.android.com
Android 17 LAN: once you target SDK 37, draining to a LAN Core needs a runtime permission. developer.android.com
Sideloading in Singapore: developer verification began on 30 September, so far covering installs from participating stores, with a free tier for teachers and hobbyists capped at 20 devices. ADB installs remain available. developer.android.com support.google.com

Before ratifying, I'd run a one-day test on a real phone. It should cover Chrome accepting the user-CA leaf on 127.0.0.1, keystore-backed TLS, a service-worker fetch after the grant, and frozen versus killed behaviour. Those four decide whether the A2 ruling survives.

Do you want me to draft v0.3 as a full document, with these changes and the missing vectors generated from your published seeds?
