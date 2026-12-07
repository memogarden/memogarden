#!/usr/bin/env python3
"""Build the triage decision-model dataset from soil.db (read-only).

Classes (operator ontology, 2026-11-21):
  NS         sensitive; surface only for NS work (unit material or embedded
             specifics; existence-only gov notifications are UNCLASSIFIED)
  Household  organizing scope: irregular home/family business
  Finances   financial SUBSTANCE (statements, balances, policy docs, alerts
             with amounts); routine cycle notifications are UNCLASSIFIED
  Personal   personal arrangements (will, legal, sensitive)
  unclassified  noise/cycle notifications/newsletters/read-and-discard
             (= operator's explicit `scopes: []` clearing)

Gold:
  - 124 scoped facts (attachments use parent email text via metadata.email_uuid)
  - all explicitly-cleared emails (operator-reviewed -> unclassified)

Triage pool (no gold): triage-labeled emails — what production runs on.

Text contract: sender || subject || body-head truncated at 512 bytes, HTML
tag-stripped. Deterministic split via sha256 bucket (holdout ~20% of cleared,
all 124 scoped kept for k-fold CV — classes too small to split).
"""
import json
import re
import sqlite3
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

DB = Path.home() / ".local/share/memogarden/soil.db"
OUT = Path(__file__).parent / "data"
N_BYTES = 512

SCOPE_LABELS = {
    "09566185-b8be-4533-be70-a73a24c08bdd": "Household",
    "1ac86953-64ee-455a-b3b4-8d191fab4e55": "NS",
    "c66d7bc4-3c7c-4b3e-8988-33ea890273bb": "Personal",
    "edaef650-8277-47d6-895c-0f200882535e": "Finances",
    "c85febda-2b10-4844-864a-193bdb17e409": "NYJC",   # automated, excluded
    "2d58e049-6202-4c57-beeb-83f71ada6a9b": "Triage",  # holding pen, no gold
}
MANUAL = {"Household", "Personal", "Finances", "NS"}

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def clean(text, n=N_BYTES):
    if not text:
        return ""
    if "<" in text and ">" in text:
        text = TAG_RE.sub(" ", text)
    return WS_RE.sub(" ", text).strip()[:n]


def email_bundle(d):
    return {
        "sender": d.get("from_address", "") or "",
        "subject": (d.get("title", "") or "")[:200],
        "body": clean(d.get("description", "")),
    }


def main():
    OUT.mkdir(exist_ok=True)
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row

    gold, pool = [], []
    rows = con.execute(
        """SELECT uuid, _type, canonical_at, data, metadata FROM item
           WHERE superseded_by IS NULL AND _type IN ('Email','File')"""
    ).fetchall()
    for r in rows:
        meta = json.loads(r["metadata"] or "{}")
        has_scopes_key = "scopes" in meta
        scopes = [SCOPE_LABELS.get(s) for s in meta.get("scopes", [])]
        data = json.loads(r["data"])
        rec = {"uuid": r["uuid"], "type": r["_type"], "canonical_at": r["canonical_at"]}
        if r["_type"] == "Email":
            rec.update(email_bundle(data))
            label = [s for s in scopes if s in MANUAL]
        else:
            eu = meta.get("email_uuid")
            prow = None
            if eu:
                prow = con.execute("SELECT data FROM item WHERE uuid=?", (eu,)).fetchone()
            if prow is not None:
                pd = json.loads(prow[0])
                rec.update(email_bundle(pd))
                rec["filename"] = data.get("filename", "")
            else:
                # No parent email (docling/~/Documents attachments, 2026-11-30):
                # the classifier sees filename-only in production too
                # (recommend.py falls back the same way) — skipping these
                # made 58 operator Finances decisions unanchorable in
                # round 7. Bundle = filename, matching the live text shape.
                rec["filename"] = data.get("filename", "") or data.get("title", "")
            label = [s for s in scopes if s in MANUAL]
        if label:
            if len(label) > 1:
                continue
            rec["label"] = label[0]
            gold.append(rec)
        elif "Triage" in scopes:
            pool.append(rec)
        elif has_scopes_key and not scopes:
            # explicitly cleared by the operator = true unclassified gold;
            # never-labeled (key absent) = pending review, NOT gold
            rec["label"] = "unclassified"
            gold.append(rec)
        # NYJC (automated) and never-labeled excluded

    # Deterministic holdout — LEAKAGE-AWARE (2026-11-22): naive per-uuid
    # splits put template-identical notifications (Box.net ×281, weekly
    # newsletters) and same-thread attachments (HDB ×17) on both sides,
    # inflating holdout accuracy ~10pts. Split at the TEMPLATE level:
    # (sender, normalized-subject-prefix) or parent-thread shares one bucket.
    def _bucket_key(rec):
        sender = (rec.get("sender") or "").split("<")[-1].strip(">").lower()
        subj = re.sub(r"re:|fwd:|\d{2,}", "", (rec.get("subject") or ""),
                      flags=re.I).strip().lower()[:80]
        return f"{sender}|{subj}" if subj else rec["uuid"]

    for rec in gold:
        key = _bucket_key(rec)
        b = int(sha256(key.encode()).hexdigest()[:2], 16) / 255
        rec["split"] = "eval" if (b < 0.2 and rec["label"] == "unclassified") else "train"

    counts = Counter((r["label"], r["split"]) for r in gold)
    (OUT / "gold.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in gold)
    )
    (OUT / "triage_pool.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in pool)
    )
    print(f"gold: {len(gold)}  ({dict(counts)})")
    print(f"triage pool (no gold): {len(pool)}")


if __name__ == "__main__":
    main()
