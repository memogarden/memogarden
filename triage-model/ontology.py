#!/usr/bin/env python3
"""Shared ontology + harness utilities for the triage decision-model eval.

Ontology as of 2026-11-21 (operator definitions, incl. tonight's refinements):
- Classification = sensitivity / work-context partition, NOT topic taxonomy.
- unclassified is a positive class: spam, notifications, newsletters, shipping
  updates, routine subscription cycles. Reviewed-and-cleared = unclassified.
- NS: surface only for NS work — unit material (61 CSSB, ICT/ICM, parade
  state) or items embedding specifics (date/time/location/reason);
  existence-only gov notifications are unclassified.
- Household: organizing scope (public by design) — irregular home/family
  business: flat purchase/sale/renovation, tenancy, family events. Context
  beats financial substance: bank docs inside a household transaction stay
  Household. Sensitive docs (helper work permit, 6ME, NRIC) stay Household
  with a sensitive flag (pending private-scope decision).
- Finances: financial substance — statements, balances, policy documents,
  institution alerts carrying amounts. Cycle notifications ("e-bill ready",
  "payment successful") are unclassified.
- Personal: personal arrangements — legal will, sensitive family matters.

Dataset unit as of RFC-017 §4.8 (2026-12): one record = one TREE (a
canonical origin plus all its alias origins), not one item — a tree votes
once, and the console/eval may address it through any of its origins.
"""
import json
import os
import time
from pathlib import Path

import psutil

HERE = Path(__file__).parent
# Dataset dir override: dev runs from an agent worktree point
# TRIAGE_MODEL_DATA at a scratch dir so the live dataset is never touched.
DATA_DIR = Path(os.environ.get("TRIAGE_MODEL_DATA", HERE / "data"))
CLASSES = ["Household", "Personal", "Finances", "NS", "unclassified"]

# ---------------------------------------------------------------------------
# Model constants — the kNN gate's actual personality. Empirically chosen on
# 2026-11-22 (re-verification matrix + production pool runs); revisited only
# via the console eval tracker, not by taste. See recommend.py for usage.
# ---------------------------------------------------------------------------
# Confidence above which a kNN vote becomes a HARD recommendation (badges +
# apply buttons; counts toward the next-100 eval). Below DEFAULT_TAU_SOFT the
# item escalates with no output at all; between the two it is a soft lean.
# 0.5 was picked over 0.6 (fewer stars, missed bulk-clear volume) and 0.4
# (noisier stars) on the post-leakage-fix curve.
DEFAULT_TAU = 0.5
DEFAULT_TAU_SOFT = 0.3
# Vote sharpening for kNN: neighbor weights are exp((sim - max) * KNN_SHARPEN)
# over cosine similarities. 10 makes a template-identical neighbor (sim ~1.0)
# dominate mid-similarity ones ~e^10:1 — deliberate: this corpus is
# template-heavy, so near-duplicates SHOULD carry the vote. Raising it makes
# single anchors near-omnipotent (see the SGLVGTI one-anchor incident);
# lowering it lets the 98%-unclassified prior flatten everything.
KNN_SHARPEN = 10.0

# Routine radius (operator ruling 2026-12-07): the model is a ROUTINE
# detector — follow prior classifications ONLY for template-following
# items whose distance to the nearest gold anchor is small; anything
# else lands in triage on the shadow of a doubt (no recommendation).
# rho=0.10 is data-derived, not taste: LOO band correctness <0.10 is
# 93-100%, 0.10-0.20 falls to 64-74%, >0.20 to 19-26% (hit median
# nn_dist 0.007, miss median 0.213). Revisit via the console eval
# tracker, not by taste.
DEFAULT_ROUTINE_RHO = 0.10

# criteria text for decision-model / prompt-based classification
CRITERIA = {
    "unclassified": (
        "Routine or disposable: spam, newsletters, shipping/delivery updates, "
        "account security notices, receipts for ordinary purchases, and "
        "recurring-cycle notifications (utility 'e-bill is ready', 'payment "
        "successful', subscription invoices). Also existence-only government "
        "notifications that deliberately contain no specifics (e.g. 'you have "
        "a callup, see portal'). If the item only tells the recipient "
        "something happened, with no statement/balance/amount detail, it is "
        "unclassified."
    ),
    "NS": (
        "National-service information that should surface only for NS work: "
        "unit material (e.g. 61 CSSB, ICT/ICM, parade state, nominal rolls) "
        "or notifications embedding specifics — exact date/time, location, "
        "or reason (which sources often obscure as 'meeting'/'briefing'). "
        "Generic existence-only NS notifications WITHOUT specifics are "
        "unclassified, not NS."
    ),
    "Household": (
        "Irregular home/family business for organizing (not secrecy): HDB "
        "flat purchase/sale/renovation, tenancy and vehicle registration, "
        "utilities contract changes, domestic-helper admin, family events, "
        "school activities, home chores/tasks. Financial documents inside a "
        "household transaction (e.g. CPF/UOB redemption statements in a flat "
        "sale) stay Household — the transaction context wins."
    ),
    "Finances": (
        "Financial substance the operator would not want quoted elsewhere: "
        "bank/credit-card statements, CPF balances and deductions, insurance "
        "policy documents, institution alerts carrying amounts (transfers, "
        "bill payments, refunds)."
    ),
    "Personal": (
        "Personal arrangements and sensitive personal matters: legal wills, "
        "baptism/family documents, personal account management (inactive "
        "account manager), private appointments for family members."
    ),
}


def text_of(rec):
    """Tree record -> single text bundle (512B truncation contract).

    5th field `content` (Artifact markdown head) arrives with the tree unit;
    tree caches get NEW filenames, so it cannot collide with the frozen
    item-era cache hashes.
    """
    parts = [rec.get("sender", ""), rec.get("subject", ""),
             rec.get("filename", ""), rec.get("body", ""),
             rec.get("content", "")]
    return " || ".join(p for p in parts if p)


def load_jsonl(p):
    return [json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()]


def gold():
    return load_jsonl(DATA_DIR / "gold_trees.jsonl")


def triage_pool():
    return load_jsonl(DATA_DIR / "pool_trees.jsonl")


def manifest():
    """tree_manifest.json (build_trees.py) -> dict; caller handles absence."""
    return json.loads((DATA_DIR / "tree_manifest.json").read_text())


class Meter:
    """Wall-clock + RSS meter for one model process."""

    def __init__(self, name):
        self.name = name
        self.proc = psutil.Process()
        self.t0 = time.perf_counter()
        self.base_rss = self.proc.memory_info().rss

    def rss(self):
        return self.proc.memory_info().rss / 1e6  # MB

    def elapsed(self):
        return time.perf_counter() - self.t0

    def summarize(self, latencies_ms, notes=""):
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e3  # MB
        lat = sorted(latencies_ms)
        n = len(lat)
        return {
            "model": self.name,
            "load_rss_mb": round(self.base_rss / 1e6, 1),
            "peak_rss_mb": round(peak, 1),
            "steady_rss_mb": round(self.rss(), 1),
            "load_seconds": round(self.elapsed(), 1),
            "n_decisions": n,
            "latency_ms_mean": round(sum(lat) / n, 1) if n else None,
            "latency_ms_p50": round(lat[n // 2], 1) if n else None,
            "latency_ms_p95": round(lat[int(n * 0.95)], 1) if n else None,
            "notes": notes,
        }
