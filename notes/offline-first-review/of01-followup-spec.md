# OF-01 follow-up — user-service study + open-questions unpack (spec, pinned)

**Mission:** ONE file —
`notes/offline-first-review/of01-followup-study-and-open-questions.md` —
answering the operator's two requests under the RULED OF-01 (structural
split, option 1; see `rulings-of-record.md` R1, commit `a4b266b`):

1. **User-service compatibility study** — "is this setup friendly with
   other network services when installed as a user service?"
2. **Open-questions unpack** — the five questions in
   `of01-bind-mechanisms-brief.md` §6, re-presented implications-first
   (operator: "too dense and context-dependent for me to comprehend").

**Read first:** `rulings-of-record.md` R1 · `of01-bind-mechanisms-brief.md`
(§2.5, §3, §5, §6) · `of01-bind-decision.html` §0 framing (not required
for content) · `notes/offline-first-stance.md` · sysinfo
`SECURITY-INVENTORY.md` + `systemd/user/` + `systemd/user/README.md`.

## Part 1 — the study (facts before judgment)

Survey the LIVE host read-only (`ss -tlnp`, `systemctl --user list-units
--type=service --type=socket`, `systemctl list-units --type=service`,
`sysctl` no; config files only) and produce:

- **Listening-surface inventory** (table): every listening port → owning
  unit, system vs user service, bind pattern (loopback / LAN IP /
  wildcard), role. Cite unit files or socket rows as evidence.
- **Precedent check**: does anything on this box already bind a wildcard
  address from a USER service? (If yes, it's the precedent; if no, say
  so and what the nearest analogue is.)
- **The proposed unit analyzed**: `memogarden-proxy.service` (user,
  wildcard `0.0.0.0` bind, unprivileged high port(s), forwarding to
  127.0.0.1:7400 and possibly 127.0.0.1:8600). For each: port-collision
  check against the inventory; privilege requirements (high ports need
  none — contrast the Caddy :80 recipe which needs root/system); firewall
  ownership (a user unit CANNOT manage nftables/iptables — identify what
  firewall the box actually runs today and who owns that rule); exposure
  posture (wildcard binds on every network incl. hotspots → the firewall
  rule is the ONLY gate; state this plainly); restart/crash blast radius
  (proxy dies → LAN origin lost, core untouched); SSE pass-through
  (Caddy proven SSE-safe — sysinfo agent-observation; raw TCP proxy also
  fine). Verdict: friendly or not, with the 2–3 conditions that make it
  friendly.
- **Interaction with each neighbour** (the services found): does the new
  proxy change anything for them? (e.g. cloudflared stays loopback-upstream
  — untouched; anything binding :7400-adjacent ports; mDNS/Avahi if
  present).

## Part 2 — open questions unpacked

For EACH of the brief's five §6 questions, same shape, plain language
(implications BEFORE options, per the operator's design-session style):

- **What it's really asking** (one sentence, no jargon).
- **Why it matters** — one concrete scenario the operator has lived
  (travel wifi, hotspot, phone on home LAN with router up/WAN down).
- **Options** (2–4, mutually exclusive, trade-offs each) — informed by
  Part 1's facts.
- **Recommendation** first-labelled, one line why.

The five: (1) is LAN exposure wanted long-term at all (loopback+tunnel
end-state vs LAN surface); (2) where the foreign-LAN gate lives (static
firewall rule keyed to home subnet / bind-watcher window / dispatch
script); (3) OF-22 hostname decision (raw LAN-IP Host on :7400 / mint a
LAN hostname in platform_hostnames / hosts-file per device — client
implications per platform); (4) wildcard exposure ceiling (firewall-only
gate vs + app-layer checks); (5) does split become the pattern for other
LAN-facing services or memogarden-only.

## Constraints

- Read-only analysis + system READ probes (`ss`, `systemctl list`,
  `sysinfo` files). NO service changes, NO network changes, NO writes
  outside the ONE output file. **NO deletions of any kind** (rm, unlink,
  truncate) — nothing gets deleted, period.
- No commits (parent commits). Shell discipline: no kill/pkill chains;
  kill only by explicit pid captured earlier, verified in a separate
  command (you should need no kills).
- Every factual claim about the host cites evidence (command output row /
  unit path). Unverified guesses go in an "Unverified claims" section.

## Verification

1. Inventory table row count matches `ss -tlnp` LISTEN rows (state the
   count).
2. Each Part-2 question has what-it's-asking / why / options /
   recommendation.
3. Report done: ≤10-line summary + the inventory count + any surprises.
