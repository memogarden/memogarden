#!/usr/bin/env python3
"""Extend the kNN train-embedding cache with new gold members.

⚠️ NECESSARY between `build_dataset.py` and `recommend.py` (README doesn't
mention it because the pool cache self-extends but the train cache does NOT):
recommend.py's cached branch intersects FROZEN npz membership with live gold
— new decisions never vote unless their embeddings are appended here
(round-4 lesson, 2026-11-23; this script extracted from that ad-hoc fix).

Usage: extend_train_cache.py [bge-small|modernbert-base]
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

from ontology import gold, text_of  # noqa: E402
from recommend import BACKBONES  # noqa: E402


def main():
    backbone = sys.argv[1] if len(sys.argv) > 1 else "bge-small"
    tag = backbone.split("-")[0]
    npz_p = HERE / "cache" / f"{tag}_train_emb.npz"

    import numpy as np
    import torch
    from transformers import AutoModel, AutoTokenizer

    z = np.load(npz_p)
    have = set(z.files)
    # Same live-gold join as recommend.py: uuid -> label, soil-prefixed.
    live = {r["uuid"]: r["label"] for r in gold()}
    todo = [u for u in live if u not in have]
    stale = sorted(have - set(live))
    if not todo:
        print(f"{tag} train cache up to date: {len(have)} embeddings, "
              f"{len(stale)} stale (harmless, dropped at load)")
        return

    print(f"{tag}: embedding {len(todo)} new gold members "
          f"({len(have)} cached, {len(stale)} stale keys kept)")
    repo = BACKBONES[backbone]
    tok = AutoTokenizer.from_pretrained(repo)
    model = AutoModel.from_pretrained(repo).eval()

    # Text bundles must match load_pool()'s shape — rebuild from soil.
    import sqlite3
    DB = Path.home() / ".local/share/memogarden/soil.db"
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    recs = []
    for u in todo:
        # ⚠️ soil item.uuid IS stored with the soil_ prefix — don't strip
        # (round-4 gotcha). Try as-is, fall back to the bare form.
        row = con.execute(
            "SELECT uuid, _type, data, metadata FROM item WHERE uuid=?",
            (u,)).fetchone()
        if row is None and u.startswith("soil_"):
            row = con.execute(
                "SELECT uuid, _type, data, metadata FROM item WHERE uuid=?",
                (u[5:],)).fetchone()
        if row is None:
            print(f"  !! {u} not in soil (superseded?) — skipped", flush=True)
            continue
        _uuid, _type, data, metadata = row
        d = json.loads(data)
        rec = {"sender": "", "subject": "", "body": "", "filename": ""}
        if _type == "Email":
            rec["sender"] = d.get("from_address", "") or ""
            rec["subject"] = (d.get("title", "") or "")[:200]
            rec["body"] = (d.get("description", "") or "")
            import re
            if "<" in rec["body"] and ">" in rec["body"]:
                rec["body"] = re.sub(r"<[^>]+>", " ", rec["body"])
            rec["body"] = " ".join(rec["body"].split())[:512]
        else:
            meta = json.loads(metadata or "{}")
            eu = meta.get("email_uuid")
            if eu:
                prow = con.execute("SELECT data FROM item WHERE uuid=?",
                                   (eu,)).fetchone()
                if prow:
                    pd = json.loads(prow[0])
                    rec["sender"] = pd.get("from_address", "") or ""
                    rec["subject"] = (pd.get("title", "") or "")[:200]
                    body = pd.get("description", "") or ""
                    import re
                    if "<" in body and ">" in body:
                        body = re.sub(r"<[^>]+>", " ", body)
                    rec["body"] = " ".join(body.split())[:512]
            rec["filename"] = d.get("filename", "") or ""
        rec["uuid"] = u
        recs.append(rec)

    added = {}
    B = 64
    with torch.no_grad():
        for i in range(0, len(recs), B):
            chunk = recs[i:i + B]
            texts = [text_of(r) for r in chunk]
            enc = tok(texts, padding=True, truncation=True,
                      max_length=512, return_tensors="pt")
            o = model(**enc)
            mask = enc["attention_mask"].unsqueeze(-1)
            e = (o.last_hidden_state * mask).sum(1) / mask.sum(1).clamp(min=1)
            e = torch.nn.functional.normalize(e, dim=-1).numpy()
            for r, v in zip(chunk, e):
                added[r["uuid"]] = v.astype(np.float32)
            print(f"  embedded {min(i + B, len(recs))}/{len(recs)}", flush=True)

    merged = {u: z[u] for u in z.files}
    merged.update(added)
    np.savez_compressed(npz_p, **merged)
    print(f"appended {len(added)} -> {npz_p} "
          f"({len(merged)} total; labels always re-read live at scoring)")


if __name__ == "__main__":
    main()
