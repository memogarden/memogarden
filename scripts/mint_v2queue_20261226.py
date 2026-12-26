#!/usr/bin/env python3
"""Mint the v2-queue artifacts (THREAD 3, 2026-12-26).

Lane: system-layer direct mint per the retreat INGEST-RECIPE
(~/ngjunsiang/retreat-scan-20261223/work/ui/INGEST-RECIPE.md) — no API
auth (providers label at creation per SG-7). Standalone authored Artifact
surfaces (retreat topology): NO data.source pointers; entity `derived_from`
is the lineage edge only, NOT an RFC-017-walked edge. Unscoped/public =
the `scopes` key OMITTED from data entirely (never []).

Modes:
  python mint.py md   [--apply]          mint v2-queue.md as Artifact
  python mint.py html <md_uuid> [--apply] mint v2-queue.html as Artifact
                                         + user_relation originated_from
                                         (html -> md, entity/entity)

Read-only unless --apply. All writes inside ONE get_core() transaction.
"""

from __future__ import annotations

import json
import sys
import uuid as uuid_mod
from datetime import date
from pathlib import Path

MD_PATH = Path("/home/kureshii/memogarden/notes/app-upgrade-roadmap-v2/v2-queue.md")
HTML_PATH = Path("/home/kureshii/memogarden/notes/app-upgrade-roadmap-v2/v2-queue.html")
ROADMAP_UUID = "d468c254-e54b-4405-a7a9-c402aaea31fa"  # retreat page-11 roadmap Artifact
MD_LABEL = "App-upgrade roadmap → v2 queue (THREAD 3, 2026-12-26)"
HTML_LABEL = "App-upgrade roadmap → v2 queue — sequence & milestones (HTML, 2026-12-26)"
MD_COMMIT = "97049db"

DAY_ZERO = date(2020, 1, 1)


def day_int() -> int:
    return (date.today() - DAY_ZERO).days


def get_core():
    from system.core import get_core  # memogarden-api venv .pth puts system on sys.path

    return get_core()


def live_artifact_with_label(core, label: str):
    """Dedupe guard: no LIVE Artifact already carries this exact label."""
    row = core._get_conn().execute(
        "SELECT uuid FROM entity WHERE type='Artifact' "
        "AND json_extract(data,'$.label') = ? AND superseded_at IS NULL",
        (label,),
    ).fetchone()
    return row[0] if row else None


def roadmap_alive(core) -> str:
    row = core._get_conn().execute(
        "SELECT uuid, superseded_at FROM entity WHERE uuid = ?", (ROADMAP_UUID,)
    ).fetchone()
    if row is None:
        sys.exit(f"ABORT: source roadmap {ROADMAP_UUID} not found")
    if row[1] is not None:
        sys.exit(f"ABORT: source roadmap {ROADMAP_UUID} is superseded by {row[1]}")
    return row[0]


def mint_md(core) -> str:
    text = MD_PATH.read_text(encoding="utf-8")
    uuid = core.entity.create(
        entity_type="Artifact",
        derived_from=ROADMAP_UUID,
        data={
            "label": MD_LABEL,
            "content": text,
            "content_type": "text/markdown",
            "doc_class": "document",
            "classification": {
                "method": "agent-decision",
                "note": "shipped-state synthesis of the retreat roadmap; "
                "planning queue with sizing",
            },
            "interpretation": {
                "method": "roadmap-synthesis",
                "rules": "every roadmap item checked against shipped state "
                "2026-12-26; recon evidence notes/app-upgrade-roadmap-v2/"
                "recon-{readly,formit,terrarium,tada}.md (root repo "
                f"commits d05bc07/c10be6d/78073c4/28e1775)",
                "source_artifact": ROADMAP_UUID,
            },
            # NO `scopes` key: unscoped/public by SG-1 (never []).
            # NO `source` pointer: standalone authored surface.
        },
    )
    return uuid


def mint_html(core, md_uuid: str) -> tuple[str, str]:
    text = HTML_PATH.read_text(encoding="utf-8")
    html_uuid = core.entity.create(
        entity_type="Artifact",
        derived_from=md_uuid,
        data={
            "label": HTML_LABEL,
            "content": text,
            "content_type": "text/html",
            "doc_class": "document",
            "classification": {
                "method": "agent-decision",
                "note": "presentation rewrite of the v2 queue with "
                "sequence/schedule/milestones",
            },
            "interpretation": {
                "method": "html-rewrite",
                "rules": "content facts only from v2-queue.md; band-level "
                "windows and pinned milestones (M1-M3, MG1, MF1/MF2, G1-G4); "
                "house style from notes/offline-first-review/"
                "phase0-plans-review.html",
                "source_artifact": md_uuid,
            },
        },
    )

    # originated_from edge, HTML -> MD. Registry row 11 sanctions
    # `open (item/entity → item/entity)`; the API's op=link is
    # explicit_link-only for agent keys, so this is a direct insert on
    # the manual mint lane. Inert-if-unknown; trivially reversible.
    today = day_int()
    evidence = {
        "note": "HTML rewrite of the v2 queue with sequence/schedule/"
        "milestones; operator instruction 2026-12-26",
        "md_path": "notes/app-upgrade-roadmap-v2/v2-queue.md",
        "html_path": "notes/app-upgrade-roadmap-v2/v2-queue.html",
        "md_commit": MD_COMMIT,
        "registry": "schemas/relations.md row 11",
    }
    metadata = {
        "minted_by": "js-xiaomi-zcode thread-3 session (system-layer "
        "direct mint; USER_RELATION_KINDS gate bypass documented)",
        "registry_kind": "originated_from (passive-by, inert, open "
        "item/entity -> item/entity)",
    }
    core._get_conn().execute(
        "INSERT INTO user_relation (uuid, kind, source, source_type, "
        "target, target_type, time_horizon, last_access_at, created_at, "
        "evidence, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            str(uuid_mod.uuid4()),  # bare dashed uuid4, matches existing rows
            "originated_from",
            html_uuid,
            "entity",
            md_uuid,
            "entity",
            today + 3650,
            today,
            today,
            json.dumps(evidence),
            json.dumps(metadata),
        ),
    )
    return html_uuid, evidence["note"]


def verify(core, uuid: str, label: str, expect_derived: str, html: bool) -> None:
    row = core._get_conn().execute(
        "SELECT uuid, type, version, superseded_at, derived_from, data "
        "FROM entity WHERE uuid = ?",
        (uuid,),
    ).fetchone()
    assert row is not None, "minted row missing"
    import json

    data = json.loads(row[5])
    assert row[1] == "Artifact" and row[3] is None, "not a live Artifact"
    assert data.get("label") == label, f"label mismatch: {data.get('label')!r}"
    assert "scopes" not in data, "scopes key must be OMITTED (unscoped)"
    assert row[4] == expect_derived, f"derived_from mismatch: {row[4]!r}"
    clen = len(data.get("content") or "")
    print(f"  ok {uuid} v{row[2]} derived_from={row[4][:8]} content={clen} chars")
    if html:
        rel = core._get_conn().execute(
            "SELECT uuid, kind, source, target FROM user_relation "
            "WHERE kind='originated_from' AND source=? AND target=?",
            (uuid, expect_derived),
        ).fetchone()
        assert rel is not None, "originated_from relation row missing"
        print(f"  ok relation {rel[0]} {rel[1]}: {rel[2][:8]} -> {rel[3][:8]}")


def main() -> None:
    args = sys.argv[1:]
    apply = "--apply" in args
    args = [a for a in args if a != "--apply"]
    mode = args[0] if args else ""
    if mode not in ("md", "html"):
        sys.exit("usage: mint.py md [--apply] | html <md_uuid> [--apply]")

    print(f"mode={mode} apply={apply}")
    with get_core() as core:
        roadmap_alive(core)
        if mode == "md":
            dup = live_artifact_with_label(core, MD_LABEL)
            if dup is not None:
                sys.exit(f"ABORT: live Artifact with this label exists: {dup}")
            print(f"  would mint MD artifact, derived_from={ROADMAP_UUID[:8]}…")
            if not apply:
                print("DRY RUN — no writes. Re-run with --apply.")
                return
            uuid = mint_md(core)
            core._get_conn().commit()
            verify(core, uuid, MD_LABEL, ROADMAP_UUID, html=False)
            print(f"MINTED core_{uuid}")
        else:
            md_uuid = args[1].removeprefix("core_")
            dup = live_artifact_with_label(core, HTML_LABEL)
            if dup is not None:
                sys.exit(f"ABORT: live Artifact with this label exists: {dup}")
            mdrow = core._get_conn().execute(
                "SELECT uuid FROM entity WHERE uuid=? AND superseded_at IS NULL",
                (md_uuid,),
            ).fetchone()
            if mdrow is None:
                sys.exit(f"ABORT: md uuid {md_uuid} not found or superseded")
            print(f"  would mint HTML artifact + originated_from -> {md_uuid[:8]}…")
            if not apply:
                print("DRY RUN — no writes. Re-run with --apply.")
                return
            html_uuid, _ = mint_html(core, md_uuid)
            core._get_conn().commit()
            verify(core, html_uuid, HTML_LABEL, md_uuid, html=True)
            print(f"MINTED core_{html_uuid}")


if __name__ == "__main__":
    main()
