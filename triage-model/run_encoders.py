#!/usr/bin/env python3
"""Encoder-family runner: embed -> logistic head, k-fold CV on scoped classes.

Usage: run_encoders.py <model_key>
  model_key in {lfm25-enc-350m, modernbert-base, bge-small}
Pooling: bge = CLS + L2norm; others = masked mean-pool.
"""
import gc
import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import KFold
from transformers import AutoModel, AutoTokenizer

sys.path.insert(0, str(Path(__file__).parent))
from ontology import CLASSES, Meter, gold, text_of

MODELS = {
    "lfm25-enc-350m": ("LiquidAI/LFM2.5-Encoder-350M", "mean"),
    "modernbert-base": ("answerdotai/ModernBERT-base", "mean"),
    "bge-small": ("BAAI/bge-small-en-v1.5", "cls"),
}
HERE = Path(__file__).parent
LAT_SAMPLE = 150
N_FOLDS = 5


@torch.no_grad()
def embed(model, tok, texts, device):
    enc = tok(texts, padding=True, truncation=True, max_length=512,
              return_tensors="pt").to(device)
    out = model(**enc)
    mask = enc["attention_mask"].unsqueeze(-1)
    if MODELS[sys.argv[1]][1] == "cls":
        emb = out.last_hidden_state[:, 0]
    else:
        emb = (out.last_hidden_state * mask).sum(1) / mask.sum(1).clamp(min=1)
    return torch.nn.functional.normalize(emb, dim=-1).cpu().float().numpy()


def main():
    key = sys.argv[1]
    repo, _ = MODELS[key]
    meter = Meter(key)
    tok = AutoTokenizer.from_pretrained(repo, trust_remote_code=True)
    model = AutoModel.from_pretrained(repo, trust_remote_code=True).eval()
    device = "cpu"
    meter.base_rss = meter.rss()  # post-load RSS
    load_s = meter.elapsed()

    g = gold()
    uncls_train = [r for r in g if r["label"] == "unclassified" and r["split"] == "train"]
    uncls_eval = [r for r in g if r["label"] == "unclassified" and r["split"] == "eval"]
    scoped = [r for r in g if r["label"] != "unclassified"]
    print(f"{key}: gold uncls {len(uncls_train)}/{len(uncls_eval)} scoped {len(scoped)} "
          f"({dict(Counter(r['label'] for r in scoped))})")

    # --- embeddings (batched for speed; latency measured separately batch=1)
    def emb_all(recs):
        texts = [text_of(r) for r in recs]
        outs = []
        for i in range(0, len(texts), 64):
            outs.append(embed(model, tok, texts[i:i + 64], device))
            if (i // 64) % 10 == 0:
                print(f"  embed {min(i + 64, len(texts))}/{len(texts)}",
                      flush=True)
        return np.vstack(outs)

    t = time.perf_counter()
    E_u_tr, E_u_ev = emb_all(uncls_train), emb_all(uncls_eval)
    E_sc = emb_all(scoped)
    y_u = [r["label"] for r in uncls_train]
    y_sc = [r["label"] for r in scoped]
    embed_s = time.perf_counter() - t

    # --- latency: batch=1 on a sample of eval items
    sample = (uncls_eval[:LAT_SAMPLE // 2] + scoped[:LAT_SAMPLE // 2]
              + scoped + scoped[:LAT_SAMPLE])[:LAT_SAMPLE]
    lats = []
    for r in sample:
        t0 = time.perf_counter()
        embed(model, tok, [text_of(r)], device)
        lats.append((time.perf_counter() - t0) * 1000)

    # --- fixed unclassified-holdout eval (model trained on train split)
    head = LogisticRegression(max_iter=2000, class_weight="balanced")
    head.fit(np.vstack([E_u_tr, E_sc]), y_u + y_sc)
    prob_ev = head.predict_proba(E_u_ev)
    pred_ev = [head.classes_[i] for i in prob_ev.argmax(1)]
    acc_u = float(np.mean(np.array(pred_ev) == np.array(
        [r["label"] for r in uncls_eval])))
    conf_u = prob_ev.max(1)

    # --- k-fold CV on scoped (head retrained per fold, uncls-train always in)
    kf = KFold(n_splits=min(N_FOLDS, len(scoped)), shuffle=True, random_state=42)
    oof_pred, oof_true, oof_conf = [], [], []
    for tr_i, te_i in kf.split(E_sc):
        h = LogisticRegression(max_iter=2000, class_weight="balanced")
        X_tr = np.vstack([E_u_tr, E_sc[tr_i]])
        y_tr = y_u + [y_sc[i] for i in tr_i]
        h.fit(X_tr, y_tr)
        p = h.predict_proba(E_sc[te_i])
        oof_pred += [h.classes_[i] for i in p.argmax(1)]
        oof_true += [y_sc[i] for i in te_i]
        oof_conf += list(p.max(1))
    acc_sc = float(np.mean(np.array(oof_pred) == np.array(oof_true)))
    per_class = {}
    for c in CLASSES:
        idx = [i for i, y in enumerate(oof_true) if y == c]
        if idx:
            per_class[c] = {
                "n": len(idx),
                "acc": round(float(np.mean(np.array(oof_pred)[idx] ==
                                           np.array(oof_true)[idx])), 3),
            }

    # --- escalate/coverage curve on all out-of-sample decisions
    all_conf = np.array(list(conf_u) + oof_conf)
    all_ok = np.array(list((np.array(pred_ev) == np.array(
        [r["label"] for r in uncls_eval])).astype(float)) +
        list((np.array(oof_pred) == np.array(oof_true)).astype(float)))
    curve = []
    for tau in [0.4, 0.5, 0.6, 0.7, 0.8, 0.9]:
        keep = all_conf >= tau
        if keep.sum():
            curve.append({"tau": tau,
                          "coverage": round(float(keep.mean()), 3),
                          "precision": round(float(all_ok[keep].mean()), 3)})

    result = meter.summarize(lats, notes=f"embed_all_s={embed_s:.1f} load_s={load_s:.1f}")
    result.update({
        "kind": "encoder+logreg",
        "uncls_holdout_acc": round(acc_u, 3),
        "scoped_cv_acc": round(acc_sc, 3),
        "scoped_per_class": per_class,
        "escalate_curve": curve,
    })
    print(json.dumps(result, indent=1))
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / f"{key}.json").write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
    gc.collect()
