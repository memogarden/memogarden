#!/usr/bin/env python3
"""One-time heal: collapse the CSS20.pdf duplicate lineage (2026-11-30).

CSS20.pdf was ingested twice (identical sha256, two File facts: soil_96271f69
on 11-26, superseded by soil_7b0c4fad on 11-29). The 10:32 docling heal
invocation's phase-3 selection raced the attachment→file_uuid key migration
(the artifacts only carried the new key from 02:36Z; the invocation started
02:32Z), so BOTH CSS20 files were treated as artifact-less and re-converted
during the idle phase — a second live Document+Artifact per lineage.

Operator ruling: heal CSS20, keep LATEST as live. Target state — exactly
one live chain: File soil_a554e476 (the live third fact, born of the
operator's 13:23 →Public amend) → Document soil_bdd64185 → Artifact
8dfbc14f (both minted 19:08 +08 by the NEW-code tick, inheritance live).
Everything older is superseded (history preserved, nothing deleted):

  Pass 1 (executed): Artifact 54c37474, c5c087e8 → 1d8e7220;
                     Document soil_c5aeedcb → soil_82c18fe3.
  Pass 2 (this):     Artifact 10b4e0bb, 1d8e7220 → 8dfbc14f
                     Document soil_82c18fe3 → soil_bdd64185.

Writes ride the sanctioned system functions (core.entity.supersede re-chains
the entity hash; Soil.mark_superseded is the canonical fact supersede), so
hashes/version bumps/change_log all behave exactly as API-driven writes.

Note: the live Document/Artifact carry Triage (empty-source fallback), NOT
the operator's 13:23 →Public — that action pre-dated the cascade deploy
and hit only the then-live File+Document. Re-asserting →Public on the
healed chain is a separate operator call (exposure-widening).

Usage:
  MEMOGARDEN_DATA_DIR=~/.local/share/memogarden \
    ~/memogarden/memogarden-api/.venv/bin/python \
    scripts/heal_css20_duplicates_20261130.py [--execute]
"""

import sys

from system.core import get_core
from system.soil import get_soil
from utils import isodatetime

LIVE_ARTIFACT = "8dfbc14f-3610-4596-a643-72f58b447a90"
SUPERSEDE_ARTIFACTS = [
    "10b4e0bb-ce8a-4367-938a-0835c9f97e86",   # today 00:46Z
    "1d8e7220-9757-40a1-8d72-4189f33795f6",   # today 10:20Z (pass-1 keeper)
]
SUPERSEDE_DOCUMENT = "soil_82c18fe3-4647-49b9-b9d0-2d82cd05b204"
LIVE_DOCUMENT = "soil_bdd64185-d44c-48c9-8e76-c32f568f17e7"


def main():
    execute = "--execute" in sys.argv
    print(f"mode={'EXECUTE' if execute else 'DRY-RUN'}")

    with get_core() as core:
        for uuid in SUPERSEDE_ARTIFACTS + [LIVE_ARTIFACT]:
            row = core._get_conn().execute(
                "SELECT uuid, superseded_by FROM entity WHERE uuid = ?",
                (uuid,),
            ).fetchone()
            if row is None:
                raise SystemExit(f"artifact missing: {uuid}")

    with get_soil() as soil:
        for uuid in (SUPERSEDE_DOCUMENT, LIVE_DOCUMENT):
            row = soil._get_connection().execute(
                "SELECT superseded_by FROM item WHERE uuid = ?", (uuid,)
            ).fetchone()
            if row is None:
                raise SystemExit(f"document missing: {uuid}")
        if not execute:
            print("would supersede artifacts:",
                  ", ".join(SUPERSEDE_ARTIFACTS), f"→ {LIVE_ARTIFACT}")
            print(f"would mark document {SUPERSEDE_DOCUMENT} superseded by "
                  f"{LIVE_DOCUMENT}")
            return

        with get_core() as core:
            for old in SUPERSEDE_ARTIFACTS:
                core.entity.supersede(old, LIVE_ARTIFACT)
                print(f"superseded artifact {old} → {LIVE_ARTIFACT}")
            core._get_conn().commit()

        superseded_at = isodatetime.now()
        ok = soil.mark_superseded(
            SUPERSEDE_DOCUMENT, LIVE_DOCUMENT, superseded_at)
        soil._get_connection().commit()
        print(f"mark_superseded {SUPERSEDE_DOCUMENT} → {LIVE_DOCUMENT}: {ok}")

    # Post-verify: exactly one live CSS20 artifact + one live Document.
    with get_core() as core:
        n_art = core._get_conn().execute(
            """SELECT count(*) FROM entity
               WHERE type = 'Artifact' AND superseded_by IS NULL
                 AND json_extract(data, '$.source.origin_path') LIKE '%CSS20%'"""
        ).fetchone()[0]
    print(f"post-verify: live CSS20 artifacts = {n_art} (expect 1)")
    with get_soil() as soil:
        n_doc = soil._get_connection().execute(
            """SELECT count(*) FROM item
               WHERE _type = 'Document' AND superseded_by IS NULL
                 AND json_extract(metadata, '$.derived_from') IN (
                     'soil_96271f69-5899-4c0d-93d4-3d2f54d48d3e',
                     'soil_7b0c4fad-e450-4de0-b199-abfeae768b0d',
                     'soil_a554e476-414e-4cd5-ae50-7ca209f1de9b')"""
        ).fetchone()[0]
    print(f"post-verify: live CSS20 documents = {n_doc} (expect 1)")
    if n_art != 1 or n_doc != 1:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
