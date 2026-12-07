#!/usr/bin/env python3
"""Generate triage recommendations for the operator console.

Reads the triage-labeled pool from soil.db (read-only), runs the chosen
decision model, writes the sidecar the API consumes:

    ~/.local/share/memogarden/triage-model/recommendations.json
    (override with MEMOGARDEN_TRIAGE_RECS)

Only non-escalated decisions (confidence >= tau) are written — absence in
the sidecar means "operator decides unaided". Re-run after new ingestion;
items added later simply have no recommendation until the next run.

Usage: recommend.py <regex|lfm25-enc-350m|d1-omni-600M> [--tau 0.7]
"""
import json
import re
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

from ontology import (DEFAULT_TAU, DEFAULT_TAU_SOFT, KNN_SHARPEN,
                      CRITERIA, Meter, text_of)  # noqa: E402

DB = Path.home() / ".local/share/memogarden/soil.db"
OUT_DIR = Path.home() / ".local/share/memogarden/triage-model"
TRIAGE_UUID = "2d58e049-6202-4c57-beeb-83f71ada6a9b"
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def clean(text, n=512):
    if not text:
        return ""
    if "<" in text and ">" in text:
        text = TAG_RE.sub(" ", text)
    return WS_RE.sub(" ", text).strip()[:n]


def load_pool():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute(
        """SELECT uuid, _type, data, metadata FROM item
           WHERE superseded_by IS NULL
             AND EXISTS (SELECT 1 FROM json_each(metadata, '$.scopes') je
                         WHERE je.value = ?)""",
        (TRIAGE_UUID,),
    ).fetchall()
    pool = []
    for uuid, _type, data, metadata in rows:
        d = json.loads(data)
        rec = {"uuid": f"soil_{uuid}" if not uuid.startswith("soil_") else uuid,
               "type": _type, "sender": "", "subject": "", "body": "", "filename": ""}
        if _type == "Email":
            rec["sender"] = d.get("from_address", "") or ""
            rec["subject"] = (d.get("title", "") or "")[:200]
            rec["body"] = clean(d.get("description", ""))
        else:
            meta = json.loads(metadata or "{}")
            eu = meta.get("email_uuid")
            if eu:
                prow = con.execute("SELECT data FROM item WHERE uuid=?", (eu,)).fetchone()
                if prow:
                    pd = json.loads(prow[0])
                    rec["sender"] = pd.get("from_address", "") or ""
                    rec["subject"] = (pd.get("title", "") or "")[:200]
                    rec["body"] = clean(pd.get("description", ""))
            rec["filename"] = d.get("filename", "") or ""
        pool.append(rec)
    return pool


def recommend_regex(pool, tau):
    from rules_baseline import classify
    out = {}
    for r in pool:
        dec, tag = classify(r["subject"], (r["filename"] + "\n" + r["body"]), r["sender"])
        if dec:  # regex hits are all-or-nothing
            out[r["uuid"]] = {"pred": dec, "confidence": 1.0, "runner": f"regex:{tag}"}
    return out


BACKBONES = {
    "modernbert-base": "answerdotai/ModernBERT-base",
    "bge-small": "BAAI/bge-small-en-v1.5",
}


def recommend_mb_knn(pool, tau, tau_soft=None, k=5, backbone="bge-small"):
    """kNN over ModernBERT embeddings of the operator's own decisions.

    After two calibration failures (balanced=squashed probs, plain-MLE and
    sigmoid-calibrated=collapse to majority), stop fitting parametric heads:
    confidence = distance-weighted vote share among the k most similar
    operator decisions. Templates dominate this corpus, so nearest-neighbour
    voting is both accurate and honestly confident; rare classes (NS n=2)
    surface only when genuinely similar items exist. Train embeddings are
    cached; pool embeddings come from the shared cache.
    """
    import json as _json
    import numpy as np
    import torch
    from transformers import AutoModel, AutoTokenizer
    from ontology import gold

    repo = BACKBONES[backbone]
    cache_dir = HERE / "cache"
    tok = AutoTokenizer.from_pretrained(repo)
    model = AutoModel.from_pretrained(repo).eval()

    @torch.no_grad()
    def emb(recs):
        texts = [text_of(r) for r in recs]
        outs = []
        for i in range(0, len(texts), 64):
            enc = tok(texts[i:i + 64], padding=True, truncation=True,
                      max_length=512, return_tensors="pt")
            o = model(**enc)
            mask = enc["attention_mask"].unsqueeze(-1)
            e = (o.last_hidden_state * mask).sum(1) / mask.sum(1).clamp(min=1)
            outs.append(torch.nn.functional.normalize(e, dim=-1))
            if i % 640 == 0:
                print(f"  embed {i + 64}/{len(recs)}", flush=True)
        return torch.cat(outs).numpy().astype(np.float32)

    tag = backbone.split("-")[0]
    train_emb_p = cache_dir / f"{tag}_train_emb.npz"
    train_meta_p = cache_dir / f"{tag}_train_meta.json"
    if train_emb_p.exists() and train_meta_p.exists():
        z = np.load(train_emb_p)
        # embeddings are label-independent and cacheable, but LABELS must be
        # read live: the operator re-decides items constantly (2026-11-22
        # lesson — a cleared SGLVGTI email kept voting Household from the
        # frozen snapshot). Cache meta is only used for membership.
        train_meta = _json.loads(train_meta_p.read_text())
        live = {r["uuid"]: r["label"] for r in gold()}
        uuids = [u for u in z.files if u in live]
        dropped = len(z.files) - len(uuids)
        labels = [live[u] for u in uuids]
        E_tr = np.vstack([z[u] for u in uuids])
        print(f"train embeddings cached: {len(uuids)} "
              f"({dropped} stale/excluded, labels re-read live)", flush=True)
    else:
        g = gold()
        train = [r for r in g if r["split"] == "train"]
        train_meta = {r["uuid"]: r["label"] for r in train}
        E_tr = emb(train)
        np.savez_compressed(train_emb_p, **{r["uuid"]: e for r, e in zip(train, E_tr)})
        train_meta_p.write_text(_json.dumps(train_meta))
        uuids = list(train_meta.keys())
        labels = [train_meta[u] for u in uuids]
        print(f"train embeddings built: {len(uuids)}", flush=True)

    # pool embeddings from the shared cache (embed only missing)
    cache_npz = cache_dir / f"{tag}_pool_emb.npz"
    cache_meta = cache_dir / f"{tag}_pool_meta.json"
    import hashlib
    cached = {}
    cached_meta = {}
    if cache_npz.exists() and cache_meta.exists():
        z = np.load(cache_npz)
        cached = {u: z[u] for u in z.files}
        cached_meta = _json.loads(cache_meta.read_text())
    todo = []
    out_meta = {}
    for r in pool:
        h = hashlib.sha256(text_of(r).encode()).hexdigest()[:16]
        out_meta[r["uuid"]] = h
        if cached_meta.get(r["uuid"]) != h or r["uuid"] not in cached:
            todo.append(r)
    print(f"pool {len(pool)}: {len(cached)} cached, {len(todo)} to embed",
          flush=True)
    for i in range(0, len(todo), 64):
        chunk = todo[i:i + 64]
        E = emb(chunk)
        for r, e in zip(chunk, E):
            cached[r["uuid"]] = e
        np.savez_compressed(cache_npz, **cached)
    np.savez_compressed(cache_npz, **cached)
    cache_meta.write_text(_json.dumps(out_meta))

    if tau_soft is None:
        tau_soft = DEFAULT_TAU_SOFT

    M = np.vstack([cached[r["uuid"]] for r in pool])          # (n, d) normalized
    T = E_tr                                                  # (m, d) normalized
    out = {}
    soft = 0
    B = 256
    for i in range(0, len(pool), B):
        sims = M[i:i + B] @ T.T                                # (b, m)
        idx = np.argpartition(-sims, k, axis=1)[:, :k]
        for j, row in enumerate(idx):
            r = pool[i + j]
            s = sims[j, row]
            w = np.exp((s - s.max()) * KNN_SHARPEN)            # sharpen sims
            w /= w.sum()
            votes = {}
            for wi, ti in zip(w, row):
                votes[labels[ti]] = votes.get(labels[ti], 0.0) + float(wi)
            pred = max(votes, key=votes.get)
            conf = votes[pred]
            # Events/Notes are out-of-distribution (gold has none — and the
            # operator's own pattern labels chores Household): display-only.
            ood = r.get("type") not in ("Email", "File")
            # Exploration signal (operator proposal 2026-11-24): cosine
            # distance to the NEAREST decided anchor — higher = farther from
            # everything already labeled = each decision populates the most
            # empty region of the space. Written on every entry; the console
            # explores (?sort=explore) farthest-first.
            nn_dist = round(float(1.0 - sims[j].max()), 4)
            entry = {"pred": pred, "confidence": round(conf, 4),
                     "runner": f"{tag}-knn5", "nn_dist": nn_dist}
            if conf >= tau and not ood:
                out[r["uuid"]] = entry
            else:
                entry["soft"] = True
                out[r["uuid"]] = entry
                soft += 1
    print(f"recs: {len(out) - soft} (>= {tau}), soft: {soft} "
          f"(>= {tau_soft})", flush=True)
    return out


def recommend_lfm(pool, tau):
    import numpy as np
    import torch
    from sklearn.linear_model import LogisticRegression
    from transformers import AutoModel, AutoTokenizer
    from ontology import gold

    repo = "LiquidAI/LFM2.5-Encoder-350M"
    tok = AutoTokenizer.from_pretrained(repo, trust_remote_code=True)
    model = AutoModel.from_pretrained(repo, trust_remote_code=True).eval()

    @torch.no_grad()
    def emb(recs):
        texts = [text_of(r) for r in recs]
        outs = []
        for i in range(0, len(texts), 64):
            enc = tok(texts[i:i + 64], padding=True, truncation=True,
                      max_length=512, return_tensors="pt")
            o = model(**enc)
            mask = enc["attention_mask"].unsqueeze(-1)
            e = (o.last_hidden_state * mask).sum(1) / mask.sum(1).clamp(min=1)
            outs.append(torch.nn.functional.normalize(e, dim=-1))
        return torch.cat(outs).numpy().astype(np.float32)

    g = gold()
    train = [r for r in g if r["split"] == "train"]
    E_tr = emb(train)
    head = LogisticRegression(max_iter=2000, class_weight="balanced")
    head.fit(E_tr, [r["label"] for r in train])
    print(f"head trained on {len(train)} gold items", flush=True)

    out = {}
    B = 64
    for i in range(0, len(pool), B):
        chunk = pool[i:i + B]
        E = emb(chunk)
        probs = head.predict_proba(E)
        for r, p in zip(chunk, probs):
            j = int(p.argmax())
            if p[j] >= tau:
                out[r["uuid"]] = {"pred": str(head.classes_[j]),
                                  "confidence": round(float(p[j]), 4),
                                  "runner": "lfm25-enc-350m+logreg"}
        if (i // B) % 10 == 0:
            print(f"  {i + len(chunk)}/{len(pool)}", flush=True)
    return out


def recommend_d1(pool, tau):
    import re
    import torch
    from transformers import AutoModel, AutoTokenizer

    # Operator granularity rule (2026-11-21): NS predictions without unit
    # material or embedded specifics are downgraded to unclassified —
    # existence-only gov notifications stay unclassified. Eval showed this
    # fixes the dominant d1 failure (163→37 NS over-triggers on the holdout).
    ns_text = re.compile(
        r"61[ -]?cssb|\b\d{1,3}[ -]?cssb\b|parade[- ]state|\bict\b|\bicm\b"
        r"|\bnsmen\b|reservist|nominal roll|ns (quarterly|report)|\bcmpb\b", re.I)
    ns_spec = re.compile(
        r"\b\d{1,2}:\d{2}\b"
        r"|\b\d{1,2} (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,? \d{4}\b"
        r"|(mon|tue|wed|thu|fri|sat|sun), \d{1,2}\b", re.I)

    repo = "LiquidAI/d1-omni-600M"
    tok = AutoTokenizer.from_pretrained(repo, trust_remote_code=True)
    model = AutoModel.from_pretrained(repo, trust_remote_code=True,
                                      dtype=torch.float32).eval()
    questions = {
        "scope": {
            "type": "choice",
            "instructions": (
                "Classify this item into the scope its INFORMATION belongs to. "
                "The classification guides which work context may reference it. "
                "When the item embeds sensitive specifics, the item takes the "
                "sensitive class even if the sender is routine; when it only "
                "notifies that something happened, it is unclassified."
            ),
            "criteria": {c: CRITERIA[c] for c in
                         ["Household", "Personal", "Finances", "NS", "unclassified"]},
        },
    }
    out = {}
    for i, r in enumerate(pool):
        ans = model.system_one(text_of(r), questions)["answers"]["scope"]
        # confidence = max prob (verified against model distributions);
        # argmax over probabilities is the picked option
        probs = ans.get("probabilities") or {}
        if not probs:
            continue
        pred = max(probs, key=probs.get)
        conf = float(probs[pred])
        if pred == "NS":
            t = " ".join([r.get("subject", ""), r.get("body", "")])
            if not (ns_text.search(t) or ns_spec.search(t)):
                pred = "unclassified"
                runner = "d1-omni-600M+granularity"
            else:
                runner = "d1-omni-600M"
        else:
            runner = "d1-omni-600M"
        if conf >= tau:
            out[r["uuid"]] = {"pred": pred, "confidence": round(conf, 4),
                              "runner": runner}
        if (i + 1) % 100 == 0:
            print(f"  {i + 1}/{len(pool)}", flush=True)
    return out


def main():
    model = sys.argv[1] if len(sys.argv) > 1 else "regex"
    tau = 0.7
    if "--tau" in sys.argv:
        tau = float(sys.argv[sys.argv.index("--tau") + 1])

    meter = Meter(f"recommend:{model}")
    pool = load_pool()
    print(f"triage pool: {len(pool)} items, tau={tau}", flush=True)
    t0 = time.perf_counter()
    if model == "regex":
        recs = recommend_regex(pool, tau)
    elif model in ("modernbert-base", "bge-small"):
        recs = recommend_mb_knn(pool, tau, backbone=model)
        if "--with-regex" in sys.argv:
            # OPT-IN only (2026-11-22 operator verdict: base gate is
            # bge+kNN ALONE — regex added ~4pts false alarms to buy back
            # exactly 1 escalation). Scoped regex hits still outrank the
            # statistical fallback when explicitly requested; regex
            # 'unclassified' (noise gate) never overrides a kNN vote.
            rx = recommend_regex(pool, tau)
            for k, v in rx.items():
                cur = recs.get(k)
                regex_scoped = v["pred"] != "unclassified"
                if cur is None or cur.get("soft") or regex_scoped:
                    recs[k] = v
            print(f"union with regex: {len(recs)} total", flush=True)
    elif model == "lfm25-enc-350m":
        recs = recommend_lfm(pool, tau)
    elif model == "d1-omni-600M":
        recs = recommend_d1(pool, tau)
    else:
        raise SystemExit(f"unknown model {model}")
    elapsed = time.perf_counter() - t0

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    from datetime import datetime, timezone
    # Binary gate semantics (operator verdict 2026-11-22): pass = confident
    # unclassified (bulk-clearable); everything else = escalate. 4-scope
    # routing is a SECONDARY suggestion on escalated items only.
    for v in recs.values():
        v["gate"] = "pass" if (v["pred"] == "unclassified"
                               and not v.get("soft")) else "escalate"
    gates = Counter(v["gate"] for v in recs.values())
    doc = {
        "model": f"{model}+knn5" if model in BACKBONES else model,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "tau": tau,
        "pool_size": len(pool),
        "gates": dict(gates),
        "recs": recs,
    }
    out_path = OUT_DIR / "recommendations.json"
    tmp = out_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False))
    tmp.replace(out_path)  # atomic swap — the API stats the live file
    print(f"wrote {len(recs)} recommendations -> {out_path} "
          f"({elapsed:.0f}s, {100*len(recs)/len(pool):.0f}% coverage)", flush=True)
    print(meter.summarize([], notes=f"pool={len(pool)} covered={len(recs)}"))


if __name__ == "__main__":
    main()
