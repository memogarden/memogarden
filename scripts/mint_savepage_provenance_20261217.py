#!/usr/bin/env python3
"""One-shot: mint the save-page provenance chain — exactly three soil
`system_relation` `originated_from` edges linking the three ingested
save-page bundle Files into a chain ending at the muse.ai PageVisit fact
(spec savepage-chain, 2026-12-17).

THE THREE EDGES (backward-looking SVO: source = the thing that came into
existence, target = its origin. Kind `originated_from` — registry
`schemas/relations.md` §originated_from: endpoints open, item→item legal,
"File → PageView (clicked into existence from a page)" is the anticipated
pairing; File→File is direct-action provenance. Order matters for the
rollback log):

  1. soil_c5cccae0-… (File, savepages/page_single.html, JP)
       → soil_156e75c3-… (PageVisit, muse.ai — the EARLIEST visited_at of
         the two live facts for that url, 14:43:08.496 seq 350)
  2. soil_e61d5412-… (File, savepages/page_single_en.html, EN)
       → soil_c5cccae0-… (JP File)
  3. soil_316b0571-… (File, savepages/page_single_en_fixed.html, EN-fixed)
       → soil_e61d5412-… (EN File)

Both endpoint types are `item` (soil facts).

VERIFY-THEN-WRITE
  The spec's uuids were re-derived from the live API before this script
  was trusted (op query on metadata.origin_path for the three Files; the
  PageVisit url query returns TWO live facts — the TARGET is the EARLIEST
  visited_at). Pre-flight asserts, read-only in dry mode and AGAIN inside
  the write txn (aborting before any INSERT on mismatch): each endpoint
  must resolve to exactly ONE LIVE (`superseded_by IS NULL`) item row of
  the expected `_type` — File endpoints with
  `json_extract(metadata,'$.origin_path')` equal to the expected savepages
  path, the PageVisit target with `json_extract(data,'$.url')` containing
  'muse.ai'. Prefixed (`soil_…`) and plain uuid forms both occur in soil —
  every uuid lookup uses the two-path IN-pair convention
  (uid_plain/uid_prefixed).

APPLY (--apply)
  - rollback log written COMPLETELY before the first write: JSON of the
    minted rows (uuid/kind/source/target in edge order; rollback = DELETE
    each listed uuid), at ~/.local/share/memogarden/migrations/
    savepage-provenance-20261217-rollback.json — kept, never rewritten,
    if a previous apply left it. A kept log is authoritative: a resumed
    run REUSES the logged uuid for a matching (kind, source, target) edge
    and ABORTS before the txn on any planned mint the log does not cover
    (never INSERT a row no log can undo).
  - the write path opens soil via system get_soil()'s write_txn (BEGIN
    IMMEDIATE, busy-timeout honored). Inside the txn: full pre-flight
    again, then the per-edge skip set is re-probed and must match the
    plan exactly, else the txn aborts with nothing written.
  - NEW-row INSERTs mirror the sessions-importer row conventions: uuid =
    generate_soil_uuid() (soil_-prefixed), created_at = days-since-epoch
    INTEGER (the importer's exact computation), BARE rows — evidence and
    metadata columns NULL (registry: structural edges stay bare until a
    consumer needs them). The sysrel change trigger logs one 'insert'
    change_log row per edge (same transaction).

IDEMPOTENT: re-run = no-op — per-edge probe `SELECT 1 FROM system_relation
WHERE kind='originated_from' AND source IN (plain, prefixed) AND target IN
(plain, prefixed)`; existing edges are skipped, reported per edge.

POST-VERIFY (after apply, exit 1 on failure; fresh ro connections): each
minted row re-read exactly — kind/source/source_type/target/target_type,
created_at as inserted, evidence and metadata NULL; exactly one relation
per edge IN-pair (no both-form twin); endpoints still LIVE; one 'insert'
change_log row per minted uuid.

Read-only until --apply (ro URI + PRAGMA query_only). Run with the API
venv python from the WORKTREE (system/memogarden-utils come from the MAIN
checkouts, like the migrate script's invocation; the data DBs are the
live ones):

  cd ~/wt/memogarden-root && \
  PYTHONPATH="$HOME/memogarden/memogarden-utils:$HOME/memogarden/memogarden-system" \
    $HOME/memogarden/memogarden-api/.venv/bin/python \
    scripts/mint_savepage_provenance_20261217.py             # dry (default)
  ... scripts/mint_savepage_provenance_20261217.py --apply   # apply+verify
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from urllib.request import pathname2url

KIND = "originated_from"
PAGEVISIT_URL_MARKER = "muse.ai"

DATA_DIR = os.environ.get("MEMOGARDEN_DATA_DIR") or os.path.expanduser(
    "~/.local/share/memogarden")
ROLLBACK_PATH = os.path.join(
    DATA_DIR, "migrations", "savepage-provenance-20261217-rollback.json")

# Relation-timestamp convention, copied from the sessions-importer.
_RELATION_EPOCH = datetime(2020, 1, 1, tzinfo=timezone.utc)


def _days_since_epoch() -> int:
    return (datetime.now(timezone.utc) - _RELATION_EPOCH).days


# Two-path uuid convention (prefixed and plain forms both occur in soil).
def uid_plain(uuid: str) -> str:
    return uuid[5:] if uuid.startswith("soil_") else uuid


def uid_prefixed(uuid: str) -> str:
    return uuid if uuid.startswith("soil_") else f"soil_{uuid}"


@dataclass(frozen=True)
class Endpoint:
    uuid: str                            # spec-pinned, prefix-canonical
    label: str
    type: str                            # expected item._type
    origin_path: Optional[str] = None    # File endpoints: exact match
    url_contains: Optional[str] = None   # PageVisit endpoint: substring


@dataclass(frozen=True)
class Edge:
    n: int
    source: Endpoint
    target: Endpoint


JP = "soil_c5cccae0-81a3-4f6a-82a0-8d7d409f3a9a"
EN = "soil_e61d5412-c937-42d5-8649-ca113248f957"
EN_FIXED = "soil_316b0571-0b44-4d9f-946b-834e95a2d5fa"
VISIT = "soil_156e75c3-5b04-4326-86b7-5d817bcab496"

EDGES = [
    Edge(1, Endpoint(JP, "JP File", "File",
                     origin_path="savepages/page_single.html"),
            Endpoint(VISIT, "muse.ai PageVisit", "PageVisit",
                     url_contains=PAGEVISIT_URL_MARKER)),
    Edge(2, Endpoint(EN, "EN File", "File",
                     origin_path="savepages/page_single_en.html"),
            Endpoint(JP, "JP File", "File",
                     origin_path="savepages/page_single.html")),
    Edge(3, Endpoint(EN_FIXED, "EN-fixed File", "File",
                     origin_path="savepages/page_single_en_fixed.html"),
            Endpoint(EN, "EN File", "File",
                     origin_path="savepages/page_single_en.html")),
]

ENDPOINT_SQL = """\
SELECT uuid, _type, superseded_by,
       json_extract(metadata, '$.origin_path') AS origin_path,
       json_extract(data, '$.url')             AS url,
       json_extract(data, '$.visited_at')      AS visited_at,
       json_extract(data, '$.seq')             AS seq
FROM item
WHERE uuid IN (?, ?)"""

EDGE_PROBE_SQL = """\
SELECT uuid FROM system_relation
WHERE kind = ?
  AND source IN (?, ?)
  AND target IN (?, ?)
LIMIT 1"""

INSERT_SQL = """\
INSERT INTO system_relation
    (uuid, kind, source, source_type, target, target_type,
     created_at, evidence, metadata)
VALUES (?, ?, ?, 'item', ?, 'item', ?, NULL, NULL)"""


def open_ro(path) -> sqlite3.Connection:
    """Read-only connection (URI mode=ro + query_only), migrate-script
    pattern. Falls back to plain rw open if the ro open fails on a WAL
    DB with unrecovered sidecars (dry mode issues no writes of its own;
    post-verify likewise reads only)."""
    abspath = os.path.abspath(path)
    uri = "file:" + pathname2url(abspath) + "?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON")
        conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
        return conn
    except sqlite3.OperationalError:
        conn = sqlite3.connect(abspath)
        conn.row_factory = sqlite3.Row
        conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
        return conn


def resolve_soil_path(args) -> str:
    """soil path: --data-dir override, else the RFC-004 resolution the
    API runtime itself uses (system.host.environment.get_db_path)."""
    if args.data_dir:
        return os.path.join(args.data_dir, "soil.db")
    from system.host.environment import get_db_path
    return str(get_db_path("soil"))


def resolve_endpoint(conn, ep: Endpoint) -> sqlite3.Row:
    """Pre-flight one endpoint: exactly one LIVE item row of the expected
    _type under the two-path IN-pair, carrying the pinned origin_path /
    url marker. SystemExit on any mismatch (abort BEFORE any INSERT)."""
    rows = conn.execute(ENDPOINT_SQL,
                        (uid_plain(ep.uuid), uid_prefixed(ep.uuid))).fetchall()
    if len(rows) != 1:
        raise SystemExit(
            f"ABORT pre-flight: endpoint {ep.label} {ep.uuid}: "
            f"{len(rows)} item row(s) under the two-path IN-pair "
            f"(expect exactly 1) — investigate before writing.")
    r = rows[0]
    if r["superseded_by"] is not None:
        raise SystemExit(
            f"ABORT pre-flight: {ep.label} {r['uuid']} is not LIVE "
            f"(superseded_by={r['superseded_by']}).")
    if r["_type"] != ep.type:
        raise SystemExit(
            f"ABORT pre-flight: {ep.label} {r['uuid']} is "
            f"_type={r['_type']!r}, expect {ep.type!r}.")
    if ep.origin_path is not None and r["origin_path"] != ep.origin_path:
        raise SystemExit(
            f"ABORT pre-flight: {ep.label} {r['uuid']} origin_path="
            f"{r['origin_path']!r}, expect {ep.origin_path!r}.")
    if ep.url_contains is not None and (
            not r["url"] or ep.url_contains not in r["url"]):
        raise SystemExit(
            f"ABORT pre-flight: {ep.label} {r['uuid']} url={r['url']!r} "
            f"lacks {ep.url_contains!r}.")
    return r


def find_existing_edge(conn, source: str, target: str):
    """Idempotency probe (two-path forms): the existing originated_from
    relation uuid on this (source, target) IN-pair, or None."""
    row = conn.execute(
        EDGE_PROBE_SQL,
        (KIND, uid_plain(source), uid_prefixed(source),
         uid_plain(target), uid_prefixed(target))).fetchone()
    return row["uuid"] if row else None


def plan_edges(conn):
    """Pre-flight every endpoint, then probe each edge in order.
    Returns (to_mint, skipped, resolved): to_mint = [(edge, source_row,
    target_row)] in edge order; skipped = [(edge, existing_rel_uuid)];
    resolved = pinned uuid -> live item row."""
    resolved = {}
    for edge in EDGES:
        for ep in (edge.source, edge.target):
            if ep.uuid not in resolved:
                resolved[ep.uuid] = resolve_endpoint(conn, ep)
    to_mint, skipped = [], []
    for edge in EDGES:
        src = resolved[edge.source.uuid]
        tgt = resolved[edge.target.uuid]
        held = find_existing_edge(conn, src["uuid"], tgt["uuid"])
        if held is None:
            to_mint.append((edge, src, tgt))
        else:
            skipped.append((edge, held))
    return to_mint, skipped, resolved


def describe_edge(edge: Edge, src, tgt, status: str) -> str:
    tgt_desc = (f"{tgt['origin_path']}" if tgt["origin_path"]
                else f"visited_at={tgt['visited_at']} seq={tgt['seq']}, "
                     f"{PAGEVISIT_URL_MARKER} url ok")
    return (f"edge {edge.n}: {src['uuid']} ({src['_type']}, "
            f"{src['origin_path']})\n"
            f"        -> {tgt['uuid']} ({tgt['_type']}, {tgt_desc})\n"
            f"        {status}")


def check_rollback_log(entries, path):
    """COMPLETE rollback log BEFORE the first write (migrate-script
    keep-if-exists). Rollback = DELETE each listed uuid. If a previous
    apply left a log, it is KEPT and authoritative: a planned mint whose
    (kind, source, target) matches a logged edge REUSES the logged uuid;
    any planned mint the log does not cover ABORTS before the txn."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            logged = json.load(fh)
        by_pair = {(e.get("kind"), e.get("source"), e.get("target")): e
                   for e in logged.get("edges", [])}
        print(f"rollback log already present, KEPT (authoritative): {path}")
        for entry in entries:
            key = (entry["kind"], entry["source"], entry["target"])
            hit = by_pair.get(key)
            if hit is None or not hit.get("uuid"):
                raise SystemExit(
                    f"ABORT: planned mint {key} is not covered by the kept "
                    f"rollback log {path} — the log must list every uuid "
                    f"this run may INSERT; reconcile it before applying.")
            entry["uuid"] = hit["uuid"]
            entry["reused_from_log"] = True
        return
    doc = {
        "script": "mint_savepage_provenance_20261217.py",
        "date": datetime.now(timezone.utc).isoformat(),
        "operation": "insert",
        "kind": KIND,
        "rollback": "DELETE FROM system_relation WHERE uuid = <uuid> "
                    "for each edges[] entry, in order",
        "edges": entries,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    print(f"rollback log written ({len(entries)} minted row(s), complete "
          f"before the first write): {path}")


def apply_edges(to_mint, skipped, mint_uuids, soil_path, day) -> int:
    """Write txn: full pre-flight INSIDE the txn (abort before any INSERT
    on mismatch), re-probe the skip set (must match the plan exactly),
    then INSERT the bare rows (importer conventions). BEGIN IMMEDIATE via
    system get_soil()'s write_txn; commits on clean exit, rolls back on
    any exception."""
    from system.soil import get_soil

    planned_mint_ns = [e.n for e, _, _ in to_mint]
    planned_skip_ns = sorted(e.n for e, _ in skipped)
    with get_soil(soil_path) as soil:
        with soil.write_txn() as conn:      # BEGIN IMMEDIATE
            live_to_mint, live_skipped, _ = plan_edges(conn)
            live_mint_ns = [e.n for e, _, _ in live_to_mint]
            live_skip_ns = sorted(e.n for e, _ in live_skipped)
            if live_mint_ns != planned_mint_ns or live_skip_ns != planned_skip_ns:
                raise SystemExit(
                    f"ABORT: edge set drifted between plan and apply "
                    f"(mint {planned_mint_ns} -> {live_mint_ns}, skip "
                    f"{planned_skip_ns} -> {live_skip_ns}); nothing "
                    f"written — re-run to re-plan.")
            for (_edge, src, tgt), new_uuid in zip(live_to_mint, mint_uuids):
                conn.execute(INSERT_SQL,
                             (new_uuid, KIND, src["uuid"], tgt["uuid"], day))
    return len(live_to_mint)


def post_verify(soil_path, entries, day):
    """Fresh ro connections. Returns (failures, lines)."""
    soil = open_ro(soil_path)
    failures, lines = [], []

    # 1. each minted row re-read exactly: bare originated_from item->item
    ok = 0
    for e in entries:
        cur = soil.execute(
            "SELECT kind, source, source_type, target, target_type, "
            "created_at, evidence, metadata FROM system_relation "
            "WHERE uuid = ?", (e["uuid"],)).fetchone()
        if cur is None:
            failures.append(f"{e['uuid']} vanished")
            continue
        if (cur["kind"] != KIND
                or cur["source"] != e["source"]
                or cur["source_type"] != "item"
                or cur["target"] != e["target"]
                or cur["target_type"] != "item"
                or cur["created_at"] != day
                or cur["evidence"] is not None
                or cur["metadata"] is not None):
            failures.append(
                f"{e['uuid']} is not the bare {KIND} item->item row as "
                f"minted (created_at day {day})")
        else:
            ok += 1
    lines.append(f"1. minted rows exact + bare (evidence/metadata NULL, "
                 f"created_at day {day}): {ok}/{len(entries)}")

    # 2. exactly one relation per edge IN-pair — no both-form twin
    single = 0
    for e in entries:
        n = soil.execute(
            "SELECT COUNT(*) c FROM system_relation WHERE kind = ? "
            "AND source IN (?, ?) AND target IN (?, ?)",
            (KIND, uid_plain(e["source"]), uid_prefixed(e["source"]),
             uid_plain(e["target"]), uid_prefixed(e["target"]))).fetchone()["c"]
        if n != 1:
            failures.append(f"edge {e['edge']}: {n} relation row(s) on the "
                            f"IN-pair (expect exactly 1)")
        else:
            single += 1
    lines.append(f"2. exactly one relation per edge IN-pair: "
                 f"{single}/{len(entries)}")

    # 3. endpoints still LIVE
    live_ok = 0
    for e in entries:
        for col in ("source", "target"):
            row = soil.execute(
                "SELECT 1 FROM item WHERE uuid = ? "
                "AND superseded_by IS NULL", (e[col],)).fetchone()
            if row is None:
                failures.append(f"edge {e['edge']} {col} {e[col]} "
                                f"no longer LIVE")
            else:
                live_ok += 1
    lines.append(f"3. endpoints still LIVE: {live_ok}/{2 * len(entries)}")

    # 4. one 'insert' change_log row per minted uuid (sysrel trigger)
    logged = soil.execute(
        "SELECT COUNT(DISTINCT uuid) c FROM change_log "
        "WHERE tbl = 'system_relation' AND kind = 'insert' "
        "AND uuid IN (%s)" % ",".join("?" * len(entries)),
        [e["uuid"] for e in entries]).fetchone()["c"]
    lines.append(f"4. change_log 'insert' rows for minted uuids: "
                 f"{logged}/{len(entries)}")
    if logged != len(entries):
        failures.append(f"change_log coverage {logged} != {len(entries)}")

    total = soil.execute(
        "SELECT COUNT(*) c FROM system_relation WHERE kind = ?",
        (KIND,)).fetchone()["c"]
    lines.append(f"   total {KIND} edges now: {total}")
    soil.close()
    return failures, lines


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Mint the save-page originated_from provenance chain "
                    "(3 soil system_relation rows; dry plan by default; "
                    "--apply inserts + post-verifies)")
    ap.add_argument("--apply", action="store_true",
                    help="apply (INSERT the missing edges), then post-verify")
    ap.add_argument("--data-dir", default=None,
                    help="override memogarden data dir (default: the "
                         "RFC-004 resolution via system.host.environment)")
    args = ap.parse_args(argv)

    soil_path = resolve_soil_path(args)
    if not os.path.exists(soil_path):
        print(f"FATAL: {soil_path} not found", file=sys.stderr)
        return 2
    print(f"soil: {soil_path}")

    soil_ro = open_ro(soil_path)
    to_mint, skipped, resolved = plan_edges(soil_ro)
    held_by_edge = {e.n: held for e, held in skipped}
    for edge in EDGES:
        src = resolved[edge.source.uuid]
        tgt = resolved[edge.target.uuid]
        held = held_by_edge.get(edge.n)
        status = (f"SKIP: {KIND} edge already present ({held})"
                  if held else
                  f"WOULD MINT: bare {KIND} item->item row")
        print(describe_edge(edge, src, tgt, status))
    soil_ro.close()
    print(f"plan: {len(to_mint)} to mint, {len(skipped)} already present")

    if not args.apply:
        if to_mint:
            print(f"DRY: {len(to_mint)} edge(s) would be INSERTed as bare "
                  f"{KIND} rows; re-run with --apply to execute "
                  f"(rollback log -> {ROLLBACK_PATH})")
        else:
            print(f"no-op: all {len(EDGES)} {KIND} edge(s) already "
                  f"present — nothing to do.")
        return 0

    if not to_mint:
        print(f"no-op (--apply): all {len(EDGES)} {KIND} edge(s) already "
              f"present; nothing minted, rollback log untouched.")
        return 0

    # Minted uuids exist before the rollback log (the log lists them).
    from system.soil.fact import generate_soil_uuid

    entries = [{"edge": e.n, "uuid": generate_soil_uuid(), "kind": KIND,
                "source": s["uuid"], "target": t["uuid"]}
               for (e, s, t) in to_mint]
    check_rollback_log(entries, ROLLBACK_PATH)
    day = _days_since_epoch()
    n = apply_edges(to_mint, skipped, [e["uuid"] for e in entries],
                    soil_path, day)
    print(f"APPLY: {n} edge(s) minted as bare {KIND} rows "
          f"(created_at day {day}):")
    for e in entries:
        print(f"  edge {e['edge']}: {e['uuid']}  "
              f"{e['source']} -> {e['target']}")

    failures, lines = post_verify(soil_path, entries, day)
    for line in lines:
        print(line)
    if failures:
        print(f"FAILURES ({len(failures)}):")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
