#!/usr/bin/env python3
"""One-off backfill: retire the v1 parse-noise whatsapp Message facts
(inaugural drain, 2026-12-01 — see observations/
2026-12-01-inaugural-observations-and-bugfixes.md).

Affected population: source=whatsapp facts with canonical_at <
2026-12-01T02:31:48Z (pre-F1–F4 drain). Classification:

- empty body (parse noise)                                → retire
- cross-chat duplicates: same (sender, ts, body-prefix) in
  >1 chat — chat-list previews misattributed; keep the first
  copy (provisional attribution), retire the extras       → retire
- "Edited<time>…" artifact bodies (F4 now cleans these
  upstream)                                                → retire

Retirement is model-conformant: ONE retraction Message fact documents
the pass; every junk fact is marked superseded_by it via the sanctioned
Soil.mark_superseded (immutable memory preserved; views collapse).

DRY-RUN by default. --execute performs the writes.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import datetime, timezone

from system.soil import get_soil
from system.soil.fact import Fact, generate_soil_uuid, current_day

CUTOFF = "2026-12-01T02:31:48"  # affected = canonical_at before this (UTC)
EDITED_PREFIX = "Edited"


def affected(fact: Fact) -> bool:
    meta = fact.metadata or {}
    return meta.get("source") == "whatsapp" and (fact.canonical_at or "") < CUTOFF


def classify(facts: list[Fact]) -> tuple[list[Fact], list[Fact], dict]:
    """Return (junk, keepers, dupe_groups)."""
    empties = [f for f in facts if not ((f.data or {}).get("body") or "").strip()]
    edited = [
        f for f in facts
        if ((f.data or {}).get("body") or "").startswith(EDITED_PREFIX)
    ]
    nonempty = [f for f in facts if f not in empties and f not in edited]

    groups: dict[tuple, list[Fact]] = defaultdict(list)
    for f in nonempty:
        d = f.data or {}
        key = (d.get("sender"), d.get("sent_at"), (d.get("body") or "")[:60])
        groups[key].append(f)
    dupes = [f for members in groups.values() if len(members) > 1 for f in members[1:]]

    dupe_uuids = {f.uuid for f in dupes}
    keepers = [f for f in nonempty if f.uuid not in dupe_uuids]
    junk = []
    seen: set[str] = set()
    for f in empties + edited + dupes:
        if f.uuid not in seen:
            seen.add(f.uuid)
            junk.append(f)
    return junk, keepers, {k: len(v) for k, v in groups.items() if len(v) > 1}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--execute", action="store_true", help="perform the writes")
    args = ap.parse_args()

    soil = get_soil()
    with soil:
        all_items = soil.list_items("Message", limit=100000)
        facts = [f for f in all_items if affected(f)]
        junk, keepers, dupe_groups = classify(facts)

        print(f"affected whatsapp facts (canonical_at < {CUTOFF}): {len(facts)}")
        print(f"  junk: {len(junk)} (empty: {len([f for f in junk if not ((f.data or {}).get('body') or '').strip()])}, "
              f"edited-artifact: {len([f for f in junk if ((f.data or {}).get('body') or '').startswith(EDITED_PREFIX)])}, "
              f"dupe-extras: {len(junk) - len([f for f in junk if not ((f.data or {}).get('body') or '').strip()] and [f for f in junk if ((f.data or {}).get('body') or '').startswith(EDITED_PREFIX)])})")
        print(f"  keepers: {len(keepers)}")
        print(f"  duplicate groups: {dupe_groups}")
        for f in junk[:10]:
            print(f"    RETIRE {f.uuid[:20]} | {(f.data or {}).get('channel','')[:20]} | {(f.data or {}).get('body','')[:36]!r}")
        if len(junk) > 10:
            print(f"    … and {len(junk) - 10} more")

        if not args.execute:
            print("\nDRY RUN — pass --execute to perform the writes.")
            return 0

        now = datetime.now(timezone.utc).isoformat()
        retraction = Fact(
            uuid=generate_soil_uuid(),
            _type="Message",
            realized_at=now,
            canonical_at=now,
            data={
                "sender": "whatsapp-importer",
                "channel": "backfill",
                "message_type": "system",
                "body": (
                    f"[backfill {now}] retired {len(junk)} v1 parse-noise facts "
                    "(empty bodies / chat-list preview duplicates / Edited "
                    "artifacts) — superseded by the F1–F5 corrected ingestion "
                    "(observations/2026-12-01-inaugural-observations-and-bugfixes.md)"
                ),
                "content_type": "text/plain",
                "edited": False,
            },
            metadata={
                "source": "whatsapp",
                "provider": "whatsapp-importer",
                "lane": "web",
                "kind": "system",
                "backfill": "inaugural-2026-12-01",
            },
        )
        retraction.compute_hash()
        soil.create_fact(retraction)
        print(f"retraction fact: {retraction.uuid}")

        retired = 0
        for f in junk:
            if soil.mark_superseded(f.uuid, retraction.uuid, now):
                retired += 1
        print(f"retired {retired}/{len(junk)} junk facts → {retraction.uuid}")
        return 0 if retired == len(junk) else 1


if __name__ == "__main__":
    sys.exit(main())
