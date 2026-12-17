#!/usr/bin/env python3
"""One-shot refresh of the three save-page extraction chains (2026-12-17).

The three ingested save-page bundles (JP / EN / EN-fixed) pre-date the
srcdoc_flatten fix (commit 53f4842, merged 6b15329), so their Artifacts
carry thin ~270-char stubs. The minted-once guard (ingest_documents.py:
a fact that minted an artifact ONCE is never a heal candidate) blocks
re-extraction on the existing facts. This script refreshes the chains by
amending the File facts — the amend mints NEW fact uuids the guard has
never seen — so the ingest heal re-mints rich Document+Artifact chains,
and the stale Documents get real successors.

PHASES (each idempotent / re-runnable; read-only until --apply)

  A  amend the 3 File facts (API op amend, agent-key attribution).
     `data` REPLACES WHOLESALE (api.md §amend) — the complete current
     data dict is passed verbatim. `metadata` MERGES — only the new
     keys:
       JP       {"amendment": {"why": "chain refresh 2026-12-17: "
                               "re-extract after srcdoc_flatten landed"}}
       EN       {"derivation": {"producer": "claude",
                                "subjectivity": "agent-generated derivation",
                                "source_file": <JP-NEW fact uuid>}}
       EN-fixed {"derivation": {"producer": "js-xiaomi-zcode",
                                "subjectivity": "agent-generated derivation",
                                "source_file": <EN-NEW fact uuid>}}
     (sequential JP -> EN -> EN-fixed: the derivation pointers cite the
     amended upstream facts, matching the retargeted edges.) The old
     fact is superseded by the amend itself; the new uuid comes from the
     response and is verified (source/origin_path/sha256/scopes intact).

  B  forget the 3 thin Artifacts (API op forget on the core_ uuids) so
     their shas stop counting as LIVE coverage in the heal's guard.

  C  retarget the 3 `originated_from` system_relation edges (ONE soil
     write_txn, BEGIN IMMEDIATE): edge1 source JP-old->JP-new (target
     stays the PageVisit); edge2 source EN-old->EN-new AND target
     JP-old->JP-new; edge3 source ENFIXED-old->ENFIXED-new AND target
     EN-old->EN-new. Rows are read first; every other column is
     preserved; the canonical prefixed uuid forms the old rows carry
     are stored back. The sysrel AU trigger logs a change_log 'update'
     row per edge (same transaction).

  D  trigger the ingest: systemctl --user start
     memogarden-docling-ingest.service (--no-block — a pass may already
     be in flight; the poll covers both), then poll until each NEW fact
     has a live Artifact with data.source.file_uuid = NEW uuid AND a
     live docling Document with metadata.derived_from = NEW uuid (the
     heal mints both; the minted-once guard keys on fact uuid — it
     misses for the new facts, which is the point).

  E  supersede the 3 OLD Document facts (soil write_txn): item
     .superseded_by/.superseded_at = the NEW Document uuids from D —
     real successors, the remediation-lane pattern.

  F  post-verify (fresh ro connections + API reads, exit 1 on failure):
     1. new File facts LIVE with merged metadata (source=documents_watch,
        origin_path, derivation/amendment keys, sha256 unchanged, scopes)
     2. old File facts superseded_by = new uuids
     3. old Artifacts superseded (forgotten)
     4. new Documents with metadata.preprocess == "srcdoc_flatten" and
        derived_from = new fact uuids
     5. new Artifacts LIVE with story prose (JP: アッキー or 離婚劇;
        EN/EN-fixed: "Akkie and Claire") — content length reported
     6. each NEW fact carries kind=originated_from edges JP-new ->
        PageVisit soil_156e75c3…, EN-new -> JP-new, ENFIXED-new ->
        EN-new (API relations surface, cross-checked in soil)
     7. old Documents superseded_by = new Document uuids
     8. change_log carries the update rows for the 3 relation retargets
        and the 3 document supersessions (plus informational inserts)

VERIFY-THEN-WRITE: every uuid in this file is a CLAIM, re-derived live
on every run from structural keys (origin_path / sha / label /
derived_from / edge endpoints) and cross-checked against the pinned
values; any disagreement aborts before any mutation.

ROLLBACK: the log at ~/.local/share/memogarden/migrations/
savepage-chain-refresh-20261217-rollback.json records the COMPLETE
pre-states (full amended-fact rows, artifact rows, relation rows,
document supersession targets) BEFORE the first mutation;
keep-if-exists (a resumed run's subset is covered by the original
superset). Server-minted new uuids cannot pre-exist, so they are
tracked in the companion savepage-chain-refresh-20261217-newuuids.json
(updated per phase) and re-derivable live. The documented rollback
statements are in the log; execution is manual.

RE-RUN = NO-OP: every phase probes current state first; a fully
applied system re-runs clean (and F re-verifies).

DISCIPLINE: no kill/pkill; no rm; the ONLY mutations are 3 amends,
3 forgets, 3 relation-row updates, 3 document supersessions (plus the
ingest pass D deliberately triggers, which owns its own writes).

Run with the API venv python, MAIN-checkout code on PYTHONPATH
(worktree script, live data DBs):

  cd ~/wt/memogarden-root && \
  MEMOGARDEN_DATA_DIR="$HOME/.local/share/memogarden" \
  PYTHONPATH="$HOME/memogarden/memogarden-utils:$HOME/memogarden/memogarden-system" \
    $HOME/memogarden/memogarden-api/.venv/bin/python \
    scripts/refresh_savepage_chains_20261217.py             # dry (default)
  ... scripts/refresh_savepage_chains_20261217.py --apply   # apply+verify
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from urllib.request import pathname2url

KIND = "originated_from"
PAGEVISIT = "soil_156e75c3-5b04-4326-86b7-5d817bcab496"
PAGEVISIT_URL_MARKER = "muse.ai"

DATA_DIR = os.environ.get("MEMOGARDEN_DATA_DIR") or os.path.expanduser(
    "~/.local/share/memogarden")
MIG_DIR = os.path.join(DATA_DIR, "migrations")
ROLLBACK_PATH = os.path.join(
    MIG_DIR, "savepage-chain-refresh-20261217-rollback.json")
NEWUUIDS_PATH = os.path.join(
    MIG_DIR, "savepage-chain-refresh-20261217-newuuids.json")
ENV_FILE = os.path.expanduser(
    "~/.config/memogarden/agents.d/js-xiaomi-zcode.env")

AMEND_WHY = "chain refresh 2026-12-17: re-extract after srcdoc_flatten landed"

# The three chains. Every uuid is a claim re-verified live per run.
CHAINS = [
    {
        "key": "jp",
        "origin_path": "savepages/page_single.html",
        "spec_file": "soil_c5cccae0-81a3-4f6a-82a0-8d7d409f3a9a",
        "spec_artifact": "core_9c6546a6-f193-40d0-81e4-25f14e482b7c",
        "spec_document": "soil_d2905288-2062-4316-9339-aabf356a1b7c",
        "amend_key": "amendment",
        "patch": lambda live: {"amendment": {"why": AMEND_WHY}},
        "source_of": None,
        "prose_markers": ["アッキー", "離婚劇"],
    },
    {
        "key": "en",
        "origin_path": "savepages/page_single_en.html",
        "spec_file": "soil_e61d5412-c937-42d5-8649-ca113248f957",
        "spec_artifact": "core_b00dc933-a82c-4f4a-9f41-63acbed2fb1b",
        "spec_document": "soil_75f6ca74-a4d8-48c0-aa64-823c97a49e54",
        "amend_key": "derivation",
        "patch": None,          # built at runtime: cites the live JP fact
        "source_of": "jp",
        "producer": "claude",
        "prose_markers": ["Akkie and Claire"],
    },
    {
        "key": "enfixed",
        "origin_path": "savepages/page_single_en_fixed.html",
        "spec_file": "soil_316b0571-0b44-4d9f-946b-834e95a2d5fa",
        "spec_artifact": "core_624c687a-375d-49f9-bca0-59bd4ff6b76a",
        "spec_document": "soil_2b469df8-63d4-4d67-8ff8-7579c0c1cfc7",
        "amend_key": "derivation",
        "patch": None,          # built at runtime: cites the live EN fact
        "source_of": "en",
        "producer": "js-xiaomi-zcode",
        "prose_markers": ["Akkie and Claire"],
    },
]
CHAIN_BY_KEY = {c["key"]: c for c in CHAINS}

# Edges (phase C), in mint order. (source_old, target_old) are looked up
# structurally; source_new/target_new resolve to the amended live facts.
EDGES = [
    {"n": 1, "src": "jp", "tgt": "visit"},
    {"n": 2, "src": "en", "tgt": "jp"},
    {"n": 3, "src": "enfixed", "tgt": "en"},
]


class Abort(Exception):
    pass


def uid_plain(uuid: str) -> str:
    return uuid[5:] if uuid.startswith("soil_") else (
        uuid[5:] if uuid.startswith("core_") else uuid)


def uid_prefixed(uuid: str) -> str:
    if uuid.startswith("soil_") or uuid.startswith("core_"):
        return uuid
    return f"soil_{uuid}"


def in_pair(uuid: str) -> tuple:
    """Two-path lookup pair (plain + prefixed both occur in soil)."""
    return (uid_plain(uuid), uid_prefixed(uuid))


def core_api_uuid(uuid: str) -> str:
    """The core_-prefixed form the API layer expects for entity targets
    (entity rows store the bare uuid; /mg adds the prefix in responses)."""
    return uuid if uuid.startswith("core_") else f"core_{uuid}"


# ---------------------------------------------------------------------------
# API (agent-key attribution; the key is never printed)
# ---------------------------------------------------------------------------

def load_agent_env() -> tuple:
    url = os.environ.get("MEMOGARDEN_URL")
    key = os.environ.get("MEMOGARDEN_API_KEY")
    if url and key:
        return url, key
    if not os.path.exists(ENV_FILE):
        raise Abort(f"no MEMOGARDEN_URL/API_KEY in env and {ENV_FILE} missing")
    with open(ENV_FILE, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    url = os.environ.get("MEMOGARDEN_URL")
    key = os.environ.get("MEMOGARDEN_API_KEY")
    if not url or not key:
        raise Abort(f"{ENV_FILE} lacks MEMOGARDEN_URL / MEMOGARDEN_API_KEY")
    return url, key


URL, API_KEY = None, None


def mg(body: dict, timeout: int = 60) -> dict:
    """POST /mg with the agent key; returns result, never prints the key."""
    req = urllib.request.Request(
        URL + "/mg",
        data=json.dumps(body).encode("utf-8"),
        headers={"X-API-Key": API_KEY, "Content-Type": "application/json"},
        method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        envelope = json.load(resp)
    if not envelope.get("ok"):
        raise Abort(f"API {body.get('op')} failed: "
                    f"{envelope.get('error')}")
    return envelope.get("result") or {}


def mg_get(target: str) -> dict:
    return mg({"op": "get", "target": target})


def mg_query_file(origin_path: str) -> list:
    res = mg({"op": "query", "target_type": "fact", "type": "File",
              "filters": {"metadata.origin_path": origin_path}})
    return res.get("results") or []


def mg_query_documents() -> list:
    res = mg({"op": "query", "target_type": "fact", "type": "Document"})
    return res.get("results") or []


# ---------------------------------------------------------------------------
# Direct soil/core reads (RFC-004 data dir; ro URI + query_only)
# ---------------------------------------------------------------------------

def open_ro(path) -> sqlite3.Connection:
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


def resolve_paths(data_dir) -> tuple:
    if data_dir:
        return (os.path.join(data_dir, "soil.db"),
                os.path.join(data_dir, "core.db"))
    from system.host.environment import get_db_path
    return str(get_db_path("soil")), str(get_db_path("core"))


def soil_item(soil_ro, uuid: str):
    """The full item row under the two-path pair, or None."""
    p, pl = in_pair(uuid)
    return soil_ro.execute(
        "SELECT uuid, _type, data, metadata, superseded_by, superseded_at "
        "FROM item WHERE uuid IN (?, ?)", (p, pl)).fetchone()


def core_entity(core_ro, uuid: str):
    """The full entity row under the two-path pair, or None."""
    p, pl = in_pair(uuid)
    return core_ro.execute(
        "SELECT uuid, type, data, superseded_by, superseded_at "
        "FROM entity WHERE uuid IN (?, ?)", (p, pl)).fetchone()


# ---------------------------------------------------------------------------
# Live state derivation (verify-then-write: every pinned uuid re-checked)
# ---------------------------------------------------------------------------

def derive_chain_state(soil_ro, core_ro) -> dict:
    """Per chain: resolve old/new fact uuids, artifact + document state.

    old_live   live fact uuid == spec uuid, key absent -> phase A todo
    amended    live fact uuid != spec uuid, spec row superseded_by ->
               live uuid, key present -> phase A done
    Anything else aborts.
    """
    state = {}
    for chain in CHAINS:
        live_rows = mg_query_file(chain["origin_path"])
        if len(live_rows) != 1:
            raise Abort(
                f"[{chain['key']}] origin_path {chain['origin_path']}: "
                f"{len(live_rows)} LIVE File facts (expect exactly 1)")
        live = live_rows[0]
        live_uuid = live["uuid"]
        spec_row = soil_item(soil_ro, chain["spec_file"])
        if spec_row is None:
            raise Abort(f"[{chain['key']}] spec File {chain['spec_file']} "
                        f"not found in soil")
        key = chain["amend_key"]
        has_key = key in (live.get("metadata") or {})
        old_uuid = spec_row["uuid"]
        old_data = json.loads(spec_row["data"] or "{}")
        old_meta = json.loads(spec_row["metadata"] or "{}")
        old_sha = old_data.get("sha256")

        if uid_plain(live_uuid) == uid_plain(old_uuid):
            if live.get("superseded_by"):
                raise Abort(f"[{chain['key']}] spec File is live but "
                            f"superseded_by set — inconsistent")
            amended = False
            if old_data.get("sha256") != (live.get("data") or {}).get("sha256"):
                raise Abort(f"[{chain['key']}] spec/live sha mismatch")
        else:
            sup_by = spec_row["superseded_by"]
            if not sup_by or uid_plain(sup_by) != uid_plain(live_uuid):
                raise Abort(
                    f"[{chain['key']}] live File {live_uuid} is not the "
                    f"amend successor of spec {old_uuid} (spec superseded_by="
                    f"{sup_by}) — investigate before writing")
            if not has_key:
                raise Abort(
                    f"[{chain['key']}] live successor {live_uuid} lacks the "
                    f"{key!r} metadata key — unexpected amend state")
            amended = True
            new_data = live.get("data") or {}
            if new_data.get("sha256") != old_sha:
                raise Abort(
                    f"[{chain['key']}] amended fact sha {new_data.get('sha256')} "
                    f"!= original {old_sha} — data was not passed verbatim")

        # derivation consistency for already-amended EN/EN-fixed
        if amended and key == "derivation":
            deriv = (live.get("metadata") or {}).get("derivation") or {}
            up = CHAIN_BY_KEY.get(chain["source_of"])
            up_live = state.get(up["key"], {}).get("live_uuid")
            if up_live and uid_plain(deriv.get("source_file") or "") != uid_plain(up_live):
                raise Abort(
                    f"[{chain['key']}] derivation.source_file "
                    f"{deriv.get('source_file')} != live upstream {up_live}")

        # artifact state (core entity)
        art = core_entity(core_ro, chain["spec_artifact"])
        if art is None:
            raise Abort(f"[{chain['key']}] spec Artifact "
                        f"{chain['spec_artifact']} not found in core")
        if art["type"] != "Artifact":
            raise Abort(f"[{chain['key']}] {art['uuid']} is type "
                        f"{art['type']!r}, expect 'Artifact'")
        art_data = json.loads(art["data"] or "{}")
        art_sha = (art_data.get("source") or {}).get("sha256")
        if old_sha and art_sha and uid_plain(art_sha) != uid_plain(old_sha):
            raise Abort(f"[{chain['key']}] artifact sha {art_sha} != fact "
                        f"sha {old_sha} — wrong artifact pinned?")
        art_live = art["superseded_by"] is None

        # document state (soil item)
        doc = soil_item(soil_ro, chain["spec_document"])
        if doc is None:
            raise Abort(f"[{chain['key']}] spec Document "
                        f"{chain['spec_document']} not found in soil")
        if doc["_type"] != "Document":
            raise Abort(f"[{chain['key']}] {doc['uuid']} is _type "
                        f"{doc['_type']!r}, expect 'Document'")
        doc_meta = json.loads(doc["metadata"] or "{}")
        if uid_plain(doc_meta.get("derived_from") or "") != uid_plain(old_uuid):
            raise Abort(f"[{chain['key']}] Document {doc['uuid']} derived_from "
                        f"{doc_meta.get('derived_from')} != File {old_uuid}")

        state[chain["key"]] = {
            "origin_path": chain["origin_path"],
            "old_uuid": old_uuid,
            "live_uuid": live_uuid,
            "amended": amended,
            "old_data": old_data,
            "old_meta": old_meta,
            "old_superseded_by": spec_row["superseded_by"],
            "old_superseded_at": spec_row["superseded_at"],
            "old_sha": old_sha,
            "live_fact_api": live,
            "artifact_uuid": art["uuid"],
            "artifact_live": art_live,
            "artifact_superseded_by": art["superseded_by"],
            "artifact_superseded_at": art["superseded_at"],
            "artifact_row": art,
            "document_uuid": doc["uuid"],
            "document_superseded_by": doc["superseded_by"],
            "document_superseded_at": doc["superseded_at"],
            "document_row": doc,
        }
    return state


def derive_relation_state(soil_ro, state) -> list:
    """Per edge: the old-pair row (todo) or new-pair row (done).

    Before the amend the old and new pairs are the SAME uuids, so the
    new-pair probe is only meaningful for amended chains: a done edge is
    one whose old endpoints no longer hold and whose amended endpoints
    do.
    """
    edges = []
    for edge in EDGES:
        src_chain = CHAIN_BY_KEY[edge["src"]]
        amended_src = state[src_chain["key"]]["amended"]
        old_src = state[src_chain["key"]]["old_uuid"]
        new_src = state[src_chain["key"]]["live_uuid"]
        if edge["tgt"] == "visit":
            old_tgt = new_tgt = PAGEVISIT
            amended_tgt = False
        else:
            tgt_chain = CHAIN_BY_KEY[edge["tgt"]]
            amended_tgt = state[tgt_chain["key"]]["amended"]
            old_tgt = state[tgt_chain["key"]]["old_uuid"]
            new_tgt = state[tgt_chain["key"]]["live_uuid"]

        def row_for(source, target):
            return soil_ro.execute(
                "SELECT uuid, kind, source, source_type, target, target_type, "
                "created_at, evidence, metadata FROM system_relation "
                "WHERE kind = ? AND source IN (?, ?) AND target IN (?, ?)",
                (KIND, *in_pair(source), *in_pair(target))).fetchall()

        old_rows = row_for(old_src, old_tgt)
        pairs_differ = amended_src or amended_tgt
        if len(old_rows) > 1:
            raise Abort(f"edge {edge['n']} ({edge['src']}->{edge['tgt']}): "
                        f"{len(old_rows)} rows on the old pair — ambiguous")
        if old_rows:
            row = old_rows[0]
            edges.append({**edge, "done": False, "row": row,
                          "old_source": row["source"],
                          "old_target": row["target"]})
            continue
        # no row on the old pair: for an amended chain the retarget may
        # already have landed on the new pair; otherwise the edge is lost
        if not pairs_differ:
            raise Abort(f"edge {edge['n']} ({old_src} -> {old_tgt}): no "
                        f"{KIND} row and the chain is not amended — "
                        f"edge lost?")
        new_rows = row_for(new_src, new_tgt)
        if len(new_rows) != 1:
            raise Abort(f"edge {edge['n']} ({edge['src']}->{edge['tgt']}): "
                        f"no row on the old pair and {len(new_rows)} on the "
                        f"new pair (expect 1) — ambiguous state")
        row = new_rows[0]
        if uid_plain(row["source"]) != uid_plain(new_src) or \
           uid_plain(row["target"]) != uid_plain(new_tgt):
            raise Abort(f"edge {edge['n']}: new-pair row endpoints "
                        f"mismatch the amended facts")
        edges.append({**edge, "done": True, "row": row,
                      "old_source": old_src, "old_target": old_tgt})
    return edges


def derive_document_successors(soil_ro, state) -> dict:
    """Live docling Document per amended (new) fact uuid, if minted."""
    successors = {}
    for chain in CHAINS:
        new_uuid = state[chain["key"]]["live_uuid"]
        row = soil_ro.execute(
            """SELECT uuid, _type, metadata FROM item
               WHERE _type = 'Document' AND superseded_by IS NULL
                 AND json_extract(metadata, '$.derived_from') IN (?, ?)
                 AND json_extract(metadata, '$.engine') = 'docling'""",
            in_pair(new_uuid)).fetchall()
        if len(row) > 1:
            raise Abort(f"[{chain['key']}] {len(row)} live docling Documents "
                        f"derive_from {new_uuid} (expect at most 1)")
        successors[chain["key"]] = row[0]["uuid"] if row else None
    return successors


# ---------------------------------------------------------------------------
# Rollback / state logs
# ---------------------------------------------------------------------------

def write_rollback_log(state, edges, nothing_todo=False):
    """COMPLETE pre-state log BEFORE the first mutation; keep-if-exists."""
    os.makedirs(MIG_DIR, exist_ok=True)
    if os.path.exists(ROLLBACK_PATH):
        print(f"rollback log already present, KEPT (covers the original "
              f"full set): {ROLLBACK_PATH}")
        return
    note = (" (run found everything already applied — these are the "
            "current states, no mutation was planned)"
            if nothing_todo else "")
    doc = {
        "script": "refresh_savepage_chains_20261217.py",
        "date": datetime.now(timezone.utc).isoformat(),
        "operation": "savepage chain refresh: amend x3 File facts, forget x3 "
                     "Artifacts, retarget x3 originated_from edges, supersede "
                     "x3 Documents" + note,
        "pre_states": {
            "file_facts": [
                {"key": c["key"], "uuid": state[c["key"]]["old_uuid"],
                 "_type": "File",
                 "data": state[c["key"]]["old_data"],
                 "metadata": state[c["key"]]["old_meta"],
                 "superseded_by": state[c["key"]]["old_superseded_by"],
                 "superseded_at": state[c["key"]]["old_superseded_at"]}
                for c in CHAINS],
            "artifacts": [
                {"key": c["key"], "uuid": state[c["key"]]["artifact_uuid"],
                 "api_uuid": core_api_uuid(state[c["key"]]["artifact_uuid"]),
                 "type": "Artifact",
                 "data": json.loads(state[c["key"]]["artifact_row"]["data"] or "{}"),
                 "superseded_by": state[c["key"]]["artifact_superseded_by"],
                 "superseded_at": state[c["key"]]["artifact_superseded_at"]}
                for c in CHAINS],
            "relations": [
                {"edge": e["n"], "uuid": e["row"]["uuid"], "kind": e["row"]["kind"],
                 "source": e["row"]["source"], "source_type": e["row"]["source_type"],
                 "target": e["row"]["target"], "target_type": e["row"]["target_type"],
                 "created_at": e["row"]["created_at"],
                 "evidence": e["row"]["evidence"], "metadata": e["row"]["metadata"]}
                for e in edges],
            "documents": [
                {"key": c["key"], "uuid": state[c["key"]]["document_uuid"],
                 "_type": "Document",
                 "data": json.loads(state[c["key"]]["document_row"]["data"] or "{}"),
                 "metadata": json.loads(state[c["key"]]["document_row"]["metadata"] or "{}"),
                 "superseded_by": state[c["key"]]["document_superseded_by"],
                 "superseded_at": state[c["key"]]["document_superseded_at"]}
                for c in CHAINS],
            "pagevisit_unchanged": PAGEVISIT,
        },
        "rollback": {
            "A_amend": [
                "UPDATE item SET superseded_by = NULL, superseded_at = NULL "
                "WHERE uuid IN (<old plain>, <old prefixed>);  -- un-supersede",
                "forget <new fact uuid> via /mg (soft-delete the amended fact)",
            ],
            "B_forget": [
                "core.db: UPDATE entity SET superseded_by = NULL, "
                "superseded_at = NULL WHERE uuid = <artifact uuid>",
            ],
            "C_relations": [
                "UPDATE system_relation SET source = <logged source>, "
                "target = <logged target> WHERE uuid = <relation uuid>",
            ],
            "E_documents": [
                "UPDATE item SET superseded_by = NULL, superseded_at = NULL "
                "WHERE uuid IN (<old doc plain>, <old doc prefixed>)",
            ],
        },
    }
    with open(ROLLBACK_PATH, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print(f"rollback log written (complete pre-states, before the first "
          f"mutation): {ROLLBACK_PATH}")


def write_newuuids_log(state, successors):
    """Companion state map: server-minted uuids as phases complete."""
    doc = {
        "script": "refresh_savepage_chains_20261217.py",
        "updated": datetime.now(timezone.utc).isoformat(),
        "file_facts": {c["key"]: state[c["key"]]["live_uuid"] for c in CHAINS},
        "document_successors": successors,
    }
    with open(NEWUUIDS_PATH, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    print(f"new-uuid map updated: {NEWUUIDS_PATH}")


# ---------------------------------------------------------------------------
# Phases
# ---------------------------------------------------------------------------

def patch_for(chain, state) -> dict:
    if chain["patch"] is not None:
        return chain["patch"](state)
    up = CHAIN_BY_KEY[chain["source_of"]]
    upstream = state[up["key"]]["live_uuid"]
    return {"derivation": {
        "producer": chain["producer"],
        "subjectivity": "agent-generated derivation",
        "source_file": upstream,
    }}


def phase_a(state) -> dict:
    """Amend the File facts that still need it; verify each successor."""
    print("\n=== Phase A: amend the 3 File facts (API amend) ===")
    for chain in CHAINS:
        key = chain["key"]
        st = state[key]
        label = f"[{key}]"
        if st["amended"]:
            print(f"{label} SKIP: already amended -> {st['live_uuid']}")
            continue
        old_uuid = st["old_uuid"]
        body = {
            "op": "amend",
            "target": old_uuid,
            "data": st["old_data"],        # REPLACES WHOLESALE — verbatim
            "metadata": patch_for(chain, state),   # MERGES — only new keys
        }
        res = mg(body)
        new_uuid = res.get("uuid")
        if not new_uuid or uid_plain(new_uuid) == uid_plain(old_uuid):
            raise Abort(f"{label} amend response lacks a new uuid: {res}")
        print(f"{label} amended {old_uuid} -> {new_uuid}")
        st["live_uuid"] = new_uuid
        st["amended"] = True
        # post-amend verification
        chk = mg_get(new_uuid)
        meta = chk.get("metadata") or {}
        data = chk.get("data") or {}
        problems = []
        if meta.get("source") != "documents_watch":
            problems.append(f"metadata.source={meta.get('source')!r}")
        if meta.get("origin_path") != chain["origin_path"]:
            problems.append(f"origin_path={meta.get('origin_path')!r}")
        if data.get("sha256") != st["old_sha"]:
            problems.append(f"sha256={data.get('sha256')!r}")
        if not (meta.get("scopes") or []):
            problems.append("scopes missing")
        if chain["amend_key"] not in meta:
            problems.append(f"{chain['amend_key']!r} key not merged")
        if problems:
            raise Abort(f"{label} post-amend verification failed: "
                        + "; ".join(problems))
        print(f"{label} verified: source/origin_path/sha256/scopes/"
              f"{chain['amend_key']} ok")
    return state


def phase_b(state) -> dict:
    """Forget the 3 thin Artifacts (API forget), skipping forgotten ones."""
    print("\n=== Phase B: forget the 3 thin Artifacts (API forget) ===")
    for chain in CHAINS:
        key = chain["key"]
        st = state[key]
        label = f"[{key}]"
        art = st["artifact_uuid"]
        if not st["artifact_live"]:
            print(f"{label} SKIP: artifact {art} already superseded "
                  f"(by {st['artifact_superseded_by']})")
            continue
        mg({"op": "forget", "target": core_api_uuid(art)})
        print(f"{label} forgot artifact {core_api_uuid(art)}")
        st["artifact_live"] = False
    return state


def phase_c(state, edges):
    """Retarget the 3 relation edges inside ONE soil write_txn."""
    print("\n=== Phase C: retarget the 3 originated_from edges "
          "(one write_txn) ===")
    todo = [e for e in edges if not e["done"]]
    for e in edges:
        row = e["row"]
        label = f"edge {e['n']} {e['src']}->{e['tgt']}"
        if e["done"]:
            print(f"  {label}: SKIP: already {row['uuid']} "
                  f"({row['source']} -> {row['target']})")
        else:
            print(f"  {label}: WOULD UPDATE {row['uuid']}")
            print(f"      source {row['source']} -> "
                  f"{state[e['src']]['live_uuid']}")
            new_tgt = (PAGEVISIT if e["tgt"] == "visit"
                       else state[e["tgt"]]["live_uuid"])
            print(f"      target {row['target']} -> {new_tgt}")
    if not todo:
        print("  no-op: all edges already retargeted")
        return 0
    from system.soil import get_soil

    soil_path = PHASE_CTX["soil_path"]
    planned = {e["n"]: (uid_plain(e["row"]["source"]),
                        uid_plain(e["row"]["target"])) for e in todo}
    with get_soil(soil_path) as soil:
        with soil.write_txn() as conn:      # BEGIN IMMEDIATE
            for e in todo:
                # re-read INSIDE the txn; must match the plan
                rows = conn.execute(
                    "SELECT uuid, source, target FROM system_relation "
                    "WHERE uuid = ?", (e["row"]["uuid"],)).fetchall()
                if len(rows) != 1:
                    raise Abort(f"edge {e['n']}: relation row "
                                f"{e['row']['uuid']} vanished inside txn")
                row = rows[0]
                if (uid_plain(row["source"]), uid_plain(row["target"])) \
                        != planned[e["n"]]:
                    raise Abort(f"edge {e['n']}: row drifted between plan "
                                f"and apply ({row['source']} -> "
                                f"{row['target']})")
                new_src = state[e["src"]]["live_uuid"]
                new_tgt = (PAGEVISIT if e["tgt"] == "visit"
                           else state[e["tgt"]]["live_uuid"])
                # canonical prefixed form for changed endpoints; an
                # endpoint whose value is unchanged keeps its stored form
                # (preserve every other column / form the old rows carry)
                new_source = uid_prefixed(new_src)
                new_target = (row["target"]
                              if uid_plain(row["target"]) == uid_plain(new_tgt)
                              else uid_prefixed(new_tgt))
                conn.execute(
                    "UPDATE system_relation SET source = ?, target = ? "
                    "WHERE uuid = ?", (new_source, new_target, row["uuid"]))
                print(f"  edge {e['n']}: UPDATED {row['uuid']} -> "
                      f"source={new_source} target={new_target}")
    return len(todo)


def chain_healed(core_ro, state, successors, key) -> bool:
    if not successors.get(key):
        return False
    new_uuid = state[key]["live_uuid"]
    art = core_ro.execute(
        """SELECT uuid FROM entity WHERE type = 'Artifact'
             AND superseded_by IS NULL
             AND json_extract(data, '$.source.file_uuid') IN (?, ?)""",
        in_pair(new_uuid)).fetchall()
    return len(art) == 1


def all_healed(soil_ro, core_ro, state, successors) -> bool:
    return all(chain_healed(core_ro, state, successors, chain["key"])
               for chain in CHAINS)


def phase_d(soil_ro, core_ro, state, successors, poll_secs):
    """Trigger the ingest heal and poll for the new chains."""
    print("\n=== Phase D: trigger memogarden-docling-ingest.service and "
          "poll for the healed chains ===")
    if all_healed(soil_ro, core_ro, state, successors):
        print("  no-op: all 3 new Artifact+Document chains already present")
        return successors
    print("  start --no-block memogarden-docling-ingest.service "
          "(a timer pass may already be in flight; the poll covers both)")
    proc = subprocess.run(
        ["systemctl", "--user", "start", "--no-block",
         "memogarden-docling-ingest.service"],
        capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"  WARN: systemctl start rc={proc.returncode} "
              f"{proc.stderr.strip()!r} — continuing to poll (the hourly "
              f"timer may still heal)")
    deadline = time.monotonic() + poll_secs
    while True:
        successors = derive_document_successors(soil_ro, state)
        if all_healed(soil_ro, core_ro, state, successors):
            break
        if time.monotonic() >= deadline:
            missing = [chain["key"] for chain in CHAINS
                       if not chain_healed(core_ro, state, successors,
                                           chain["key"])]
            raise Abort(f"phase D poll timed out after {poll_secs}s; still "
                        f"missing chains: {missing} — re-run --apply to "
                        f"resume at phase D (phases A-C skip)")
        time.sleep(15)
    for chain in CHAINS:
        print(f"  [{chain['key']}] healed: Document "
              f"{successors[chain['key']]} + Artifact for fact "
              f"{state[chain['key']]['live_uuid']}")
    return successors


def phase_e(soil_ro, state, successors):
    """Supersede the 3 old Documents with the healed successors."""
    print("\n=== Phase E: supersede the 3 old Documents (one write_txn) ===")
    todo = []
    for chain in CHAINS:
        key = chain["key"]
        st = state[key]
        new_doc = successors.get(key)
        cur = st["document_superseded_by"]
        if new_doc is None:
            raise Abort(f"[{key}] no healed Document to succeed "
                        f"{st['document_uuid']} — phase D incomplete")
        if cur and uid_plain(cur) == uid_plain(new_doc):
            print(f"  [{key}] SKIP: already superseded_by {cur}")
            continue
        if cur:
            raise Abort(f"[{key}] old Document {st['document_uuid']} is "
                        f"superseded by {cur}, not the healed successor "
                        f"{new_doc} — investigate")
        todo.append((key, st, new_doc))
    if not todo:
        print("  no-op: all old Documents already superseded")
        return 0
    from system.soil import get_soil
    from utils import isodatetime

    soil_path = PHASE_CTX["soil_path"]
    now = isodatetime.now()
    with get_soil(soil_path) as soil:
        with soil.write_txn() as conn:      # BEGIN IMMEDIATE
            for key, st, new_doc in todo:
                rows = conn.execute(
                    "SELECT uuid, superseded_by FROM item WHERE uuid = ?",
                    (st["document_uuid"],)).fetchall()
                if len(rows) != 1:
                    raise Abort(f"[{key}] old Document row "
                                f"{st['document_uuid']} vanished inside txn")
                if rows[0]["superseded_by"] is not None:
                    raise Abort(f"[{key}] old Document superseded mid-run "
                                f"by {rows[0]['superseded_by']}")
                # mark_superseded convention: prefixed successor + ISO now
                conn.execute(
                    "UPDATE item SET superseded_by = ?, superseded_at = ? "
                    "WHERE uuid = ?",
                    (uid_prefixed(new_doc), now, rows[0]["uuid"]))
                print(f"  [{key}] superseded {rows[0]['uuid']} -> "
                      f"{uid_prefixed(new_doc)} (superseded_at {now})")
    return len(todo)


# ---------------------------------------------------------------------------
# Post-verify
# ---------------------------------------------------------------------------

def post_verify(soil_ro, core_ro, state, edges, successors) -> tuple:
    failures, lines = [], []
    for chain in CHAINS:
        st = state[chain["key"]]
        new_uuid = st["live_uuid"]

        # 1. new File fact LIVE with merged metadata (API)
        live_rows = mg_query_file(chain["origin_path"])
        ok = len(live_rows) == 1 and \
            uid_plain(live_rows[0]["uuid"]) == uid_plain(new_uuid)
        prob = []
        if ok:
            fact = live_rows[0]
            meta = fact.get("metadata") or {}
            data = fact.get("data") or {}
            if fact.get("superseded_by"):
                prob.append("not live")
            if meta.get("source") != "documents_watch":
                prob.append(f"source={meta.get('source')!r}")
            if meta.get("origin_path") != chain["origin_path"]:
                prob.append(f"origin_path={meta.get('origin_path')!r}")
            if data.get("sha256") != st["old_sha"]:
                prob.append("sha256 changed")
            if not (meta.get("scopes") or []):
                prob.append("scopes missing")
            if chain["amend_key"] not in meta:
                prob.append(f"{chain['amend_key']} key missing")
        else:
            prob.append(f"live query returned "
                        f"{[r['uuid'] for r in live_rows]}")
        if prob:
            failures.append(f"1.[{chain['key']}] new File fact: " + "; ".join(prob))
        else:
            lines.append(f"1.[{chain['key']}] new File fact {new_uuid} LIVE, "
                         f"merged metadata ok")

        # 2. old File fact superseded by the new uuid (soil)
        row = soil_item(soil_ro, st["old_uuid"])
        if row is None or not row["superseded_by"]:
            failures.append(f"2.[{chain['key']}] old fact not superseded")
        elif uid_plain(row["superseded_by"]) != uid_plain(new_uuid):
            failures.append(f"2.[{chain['key']}] old fact superseded_by "
                            f"{row['superseded_by']} != {new_uuid}")
        else:
            lines.append(f"2.[{chain['key']}] old fact superseded_by "
                         f"{row['superseded_by']} ok")

        # 3. old Artifact superseded (forgotten) (core)
        art = core_entity(core_ro, st["artifact_uuid"])
        if art is None or art["superseded_by"] is None:
            failures.append(f"3.[{chain['key']}] artifact "
                            f"{st['artifact_uuid']} not forgotten")
        else:
            lines.append(f"3.[{chain['key']}] artifact superseded_by "
                         f"{art['superseded_by']} ok")

        # 4. new Document: preprocess=srcdoc_flatten + derived_from=new (soil)
        doc_uuid = successors.get(chain["key"])
        doc_rows = soil_ro.execute(
            """SELECT uuid, metadata FROM item
               WHERE _type = 'Document' AND superseded_by IS NULL
                 AND json_extract(metadata, '$.derived_from') IN (?, ?)""",
            in_pair(new_uuid)).fetchall()
        if len(doc_rows) != 1:
            failures.append(f"4.[{chain['key']}] {len(doc_rows)} live "
                            f"Documents derive_from {new_uuid} (expect 1)")
        else:
            dmeta = json.loads(doc_rows[0]["metadata"] or "{}")
            if dmeta.get("preprocess") != "srcdoc_flatten":
                failures.append(f"4.[{chain['key']}] preprocess="
                                f"{dmeta.get('preprocess')!r}")
            elif not doc_uuid or uid_plain(doc_uuid) != uid_plain(doc_rows[0]["uuid"]):
                failures.append(f"4.[{chain['key']}] successor map out of "
                                f"sync ({doc_uuid})")
            else:
                lines.append(f"4.[{chain['key']}] Document "
                             f"{doc_rows[0]['uuid']} preprocess="
                             f"srcdoc_flatten, derived_from ok")

        # 5. new Artifact LIVE with story prose (core)
        arts = core_ro.execute(
            """SELECT uuid, data FROM entity WHERE type = 'Artifact'
                 AND superseded_by IS NULL
                 AND json_extract(data, '$.source.file_uuid') IN (?, ?)""",
            in_pair(new_uuid)).fetchall()
        if len(arts) != 1:
            failures.append(f"5.[{chain['key']}] {len(arts)} live Artifacts "
                            f"for {new_uuid} (expect 1)")
        else:
            content = (json.loads(arts[0]["data"] or "{}")).get("content") or ""
            hits = [m for m in chain["prose_markers"] if m in content]
            if not hits:
                failures.append(f"5.[{chain['key']}] content lacks all prose "
                                f"markers {chain['prose_markers']} "
                                f"(len {len(content)})")
            else:
                lines.append(f"5.[{chain['key']}] Artifact {arts[0]['uuid']} "
                             f"prose ok ({hits[0]!r}; content "
                             f"{len(content)} chars)")

        # 6. originated_from edges on the NEW facts (API surface + soil)
        api_fact = (mg_query_file(chain["origin_path"]) or [{}])[0]
        api_rels = api_fact.get("relations") or []
        want_tgt = (PAGEVISIT if chain["key"] == "jp"
                    else state[CHAIN_BY_KEY[chain["source_of"]]["key"]]["live_uuid"])
        hit = any(r.get("relation_type") == KIND and
                  uid_plain(r.get("target") or "") == uid_plain(want_tgt)
                  for r in api_rels)
        soil_edge = soil_ro.execute(
            "SELECT uuid FROM system_relation WHERE kind = ? "
            "AND source IN (?, ?) AND target IN (?, ?)",
            (KIND, *in_pair(new_uuid), *in_pair(want_tgt))).fetchall()
        if not hit or len(soil_edge) != 1:
            failures.append(f"6.[{chain['key']}] {KIND} edge -> {want_tgt}: "
                            f"api={hit}, soil rows={len(soil_edge)}")
        else:
            lines.append(f"6.[{chain['key']}] {KIND} edge -> "
                         f"{want_tgt} ok ({soil_edge[0]['uuid']})")

    # 7. old Documents superseded by the healed successors (soil)
    for chain in CHAINS:
        st = state[chain["key"]]
        new_doc = successors.get(chain["key"])
        row = soil_item(soil_ro, st["document_uuid"])
        if row is None or not row["superseded_by"]:
            failures.append(f"7.[{chain['key']}] old Document not superseded")
        elif not new_doc or uid_plain(row["superseded_by"]) != uid_plain(new_doc):
            failures.append(f"7.[{chain['key']}] old Document superseded_by "
                            f"{row['superseded_by']} != {new_doc}")
        else:
            lines.append(f"7.[{chain['key']}] old Document superseded_by "
                         f"{row['superseded_by']} ok")

    # 8. change_log rows for the soil mutations
    rel_uuids = [e["row"]["uuid"] for e in edges]
    rel_logged = soil_ro.execute(
        "SELECT COUNT(DISTINCT uuid) c FROM change_log "
        "WHERE tbl = 'system_relation' AND kind = 'update' "
        "AND uuid IN (%s)" % ",".join("?" * len(rel_uuids)),
        rel_uuids).fetchone()["c"]
    if rel_logged != len(rel_uuids):
        failures.append(f"8. relation retarget change_log rows "
                        f"{rel_logged} != {len(rel_uuids)}")
    else:
        lines.append(f"8. change_log 'update' rows for retargeted edges: "
                     f"{rel_logged}/{len(rel_uuids)}")
    doc_uuids = [state[c["key"]]["document_uuid"] for c in CHAINS]
    doc_logged = soil_ro.execute(
        "SELECT COUNT(DISTINCT uuid) c FROM change_log "
        "WHERE tbl = 'item' AND kind = 'update' "
        "AND uuid IN (%s)" % ",".join("?" * len(doc_uuids)),
        doc_uuids).fetchone()["c"]
    if doc_logged != len(doc_uuids):
        failures.append(f"8. document supersession change_log rows "
                        f"{doc_logged} != {len(doc_uuids)}")
    else:
        lines.append(f"8. change_log 'update' rows for superseded "
                     f"Documents: {doc_logged}/{len(doc_uuids)}")
    file_uuids = [state[c["key"]]["old_uuid"] for c in CHAINS]
    file_logged = soil_ro.execute(
        "SELECT COUNT(DISTINCT uuid) c FROM change_log "
        "WHERE tbl = 'item' AND kind = 'update' "
        "AND uuid IN (%s)" % ",".join("?" * len(file_uuids)),
        file_uuids).fetchone()["c"]
    lines.append(f"   informational: change_log 'update' rows for the "
                 f"3 amended-away File facts: {file_logged}/3")
    return failures, lines


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

PHASE_CTX = {}


def print_plan(state, edges, successors):
    print("\n--- PLAN (dry) ---")
    for chain in CHAINS:
        st = state[chain["key"]]
        amended = "DONE" if st["amended"] else "TODO"
        print(f"[{chain['key']}] File {st['old_uuid']}")
        print(f"    A amend: {amended}"
              + (f" -> {st['live_uuid']}" if st["amended"]
                 else " -> new uuid minted by the API at apply time"))
        if not st["amended"]:
            print(f"       metadata patch: {json.dumps(patch_for(chain, state), ensure_ascii=False)}")
            print(f"       data passed verbatim: {sorted(st['old_data'].keys())}"
                  f" (sha256 {st['old_sha'][:12]}…)")
        print(f"    B forget Artifact {core_api_uuid(st['artifact_uuid'])} "
              f"(stored bare: {st['artifact_uuid']}): "
              f"{'DONE (superseded)' if not st['artifact_live'] else 'TODO'}")
        print(f"    D healed Document: "
              + (successors.get(chain["key"]) or "PENDING phase D"))
        print(f"    E supersede Document {st['document_uuid']}: "
              + ("DONE" if st["document_superseded_by"] else "TODO")
              + (f" -> {st['document_superseded_by']}"
                 if st["document_superseded_by"] else ""))
    for e in edges:
        row = e["row"]
        print(f"edge {e['n']} {e['src']}->{e['tgt']}: "
              + ("DONE " if e["done"] else "TODO ") + row["uuid"]
              + f" ({row['source']} -> {row['target']})")
    print(f"PageVisit target (unchanged): {PAGEVISIT}")
    print(f"rollback log: {ROLLBACK_PATH} "
          f"({'present' if os.path.exists(ROLLBACK_PATH) else 'will be written before the first mutation'})")


def main(argv=None) -> int:
    global URL, API_KEY
    ap = argparse.ArgumentParser(
        description="Refresh the 3 save-page extraction chains (amend "
                    "Files, forget thin Artifacts, retarget edges, heal, "
                    "supersede Documents; dry plan by default)")
    ap.add_argument("--apply", action="store_true",
                    help="apply all phases, then post-verify")
    ap.add_argument("--poll-secs", type=int, default=240,
                    help="phase D poll budget (default 240)")
    ap.add_argument("--data-dir", default=None,
                    help="override memogarden data dir (default: the "
                         "RFC-004 resolution via system.host.environment)")
    args = ap.parse_args(argv)

    URL, API_KEY = load_agent_env()
    print(f"memogarden API: {URL} (agent key loaded, not shown)")
    soil_path, core_path = resolve_paths(args.data_dir)
    for p in (soil_path, core_path):
        if not os.path.exists(p):
            print(f"FATAL: {p} not found", file=sys.stderr)
            return 2
    PHASE_CTX["soil_path"] = soil_path
    print(f"soil: {soil_path}\ncore: {core_path}")

    soil_ro, core_ro = open_ro(soil_path), open_ro(core_path)

    try:
        # verify-then-write: re-derive EVERYTHING live
        state = derive_chain_state(soil_ro, core_ro)
        edges = derive_relation_state(soil_ro, state)
        successors = derive_document_successors(soil_ro, state)
        visit = mg_get(PAGEVISIT)
        if PAGEVISIT_URL_MARKER not in ((visit.get("data") or {}).get("url") or ""):
            raise Abort(f"PageVisit {PAGEVISIT} url lacks "
                        f"{PAGEVISIT_URL_MARKER!r}")

        all_amended = all(state[c["key"]]["amended"] for c in CHAINS)
        all_forgotten = all(not state[c["key"]]["artifact_live"] for c in CHAINS)
        all_retgt = all(e["done"] for e in edges)
        healed = all_healed(soil_ro, core_ro, state, successors)
        all_superseded = all(state[c["key"]]["document_superseded_by"]
                             for c in CHAINS)
        if all_amended and all_forgotten and all_retgt and healed \
                and all_superseded:
            print("\nno-op: every phase already applied; running "
                  "post-verify only.")

        if not args.apply:
            print_plan(state, edges, successors)
            print("\nDRY: re-run with --apply to execute phases A-F "
                  "(rollback log -> "
                  f"{ROLLBACK_PATH})")
            soil_ro.close()
            core_ro.close()
            return 0

        write_rollback_log(
            state, edges,
            nothing_todo=(all_amended and all_forgotten and all_retgt
                          and healed and all_superseded))

        state = phase_a(state)
        state = phase_b(state)
        n_edges = phase_c(state, edges)
        successors = phase_d(soil_ro, core_ro, state, successors,
                             args.poll_secs)
        write_newuuids_log(state, successors)
        n_docs = phase_e(soil_ro, state, successors)

        soil_ro.close()
        core_ro.close()
        # F: fresh connections + API reads
        soil_ro, core_ro = open_ro(soil_path), open_ro(core_path)
        failures, lines = post_verify(soil_ro, core_ro, state, edges,
                                      successors)
        print("\n=== Phase F: post-verify ===")
        for line in lines:
            print("  " + line)
        if failures:
            print(f"FAILURES ({len(failures)}):")
            for f in failures:
                print(f"  - {f}")
            return 1
        print(f"\nAPPLY SUMMARY: {len(CHAINS)} chains refreshed; edges "
              f"retargeted this run: {n_edges}; documents superseded this "
              f"run: {n_docs}")
        print("ALL CHECKS PASSED")
        return 0
    except Abort as exc:
        print(f"ABORT: {exc}", file=sys.stderr)
        return 1
    finally:
        try:
            soil_ro.close()
            core_ro.close()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
