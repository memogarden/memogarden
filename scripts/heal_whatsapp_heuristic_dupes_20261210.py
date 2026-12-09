#!/usr/bin/env python3
"""One-time heal: collapse live WhatsApp Message facts that share a
heuristic dedup key (2026-12-10).

Root cause (fixed in the same change that motivates this heal):
soil.list_items orders ``realized_at DESC`` and RETURNS superseded
facts, and importer._existing_index was an unguarded last-wins build —
an older (often already-superseded) twin sharing a
``(chat, sender, ts, body-prefix)`` key with a different content hash
overwrote the live newest hash, so every subsequent drain took the
supersede path again and re-inserted the same message. Grew ~1
duplicate/hour while the scan half was down (single never-acked staging
file re-drained each hourly sync); 32 same-key groups / 60 excess live
facts at heal time.

Target state: exactly ONE live fact per heuristic key — the newest
realized_at (history preserved, nothing deleted; every older twin gets
superseded_by the keeper via the sanctioned Soil.mark_superseded).

Usage:
  MEMOGARDEN_DATA_DIR=~/.local/share/memogarden \
    ~/memogarden/memogarden-api/.venv/bin/python \
    scripts/heal_whatsapp_heuristic_dupes_20261210.py [--execute]
"""

import sys

from system.soil import get_soil
from utils import isodatetime


def main():
    execute = "--execute" in sys.argv
    print(f"mode={'EXECUTE' if execute else 'DRY-RUN'}")

    with get_soil() as soil:
        groups: dict[tuple, list] = {}
        for fact in soil.list_items("Message", limit=100000):
            if getattr(fact, "superseded_by", None):
                continue
            meta = getattr(fact, "metadata", None) or {}
            if not isinstance(meta, dict) or meta.get("source") != "whatsapp":
                continue
            key = tuple(meta.get("heuristic_key") or [])
            if key:
                groups.setdefault(key, []).append(fact)

        dupes = {k: v for k, v in groups.items() if len(v) > 1}
        excess = sum(len(v) - 1 for v in dupes.values())
        print(f"live whatsapp Message facts grouped: {sum(len(v) for v in groups.values())}"
              f" | same-key groups: {len(dupes)} | excess live: {excess}")

        if not dupes:
            print("nothing to heal")
            return

        now = isodatetime.now()
        superseded = 0
        for key, facts in sorted(dupes.items()):
            keeper = max(facts, key=lambda f: ((getattr(f, "realized_at", "") or ""),
                                               getattr(f, "uuid", "")))
            print(f"\nkey: chat={key[0][:48]!r} sender={key[1][:24]!r} ts={key[2]}")
            print(f"  keeper: {keeper.uuid} (realized {keeper.realized_at})")
            for f in facts:
                if f.uuid == keeper.uuid:
                    continue
                print(f"  supersede: {f.uuid} (realized {f.realized_at})")
                if execute:
                    soil.mark_superseded(f.uuid, keeper.uuid, now)
                    superseded += 1
        print(f"\n{'superseded' if execute else 'would supersede'}: {superseded}")


if __name__ == "__main__":
    main()
