#!/usr/bin/env python3
"""Generate triage recommendations for the operator console.

The model's contract (operator ruling 2026-12-07): a ROUTINE detector.
Its only job is to assess whether an item follows a template already in
gold (contents do not deviate semantically) and, if so, follow the prior
classification — the neighbours' labels. Distance to the nearest gold
anchor must stay small for that: every kNN recommendation additionally
requires nn_dist <= rho (routine radius, default DEFAULT_ROUTINE_RHO
0.10). Non-routine items land in triage on the shadow of a doubt — NO
entry at any confidence; absence in the sidecar = operator decides
unaided. --rho 1.0 reproduces the legacy no-radius behaviour for
everything EXCEPT the tau_soft floor, which is enforced as documented
(below tau_soft: no entry; pre-2026-12-07 code emitted a soft entry for
every sub-tau item — that discrepancy is closed). regex (and lfm/d1)
runners predate the gate and carry no nn_dist — exempt from the radius.

Reads the tree-level triage pool (ontology.triage_pool(), RFC-017 §4.8:
one record = one tree, one vote), runs the chosen decision model, writes
the sidecar the API consumes:

    ~/.local/share/memogarden/triage-model/recommendations.json
    (override with MEMOGARDEN_TRIAGE_RECS; --out PATH for dev runs —
    worktree/dev runs MUST pass --out, the default is the LIVE sidecar)

Only routine in-band decisions (tau_soft <= confidence, nn_dist <= rho)
are written. Re-run after new ingestion; trees added later simply have
no recommendation until the next run.
Each tree's entry is published under EVERY origin uuid (alias keying) so
the console/eval can address the tree through any of its origins.

Usage: recommend.py <regex|bge-small|modernbert-base|lfm25-enc-350m|d1-omni-600M>
       [--tau 0.7] [--rho 0.1] [--with-regex] [--out PATH]
"""
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

from ontology import (DEFAULT_TAU, DEFAULT_TAU_SOFT, DEFAULT_ROUTINE_RHO,
                      KNN_SHARPEN, CRITERIA, Meter, text_of, triage_pool)  # noqa: E402

OUT_DIR = Path.home() / ".local/share/memogarden/triage-model"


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


def recommend_mb_knn(pool, tau, tau_soft=None, k=5, backbone="bge-small",
                     rho=DEFAULT_ROUTINE_RHO):
    """kNN over ModernBERT embeddings of the operator's own decisions.

    After two calibration failures (balanced=squashed probs, plain-MLE and
    sigmoid-calibrated=collapse to majority), stop fitting parametric heads:
    confidence = distance-weighted vote share among the k most similar
    operator decisions. Templates dominate this corpus, so nearest-neighbour
    voting is both accurate and honestly confident; rare classes (NS n=2)
    surface only when genuinely similar items exist. Train embeddings are
    cached; pool embeddings come from the shared cache.

    Routine radius (operator ruling 2026-12-07): nn_dist <= rho is the
    ROUTINE band — outside it the model abstains entirely (no entry at
    any confidence): prior-following is only for template-following
    items. rho=1.0 restores the legacy no-radius behaviour except the
    tau_soft floor, now enforced as documented.
    """
    import json as _json
    import numpy as np
    import torch
    from transformers import AutoModel, AutoTokenizer
    from ontology import gold

    repo = BACKBONES[backbone]
    cache_dir = HERE / "cache"
    cache_dir.mkdir(exist_ok=True)  # fresh checkout/worktree has no cache/ yet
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
    # NEW filenames for the tree unit (RFC-017 §4.8) — the frozen item-era
    # caches keep their old meaning untouched.
    train_emb_p = cache_dir / f"{tag}_trees_train_emb.npz"
    train_meta_p = cache_dir / f"{tag}_trees_train_meta.json"
    E_tr = None
    uuids = labels = []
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
        # A fully-stale cache (unit change, rebuilt gold) must fall through
        # to the rebuild — vstack([]) would crash here otherwise.
        if uuids:
            labels = [live[u] for u in uuids]
            E_tr = np.vstack([z[u] for u in uuids])
            print(f"train embeddings cached: {len(uuids)} "
                  f"({dropped} stale/excluded, labels re-read live)",
                  flush=True)
    if E_tr is None:
        g = gold()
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
    cache_npz = cache_dir / f"{tag}_trees_pool_emb.npz"
    cache_meta = cache_dir / f"{tag}_trees_pool_meta.json"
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
    routine_ct = 0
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
            # Document joins the in-distribution set (RFC-017 §4.8): its
            # content lane gives real signal now. Messages (rare pool
            # singles) stay out-of-distribution -> soft/display-only.
            ood = r.get("type") not in ("Email", "File", "Document")
            # Exploration signal (operator proposal 2026-11-24): cosine
            # distance to the NEAREST decided anchor — higher = farther from
            # everything already labeled = each decision populates the most
            # empty region of the space. Written on every entry; the console
            # explores (?sort=explore) farthest-first. Since 2026-12-07 it
            # is ALSO the routine gate: see rho below.
            nn_dist = round(float(1.0 - sims[j].max()), 4)
            entry = {"pred": pred, "confidence": round(conf, 4),
                     "runner": f"{tag}-knn5", "nn_dist": nn_dist}
            # Routine radius (operator ruling 2026-12-07): the model is a
            # ROUTINE detector — follow the prior classification ONLY for
            # template-following items (nn_dist <= rho); anything farther
            # is non-routine and lands in triage on the shadow of a doubt
            # (NO entry at any confidence).
            routine = nn_dist <= rho
            if routine:
                routine_ct += 1
                if not ood:
                    if conf >= tau:
                        out[r["uuid"]] = entry              # HARD rec
                        continue
                    if conf >= tau_soft:
                        entry["soft"] = True                # SOFT lean
                        out[r["uuid"]] = entry
                        soft += 1
                        continue
                    # below the tau_soft floor: no entry at all (the
                    # documented tiering, enforced as of 2026-12-07)
                elif conf >= tau_soft:
                    # OOD type: never hard; display-only lean when routine
                    # and above the floor.
                    entry["soft"] = True
                    out[r["uuid"]] = entry
                    soft += 1
                    continue
            # Non-routine (nn_dist > rho) or below the soft floor: fall
            # through — NO entry; absence = operator decides unaided.
    print(f"routine-band: {routine_ct} of {len(pool)} (routine rho={rho})",
          flush=True)
    print(f"recs: {len(out) - soft} (>= {tau}), soft: {soft} "
          f"(>= {tau_soft})", flush=True)
    return out


# Non-production backburners (2026-12-07): lfm/d1 predate the binary gate
# and carry no nn_dist, so they are EXEMPT from the routine radius — their
# selection stays plain `conf >= tau`. Do not route them through the kNN
# gate logic; entries they emit simply have no distance to gate on.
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


# Non-production backburner — see the recommend_lfm note: no nn_dist,
# exempt from the routine radius, selection untouched.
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
    rho = DEFAULT_ROUTINE_RHO
    if "--rho" in sys.argv:
        rho = float(sys.argv[sys.argv.index("--rho") + 1])
    out_path = OUT_DIR / "recommendations.json"
    if "--out" in sys.argv:
        out_path = Path(sys.argv[sys.argv.index("--out") + 1])

    meter = Meter(f"recommend:{model}")
    pool = triage_pool()
    print(f"triage pool: {len(pool)} trees, tau={tau}, rho={rho}", flush=True)
    t0 = time.perf_counter()
    if model == "regex":
        recs = recommend_regex(pool, tau)
    elif model in ("modernbert-base", "bge-small"):
        recs = recommend_mb_knn(pool, tau, backbone=model, rho=rho)
        if "--with-regex" in sys.argv:
            # OPT-IN only (2026-11-22 operator verdict: base gate is
            # bge+kNN ALONE — regex added ~4pts false alarms to buy back
            # exactly 1 escalation). Scoped regex hits still outrank the
            # statistical fallback when explicitly requested; regex
            # 'unclassified' (noise gate) never overrides a kNN vote.
            # Regex entries (runner starts with "regex") are rule matches
            # with no nn_dist — EXEMPT from the routine radius; where the
            # radius dropped a kNN entry, a regex hit still joins here.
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

    out_path.parent.mkdir(parents=True, exist_ok=True)
    from datetime import datetime, timezone
    # Binary gate semantics (operator verdict 2026-11-22): pass = confident
    # unclassified (bulk-clearable); everything else = escalate. 4-scope
    # routing is a SECONDARY suggestion on escalated items only.
    for v in recs.values():
        v["gate"] = "pass" if (v["pred"] == "unclassified"
                               and not v.get("soft")) else "escalate"
    # Gates count canonical entries ONLY — compute BEFORE alias expansion.
    gates = Counter(v["gate"] for v in recs.values())
    n_canon = len(recs)
    # Alias keying (RFC-017): one tree votes once, but the api may address
    # the tree through ANY of its origins (tree cards join via origins[0],
    # the eval tracker via whatever origin uuid the Action named). Publish
    # the SAME entry object under every alias. Only entries that exist
    # expand — absence stays a meaningful "operator decides unaided".
    n_alias = 0
    for r in pool:
        for alias in r["origins"][1:]:
            if r["uuid"] in recs:
                recs[alias] = recs[r["uuid"]]
                n_alias += 1
    doc = {
        "model": f"{model}+knn5" if model in BACKBONES else model,
        "unit": "tree (RFC-017 §4.8)",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "tau": tau,
        "rho": rho,  # routine radius; kNN entries only (regex/lfm/d1 exempt)
        "pool_size": len(pool),  # TREE records, canonical only
        "gates": dict(gates),
        "recs": recs,
    }
    tmp = out_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False))
    tmp.replace(out_path)  # atomic swap — the API stats the live file
    print(f"wrote {n_canon} trees ({n_alias} alias keys) -> {out_path} "
          f"({elapsed:.0f}s, {100*n_canon/len(pool):.0f}% coverage)", flush=True)
    print(meter.summarize([], notes=f"pool={len(pool)} covered={n_canon}"))


if __name__ == "__main__":
    main()
