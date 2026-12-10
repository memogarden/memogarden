#!/usr/bin/env python3
"""One-shot migration: session-download `contained_by` edges →
`originated_from` (registry row 11, operator ruling 2026-12-10 — downloads
are ORIGIN provenance, not containment).

SET (spec-pinned)
  soil `system_relation` rows WHERE kind='contained_by' AND target is a
  core entity with type='Session' AND source item `_type='File'` AND
  `json_extract(metadata,'$.stream')='downloads'`.
  Expected EXACTLY 41 at spec time; the count is asserted via --expect
  (default 41) and the run ABORTS if the live count differs. The spec's
  snapshot was taken before the still-running pre-split importer drained
  one more download (2026-12-10 12:01:08 UTC, whatsapp session); verified
  live count at execution time was 42 — same shape, applied with
  --expect 42. NOT in the set: screenshot Files (stay contained_by), and
  the whatsapp-slice File→Message containment edges (target is a Message
  item, not a core Session entity — the attachment-in-message test holds).

APPLY (--apply)
  - rollback log written COMPLETELY before the first write: JSON mapping
    uuid → old kind, at ~/.local/share/memogarden/migrations/
    originated-from-20261210-rollback.json (kept, never rewritten, if a
    previous apply left it — a resumed run's remaining subset is covered
    by the original superset).
  - each row's kind is UPDATED in place (uuid / source / target /
    created_at / evidence / metadata preserved); the soil sysrel AU
    trigger logs a change_log 'update' row per edge (same transaction).
  - the set is re-queried INSIDE the write transaction and must match the
    rollback-logged rows exactly, else the txn aborts (a drain that landed
    between plan and apply re-runs as a fresh apply).
  - re-run = no-op: the originated_from probe runs first.

POST-VERIFY (after apply, exit 1 on failure)
  migrated uuids are originated_from with fields preserved; zero
  contained_by File→Session download edges remain; the File→Session
  screenshot contained_by edges are reported (spec expectation: 2);
  zero files carry BOTH kinds toward a Session target; change_log holds
  one 'update' row per migrated edge.

Read-only until --apply (ro URI connections, PRAGMA query_only). The
write path opens soil via system get_soil()'s write_txn (BEGIN IMMEDIATE,
busy-timeout honored). Run with the API venv python:

  PYTHONPATH="$PWD/memogarden-utils:$PWD/memogarden-system" \
    memogarden-api/.venv/bin/python \
    providers/sessions-importer/migrate_downloads_origin.py            # dry
  ... migrate_downloads_origin.py --apply --expect 42                  # apply
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from urllib.request import pathname2url

OLD_KIND = "contained_by"
NEW_KIND = "originated_from"
DEFAULT_EXPECT = 41
EXPECTED_SCREENSHOTS = 2

DATA_DIR = os.environ.get("MEMOGARDEN_DATA_DIR") or os.path.expanduser(
    "~/.local/share/memogarden")
ROLLBACK_PATH = os.path.join(
    DATA_DIR, "migrations", "originated-from-20261210-rollback.json")

# The set: contained_by edges from downloads-File items to core Session
# entities. Session uuids come from core.db (separate file), so the soil
# query takes them as an IN-list.
SET_SQL = """\
SELECT r.uuid, r.kind, r.source, r.target, r.created_at,
       r.source_type, r.target_type, r.evidence, r.metadata
FROM system_relation r
JOIN item i ON i.uuid = r.source
WHERE r.kind = ?
  AND i._type = 'File'
  AND json_extract(i.metadata, '$.stream') = 'downloads'
  AND r.target IN (%s)"""


def open_ro(path) -> sqlite3.Connection:
    """Read-only connection (URI mode=ro + query_only), dedupe-script
    pattern. Falls back to plain rw open if the ro open fails on a WAL
    DB with unrecovered sidecars (dry mode issues no writes of its own)."""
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


def resolve_paths(args):
    """soil/core paths: --data-dir override, else the RFC-004 resolution
    the API runtime itself uses (system.host.environment.get_db_path)."""
    if args.data_dir:
        return (os.path.join(args.data_dir, "soil.db"),
                os.path.join(args.data_dir, "core.db"))
    from system.host.environment import get_db_path
    return str(get_db_path("soil")), str(get_db_path("core"))


def session_uuids(core) -> list:
    return [r["uuid"] for r in core.execute(
        "SELECT uuid FROM entity WHERE type = 'Session'")]


def find_rows(soil, sessions) -> list:
    """The spec-pinned set, newest last (rowid order = creation order)."""
    sql = SET_SQL % ",".join("?" * len(sessions))
    return soil.execute(sql, (OLD_KIND, *sessions)).fetchall()


def origin_probe(soil, sessions) -> int:
    """originated_from edges already in the target shape (re-run probe)."""
    sql = (SET_SQL % ",".join("?" * len(sessions))).replace(
        "r.kind = ?", "r.kind = '" + NEW_KIND + "'", 1)
    return len(soil.execute(sql, tuple(sessions)).fetchall())


def stamp_stats(soil, rows) -> tuple:
    """(stamped, unstamped) distinct source Files by metadata.scopes
    presence (SG-7 mint-time stamping — the registry note's 34/43)."""
    stamped = unstamped = 0
    seen = set()
    for r in rows:
        if r["source"] in seen:
            continue
        seen.add(r["source"])
        has = soil.execute(
            "SELECT 1 FROM item WHERE uuid = ? "
            "AND json_extract(metadata, '$.scopes') IS NOT NULL",
            (r["source"],)).fetchone()
        if has:
            stamped += 1
        else:
            unstamped += 1
    return stamped, unstamped


def describe(rows, core) -> str:
    per_target = {}
    for r in rows:
        per_target[r["target"]] = per_target.get(r["target"], 0) + 1
    superseded = [
        r["target"] for r in {r["target"]: r for r in rows}.values()
        if core.execute("SELECT superseded_by FROM entity WHERE uuid = ?",
                        (r["target"],)).fetchone() is not None
        and core.execute("SELECT superseded_by FROM entity WHERE uuid = ?",
                         (r["target"],)).fetchone()["superseded_by"]
    ]
    lines = [f"  edges: {len(rows)}; distinct sources: "
             f"{len({r['source'] for r in rows})}; targets: {len(per_target)}"]
    for t, n in sorted(per_target.items()):
        lines.append(f"    {t[:18]}… ← {n}")
    if superseded:
        lines.append(f"  WARNING: superseded session targets: {superseded}")
    return "\n".join(lines)


def abort_if_dirty(rows, soil, sessions, expect):
    """Spec guard: the set must be exactly --expect rows, and no row may
    already have an originated_from twin on (source, target) (partial
    prior migration)."""
    if len(rows) != expect:
        print(f"ABORT: set count {len(rows)} != expected {expect} "
              f"(--expect). The spec pinned EXACTLY {DEFAULT_EXPECT}; "
              f"investigate the difference before applying.", file=sys.stderr)
        sys.exit(1)
    for r in rows:
        twin = soil.execute(
            "SELECT 1 FROM system_relation WHERE kind = ? "
            "AND source = ? AND target = ?",
            (NEW_KIND, r["source"], r["target"])).fetchone()
        if twin:
            print(f"ABORT: {r['uuid']} has an existing {NEW_KIND} twin "
                  f"on ({r['source'][:13]}…, {r['target'][:13]}…) — "
                  f"partial prior migration?", file=sys.stderr)
            sys.exit(1)


def no_op_check(soil_ro, sessions) -> bool:
    """Re-run = no-op: probe originated_from first (spec)."""
    rows = find_rows(soil_ro, sessions)
    origins = origin_probe(soil_ro, sessions)
    if rows:
        return False
    print(f"no-op: 0 '{OLD_KIND}' rows in the target set; "
          f"{origins} '{NEW_KIND}' edge(s) already present. Nothing to do.")
    return True


def write_rollback_log(rows, path):
    """COMPLETE rollback log BEFORE any write: JSON of uuid → old kind."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        print(f"rollback log already present, KEPT (covers the original "
              f"full set): {path}")
        return
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({r["uuid"]: OLD_KIND for r in rows}, fh,
                  indent=2, sort_keys=True)
    print(f"rollback log written ({len(rows)} rows): {path}")


def apply_rows(rows, soil_path, core_path):
    """Re-query the set INSIDE the write txn (must match the plan), then
    UPDATE kind in place; the sysrel AU trigger logs change_log updates."""
    from system.soil import get_soil

    planned = {r["uuid"] for r in rows}
    sessions = session_uuids(open_ro(core_path))
    with get_soil(soil_path) as soil:          # context-managed (enforced)
        with soil.write_txn() as conn:         # BEGIN IMMEDIATE
            live = {r["uuid"] for r in find_rows(conn, sessions)}
            if live != planned:
                raise SystemExit(
                    f"ABORT: set drifted between plan and apply "
                    f"(+{len(live - planned)} / -{len(planned - live)}); "
                    f"nothing written — re-run to pick up the new set.")
            conn.execute(
                f"UPDATE system_relation SET kind = ? WHERE uuid IN "
                f"({','.join('?' * len(planned))})",
                (NEW_KIND, *planned))
    return len(planned)


def post_verify(soil_path, core_path, rows):
    """Returns (failures, lines). Fresh ro connections."""
    soil, core = open_ro(soil_path), open_ro(core_path)
    sessions = session_uuids(core)
    failures, lines = [], []
    uuids = [r["uuid"] for r in rows]

    # 1. every migrated uuid is originated_from with fields preserved
    ok = 0
    for r in rows:
        cur = soil.execute(
            "SELECT kind, source, target, created_at FROM system_relation "
            "WHERE uuid = ?", (r["uuid"],)).fetchone()
        if cur is None:
            failures.append(f"{r['uuid']} vanished")
        elif (cur["kind"] != NEW_KIND or cur["source"] != r["source"]
              or cur["target"] != r["target"]
              or cur["created_at"] != r["created_at"]):
            failures.append(f"{r['uuid']} mutated beyond kind")
        else:
            ok += 1
    lines.append(f"1. migrated edges origin-preserving: {ok}/{len(rows)}")

    # 2. no contained_by File→Session download edges remain
    left = len(find_rows(soil, sessions))
    lines.append(f"2. contained_by File→Session download edges left: "
                 f"{left} (expect 0)")
    if left:
        failures.append(f"{left} download edge(s) still contained_by")

    # 3. screenshot File→Session contained_by edges (spec expectation: 2)
    shots = soil.execute(
        """SELECT COUNT(*) c FROM system_relation r
           JOIN item i ON i.uuid = r.source
           WHERE r.kind = ? AND i._type = 'File'
             AND json_extract(i.metadata, '$.stream') = 'screenshots'
             AND r.target IN (%s)""" % ",".join("?" * len(sessions)),
        (OLD_KIND, *sessions)).fetchone()["c"]
    lines.append(f"3. screenshot File→Session contained_by edges: {shots} "
                 f"(spec expectation: {EXPECTED_SCREENSHOTS}) — untouched")

    # 4. zero files carry BOTH kinds toward a Session target
    both_any = soil.execute(
        """SELECT COUNT(DISTINCT r.source) c FROM system_relation r
           WHERE r.kind = ? AND r.source IN
             (SELECT r2.source FROM system_relation r2
              JOIN item i2 ON i2.uuid = r2.source
              WHERE r2.kind = ? AND i2._type = 'File'
                AND json_extract(i2.metadata, '$.stream') = 'downloads')
             AND r.target IN (%s)"""
        % ",".join("?" * len(sessions)),
        (OLD_KIND, NEW_KIND, *sessions)).fetchone()["c"]
    lines.append(f"4. downloads Files with BOTH kinds → Session targets: "
                 f"{both_any} (expect 0)")
    if both_any:
        failures.append(f"{both_any} file(s) hold both kinds")

    # 5. change_log: one 'update' row per migrated edge (sysrel AU trigger)
    logged = soil.execute(
        """SELECT COUNT(DISTINCT uuid) c FROM change_log
           WHERE tbl = 'system_relation' AND kind = 'update'
             AND uuid IN (%s)""" % ",".join("?" * len(uuids)),
        uuids).fetchone()["c"]
    lines.append(f"5. change_log 'update' rows for migrated edges: "
                 f"{logged}/{len(uuids)}")
    if logged != len(uuids):
        failures.append(f"change_log coverage {logged} != {len(uuids)}")

    origins_total = soil.execute(
        "SELECT COUNT(*) c FROM system_relation WHERE kind = ?",
        (NEW_KIND,)).fetchone()["c"]
    lines.append(f"   total {NEW_KIND} edges now: {origins_total}")
    soil.close()
    core.close()
    return failures, lines


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Session-download contained_by → originated_from "
                    "(dry plan by default; --apply applies + verifies)")
    ap.add_argument("--apply", action="store_true",
                    help="apply the migration, then post-verify")
    ap.add_argument("--expect", type=int, default=DEFAULT_EXPECT,
                    help=f"exact expected set count (default "
                         f"{DEFAULT_EXPECT}; abort if the live count "
                         f"differs)")
    ap.add_argument("--data-dir", default=None,
                    help="override memogarden data dir (default: the "
                         "RFC-004 resolution via system.host.environment)")
    args = ap.parse_args(argv)

    soil_path, core_path = resolve_paths(args)
    if not os.path.exists(soil_path) or not os.path.exists(core_path):
        print(f"FATAL: {soil_path} / {core_path} not found", file=sys.stderr)
        return 2
    print(f"soil: {soil_path}\ncore: {core_path}")

    soil_ro, core_ro = open_ro(soil_path), open_ro(core_path)
    sessions = session_uuids(core_ro)
    print(f"core Session entities: {len(sessions)}")

    if no_op_check(soil_ro, sessions):
        return 0
    rows = find_rows(soil_ro, sessions)
    stamped, unstamped = stamp_stats(soil_ro, rows)
    print(f"set ({OLD_KIND} → {NEW_KIND}):")
    print(describe(rows, core_ro))
    print(f"  scope stamps: {stamped} stamped / {unstamped} unstamped "
          f"distinct source Files (SG-7 mint-time; informational)")
    abort_if_dirty(rows, soil_ro, sessions, args.expect)
    soil_ro.close()
    core_ro.close()

    if not args.apply:
        print(f"DRY: {len(rows)} edge(s) would be re-kinded in place; "
              f"re-run with --apply --expect {len(rows)} to execute "
              f"(rollback log → {ROLLBACK_PATH})")
        return 0

    write_rollback_log(rows, ROLLBACK_PATH)
    n = apply_rows(rows, soil_path, core_path)
    print(f"APPLY: {n} edge(s) re-kinded {OLD_KIND} → {NEW_KIND} in place")

    failures, lines = post_verify(soil_path, core_path, rows)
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
