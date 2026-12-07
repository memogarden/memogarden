#!/usr/bin/env python3
"""d1-omni-600M runner: zero-shot decision-model eval.

One typed `choice` question over the 5 classes; ontology lives in the
criteria (no training). d1 reads answers from the model distribution with
calibrated probabilities.
"""
import json
import sys
import time
from collections import Counter
from pathlib import Path

import torch
from transformers import AutoModel, AutoTokenizer

sys.path.insert(0, str(Path(__file__).parent))
from ontology import CLASSES, CRITERIA, Meter, gold, text_of

HERE = Path(__file__).parent
LAT_SAMPLE = 200

QUESTIONS = {
    "scope": {
        "type": "choice",
        "instructions": (
            "Classify this item into the scope its INFORMATION belongs to. "
            "The classification guides which work context may reference it. "
            "When the item embeds sensitive specifics, the item takes the "
            "sensitive class even if the sender is routine; when it only "
            "notifies that something happened, it is unclassified."
        ),
        "criteria": {c: CRITERIA[c] for c in CLASSES},
    },
}


def main():
    meter = Meter("d1-omni-600M")
    tok = AutoTokenizer.from_pretrained("LiquidAI/d1-omni-600M",
                                        trust_remote_code=True)
    model = AutoModel.from_pretrained(
        "LiquidAI/d1-omni-600M", trust_remote_code=True, dtype=torch.float32
    ).eval()
    meter.base_rss = meter.rss()
    load_s = meter.elapsed()
    print(f"loaded in {load_s:.1f}s, rss {meter.base_rss/1e3:.0f}MB")

    g = gold()
    scoped = [r for r in g if r["label"] != "unclassified"]
    uncls_eval = [r for r in g
                  if r["label"] == "unclassified" and r["split"] == "eval"]
    eval_set = scoped + uncls_eval[:500]  # keep runtime bounded tonight
    print(f"eval set: {len(scoped)} scoped + {len(eval_set)-len(scoped)} uncls "
          f"({dict(Counter(r['label'] for r in eval_set))})")

    recs = []
    lats = []
    t = time.perf_counter()
    for i, r in enumerate(eval_set):
        t0 = time.perf_counter()
        out = model.system_one(text_of(r), QUESTIONS)
        dt = (time.perf_counter() - t0) * 1000
        lats.append(dt)
        ans = out["answers"]["scope"]
        # answer: {option, confidence, probabilities}
        probs = ans.get("probabilities") or {}
        recs.append({
            "uuid": r["uuid"], "gold": r["label"],
            "pred": ans.get("option") or ans.get("answer"),
            "conf": ans.get("confidence"),
            "probs": {k: round(v, 4) for k, v in probs.items()},
        })
        if (i + 1) % 50 == 0:
            print(f"  {i+1}/{len(eval_set)}  p50={sorted(lats)[len(lats)//2]:.0f}ms  "
                  f"elapsed={time.perf_counter()-t:.0f}s")

    correct = [r for r in recs if r["pred"] == r["gold"]]
    acc = len(correct) / len(recs)
    per_class = {}
    for c in CLASSES:
        sub = [r for r in recs if r["gold"] == c]
        if sub:
            per_class[c] = {"n": len(sub),
                            "acc": round(sum(r["pred"] == c for r in sub) / len(sub), 3)}
    confs = [r["conf"] for r in recs if r["conf"] is not None]
    oks = [float(r["pred"] == r["gold"]) for r in recs]
    curve = []
    for tau in [0.4, 0.5, 0.6, 0.7, 0.8, 0.9]:
        keep = [i for i, c in enumerate(confs) if c is not None and c >= tau]
        if keep:
            curve.append({"tau": tau, "coverage": round(len(keep) / len(confs), 3),
                          "precision": round(sum(oks[i] for i in keep) / len(keep), 3)})

    result = meter.summarize(lats, notes="zero-shot, no training")
    result.update({
        "kind": "decision-model zero-shot",
        "acc_all": round(acc, 3),
        "per_class": per_class,
        "escalate_curve": curve,
    })
    print(json.dumps(result, indent=1))
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "d1-omni-600M.json").write_text(json.dumps(result, indent=1))
    (HERE / "results" / "d1-omni-600M-decisions.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in recs))


if __name__ == "__main__":
    main()
