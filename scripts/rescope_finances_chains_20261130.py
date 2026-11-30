#!/usr/bin/env python3
"""One-time D8-style rescope: Finances-rooted document chains out of Triage.

2026-11-30: the File/Document split's downstream creation stamps
Triage/Untrusted unconditionally (providers/docling-extractor stamps all
three planes at insert), so the 58 ~/Documents chains whose File facts the
operator had already scoped Finances got their Document facts + Artifact
entities dumped into Triage anyway.

This script moves those downstream items to Finances the sanctioned way:

  - Document fact   -> POST /mg ``amend`` (new superseding version; the
    handler merges metadata, so ``{"scopes": [finances]}`` keeps
    ``derived_from``/provider/etc. intact).
  - Artifact entity -> POST /mg ``edit`` (``set`` scopes AND migrate
    ``source.document_uuid`` to the amended uuid, so the derived pointer
    stays live — the D8-correct reference migration; a bare amend would
    stale-ify the artifact's document link).

Discovery is read-only SQL against the live DBs (same criterion as the
2026-11-30 trace); all writes go through the Semantic API with the bound
agent key, so §4.5/D2 scope gates, Action-fact attribution, integrity
hashes and the trigger-fed change_log all apply.

Usage:
  python3 scripts/rescope_finances_chains_20261130.py             # dry-run
  python3 scripts/rescope_finances_chains_20261130.py --execute
  python3 scripts/rescope_finances_chains_20261130.py --execute --expect 12

The first run swept exactly 58 chains (the 2026-11-30 triage dump). The
script is re-runnable: --expect overrides the expected count (e.g. after
the docling heal backlog re-dumps stragglers born under the old stamping
code); without it, any count other than 58 aborts so a drifted corpus is
looked at before writing.
"""

import json
import os
import sqlite3
import sys
import time
import urllib.request

AGENT_ENV = os.path.expanduser(
    "~/.config/memogarden/agents.d/js-xiaomi-zcode.env")
SOIL_DB = os.path.expanduser("~/.local/share/memogarden/soil.db")
CORE_DB = os.path.expanduser("~/.local/share/memogarden/core.db")

FINANCES_LABEL = "Finances"
TRIAGE_LABEL = "Triage / Untrusted"
PACING_S = 0.15  # gentle on the single sync worker between chains

DISCOVERY_SQL = """
SELECT f.uuid            AS file_uuid,
       json_extract(f.metadata, '$.origin_path') AS origin_path,
       d.uuid            AS doc_uuid,
       e.uuid            AS artifact_uuid
FROM item d
JOIN item f ON f.uuid = json_extract(d.metadata, '$.derived_from')
JOIN core.entity e ON json_extract(e.data, '$.source.document_uuid') = d.uuid
WHERE d._type = 'Document' AND d.superseded_by IS NULL
  AND f._type = 'File' AND f.superseded_by IS NULL
  AND json_extract(f.metadata, '$.source') = 'documents_watch'
  AND json_extract(f.metadata, '$.scopes[0]') = :finances
  AND json_extract(d.metadata, '$.scopes[0]') = :triage
  AND json_extract(e.data, '$.scopes[0]') = :triage
ORDER BY origin_path
"""


def load_agent_env():
    env = {}
    with open(AGENT_ENV) as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"')
    return env["MEMOGARDEN_URL"], env["MEMOGARDEN_API_KEY"]


def mg(url, key, payload):
    req = urllib.request.Request(
        url.rstrip("/") + "/mg",
        data=json.dumps(payload).encode(),
        headers={"X-API-Key": key, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.loads(resp.read())
    if body.get("ok") is not True:
        raise RuntimeError(f"/mg rejected {payload.get('op')}: {body.get('error')}")
    return body.get("result") or body


def fact_obj(response):
    """Pull the item/entity object (uuid + data + metadata) out of a /mg
    get/amend/edit response, tolerating envelope nesting."""
    for candidate in (response, response.get("fact"), response.get("item"),
                      response.get("entity")):
        if isinstance(candidate, dict) and candidate.get("uuid"):
            return candidate
    raise RuntimeError(f"no uuid in /mg response: {list(response)}")


def fact_uuid(response):
    return fact_obj(response)["uuid"]


def discover():
    sql = sqlite3.connect(f"file:{SOIL_DB}?mode=ro", uri=True)
    try:
        sql.execute(
            "ATTACH DATABASE ? AS core", (f"file:{CORE_DB}?mode=ro",))
        sql.row_factory = sqlite3.Row
        return sql.execute(DISCOVERY_SQL, {"finances": FINANCES_UUID,
                                           "triage": TRIAGE_UUID}).fetchall()
    finally:
        sql.close()


def fact_scope_ok(fact, uuid):
    scopes = (fact.get("metadata") or {}).get("scopes") or []
    if scopes != [FINANCES_UUID] and scopes != [TRIAGE_UUID]:
        raise RuntimeError(f"{uuid}: unexpected scopes {scopes}")


def main():
    execute = "--execute" in sys.argv
    expect = None
    for i, arg in enumerate(sys.argv):
        if arg == "--expect" and i + 1 < len(sys.argv):
            expect = int(sys.argv[i + 1])
    url, key = load_agent_env()

    # Resolve scope label uuids from the registry (core.db Scope entities).
    cdb = sqlite3.connect(f"file:{CORE_DB}?mode=ro", uri=True)
    global FINANCES_UUID, TRIAGE_UUID
    rows = cdb.execute(
        "SELECT uuid, json_extract(data,'$.label') FROM entity "
        "WHERE type='Scope'").fetchall()
    cdb.close()
    labels = dict((label, uuid) for uuid, label in rows)
    FINANCES_UUID = labels[FINANCES_LABEL]
    TRIAGE_UUID = labels[TRIAGE_LABEL]

    chains = discover()
    expected = expect if expect is not None else 58
    print(f"discovered {len(chains)} Finances-rooted chains "
          f"(expecting {expected}); mode={'EXECUTE' if execute else 'DRY-RUN'}")
    if len(chains) != expected:
        print(f"!! chain count drifted from the expected {expected} — "
              "aborting (pass --expect N after reviewing the dry-run)")
        for c in chains[:10]:
            print(f"  {c['origin_path']}")
        sys.exit(1)

    stamps_before = review_stamp_count()

    if not execute:
        for c in chains[:8] + chains[-2:]:
            print(f"  {c['origin_path']}: doc {c['doc_uuid']} → amend; "
                  f"artifact {c['artifact_uuid']} → edit")
        if len(chains) > 10:
            print(f"  … {len(chains) - 10} more")
        return

    done = 0
    for c in chains:
        origin = c["origin_path"]

        # 1. Amend the Document fact (metadata merge keeps derived_from).
        doc_obj = fact_obj(mg(url, key, {"op": "get", "target": c["doc_uuid"]}))
        doc_data = doc_obj.get("data")
        fact_scope_ok(doc_obj, c["doc_uuid"])
        amended = mg(url, key, {
            "op": "amend",
            "target": c["doc_uuid"],
            "data": doc_data,
            "metadata": {"scopes": [FINANCES_UUID]},
        })
        new_doc_uuid = fact_uuid(amended)
        if new_doc_uuid == c["doc_uuid"]:
            raise RuntimeError(f"{origin}: amend returned the same uuid")

        # 2. Edit the Artifact entity: scopes + live document pointer.
        art_obj = fact_obj(mg(url, key, {
            "op": "get", "target": "core_" + c["artifact_uuid"]}))
        art_data = art_obj.get("data") or {}
        source = dict(art_data["source"])
        if source.get("document_uuid") != c["doc_uuid"]:
            raise RuntimeError(
                f"{origin}: artifact source.document_uuid drifted: "
                f"{source.get('document_uuid')}")
        source["document_uuid"] = new_doc_uuid
        edited_obj = fact_obj(mg(url, key, {
            "op": "edit",
            "target": "core_" + c["artifact_uuid"],
            "set": {"scopes": [FINANCES_UUID], "source": source},
        }))
        ed = edited_obj.get("data") or {}
        if ed.get("scopes") != [FINANCES_UUID]:
            raise RuntimeError(f"{origin}: artifact scopes after edit: {ed.get('scopes')}")

        done += 1
        if done % 10 == 0:
            print(f"  {done}/{len(chains)} chains rescoped "
                  f"(last: {origin})")
        time.sleep(PACING_S)

    print(f"rescoped {done} chains")

    # Post-verify: discovery must now come back empty, verdicts intact.
    leftover = discover()
    stamps_after = review_stamp_count()
    print(f"post-verify: leftover Finances-rooted-Triage chains = "
          f"{len(leftover)} (expect 0)")
    print(f"post-verify: artifact review stamps {stamps_before} → "
          f"{stamps_after} (expect unchanged)")
    if leftover:
        for c in leftover:
            print(f"  LEFTOVER {c['origin_path']}")
        sys.exit(1)


def review_stamp_count():
    """Artifacts in the sweep set carrying classification.review stamps."""
    cdb = sqlite3.connect(f"file:{CORE_DB}?mode=ro", uri=True)
    try:
        return cdb.execute(
            "SELECT count(*) FROM entity WHERE type='Artifact' "
            "AND json_extract(data,'$.classification.review') IS NOT NULL"
        ).fetchone()[0]
    finally:
        cdb.close()


if __name__ == "__main__":
    main()
