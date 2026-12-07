#!/usr/bin/env python3
"""Offline round eval: score the operator's decisions since the last sidecar
regen against the frozen recommendations (same join as the console tracker,
`GET /api/v1/triage/eval`, but full-round instead of first-100).

Usage: eval_round.py [--since ISO8601] [--recs PATH]
(--recs lets dev sidecars be scored without touching the live one.)
Valid because recommend.py is the only writer of the sidecar and regen folds
the round's decisions into the new training set — run this BEFORE the next
`recommend.py` regen, or the window is gone (round-4 lesson).

Tree unit (RFC-017 §4.8): Actions may address a tree through any of its
origins/members — targets resolve to the canonical origin via the tree
manifest before scoring; a tree decided twice scores once, latest wins.

Read-only on soil.db / core.db; ~2s.
"""
import argparse, json, sqlite3, sys
from collections import Counter
from pathlib import Path

SOIL = Path.home() / ".local/share/memogarden/soil.db"
CORE = Path.home() / ".local/share/memogarden/core.db"
RECS = Path.home() / ".local/share/memogarden/triage-model/recommendations.json"

sys.path.insert(0, str(Path(__file__).parent))
import ontology  # noqa: E402  (tree manifest: member -> canonical origin)


def loads(value):
    if isinstance(value, str):
        return json.loads(value)
    return value


def identify(cur, uuid):
    """Short human identifier for a soil item (miss anatomy)."""
    row = cur.execute(
        "SELECT _type, data FROM item WHERE uuid = ?", (uuid,)
    ).fetchone()
    if row is None:
        return "?", "?"
    d = loads(row["data"]) or {}
    label = (d.get("title") or d.get("filename") or d.get("subject")
             or d.get("summary") or "")
    snippet = " ".join(str(label).split())[:70]
    return row["_type"], snippet or "(no title)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", help="override window start (ISO8601 UTC)")
    ap.add_argument("--recs", type=Path, default=RECS,
                    help="sidecar path (dev runs point at a scratch sidecar)")
    args = ap.parse_args()

    doc = json.loads(args.recs.read_text())
    recs = doc["recs"]
    since = args.since or doc["generated_at"]
    tau = doc.get("tau")

    # Tree manifest: an Action target may name ANY member of a tree; resolve
    # to the canonical origin before joining recs (RFC-017 §4.8). Absent
    # manifest = no member resolution, direct hits only.
    try:
        member_to_origin = ontology.manifest().get("member_to_origin", {})
    except FileNotFoundError:
        member_to_origin = {}

    soil = sqlite3.connect(f"file:{SOIL}?mode=ro", uri=True)
    soil.row_factory = sqlite3.Row
    cur = soil.cursor()

    rows = cur.execute(
        """SELECT realized_at, data FROM item
           INDEXED BY idx_item_realized
           WHERE _type = 'Action' AND superseded_by IS NULL
             AND json_extract(data, '$.actor_type') = 'operator'
             AND json_extract(data, '$.operation') IN ('amend', 'decide')
             AND realized_at >= ?
           ORDER BY realized_at ASC""",
        (since,),
    ).fetchall()

    core = sqlite3.connect(f"file:{CORE}?mode=ro", uri=True)
    core.row_factory = sqlite3.Row
    scope_labels = {}
    for r in core.execute(
        "SELECT uuid, data FROM entity WHERE type='Scope' AND superseded_by IS NULL"
    ):
        label = (loads(r["data"]) or {}).get("label")
        if label:
            # core.db stores entity uuids bare; Actions carry the core_ prefix
            scope_labels[r["uuid"]] = label
            scope_labels[f"core_{r['uuid']}"] = label

    # Latest decision per RESOLVED tree key (rows arrive realized_at ASC, so
    # dict overwrite = latest wins): a tree addressed through any of its
    # origins/members scores once. Resolution: direct recs hit first, else
    # member -> canonical origin via the manifest; unresolvable targets keep
    # their raw uuid and land in the no-rec bucket.
    decisions = {}
    decisions_in = 0
    for row in rows:
        d = loads(row["data"]) or {}
        params = d.get("params") or {}
        target = params.get("target")
        if not target:
            continue
        scopes = (params.get("metadata") or {}).get("scopes")
        if scopes is None:
            continue
        decisions_in += 1
        key = target if target in recs else member_to_origin.get(target, target)
        decided = scope_labels.get(scopes[0], scopes[0]) if scopes else "unclassified"
        decisions[key] = {"decided": decided, "at": row["realized_at"]}
    tree_dedup = decisions_in - len(decisions)

    scored, soft, unknown = [], [], []
    for target, dec in decisions.items():
        rec = recs.get(target)
        if rec is None:
            unknown.append((target, dec))
        elif rec.get("soft"):
            soft.append((target, dec, rec))
        else:
            scored.append((target, dec, rec))
    # The console strip's view: first 100 scored entries, realized_at order
    # (decisions dict preserves insertion order = realized_at ASC).
    strip = scored[:100]

    agree = sum(1 for _, d, r in scored if r["pred"] == d["decided"])
    ex_ns = [(t, d, r) for t, d, r in scored
             if "NS" not in (r["pred"], d["decided"])]
    agree_ex_ns = sum(1 for _, d, r in ex_ns if r["pred"] == d["decided"])

    print(f"window      : decisions realized_at >= {since}  (tau={tau})")
    print(f"unit        : tree (sidecar unit: {doc.get('unit', 'unspecified')})")
    print(f"sidecar     : {doc['model']} generated {doc['generated_at']}")
    wins = sorted({d['at'][:16] for _, d, _ in scored} |
                  {d['at'][:16] for _, d, _ in soft} |
                  {d['at'][:16] for _, d in unknown})
    if wins:  # empty window = honest zero, don't crash on wins[0]
        print(f"round span  : {wins[0]} .. {wins[-1]}  ({len(wins)} active minutes)")
    print()
    print(f"decisions   : {len(decisions)} trees "
          f"({decisions_in} decisions in, {tree_dedup} deduped) "
          f"(scored {len(scored)}, soft {len(soft)}, "
          f"out-of-pool {len(unknown)})")
    if scored:
        print(f"hard recs   : {len(scored)}/{len(decisions)} "
              f"({100*len(scored)/len(decisions):.0f}%)")
        print(f"agreement   : {agree}/{len(scored)} = "
              f"{100*agree/len(scored):.1f}%  "
              f"(ex-NS {agree_ex_ns}/{len(ex_ns)} = "
              f"{100*agree_ex_ns/len(ex_ns):.1f}%)" if ex_ns else "")
        strip_agree = sum(1 for _, d, r in strip if r["pred"] == d["decided"])
        print(f"strip view  : first 100 scored = {strip_agree}/100 "
              f"(what /api/v1/triage/eval shows)")
        n_pass = sum(1 for _, _, r in scored if r.get("gate") == "pass")
        n_esc = len(scored) - n_pass
        pass_agree = sum(1 for _, d, r in scored
                         if r.get("gate") == "pass" and r["pred"] == d["decided"])
        esc_agree = sum(1 for _, d, r in scored
                        if r.get("gate") != "pass" and r["pred"] == d["decided"])
        print(f"gate        : pass {pass_agree}/{n_pass} agree, "
              f"escalate-rec router {esc_agree}/{n_esc} agree")
    print()

    conf = Counter((r["pred"], d["decided"]) for _, d, r in scored)
    print("confusion (pred → decided):")
    for (pred, dec), n in sorted(conf.items(), key=lambda kv: -kv[1]):
        mark = "" if pred == dec else "   ← MISS"
        print(f"  {pred:>14} → {dec:<14} {n:>4}{mark}")

    # Gate view: a pass decision (rec unclassified@pass) the operator scoped
    # is a false pass — the dangerous axis (round-4: DBS digibank class).
    fp = [(t, d, r) for t, d, r in scored
          if r["pred"] == "unclassified" and r.get("gate") == "pass"
          and d["decided"] != "unclassified"]
    soft_choices = Counter(d["decided"] for _, d, _ in soft)
    print()
    print(f"false passes : {len(fp)} (gate=pass unclassified, operator scoped it)")
    if soft:
        print(f"soft leans   : operator chose → {dict(soft_choices)}")

    for name, bucket in (("MISSES (pred ≠ decided)", [
            (t, d, r) for t, d, r in scored if r["pred"] != d["decided"]]),
            ("FALSE PASSES", fp), (
            "SOFT LEANS decided", soft), (
            "NO-REC targets", unknown)):
        if not bucket:
            continue
        print(f"\n{name} — {len(bucket)}:")
        for row in bucket[:40]:
            t, d, r = (row if len(row) == 3 else (*row, None))
            typ, snip = identify(cur, t)
            rec_part = (f"rec={r['pred']}@{r.get('confidence')} "
                        f"gate={r.get('gate')}" if r else "no rec")
            print(f"  {d['at'][11:16]} {typ:<10} {snip:<70} "
                  f"{rec_part:<34} decided={d['decided']}")
        if len(bucket) > 40:
            print(f"  … +{len(bucket)-40} more")


if __name__ == "__main__":
    sys.exit(main())
