#!/usr/bin/env python3
"""Build the RFC-017 P3 tree-level triage dataset from live DBs (read-only).

Unit change (r9 -> RFC-017 P3): the decision model's unit is no longer the
individual soil item but the provenance tree — one recommendation per tree,
gold keyed by the tree's canonical origin, eval at tree granularity. The
canonical graph comes from the api: `api.provenance._load_graph` (typed
universe + contained_by/result_of/derived_from/source-pointer edges), so
this script MUST run under the server venv
(`~/memogarden/memogarden-api/.venv/bin/python`) which has api/system/utils
installed; a sys.path fallback covers venvs that only ship system/utils.

Outputs (triage-model/data/):
  gold_trees.jsonl   one record per gold tree (label + text lanes + split)
  pool_trees.jsonl   one record per undecided tree (production run targets)
  tree_manifest.json generated_at, stats, tree->aliases/members map and
                     member->canonical-origin map (eval joins, tree rollups)

Gold rules, in order (a member is "TRIAGE"/"UNCLASSIFIED"/manual-label/None
by decision_state):
  a. origin authority — every origin carries the SAME manual class and no
     member vote contradicts it (§4.4: a decided tree with a member still
     in Triage is a conflict; a member holding a different stamp is a pin,
     and pins are never predicted, §4.8) -> that class.
  b. legacy per-item cascade — no manual origin, but every vote is the same
     manual class (origins may be never-labeled legacy) -> that class.
  c. cleared tree — only UNCLASSIFIED votes (explicit `[]`, no Triage, no
     manual anywhere) -> "unclassified".

Pool: trees that decided nothing but are fully evaluable — uniform-Triage
(undecided), all members resolved, no conflicts. Uniform-decided trees that
produced no gold are skipped (not queue material). The §4.5 deriving gate
blocks a tree entirely while a non-parked Document lacks its Artifact.

Representative per tree: canonical origin = min(prefixed origins); text
lanes from that origin (sender/subject/body or filename, 512B contract);
content from the shallowest-then-newest Artifact in the tree — the document
body the operator actually read.

Entity origins (chats/calendars/tasks) are OUT of scope: their scope space
follows the operator's chat heuristics, not the document ontology.
"""
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict, deque
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).parent
# Fallback for venvs that have system/utils but not an installed `api`:
# the sibling checkout lives next to the workspace root this script sits in.
sys.path.insert(0, str(HERE.parent / "memogarden-api"))

from api import provenance  # noqa: E402
from utils import isodatetime, uid  # noqa: E402

SOIL = Path.home() / ".local/share/memogarden/soil.db"
CORE = Path.home() / ".local/share/memogarden/core.db"
OUT = HERE / "data"
N_BYTES = 512
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
MANUAL = ("Household", "Personal", "Finances", "NS")


def clean(text, n=N_BYTES):
    """Same contract as ontology.clean: strip HTML, collapse ws, truncate."""
    if not text:
        return ""
    if "<" in text and ">" in text:
        text = TAG_RE.sub(" ", text)
    return WS_RE.sub(" ", text).strip()[:n]


def is_deriving(members, children_of, component):
    """§4.5 gate mirror: a non-parked Document without its Artifact successor
    means derivation is still in flight — the tree may keep growing."""
    for c in component:
        m = members[c]
        if m["type"] != "Document" or m.get("engine") == "manual":
            continue
        if not any(members[x]["type"] == "Artifact"
                   for x in children_of.get(c, ())):
            return True
    return False


def decision_state(prefixed, members, triage_uuid, scope_labels,
                   has_scopes_key):
    """Per-member decision: manual label / TRIAGE / UNCLASSIFIED / None.

    scope uuids -> operator labels; uniform-Triage -> "TRIAGE"; explicit
    `[]` -> "UNCLASSIFIED"; scopes key absent -> None (never-labeled legacy,
    not a decision).
    """
    scopes = members[prefixed]["scopes"]
    if scopes:
        non_triage = [s for s in scopes if s != triage_uuid]
        if non_triage:
            return scope_labels.get(non_triage[0], non_triage[0])
        return "TRIAGE"
    if has_scopes_key.get(prefixed):
        return "UNCLASSIFIED"
    return None


def undecided_predicate(component, members, triage_uuid):
    """Lockstep with resolve_provenance_trees: undecided == no member
    anywhere carries a real (non-Triage) scope."""
    return not any(
        s != triage_uuid
        for c in component
        for s in members[c]["scopes"]
    )


def effective_scope(prefixed, members, triage_uuid, scope_labels):
    """Pool-vote view of a member: None (no scopes) / "Triage" / label."""
    scopes = members[prefixed]["scopes"]
    if not scopes:
        return None
    non_triage = [s for s in scopes if s != triage_uuid]
    if not non_triage:
        return provenance.TRIAGE_MARK
    return scope_labels.get(non_triage[0], non_triage[0])


def origin_bundle(con, prefixed):
    """Text lanes for the canonical origin (512B contract, r9 shape)."""
    # soil item.uuid IS stored with the soil_ prefix (round-4 gotcha, also
    # flagged in extend_train_cache): query AS-GIVEN first, bare form as
    # the fallback — stripping first silently misses every row and leaves
    # all text lanes empty.
    row = con.execute(
        "SELECT _type, data FROM item WHERE uuid=?", (prefixed,)
    ).fetchone()
    if row is None:
        row = con.execute(
            "SELECT _type, data FROM item WHERE uuid=?",
            (uid.strip_prefix(prefixed),),
        ).fetchone()
    if row is None:
        return {}
    d = json.loads(row["data"] or "{}")
    if row["_type"] == "Email":
        return {
            "sender": d.get("from_address", "") or "",
            "subject": (d.get("title", "") or "")[:200],
            "body": clean(d.get("description", "")),
        }
    if row["_type"] == "File":
        return {"filename": d.get("filename", "") or d.get("title", "") or ""}
    return {"filename": d.get("title", "") or ""}


def make_record(canon, origins_list, component, members, children_of,
                artifact_content, con):
    """Tree record: identity + text lanes + representative document body."""
    # Derivation depth: min hops from any origin, BFS downward (same walk
    # the resolver uses for member views).
    depth = {}
    bfs = deque((o, 0) for o in origins_list)
    while bfs:
        node, hops = bfs.popleft()
        if node in depth and depth[node] <= hops:
            continue
        depth[node] = hops
        for child in children_of.get(node, ()):
            bfs.append((child, hops + 1))

    # Representative content: shallowest Artifact, newest within that depth
    # (stable min over a created_at-descending sort = depth asc, created desc).
    artifacts = [c for c in component if members[c]["type"] == "Artifact"]
    content = ""
    if artifacts:
        ranked = sorted(
            artifacts,
            key=lambda a: artifact_content.get(a, {}).get("created_at") or "",
            reverse=True,
        )
        best = min(ranked, key=lambda a: depth.get(a, 99))
        content = clean(artifact_content.get(best, {}).get("content"))

    rec = {
        "uuid": canon,
        "type": members[canon]["type"],
        "origins": sorted(origins_list),
        "member_count": len(component),
        "canonical_at": max(
            (members[c].get("canonical_at") or "" for c in component),
            default="",
        ),
    }
    rec.update(origin_bundle(con, canon))
    rec["content"] = content
    return rec


def _bucket_key(rec):
    """Leakage-aware template bucket (r9 idiom, per tree)."""
    sender = (rec.get("sender") or "").split("<")[-1].strip(">").lower()
    subj = re.sub(r"re:|fwd:|\d{2,}", "", (rec.get("subject") or ""),
                  flags=re.I).strip().lower()[:80]
    return f"{sender}|{subj}" if subj else rec["uuid"]


def build(soil_conn, core_conn, out_dir: Path) -> dict:
    """Steps 2-16 over open read-only connections; returns a summary dict."""
    out_dir.mkdir(parents=True, exist_ok=True)

    # ---- triage scope uuid (deployment-specific) -------------------------
    row = core_conn.execute(
        "SELECT uuid FROM entity WHERE type='Scope' "
        "AND json_extract(data,'$.label')='Triage / Untrusted' "
        "AND superseded_by IS NULL"
    ).fetchone()
    if row is None:
        raise SystemExit(
            "triage-model: Triage / Untrusted scope not found in core db")
    triage_uuid = row["uuid"]
    print(f"triage scope: {triage_uuid}")

    # ---- canonical graph + lookup tables ---------------------------------
    members, parent_of = provenance._load_graph(soil_conn, core_conn)
    edged = len(set(parent_of) | set().union(*parent_of.values())) \
        if parent_of else 0
    print(f"universe: {len(members)} members, {edged} edged")

    scope_labels = {}
    for row in core_conn.execute(
        "SELECT uuid, data FROM entity WHERE type='Scope' "
        "AND superseded_by IS NULL"
    ):
        scope_labels[row["uuid"]] = \
            json.loads(row["data"] or "{}").get("label") or row["uuid"]

    # _load_graph normalizes member scopes so absent == explicit-[]; the
    # gold rules need the distinction ([] is a decision, absent is legacy).
    has_scopes_key = {}
    for row in soil_conn.execute(
        "SELECT uuid, (json_extract(metadata,'$.scopes') IS NOT NULL) "
        "AS has_key FROM item WHERE superseded_by IS NULL "
        "AND _type IN (?, ?, ?, ?, ?)",
        provenance.FACT_TYPES,
    ):
        has_scopes_key[uid.add_soil_prefix(uid.strip_prefix(row["uuid"]))] = \
            bool(row["has_key"])

    artifact_content = {}
    for row in core_conn.execute(
        "SELECT uuid, created_at, json_extract(data,'$.content') AS content "
        "FROM entity WHERE type='Artifact' AND superseded_by IS NULL"
    ):
        artifact_content[uid.add_core_prefix(row["uuid"])] = {
            "content": row["content"],
            "created_at": row["created_at"],
        }

    # ---- union-find over the edge graph (resolver lockstep) ---------------
    nodes = set(parent_of)
    for parents in parent_of.values():
        nodes.update(parents)
    uf = {n: n for n in nodes}

    def find(x):
        while uf[x] != x:
            uf[x] = uf[uf[x]]
            x = uf[x]
        return x

    for child, parents in parent_of.items():
        for parent in parents:
            root_child, root_parent = find(child), find(parent)
            if root_child != root_parent:
                uf[root_parent] = root_child

    components = defaultdict(list)
    for node in nodes:
        components[find(node)].append(node)

    children_of = defaultdict(list)
    for child, parents in parent_of.items():
        for par in parents:
            children_of[par].append(child)

    # ---- tree loop: gold rules, then pool predicate -----------------------
    gold, pool = [], []
    manifest_trees = {}
    member_to_origin = {}
    stats = defaultdict(int)

    for component in components.values():
        origins = [c for c in component if c not in parent_of]
        if not origins:
            stats["originless_components"] += 1
            continue
        if is_deriving(members, children_of, component):
            stats["deriving"] += 1
            continue
        canon_type = members[min(origins)]["type"]
        if canon_type == "Message":
            # Same chat-domain exclusion as the singles pass: a chat message
            # that gained an inheritance edge (rare) still classifies via
            # its chat, not the document ontology.
            stats["skip_message_component"] += 1
            continue

        state_of = {
            c: decision_state(c, members, triage_uuid, scope_labels,
                              has_scopes_key)
            for c in component
        }
        states = [state_of[o] for o in origins]
        votes = [s for s in state_of.values() if s is not None]

        label = None
        # Rule a — origin authority: uniform manual stamps on every origin,
        # AND no member vote contradicting them (a Triage-stamped member is
        # §4.4 conflict material; a differently-stamped member is a pin and
        # pins are never predicted).
        manual_states = [s for s in states if s in MANUAL]
        if (manual_states
                and len(set(manual_states)) == 1
                and len(manual_states) == len(states)
                and all(v == manual_states[0] for v in votes)):
            label = manual_states[0]
        # Rule b — legacy per-item cascade: origins never labeled, but every
        # vote is the same manual class. Triage/UNCLASSIFIED votes break
        # uniformity -> falls through.
        if label is None:
            manual_votes = [v for v in votes if v in MANUAL]
            if (manual_votes
                    and len(set(manual_votes)) == 1
                    and len(manual_votes) == len(votes)):
                label = manual_votes[0]
        # Rule c — cleared tree: only UNCLASSIFIED votes anywhere.
        if label is None:
            if (any(v == "UNCLASSIFIED" for v in votes)
                    and not any(v in MANUAL for v in votes)
                    and not any(v == "TRIAGE" for v in votes)):
                label = "unclassified"

        if label:
            canon = min(origins)
            rec = make_record(canon, origins, component, members,
                              children_of, artifact_content, soil_conn)
            rec["label"] = label
            gold.append(rec)
            manifest_trees[canon] = {
                "aliases": sorted(origins),
                "members": sorted(component),
            }
            for m in component:
                member_to_origin[m] = canon
            stats[f"gold_{label}"] += 1
            continue

        # Pool predicate (resolver verdicts, §4.4): every scope-bearing
        # member must carry the same effective scope; pins count as
        # resolved without voting a contradiction into `distinct`.
        voted = {}
        for c in component:
            es = effective_scope(c, members, triage_uuid, scope_labels)
            if es is not None:
                voted[c] = es
        distinct = set(voted.values())
        resolved = set(voted) | {c for c in component
                                 if members[c]["pinned"]}
        if not resolved:
            stats["not_evaluable"] += 1
            continue
        if len(distinct) >= 2:
            stats["review_conflict"] += 1
            continue
        if len(resolved) < len(component):
            stats["review_incomplete"] += 1
            continue
        if not undecided_predicate(component, members, triage_uuid):
            # uniform-decided trees that produced no gold (e.g. []-origins
            # with a labeled pin member) are not queue material
            stats["skip_uniform_decided"] += 1
            continue
        canon = min(origins)
        pool.append(make_record(canon, origins, component, members,
                                children_of, artifact_content, soil_conn))
        # Pool trees join the manifest too: the tree-granularity eval must
        # resolve an Action naming ANY member of a tree the operator decides
        # AFTER this build (that is exactly the round being scored).
        manifest_trees[canon] = {"aliases": sorted(origins),
                                 "members": sorted(component)}
        for m in component:
            member_to_origin[m] = canon
        stats["pool_trees"] += 1

    # ---- singles pass (lockstep with resolve's singles) -------------------
    for uuid_, m in members.items():
        if uuid_ in nodes:
            continue  # has edges — already in a component
        if m["type"] == "Message":
            # Chat-domain, not document-ontology: Message stamps ride the
            # chat-level cascade (operator chat heuristics, Public/NYJC
            # space) — cascaded message singles taught the r8/r9-side fold
            # an NS class 18x too big (338 of 357 were Messages). Out.
            stats["skip_message_single"] += 1
            continue
        state = decision_state(uuid_, members, triage_uuid, scope_labels,
                               has_scopes_key)
        if state in MANUAL:
            rec = make_record(uuid_, [uuid_], [uuid_], members, children_of,
                              artifact_content, soil_conn)
            rec["label"] = state
            gold.append(rec)
            manifest_trees[uuid_] = {"aliases": [uuid_], "members": [uuid_]}
            member_to_origin[uuid_] = uuid_
            stats[f"gold_{state}"] += 1
        elif state == "UNCLASSIFIED":
            rec = make_record(uuid_, [uuid_], [uuid_], members, children_of,
                              artifact_content, soil_conn)
            rec["label"] = "unclassified"
            gold.append(rec)
            manifest_trees[uuid_] = {"aliases": [uuid_], "members": [uuid_]}
            member_to_origin[uuid_] = uuid_
            stats["gold_unclassified"] += 1
        elif state == "TRIAGE":
            if is_deriving(members, children_of, [uuid_]):
                stats["deriving_singles"] += 1
                continue
            pool.append(make_record(uuid_, [uuid_], [uuid_], members,
                                    children_of, artifact_content,
                                    soil_conn))
            manifest_trees[uuid_] = {"aliases": [uuid_], "members": [uuid_]}
            member_to_origin[uuid_] = uuid_
            stats["pool_singles"] += 1
        # None: never-labeled pre-policy legacy — skip silently

    # ---- leakage-aware split (template bucket, per tree) ------------------
    for rec in gold:
        key = _bucket_key(rec)
        b = int(sha256(key.encode()).hexdigest()[:2], 16) / 255
        rec["split"] = ("eval"
                        if (b < 0.2 and rec["label"] == "unclassified")
                        else "train")

    # ---- write -------------------------------------------------------------
    (out_dir / "gold_trees.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in gold))
    (out_dir / "pool_trees.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in pool))
    (out_dir / "tree_manifest.json").write_text(json.dumps({
        "generated_at": isodatetime.now(),
        "stats": dict(stats),
        "trees": manifest_trees,
        "member_to_origin": member_to_origin,
    }, ensure_ascii=False, indent=2) + "\n")

    label_counts = Counter(r["label"] for r in gold)
    print(f"gold trees: {len(gold)}  per-label: {dict(label_counts)}")
    print(f"pool trees: {len(pool)}")
    print(f"stats: {dict(stats)}")
    return {"gold": len(gold), "pool": len(pool), "stats": dict(stats)}


def main():
    soil = sqlite3.connect(f"file:{SOIL}?mode=ro", uri=True)
    soil.row_factory = sqlite3.Row
    core = sqlite3.connect(f"file:{CORE}?mode=ro", uri=True)
    core.row_factory = sqlite3.Row
    build(soil, core, OUT)


if __name__ == "__main__":
    main()
