#!/usr/bin/env python3
"""Smoke test for build_trees.py — temp sqlite DBs, live DBs never touched.

Builds the minimal soil/core schema, inserts a Triage/Finances/Household
scope trio plus twelve hand-computed scenarios (gold trees, pool singles,
[]-clears, derivation gate, conflicts, multi-origin graft, entity/legacy
exclusions), runs build_trees.build() once, and asserts the exact outcome.
Stdlib only at the top level; runs under the server venv because
build_trees imports api.provenance + utils.
"""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

import build_trees  # noqa: E402

TS = "2026-12-01T00:00:00+00:00"

SCHEMA = """
CREATE TABLE item (uuid TEXT PRIMARY KEY, _type TEXT, canonical_at TEXT,
                   realized_at TEXT, data TEXT, metadata TEXT,
                   superseded_by TEXT);
CREATE TABLE system_relation (source TEXT, target TEXT, kind TEXT);
CREATE TABLE entity (uuid TEXT, type TEXT, created_at TEXT, data TEXT,
                     superseded_by TEXT);
"""


def insert_item(con, uuid, _type, data, metadata):
    con.execute(
        "INSERT INTO item (uuid, _type, canonical_at, realized_at, data,"
        " metadata, superseded_by) VALUES (?, ?, ?, ?, ?, ?, NULL)",
        (uuid, _type, TS, TS, json.dumps(data), json.dumps(metadata)))


def insert_entity(con, uuid, type_, data):
    con.execute(
        "INSERT INTO entity (uuid, type, created_at, data, superseded_by)"
        " VALUES (?, ?, ?, ?, NULL)",
        (uuid, type_, TS, json.dumps(data)))


def insert_rel(con, source, target, kind):
    con.execute(
        "INSERT INTO system_relation (source, target, kind) VALUES (?, ?, ?)",
        (source, target, kind))


def read_jsonl(path):
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def main():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        soil = sqlite3.connect(str(td / "soil.db"))
        soil.row_factory = sqlite3.Row
        soil.executescript(SCHEMA)
        core = sqlite3.connect(str(td / "core.db"))
        core.row_factory = sqlite3.Row
        core.executescript(SCHEMA)

        # scopes
        insert_entity(core, "t-uuid", "Scope",
                      {"label": "Triage / Untrusted"})
        insert_entity(core, "fin-uuid", "Scope", {"label": "Finances"})
        insert_entity(core, "hh-uuid", "Scope", {"label": "Household"})

        # 1. TREE GOLD + content lane: email -> file -> docling doc -> artifact
        insert_item(soil, "E1", "Email",
                    {"from_address": "Bank <b@x.com>",
                     "title": "Statement October",
                     "description": "<p>Your monthly statement is ready. "
                                    "Balance details inside.</p>"},
                    {"scopes": ["fin-uuid"]})
        insert_item(soil, "F1", "File",
                    {"filename": "statement_oct.pdf"},
                    {"scopes": ["fin-uuid"]})
        insert_rel(soil, "F1", "E1", "contained_by")
        insert_item(soil, "Doc1", "Document",
                    {"title": "Statement October"},
                    {"scopes": ["fin-uuid"], "engine": "docling"})
        insert_rel(soil, "Doc1", "F1", "result_of")
        insert_entity(core, "ART1", "Artifact",
                      {"label": "statement_oct.md",
                       "content": "Senoko ELECTRICITY TAX INVOICE total "
                                  "amount payable ...",
                       "scopes": ["fin-uuid"],
                       "source": {"file_uuid": "F1",
                                  "document_uuid": "Doc1"}})

        # 2. POOL SINGLE: triage-stamped file with no edges
        insert_item(soil, "F2", "File",
                    {"filename": "random_download.pdf"},
                    {"scopes": ["t-uuid"]})

        # 3. []-CLEARED TREE: explicit empty scopes KEY on both members
        insert_item(soil, "E3", "Email",
                    {"from_address": "news@x.com", "title": "Weekly digest",
                     "description": "unsubscribe anytime"},
                    {"scopes": []})
        insert_item(soil, "F3", "File", {"filename": "banner.png"},
                    {"scopes": []})
        insert_rel(soil, "F3", "E3", "contained_by")

        # 4. DERIVING TREE: docling document still missing its artifact
        insert_item(soil, "E5", "Email",
                    {"from_address": "scan@x.com", "title": "scan in flight",
                     "description": "attached"},
                    {"scopes": ["t-uuid"]})
        insert_item(soil, "F5", "File", {"filename": "scan.pdf"},
                    {"scopes": ["t-uuid"]})
        insert_rel(soil, "F5", "E5", "contained_by")
        insert_item(soil, "Doc5", "Document", {"title": "scan in flight"},
                    {"scopes": ["t-uuid"], "engine": "docling"})
        insert_rel(soil, "Doc5", "F5", "result_of")

        # 5. CONFLICT: origin Finances + member still in Triage (§4.4)
        insert_item(soil, "E4", "Email",
                    {"from_address": "Bank <b@x.com>",
                     "title": "Statement November", "description": "stmt"},
                    {"scopes": ["fin-uuid"]})
        insert_item(soil, "F4", "File", {"filename": "scan.pdf"},
                    {"scopes": ["t-uuid"]})
        insert_rel(soil, "F4", "E4", "contained_by")

        # 6. MULTI-ORIGIN GRAFT: one file filed under two Finances emails
        insert_item(soil, "A", "Email",
                    {"from_address": "a@x.com", "title": "graft left",
                     "description": "l"}, {"scopes": ["fin-uuid"]})
        insert_item(soil, "B", "Email",
                    {"from_address": "b@x.com", "title": "graft right",
                     "description": "r"}, {"scopes": ["fin-uuid"]})
        insert_item(soil, "X", "File", {"filename": "shared.pdf"},
                    {"scopes": ["fin-uuid"]})
        insert_rel(soil, "X", "A", "contained_by")
        insert_rel(soil, "X", "B", "contained_by")

        # 7. ENTITY ORIGIN EXCLUDED: triage ConversationLog is outside the
        #    fact universe — chats follow chat heuristics, not this ontology
        insert_entity(core, "cl-1", "ConversationLog",
                      {"title": "chat", "scopes": ["t-uuid"]})

        # 8. NEVER-LABELED SINGLE EXCLUDED (pre-policy legacy)
        insert_item(soil, "F9", "File", {"filename": "legacy.pdf"}, {})

        # 9. []-SINGLE GOLD: explicit empty scopes on a single
        insert_item(soil, "F10", "File", {"filename": "cleared.txt"},
                    {"scopes": []})

        # 10. GOLD SINGLE: Household email
        insert_item(soil, "E11", "Email",
                    {"from_address": "hdb@x.com", "title": "Flat matters",
                     "description": "renovation schedule"},
                    {"scopes": ["hh-uuid"]})

        # 11. CONFLICT (origin triage + member labeled): triage origin can't
        #     lend authority and the Finances member breaks vote uniformity
        insert_item(soil, "E12", "Email",
                    {"from_address": "x@x.com", "title": "misc",
                     "description": "d"}, {"scopes": ["t-uuid"]})
        insert_item(soil, "F12", "File", {"filename": "bill.pdf"},
                    {"scopes": ["fin-uuid"]})
        insert_rel(soil, "F12", "E12", "contained_by")

        # 11b. TRUE LEGACY-CASCADE: never-labeled origin, labeled member —
        #      rule b fires (votes = [Finances] only)
        insert_item(soil, "E13", "Email",
                    {"from_address": "bank@x.com", "title": "Statement June",
                     "description": "balance 123.45"}, {})
        insert_item(soil, "F13", "File", {"filename": "stmt_jun.pdf"},
                    {"scopes": ["fin-uuid"]})
        insert_rel(soil, "F13", "E13", "contained_by")

        soil.commit()
        core.commit()

        out = td / "out"
        build_trees.build(soil, core, out)

        gold = read_jsonl(out / "gold_trees.jsonl")
        pool = read_jsonl(out / "pool_trees.jsonl")
        manifest = json.loads((out / "tree_manifest.json").read_text())
        stats = manifest["stats"]
        print(f"stats: {stats}")
        by_uuid = {g["uuid"]: g for g in gold}

        # 1. TREE GOLD + content lane
        s1 = by_uuid.get("soil_E1")
        assert s1 is not None, "scenario 1: soil_E1 missing from gold"
        assert s1["label"] == "Finances", s1
        assert s1["member_count"] == 4, s1
        assert "Senoko" in s1["content"], s1
        assert s1["origins"] == ["soil_E1"], s1
        assert s1["sender"] == "Bank <b@x.com>", s1
        assert s1["subject"] == "Statement October", s1
        assert "monthly statement" in s1["body"], s1  # HTML stripped
        assert s1["split"] == "train", s1  # manual classes never go to eval
        assert manifest["trees"]["soil_E1"]["members"] == sorted(
            ["soil_E1", "soil_F1", "soil_Doc1", "core_ART1"])
        assert manifest["member_to_origin"]["core_ART1"] == "soil_E1"
        print("PASS 1  tree gold + content lane (email->file->doc->artifact)")

        # 2. POOL SINGLE
        assert any(p["uuid"] == "soil_F2" for p in pool), pool
        assert not any(g["uuid"] == "soil_F2" for g in gold)
        p2 = next(p for p in pool if p["uuid"] == "soil_F2")
        assert p2["filename"] == "random_download.pdf", p2
        print("PASS 2  pool single (triage-stamped file)")

        # 3. []-CLEARED TREE
        s3 = by_uuid.get("soil_E3")
        assert s3 is not None and s3["label"] == "unclassified", s3
        print("PASS 3  []-cleared tree -> unclassified gold")

        # 4. DERIVING TREE: excluded from gold AND pool
        assert stats["deriving"] == 1, stats
        assert not any(r["uuid"] == "soil_E5" for r in gold + pool)
        print("PASS 4  deriving tree gated out (stats.deriving == 1)")

        # 5. CONFLICT: not gold, not pool
        assert not any(r["uuid"] == "soil_E4" for r in gold + pool)
        assert stats["review_conflict"] == 2, stats  # scenarios 5 + 11
        print("PASS 5  origin-Finances + member-Triage -> review_conflict")

        # 6. MULTI-ORIGIN GRAFT
        s6 = by_uuid.get("soil_A")
        assert s6 is not None and s6["label"] == "Finances", s6
        assert s6["origins"] == ["soil_A", "soil_B"], s6
        assert s6["member_count"] == 3, s6
        assert manifest["member_to_origin"]["soil_X"] == "soil_A"
        print("PASS 6  multi-origin graft -> one tree, canon=min(origins)")

        # 7. ENTITY ORIGIN EXCLUDED: pool stays chat-free
        assert not any(p["uuid"] == "core_cl-1" for p in pool)
        assert "core_cl-1" not in manifest["member_to_origin"]
        print("PASS 7  ConversationLog entity origin excluded")

        # 8. NEVER-LABELED SINGLE EXCLUDED
        assert not any(r["uuid"] == "soil_F9" for r in gold + pool)
        print("PASS 8  never-labeled single excluded")

        # 9. []-SINGLE GOLD
        s9 = by_uuid.get("soil_F10")
        assert s9 is not None and s9["label"] == "unclassified", s9
        print("PASS 9  []-single -> unclassified gold")

        # 10. GOLD SINGLE
        s10 = by_uuid.get("soil_E11")
        assert s10 is not None and s10["label"] == "Household", s10
        print("PASS 10  Household single gold")

        # 11. CONFLICT (origin triage + member labeled)
        assert not any(r["uuid"] == "soil_E12" for r in gold + pool)
        print("PASS 11  origin-Triage + member-Finances -> review_conflict")

        # 11b. TRUE LEGACY-CASCADE
        s11b = by_uuid.get("soil_E13")
        assert s11b is not None and s11b["label"] == "Finances", s11b
        assert manifest["member_to_origin"]["soil_F13"] == "soil_E13"
        print("PASS 11b  never-labeled origin + Finances votes -> rule b gold")

        # totals + exact stats (catches scenarios leaking into wrong buckets)
        assert len(gold) == 6, sorted(by_uuid)
        assert len(pool) == 1, pool
        assert stats == {
            "deriving": 1,            # scenario 4
            "gold_Finances": 3,       # 1, 6, 11b
            "gold_unclassified": 2,   # 3, 9
            "gold_Household": 1,      # 10
            "review_conflict": 2,     # 5, 11
            "pool_singles": 1,        # 2
        }, stats
        print("PASS totals  gold=6 pool=1, stats exact match")

    print("SMOKE OK")


if __name__ == "__main__":
    main()
