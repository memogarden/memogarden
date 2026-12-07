#!/usr/bin/env python3
"""Re-verification matrix: {ModernBERT, bge-small} x {logreg, kNN-5} on the
tree-level leakage-aware split (RFC-017 §4.8: unit = one tree).

For each backbone:
  - embed gold train + eval once (cached per backbone)
  - logreg (balanced): 5-fold CV on scoped + fixed uncls-holdout eval
  - kNN-5: LOO on scoped + direct holdout eval
  - escalate curve on all out-of-sample decisions

Writes results/re-verification_{key}_trees.json. Usage:
eval_matrix.py <backbone_key>, backbone_key in {mb, bge}
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import KFold
from transformers import AutoModel, AutoTokenizer

sys.path.insert(0, str(Path(__file__).parent))
from ontology import CLASSES, gold, text_of

HERE = Path(__file__).parent
BACKBONES = {
    "mb": "answerdotai/ModernBERT-base",
    "bge": "BAAI/bge-small-en-v1.5",
}
K = 5


def main():
    key = sys.argv[1]
    repo = BACKBONES[key]
    tok = AutoTokenizer.from_pretrained(repo)
    model = AutoModel.from_pretrained(repo).eval()

    @torch.no_grad()
    def emb(recs):
        outs = []
        for i in range(0, len(recs), 64):
            enc = tok([text_of(r) for r in recs[i:i + 64]], padding=True,
                      truncation=True, max_length=512, return_tensors="pt")
            o = model(**enc)
            m = enc["attention_mask"].unsqueeze(-1)
            e = (o.last_hidden_state * m).sum(1) / m.sum(1).clamp(min=1)
            outs.append(torch.nn.functional.normalize(e, dim=-1))
            if i % 640 == 0:
                print(f"  embed {i + 64}/{len(recs)}", flush=True)
        return torch.cat(outs).numpy().astype(np.float32)

    # Tree-unit caches (RFC-017 §4.8) — new filenames, item-era caches keep
    # their old meaning. Same order-meta assertion as before.
    cache_p = HERE / "cache" / f"evalmat_{key}_trees.npz"
    meta_p = HERE / "cache" / f"evalmat_{key}_trees.json"
    meta_p.parent.mkdir(exist_ok=True)  # fresh checkout/worktree has no cache/ yet
    g = gold()
    train = [r for r in g if r["split"] == "train"]
    evalu = [r for r in g if r["split"] == "eval"]
    scoped = [r for r in g if r["label"] != "unclassified"]
    if cache_p.exists() and meta_p.exists():
        z = np.load(cache_p)
        meta = json.loads(meta_p.read_text())
        E = {u: z[u] for u in z.files}
        assert meta["order"] == list(E.keys())
        print(f"embeddings cached: {len(E)}", flush=True)
    else:
        all_recs = train + evalu + scoped
        Earr = emb(all_recs)
        E = {r["uuid"]: e for r, e in zip(all_recs, Earr)}
        np.savez_compressed(cache_p, **E)
        meta_p.write_text(json.dumps({"order": list(E.keys())}))
    t = time.perf_counter()

    def M(recs):
        return np.vstack([E[r["uuid"]] for r in recs])

    y_tr_u = [r["label"] for r in train]
    y_sc = [r["label"] for r in scoped]
    E_tr, E_sc, E_ev = M(train), M(scoped), M(evalu)
    y_ev = [r["label"] for r in evalu]

    out = {"backbone": repo,
           "split": "template-bucket per tree (leakage-aware, RFC-017 P3)"}

    # ---- logreg (balanced, the eval-standard head from the first round)
    lr = LogisticRegression(max_iter=2000, class_weight="balanced")
    lr.fit(np.vstack([E_tr, E_sc]), y_tr_u + y_sc)
    p_ev = lr.predict_proba(E_ev)
    pred_ev = [lr.classes_[i] for i in p_ev.argmax(1)]
    conf_ev = p_ev.max(1)
    ok_ev = [p == y for p, y in zip(pred_ev, y_ev)]
    kf = KFold(n_splits=5, shuffle=True, random_state=42)
    oof_p, oof_t = [], []
    for tr_i, te_i in kf.split(E_sc):
        h = LogisticRegression(max_iter=2000, class_weight="balanced")
        h.fit(np.vstack([E_tr, E_sc[tr_i]]), y_tr_u + [y_sc[i] for i in tr_i])
        pr = h.predict_proba(E_sc[te_i])
        oof_p += [h.classes_[i] for i in pr.argmax(1)]
        oof_t += [y_sc[i] for i in te_i]
    out["logreg"] = {
        "uncls_holdout_acc": round(float(np.mean(ok_ev)), 3),
        "scoped_cv_acc": round(float(np.mean(np.array(oof_p) == np.array(oof_t))), 3),
        "scoped_per_class": {c: {
            "n": sum(1 for y in oof_t if y == c),
            "acc": round(float(np.mean([p == y for p, y in zip(oof_p, oof_t)
                                         if y == c])), 3)}
            for c in CLASSES if any(y == c for y in oof_t)},
    }
    lr_conf = list(conf_ev) + [None] * len(oof_t)  # no per-fold conf stored
    curve_lr = []
    ev_ok_arr = np.array(ok_ev)
    for tau in (0.5, 0.6, 0.7):
        keep = conf_ev >= tau
        curve_lr.append({"tau": tau, "coverage": round(float(keep.mean()), 3),
                         "precision": round(float(ev_ok_arr[keep].mean()), 3)})
    out["logreg"]["eval_holdout_curve"] = curve_lr

    # ---- kNN-5
    def knn_block(Q, exclude_idx=None):
        """Q (n,d) against E; returns preds + confs. exclude_idx: set of
        corpus indices to drop per-query (LOO self)."""
        preds, confs = [], []
        for i in range(0, len(Q), 256):
            sims = Q[i:i + 256] @ E_T.T
            for j in range(len(sims)):
                row = sims[j]
                order = np.argsort(-row)[:K + 8]
                hits = [o for o in order
                        if exclude_idx is None or o not in exclude_idx][:K]
                w = np.exp((row[hits] - row[hits].max()) * 10)
                w /= w.sum()
                votes = {}
                for wi, oi in zip(w, hits):
                    votes[labels[oi]] = votes.get(labels[oi], 0.0) + float(wi)
                p = max(votes, key=votes.get)
                preds.append(p)
                confs.append(votes[p])
        return preds, confs

    labels = y_tr_u + y_sc
    corpus_uuids = [r["uuid"] for r in train] + [r["uuid"] for r in scoped]
    E_T = np.vstack([E_tr, E_sc])
    n_tr, n_sc = len(E_tr), len(E_sc)
    # scoped LOO: exclude EVERY corpus position of the query uuid, not just
    # its scoped index — manual trees sit in `train` AND `scoped` (the split
    # only ever evals unclassified), so a self-index-only exclusion let the
    # train copy vote for itself (item-era inflation, RFC-017 §1's exact
    # near-duplicate class; found cross-checking the P3 anatomy 2026-12-07).
    loo_pred, loo_conf = [], []
    for i in range(n_sc):
        own = {idx for idx, u in enumerate(corpus_uuids)
               if u == corpus_uuids[n_tr + i]}
        p, c = knn_block(E_sc[i:i + 1], exclude_idx=own)
        loo_pred.append(p[0]); loo_conf.append(c[0])
    loo_ok = [p == y for p, y in zip(loo_pred, y_sc)]
    ev_pred, ev_conf = knn_block(E_ev)
    ev_ok = [p == y for p, y in zip(ev_pred, y_ev)]
    all_conf = np.array(list(loo_conf) + list(ev_conf))
    all_ok = np.array(list(loo_ok) + list(ev_ok), dtype=float)
    curve = []
    for tau in (0.5, 0.7, 0.9):
        keep = all_conf >= tau
        if keep.any():
            curve.append({"tau": tau, "coverage": round(float(keep.mean()), 3),
                          "precision": round(float(all_ok[keep].mean()), 3)})
    out["knn5"] = {
        "scoped_loo_acc": round(float(np.mean(loo_ok)), 3),
        "scoped_per_class": {c: {
            "n": sum(1 for y in y_sc if y == c),
            "acc": round(float(np.mean([p == y for p, y in zip(loo_pred, y_sc)
                                         if y == c])), 3)}
            for c in CLASSES if any(y == c for y in y_sc)},
        "uncls_holdout_acc": round(float(np.mean(ev_ok)), 3),
        "escalate_curve": curve,
    }

    out["embed_eval_seconds"] = round(time.perf_counter() - t, 1)
    print(json.dumps(out, indent=1))
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / f"re-verification_{key}_trees.json").write_text(
        json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
