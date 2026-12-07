#!/usr/bin/env python3
"""ONE-TIME family re-triage sweep (operator-approved 2026-11-22, bucket A).

Find attachments currently in Triage whose live parent email is never-labeled
(scopes key absent) — the Nov-21 attachment-policy sweep orphaned these
families — and reset each such PARENT into Triage via /mg amend (append-only,
agent-key attributed). Files (ex-Attachment) are already triage; after the reset the
console family pull-in renders parent + attachments as one decision.

Usage: family_reset.py [--pilot N] [--execute]
  default: dry-run listing. --pilot 50 runs the first 50 only.
"""
import json
import os
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path

DB = Path.home() / ".local/share/memogarden/soil.db"
TRIAGE = "2d58e049-6202-4c57-beeb-83f71ada6a9b"
URL = os.environ.get("MEMOGARDEN_URL")
KEY = os.environ.get("MEMOGARDEN_API_KEY")


def find_parents():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute("""
      SELECT p.uuid, p.data, p.metadata, count(a.uuid)
      FROM item a
      JOIN item p ON p.uuid = json_extract(a.metadata, '$.email_uuid')
      WHERE a._type='File' AND a.superseded_by IS NULL
        AND p.superseded_by IS NULL
        AND json_extract(a.metadata, '$.scopes') LIKE ?
        AND p.metadata NOT LIKE '%scopes%'
      GROUP BY p.uuid
    """, (f'%"{TRIAGE}"%',)).fetchall()
    out = []
    for pu, pd, pm, natt in rows:
        meta = json.loads(pm or "{}")
        if meta.get("scopes"):      # double-check: never-labeled only
            continue
        out.append((pu, json.loads(pd or "{}"), meta, natt))
    return out


def amend(pu, data, meta):
    # data is REQUIRED by AmendRequest — pass the original through unchanged
    # (metadata-only amendment; canonical_at defaults to original).
    # system#14 resolve-and-retry: a historical (superseded) uuid 400s with
    # details.superseded_by — retarget and retry, bounded. (The sweep this
    # script ran is complete; kept correct in case it is ever re-run.)
    target = pu
    for _ in range(5):
        body = json.dumps({
            "op": "amend",
            "target": target,
            "data": data,
            "metadata": {**meta, "scopes": [TRIAGE]},
        }).encode()
        req = urllib.request.Request(
            f"{URL}/mg", data=body, method="POST",
            headers={"X-API-Key": KEY, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code != 400:
                raise
            err = json.loads(e.read() or "{}").get("error", {})
            nxt = (err.get("details") or {}).get("superseded_by")
            if not nxt:
                raise
            target = nxt
    raise RuntimeError(f"supersedes chain too deep for {pu}")


def main():
    parents = find_parents()
    print(f"bucket-A parents to reset: {len(parents)}")
    if "--execute" not in sys.argv:
        for pu, data, meta, natt in parents[:10]:
            print(f"  would reset {pu} ({natt} attachments)")
        print("dry run — pass --execute [--pilot N]")
        return

    todo = parents[:int(sys.argv[sys.argv.index("--pilot") + 1])] \
        if "--pilot" in sys.argv else parents
    ok = fail = 0
    t0 = time.time()
    for i, (pu, data, meta, natt) in enumerate(todo):
        try:
            resp = amend(pu, data, meta)
            assert resp.get("ok", True), resp
            ok += 1
        except Exception as e:
            fail += 1
            print(f"  FAIL {pu}: {e}", flush=True)
        if (i + 1) % 100 == 0:
            print(f"  {i+1}/{len(todo)} ok={ok} fail={fail} "
                  f"({time.time()-t0:.0f}s)", flush=True)
    print(f"done: ok={ok} fail={fail} in {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
