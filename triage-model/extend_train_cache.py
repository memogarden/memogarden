#!/usr/bin/env python3
"""Extend the kNN train-embedding cache with new gold trees.

⚠️ NECESSARY between `build_trees.py` and `recommend.py` (README doesn't
mention it because the pool cache self-extends but the train cache does NOT):
recommend.py's cached branch intersects FROZEN npz membership with live gold
— new decisions never vote unless their embeddings are appended here
(round-4 lesson, 2026-11-23; this script extracted from that ad-hoc fix).

Tree records ARE the text bundle (build_trees.py wrote sender/subject/
filename/body/content per tree) — no soil.db re-derivation needed anymore.

Usage: extend_train_cache.py [bge-small|modernbert-base]
"""
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

from ontology import gold, text_of  # noqa: E402
from recommend import BACKBONES  # noqa: E402


def main():
    backbone = sys.argv[1] if len(sys.argv) > 1 else "bge-small"
    tag = backbone.split("-")[0]
    npz_p = HERE / "cache" / f"{tag}_trees_train_emb.npz"
    npz_p.parent.mkdir(exist_ok=True)  # fresh checkout/worktree has no cache/ yet

    import numpy as np
    import torch
    from transformers import AutoModel, AutoTokenizer

    z = np.load(npz_p)
    have = set(z.files)
    # Same live-gold join as recommend.py: canonical tree uuid -> label.
    # Labels are ALWAYS re-read live at scoring; this cache is embeddings
    # only (round-4/5 lesson: skipping this append = new gold silently
    # never votes, the gap had grown to 1,578 members before anyone noticed).
    live = {r["uuid"]: r["label"] for r in gold()}
    todo = [u for u in live if u not in have]
    stale = sorted(have - set(live))
    if not todo:
        print(f"{tag} train cache up to date: {len(have)} embeddings, "
              f"{len(stale)} stale (harmless, dropped at load)")
        return

    by_uuid = {r["uuid"]: r for r in gold()}
    recs = [by_uuid[u] for u in todo]

    print(f"{tag}: embedding {len(recs)} new gold trees "
          f"({len(have)} cached, {len(stale)} stale keys kept)")
    repo = BACKBONES[backbone]
    tok = AutoTokenizer.from_pretrained(repo)
    model = AutoModel.from_pretrained(repo).eval()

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
