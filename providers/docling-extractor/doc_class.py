"""doc_class — content-only document classification for ingested documents.

Stage-2 v2 (register C1, amends A2 — provisional until operator-ratified):
`mixed` is retired as a stored class value; a consolidated/multi-section
document is a COMPOSITION, not a type. doc_class answers the species
(product family) with month-to-month stability; the classification object
carries composition (structure), institution, and period as item metadata.

Species decision ladder (evidence-carrying throughout — "today's sorting
= tomorrow's audit trail"):
  bill      — bill markers ≥2, no transaction ledgers
  policy    — policy markers ≥1, no ledgers, no statement markers
  notice    — notice markers ≥2, nothing else present
  statement — transaction ledgers (structural) OR statement-family
              markers (title/product markers; a statement month with no
              movements stays statement — composition lives in structure)
  overview  — overview markers ≥1 (point-in-time account state, no
              ledgers, no statement title)
  document  — foreword/table-of-contents markers
  unknown   — nothing matched

Filenames are NEVER a signal (A2). Period and institution derive from
content only. All value/evidence pairs are deterministic — the cached
judgment agents consume instead of re-reading PDFs (issue #25).
"""

from __future__ import annotations

import re

from content_checks import classify_ledger_table, iter_tables

ENUM = (
    "statement", "overview", "bill", "notice", "policy",
    "document", "unknown",
)

# Content-only species markers. The statement family carries the bank
# product titles (C1: a doc issued as the account's statement product is
# `statement` regardless of this month's composition); the overview
# markers shrink to point-in-time account state.
RULES = (
    ("bill", (
        "tax invoice", "total amount payable", "total amount due",
        "payment due", "invoice no", "billing period",
        "summary of charges",
    )),
    ("statement", (  # family: transaction-table keywords + the product titles
        "description of transaction", "transaction details",
        "transaction date",
        "consolidated statement", "credit card(s) statement",
        "statement of account",
    )),
    ("overview", (   # point-in-time account/loan/summary state, no ledgers
        "account summary as at", "portfolio overview",
        "total outstanding", "available balance", "end of summary",
    )),
    ("notice", (
        "dear mr", "dear ms", "dear mrs", "dear policy owner",
        "approval of", "change of plan",
    )),
    ("policy", (
        "policy no", "policy contract", "product summary", "freelook",
    )),
    ("document", ("foreword", "tables of contents", "table of contents")),
)

# Content-only issuer identification (D10's classification triad, now
# built). Word-boundary regexes (case-insensitive — classify() sees the
# lowercased text) to avoid substring false positives; unknown (None) is
# the honest fallback. Extend on evidence.
ISSUERS = (
    ("DBS POSB", re.compile(r"\b(DBS|POSB)\b", re.I)),
    ("UOB", re.compile(r"\bUOB\b|United Overseas Bank", re.I)),
    ("OCBC", re.compile(r"\bOCBC\b", re.I)),
    ("SP Group", re.compile(r"\bSP\s+(Services|Group)\b", re.I)),
    ("Senoko", re.compile(r"\bSenoko\b", re.I)),
    ("Singtel", re.compile(r"\bSingtel\b", re.I)),
    ("StarHub", re.compile(r"\bStarHub\b", re.I)),
    ("AIA", re.compile(r"\bAIA\b", re.I)),
    ("City Energy", re.compile(r"\bCity\s+Energy\b", re.I)),
    ("Great Eastern", re.compile(r"\bGreat\s+Eastern\b", re.I)),
    ("Prudential", re.compile(r"\bPrudential\b", re.I)),
)

# Content-only period extraction, normalized to YYYY-MM (the month the
# document attests to). "as at" anchors statements; range forms take the
# END month (the bill's closing month). Named groups: _MONTH_RE carries
# its own capture, so patterns address months/years BY NAME.
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun",
           "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH_RE = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
PERIOD_PATTERNS = (
    # "as at 30 Nov 2026" / "as at 30 November 2026"
    ("as-at", re.compile(
        r"as at\s+(?P<day>\d{1,2})\s+(?P<mon>" + _MONTH_RE
        + r")\.?\s+(?P<year>\d{4})", re.I)),
    # "01 Nov 2026 to 30 Nov 2026" (statement/billing period ranges) —
    # the END month wins.
    ("range-end", re.compile(
        r"\d{1,2}\s+(?:" + _MONTH_RE + r")\.?\s+\d{4}\s*(?:to|-|–|—)\s*"
        r"(?P<day>\d{1,2})\s+(?P<mon>" + _MONTH_RE
        + r")\.?\s+(?P<year>\d{4})", re.I)),
)


def _structure(content: str) -> dict:
    """Structural pass: markdown tables, transaction ledgers, rows.

    Returns {"tables", "transaction_tables", "transaction_rows"} — the
    composition tags C1 stamps under classification.structure. Empty
    ledger shells (brought/carried-forward rows only) still count: the
    section exists; the month simply had no movements (DBS Nov-2026).
    """
    n_tables = 0
    tx_tables = 0
    tx_rows = 0
    for header, body in iter_tables(content):
        n_tables += 1
        verdict = classify_ledger_table(header, body)
        if verdict is not None:
            tx_tables += 1
            tx_rows += max(0, len(body) - verdict["header_rows_consumed"])
    return {"tables": n_tables, "transaction_tables": tx_tables,
            "transaction_rows": tx_rows}


def _institution(text: str) -> tuple:
    """Issuer from content; returns (institution, evidence).

    Earliest match in the DOCUMENT wins, not first list entry — a
    payment-instruction bank named deep in the body must not override
    the letterhead issuer (a Senoko bill paying via UOB is Senoko's)."""
    best = None
    for name, pattern in ISSUERS:
        m = pattern.search(text)
        if m and (best is None or m.start() < best[0]):
            line_start = text.rfind("\n", 0, m.start()) + 1
            line_end = text.find("\n", m.end())
            line = text[line_start:(line_end if line_end != -1 else None)]
            best = (m.start(), name, line.strip()[:80])
    if best:
        return best[1], [best[2]]
    return None, []


def _period(text: str) -> tuple:
    """Issue period YYYY-MM from content; returns (period, evidence).

    Both patterns share their group layout (end month = group 2, end
    year = group 3); evidence names which pattern matched.
    """
    for name, pat in PERIOD_PATTERNS:
        m = pat.search(text)
        if m:
            mon = m.group("mon").lower()
            year = int(m.group("year"))
            mm = next(i + 1 for i, m0 in enumerate(_MONTHS)
                      if mon.startswith(m0))
            return f"{year}-{mm:02d}", [f"{name}: {m.group(0)[:60]}"]
    return None, []


def classify(content: str) -> dict:
    """Classify one document's extracted content (C1 species + tags).

    Returns:
        {doc_class, confidence, evidence (list[str]), structure,
        institution, period} — no `mixed` key: composition lives in
        structure (register C1).
    """
    text = (content or "").lower()
    if len(text.strip()) < 60:
        return {
            "doc_class": "unknown",
            "confidence": "low",
            "evidence": ["content too short (likely no-text scan)"],
            "structure": {"tables": 0, "transaction_tables": 0,
                          "transaction_rows": 0},
            "institution": None,
            "period": None,
        }

    structure = _structure(content)
    scores, evidence = {}, {}
    for cls, markers in RULES:
        hits = [m for m in markers if m in text]
        if hits:
            scores[cls] = len(hits)
            evidence[cls] = hits
    institution, inst_ev = _institution(text)
    period, period_ev = _period(text)

    def ev_line(cls: str) -> str:
        hits = ", ".join(evidence[cls][:2])
        return f"{cls}:{scores[cls]} [{hits}]"

    def result(doc_class: str, conf: str, why: list) -> dict:
        ev = list(why)
        tx = structure["transaction_tables"]
        ev.append(f"structure: {structure['tables']} tables, "
                  f"{tx} transaction ledger{'s' if tx != 1 else ''}, "
                  f"{structure['transaction_rows']} rows")
        if institution:
            ev.append(f"institution: {institution} [{inst_ev[0]}]")
        if period:
            ev.append(f"period: {period} [{period_ev[0]}]")
        return {
            "doc_class": doc_class, "confidence": conf,
            "evidence": ev, "structure": structure,
            "institution": institution, "period": period,
        }

    # --- species ladder (see module docstring) ---
    tx = structure["transaction_tables"]

    if (scores.get("bill", 0) >= 2 and tx == 0
            and "statement" not in scores):
        # A credit-facility statement (Cashline) carries payment-due
        # language too — the statement-family marker wins the species,
        # the bill markers are the facility's terms, not the document's.
        return result("bill", "high", [ev_line("bill")])  # branch gated ≥2
    if (scores.get("policy", 0) >= 1 and tx == 0
            and "statement" not in scores):
        return result("policy", "high", [ev_line("policy")])
    if (scores.get("notice", 0) >= 2 and tx == 0
            and "statement" not in scores and "overview" not in scores):
        return result("notice", "high", [ev_line("notice")])
    if tx >= 1 or scores.get("statement", 0) >= 1:
        conf = "high" if ((scores.get("statement", 0) >= 1 and tx >= 1)
                          or scores.get("statement", 0) >= 2) else "medium"
        why = [ev_line("statement")] if scores.get("statement") else []
        if tx >= 1:
            why = why or [f"transaction ledgers: {tx} "
                          f"({structure['transaction_rows']} rows)"]
        return result("statement", conf, why)
    if scores.get("overview", 0) >= 1:
        return result("overview",
                      "high" if scores["overview"] >= 2 else "medium",
                      [ev_line("overview")])
    if scores.get("document", 0) >= 1:
        return result("document", "medium", [ev_line("document")])

    return {
        "doc_class": "unknown",
        "confidence": "low",
        "evidence": ["no rule matched"],
        "structure": structure,
        "institution": institution,
        "period": period,
    }
