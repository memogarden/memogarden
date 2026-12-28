# External review — satellite handshake spec (Fable, 2026-12-28)

**Status:** verbatim external review, relayed by the operator 2026-12-28
(model: Fable; the operator's frontier-model pass requested when the spec
was minted). **Assessment + redesign are the FOLLOW-UP SESSION's job**
(handoff issued 2026-12-28 — session token budget). Under review:
`plan/satellite_handshake_specification_v0_1.md` (commit `0217077`,
branch `agent/offline-first-phase2/design-threads`). Nothing below has
been triaged yet — the reviewer's claims, including its platform-fact
assertions (§B), are CLAIMS to verify. **UPDATE (2026-12-28, later):**
triaged + redesigned — every finding dispositioned in
`plan/satellite_handshake_specification_v0_2.md` §"Change log from
v0.1" (A/B/C/D rows); §B's platform-fact claims were verified against
primary sources the same day (two reports in
`notes/offline-first-review/phase2/` — LNA/KeyStore; the reviewer's
API-33 KeyStore recollection was WRONG, framework support is API 35+);
§11's vector verification was independently reproduced.

---

Verdict: the trust chain (pin → core-signed attestation → proof of
possession) is sound and the right shape; rejecting TOFU is correct. But
the handshake does not deliver its stated goal: it authenticates an
endpoint and then leaves the data path unbound, so the MITM it exists to
prevent remains available to the adversary the spec says it defeats.

I verified §11: key_id and both signatures check out against the stated
strings and public keys.

## A. Structural (these change the design)

Fix the threat-model contradiction in §7/§8. §8 claims defence against
"a hostile app binding the port"; §7 dismisses relay as "device
compromise, out of model". These are the same adversary. Any installed
Android app with INTERNET permission can bind a loopback port and
connect to the real satellite, with no root or sandbox escape. If the
satellite is ever on a port other than the one the PWA tries (and §5's
persisted-port and handoff rules imply it can be), the impostor relays
the handshake and owns the data path.

Bind the data channel to the handshake. Rationale: after recognition,
personal data flows over a channel the handshake says nothing about.
Options, in order of preference:

1. Session key, per-message AEAD or MAC. Add an ephemeral X25519
   exchange to the handshake, with the satellite's signature covering
   both ephemerals (SIGMA or Noise-style), then protect every request
   and response at the application layer. A relay becomes a blind pipe.
2. HPKE per request (RFC 9180, OHTTP-style). The attestation covers a
   KEM key and each request is sealed to it. This removes the separate
   handshake and the notion of "connection" entirely.
3. Real TLS on loopback. The core's internal CA issues the satellite a
   certificate with IP SAN 127.0.0.1. The browser enforces the channel
   and no custom crypto is needed, but it only works where the device
   trusts the internal CA, so tunnel-only devices are excluded.
4. Cheap partial fix, worth doing regardless: put the listening port in
   the proof string. The satellite signs the port taken from its own
   listening socket (never from the Host header), and the PWA checks it
   equals the port it dialled. The kernel gives one UID exclusive
   ownership of (127.0.0.1, port), so a relay on port A fronting a
   satellite on port B fails. This closes the live relay but not the
   time-of-check gap in item 4.

Define "connection", or delete the claim. §6 says every connection
begins with a fresh handshake, but fetch() gives the PWA no control over
TCP connections. Android kills background processes routinely; when the
satellite dies, a squatter can take the port between handshake and next
request. Outbox deltas then go to the impostor and reads are poisoned,
with no verification failure. Only per-message authentication (item 2)
closes this.

Authenticate the client; the CORS allowlist is not access control.
Native apps forge Origin and Host freely. As drafted, any installed app
can read the personal store from loopback and write into the outbox.
"Authorization is a non-goal" is fine for this spec, but §8's privacy
claim that the allowlist "limits which pages can even ask" misleads a
reviewer. Recommended: at pin time, the core also attests a
non-extractable WebCrypto key held by the PWA origin, making the
handshake mutual and still offline. At minimum, reserve the slot in the
v1 transcript so adding it does not force v2.

Gate who may mint a role=satellite attestation. As written, any holder
of an RFC-018 API key on a pin-grade lane can present a pubkey. If
third-party enrolled apps exist, any of them can become a recognized
satellite. Require an operator-consented scope, which argues for the
enrollment-amendment answer to §12.6. Also require proof of possession
at mint (CSR-style self-signature) and record an attestation ID and
device label core-side for audit.

Drop hard expiry for same-device recognition. I'm confident on this
one. Prover and verifier sit on the same device, so expiry bounds
nothing an attacker with that device doesn't already have, and an
extracted key is only useful via an impostor on the victim's device,
which is already out of model. The check also runs against a
user-settable clock with no not-before. Against that near-zero benefit,
it removes availability in the long-offline case the platform exists
for. Make expiry a re-attestation hygiene hint with a degraded indicator
at most. Real revocation is the core refusing that device's outbox
drain, which API-key revocation already provides.

## B. Platform facts to re-verify (the spec is stale here)

Replace the PNA guidance in §10 with Local Network Access. Chrome put
PNA on hold and Local Network Access replaces that effort, with the
permission prompt launching in Chrome 142. Loopback is in scope both
from public sites and from intranet origins, so tunnel and LAN origins
are both affected. Chrome's guidance now says not to rely on the PNA
preflight headers. Consequences to design for:

- The user sees a permission prompt before the first handshake, and
  denial is a new failure state for §6's inventory.
- Per the same guidance, permission state can be queried up front for
  loopback-network rather than probing blind.
- The 300B model should check whether service-worker fetches to loopback
  can trigger the prompt. If not, a background outbox drain through the
  satellite fails unless permission was granted from a document.

Re-check the AndroidKeyStore claims in §3. From my recollection, not
verified here: Ed25519 and X25519 in AndroidKeyStore need API 33+,
StrongBox supports only P-256, and Curve25519 hardware backing varies by
device. If so, "StrongBox/TEE where available" overstates. Either state
a minSdk and drop the StrongBox claim, or allow P-256 for the satellite
key with an explicit algorithm field in the attestation.

Hardware key attestation is not Play Integrity. §4 dismisses app-binary
integrity as Play-dependent. AndroidKeyStore key attestation works on
sideloaded apps and lets the core verify at mint that the key is
hardware-backed and belongs to a package with a given signing
certificate. Optional, but record it as a considered option.

## C. Protocol hygiene

Resolve the nonce contradiction; preferably delete nonce-less mode. The
wire rules say a missing nonce returns 400; the next section says it
returns 200 without proof. The mode has no consumer, since recognition
always needs a proof, and it hands a stable identifier to any caller.

Reduce the fingerprinting surface. instance_id plus pubkeys returned to
unauthenticated callers is a durable cross-app tracking identifier.
Cheap gate: the request must carry the instance key ID, and the
satellite returns 404 on mismatch, so only callers already enrolled with
this instance can elicit the document.

Sign a transcript, not just the nonce. The proof should cover nonce,
instance_id, port, a hash of the attestation, and the ephemeral keys
from item 2. State that the app key signs only this domain-separated
string, since the endpoint is a signing oracle for attacker-chosen
nonces. Bound nonce length and reject uppercase hex rather than
normalising.

Remove requirements a PWA cannot implement. JSON.parse silently takes
the last duplicate key, so "duplicate keys fail verification" needs a
custom parser. Drop it: rebuilding canonical strings from parsed values
makes duplicates harmless as long as the same values are verified and
used. atob is lenient, so define strict base64 as "decode, re-encode,
compare".

Pin field grammars before rebuilding canonical strings. Lowercase
canonical UUID, the exact YYYY-MM-DDTHH:MM:SSZ form, and 44-character
base64. Otherwise the signed string and the parsed instant can diverge
between lenient parsers.

Make signed content extensible. "Unknown fields are ignored" means every
future field is unsigned. Per-app scoping, attestation ID, or an
algorithm field each force a v2 string. Either add a signed extensions
hash now or accept that explicitly.

Specify Ed25519 verification strictness. Canonical S, rejection of
small-order keys, and which rule set (RFC 8032 strict or ZIP-215), since
WebCrypto and Android libraries differ at the edges.

Make the Host check and server-side Origin rejection normative. CORS
only withholds responses; simple requests still execute. Writes on the
data API need a non-simple content type or custom header as well as
Origin rejection on the server.

Never let satellite-side evidence prompt a re-pin. §6's rotation
interplay surfaces anchor mismatch as "a pin event". Any loopback
listener can present a different instance_pubkey and trigger that UI,
which is a phishing lever. Mismatch should surface only as "satellite
unrecognized"; re-pinning starts only from the verified core lane. Open
question for the design pass: a rotation certificate (old key signs new)
carried by the satellite would let offline PWAs follow a rotation.

Give failures a taxonomy. Distinguish closed port, not a satellite (some
other dev server on 7401), wrong instance, lapsed attestation, and bad
signature under the right instance. Only the last, and a changed key at
a known port, merit a user alarm.

Tighten discovery. §5 is silent when the persisted port is closed rather
than failing verification. Pass the handoff port in the URL fragment,
not the query, so it never reaches a server, history sync, or Referer.
Have the satellite surface EADDRINUSE in the app UI, since it is the
only party that can tell a squatter from absence.

Note that pins are per origin. Tunnel and LAN names are different
origins with separate storage, so each needs its own pin acquisition and
has its own IndexedDB. Browser storage is also evictable; request
persistent storage.

## D. Vectors and editorial

Publish the throwaway seeds. Ed25519 is deterministic, so with seeds the
signing side is reproducible; without them "implementations must
reproduce them exactly" holds only for verification.

Add negative vectors. Wrong nonce, tampered field, wrong instance key,
missing proof, lenient base64, and uppercase nonce.

Replace the live dev instance_id with a synthetic one. This document is
going to external review.

Fix the dangling reference in §6. "The Cache-Control: no-store above"
refers to nothing; state the header requirement explicitly.

Sensible as drafted: the key chain, rebuild-not-split canonicalisation,
never trusting proof.nonce, versioned domain-separation prefixes
(sufficient agility; don't add negotiation), treating key_id as
decorative, and "absence is never a dead end".
