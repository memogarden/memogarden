"""Content checks for the statement triage eval (operator directive,
2026-11-30): the checks that decide "needs remediation" without human
eyes — distilled from the operator's own 121-verdict review pass and
PDF ground truth for the contrasting docs.

Two tiers:
  DATA checks (layout-agnostic; mint remediation on failure):
    balance_continuity — every parseable balance chain must reconcile
      (bal[i] = bal[i-1] - W + D). Catches dropped rows (One Account
      _202509 lost 2 rows, verified vs PDF) and mis-detected columns.
      A document with NO parseable chain is UNCHECKED, never failing —
      checker coverage is honest, not a mass-remediation engine.
    totals — per transaction table, itemized sums vs the table's Total
      row when present must agree.
  COSMETIC checks (calibrated on the UOB corpus; enforced only for
  UOB-shaped content):
    header_markers — M1 (banner repeated across header cells, real
      headers demoted to a body row — the corruption class behind the
      19 evening remediations) and M2-only (account number merged into
      header cells with no units-in-header anchor — COMBINE_202210,
      remediated). M2-with-units is the operator-accepted clean shape
      (28/28 ok'd) and passes.
    sgd_leak — a standalone currency token as a table body cell under
      a non-currency column header.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_SEP = re.compile(r"^\s*\|[\s:|-]+\|\s*$")
_CURRENCIES = ("SGD", "USD", "MYR", "EUR", "GBP", "JPY", "CHF", "AUD",
               "CNH", "CNY", "CAD", "NZD", "HKD")
_UOB_CONTENT = re.compile(r"\bUOB\b|United Overseas Bank", re.I)
_HEADER_CELL_ACCOUNT = re.compile(r"\d{3}-\d{3,}-\d{3,}-\d")
_CURRENCY_HEADER = re.compile(r"currency|ccy", re.I)
_TOTAL_CELL = re.compile(r"^(grand\s+total|total)\b", re.I)


@dataclass
class CheckResult:
    name: str
    status: str  # "pass" | "fail" | "unchecked"
    failures: list = field(default_factory=list)
    checked: int = 0

    def to_dict(self) -> dict:
        return {
            "name": self.name, "status": self.status,
            "checked": self.checked, "failures": self.failures[:8],
            "failure_count": len(self.failures),
        }


# ============================================================================
# Table primitives
# ============================================================================

def iter_tables(content: str):
    """Markdown pipe tables as (header_cells, body_rows) tuples. A table
    starts at a separator line; the header is the line above it."""
    lines = content.splitlines()
    i = 0
    while i < len(lines):
        if "|" in lines[i] and _SEP.match(lines[i]) and "-" in lines[i]:
            header_line = lines[i - 1] if i > 0 else ""
            if header_line.strip().startswith("|"):
                header = [c.strip() for c in header_line.strip().strip("|").split("|")]
            else:
                header = []
            body, j = [], i + 1
            while j < len(lines) and lines[j].strip().startswith("|"):
                body.append([c.strip() for c in lines[j].strip().strip("|").split("|")])
                j += 1
            yield header, body
            i = j
        else:
            i += 1


def _cell_amount(cell: str):
    """Number from a table cell: None (no movement), float, or "X"
    (unparseable junk). Strips a leading currency token ('SGD 964.46')
    and thousands separators; treats a bare currency token as no
    movement (the unit leak is cosmetic, detected by its own check)."""
    c = cell.strip()
    for cur in _CURRENCIES:
        if c == cur:
            return None
        if c.startswith(cur + " ") or c.startswith(cur + " "):
            c = c[len(cur) + 1:]
    c = c.replace(",", "").replace("$", "").strip()
    if c in ("", "-", "–", "—"):
        return None
    try:
        return float(c)
    except ValueError:
        return "X"


def _col_map(header: list, body: list) -> dict:
    """Column roles for a candidate transaction table: balance via the
    BALANCE B/F row's number-bearing column, else the header cell saying
    'balance'; withdrawal/deposit are the two columns left of balance.
    Returns {} when no balance column can be located."""
    ncol = max((len(r) for r in body), default=0)
    if not ncol:
        return {}
    header = (header + [""] * ncol)[:ncol]
    bf_row = next((r for r in body
                   if any("balance b/f" in c.lower() for c in r)), None)
    bal_idx = None
    if bf_row is not None:
        for k in range(len(bf_row) - 1, -1, -1):
            if isinstance(_cell_amount(bf_row[k]), float):
                bal_idx = k
                break
        if bal_idx is None:
            # the heavily-merged shape: header words fused onto the B/F
            # values ('Balance SGD 1,014.71') — locate the amount by
            # pattern instead
            for k in range(len(bf_row) - 1, -1, -1):
                if re.search(r"\d[\d,]*\.\d{2}", bf_row[k]):
                    bal_idx = k
                    break
    if bal_idx is None:
        for k, h in enumerate(header):
            if "balance" in h.lower() and "description" not in h.lower():
                bal_idx = k
                break
    if bal_idx is None:
        return {}
    date_idx = next((k for k, h in enumerate(header)
                     if h and "date" in h.lower()), None)
    if date_idx is None:
        # headers demoted to row 1 (the M1 shape): the real Date header
        # is the first body row's cell containing 'date'
        date_idx = next((k for k in range(ncol)
                         if any("date" in (r[k] if k < len(r) else "").lower()
                                for r in body[:2])), None)
    return {"bal": bal_idx, "w": bal_idx - 2, "d": bal_idx - 1,
            "date": date_idx, "ncol": ncol, "header": header}


def _is_transaction_table(header: list, body: list) -> bool:
    """A table that looks like a transaction ledger: balance column
    locatable AND (a BALANCE B/F row anywhere in the body, or an
    explicit 'withdraw' column header).

    The anchors matter: the summary table named 'Deposits | Currency |
    Interest Earned^ | Charged^ | Balance' contains 'deposit' too, and
    counting it polluted totals by exactly the Interest Earned value
    (agent-verified against the PDFs, batch 6 of the 2026-11-30 eval).
    """
    if len(body) < 2:
        return False
    cm = _col_map(header, body)
    if not cm:
        return False
    if any("balance b/f" in c.lower() for r in body for c in r):
        return True
    return "withdraw" in " ".join(header).lower()


_NON_LEDGER_HEADER_MARKERS = (
    "interest earned",
    "credit line",
    "cash balance",
    "balance (base currency)",
    "balance (sgd equivalent)",
    "balance (s$ equivalent)",
    "fx, gold, silver",
    "card name",
    "minimum payment",
    "amount due",
    "amount to pay",
    "investment limit",
    "cash rebate",
    "original amount",
    "outstanding balance",
    "type/tranche",
)

_NON_TX_AMOUNT_WORDS = (
    "original", "payment", "total", "limit", "due", "to pay",
)


def _header_currency(cells: list[str]) -> str | None:
    """Infer an ISO 4217 currency code from table header cells."""
    for cell in cells:
        up = cell.upper()
        for cur in _CURRENCIES:
            if re.search(rf"\b{cur}\b", up):
                return cur
        if "S$" in up or "($)" in up:
            return "SGD"
    return None


def classify_ledger_table(header: list[str], body: list[list[str]]) -> dict | None:
    """Authoritative per-table transaction-ledger classifier shared by
    doc_class._structure and row_extractor.extract_tables.

    Accepts normalized cell-text rows (works identically on markdown pipe
    tables and DoclingDocument JSON grids). Recognizes:
      - balance_ledger: deposit / savings / SRS / CPFIS tables with a
        Balance column plus Withdrawal/Deposit columns or BALANCE B/F
        (including single-side Deposits-only months and multi-row banners).
      - card_ledger: single-amount credit card, debit card, and credit-line
        tables with Date + Description/Activity + Amount columns.

    Returns a verdict dict describing kind, consumed banner rows, effective
    header, currency, and column indices — or None for non-ledger tables.
    """
    ncol = max([len(header)] + [len(r) for r in body], default=0)
    if ncol < 3 or not body:
        return None

    candidates: list[tuple[int, list[str], list[list[str]]]] = [
        (0, list(header), body),
    ]
    for offset in (1, 2):
        if len(body) > offset:
            candidates.append((offset, list(body[offset - 1]), body[offset:]))

    for offset, cand_hdr, rem_body in candidates:
        if not rem_body:
            continue
        hdr = (cand_hdr + [""] * ncol)[:ncol]
        low = [c.lower().strip() for c in hdr]
        joined = " ".join(low)
        if any(marker in joined for marker in _NON_LEDGER_HEADER_MARKERS):
            continue

        # --- Path 1: balance_ledger (deposit / savings / SRS / CPFIS) ---
        bal_idx = next(
            (k for k in range(ncol - 1, -1, -1)
             if "balance" in low[k] and "description" not in low[k]),
            None,
        )
        has_bf = any(
            "balance b/f" in c.lower() or "balance brought forward" in c.lower()
            for r in rem_body for c in r
        )
        if bal_idx is None and offset == 0 and has_bf:
            bf_row = next(
                r for r in rem_body
                if any("balance b/f" in c.lower()
                       or "balance brought forward" in c.lower() for c in r)
            )
            for k in range(len(bf_row) - 1, -1, -1):
                if isinstance(_cell_amount(bf_row[k]), float) or re.search(
                    r"\d[\d,]*\.\d{2}", bf_row[k]
                ):
                    bal_idx = k
                    break

        w_idx = next((k for k, h in enumerate(low) if "withdraw" in h), None)
        d_idx = next((k for k, h in enumerate(low) if "deposit" in h), None)
        has_date = any("date" in h for h in low)

        is_balance_ledger = (
            bal_idx is not None
            and (
                w_idx is not None
                or (d_idx is not None and has_date)
                or (has_bf and (has_date or any("description" in h for h in low)))
            )
        )
        if is_balance_ledger:
            merged_wd = None
            if w_idx is not None and d_idx == w_idx:
                merged_wd = w_idx
                w_idx = None
                d_idx = None
            elif w_idx is None and d_idx is None and bal_idx >= 2:
                w_idx = bal_idx - 2
                d_idx = bal_idx - 1
            elif w_idx is not None and d_idx is None and bal_idx - 1 != w_idx:
                if bal_idx - 1 >= 0:
                    d_idx = bal_idx - 1

            date_idx = next((k for k, h in enumerate(low) if "date" in h), 0)
            desc_idx = next(
                (k for k, h in enumerate(low) if "description" in h),
                None,
            )
            if desc_idx is None:
                desc_idx = 1 if date_idx == 0 and ncol > 2 else None
            merged_date_desc = (
                date_idx if desc_idx is not None and desc_idx == date_idx else None
            )
            cur_cells = [
                hdr[i] for i in (bal_idx, w_idx, d_idx) if i is not None
            ] + hdr
            return {
                "kind": "balance_ledger",
                "header_rows_consumed": offset,
                "header": hdr,
                "ncol": ncol,
                "currency": _header_currency(cur_cells),
                "cols": {
                    "date": date_idx,
                    "desc": desc_idx,
                    "merged_date_desc": merged_date_desc,
                    "withdrawal": w_idx,
                    "deposit": d_idx,
                    "merged_wd": merged_wd,
                    "balance": bal_idx,
                },
            }

        # --- Path 2: card_ledger (credit card / debit card / cashline) ---
        post_date_idx = next(
            (k for k, h in enumerate(low) if "post date" in h), None
        )
        trans_date_idx = next(
            (k for k, h in enumerate(low) if "trans date" in h), None
        )
        plain_date_idx = next(
            (k for k, h in enumerate(low)
             if "date" in h and "description" not in h
             and k not in (post_date_idx, trans_date_idx)),
            None,
        )
        date_idx = (
            trans_date_idx if trans_date_idx is not None
            else (plain_date_idx if plain_date_idx is not None else post_date_idx)
        )
        desc_indices = [
            k for k, h in enumerate(low)
            if ("description" in h or "transaction activity" in h or "activity" in h)
            and k not in (post_date_idx, plain_date_idx)
        ]
        amt_idx = next(
            (k for k in range(ncol - 1, -1, -1)
             if "amount" in low[k]
             and not any(bad in low[k] for bad in _NON_TX_AMOUNT_WORDS)),
            None,
        )
        if date_idx is not None and desc_indices and amt_idx is not None:
            orig_amt_hdr = hdr[amt_idx]
            # Split currency-symbol column: ['DATE', 'DESC', 'AMOUNT(S$)', '']
            # where amt_idx holds '$' and amt_idx + 1 holds the numbers.
            if amt_idx + 1 < ncol and not hdr[amt_idx + 1].strip():
                has_right_nums = any(
                    len(r) > amt_idx + 1
                    and re.search(r"\d[\d,]*\.\d{2}", r[amt_idx + 1])
                    and r[amt_idx].strip() in ("", "$", "S$")
                    for r in rem_body[:12]
                )
                if has_right_nums:
                    amt_idx = amt_idx + 1
            left_bound = max(
                k for k in (date_idx, post_date_idx) if k is not None
            )
            desc_cols = [
                k for k in range(left_bound + 1, amt_idx)
                if k in desc_indices or not low[k]
            ] or desc_indices
            return {
                "kind": "card_ledger",
                "header_rows_consumed": offset,
                "header": hdr,
                "ncol": ncol,
                "currency": _header_currency([orig_amt_hdr] + hdr),
                "cols": {
                    "date": date_idx,
                    "post_date": post_date_idx,
                    "desc_cols": desc_cols,
                    "amount": amt_idx,
                },
            }

    return None


def _row_skip(row: list, cm: dict) -> bool:
    """Continuation/banner/Total rows don't participate in the chain."""
    joined = " ".join(c.lower() for c in row)
    if "balance b/f" in joined:
        return True  # handled as the chain seed
    if _TOTAL_CELL.match((row[1] if len(row) > 1 else "").strip()) or \
            any(_TOTAL_CELL.match(c.strip()) for c in row[2:]):
        return True
    date_idx = cm.get("date")
    if date_idx is not None and date_idx < len(row):
        dcell = row[date_idx].strip()
        if not dcell and not any(isinstance(_cell_amount(c), float)
                                 for c in row):
            return True
    return False


def check_balance_continuity(content: str) -> CheckResult:
    """Every parseable balance chain must reconcile. Skipped (not
    failing) when no transaction table yields a parseable chain."""
    res = CheckResult(name="balance_continuity", status="unchecked")
    for header, body in iter_tables(content):
        if not _is_transaction_table(header, body):
            continue
        cm = _col_map(header, body)
        ncol = cm["ncol"]
        prev = None
        for row0 in body:
            row = (list(row0) + [""] * ncol)[:ncol]
            joined = " ".join(c.lower() for c in row)
            if "balance b/f" in joined:
                v = _cell_amount(row[cm["bal"]])
                prev = v if isinstance(v, float) else None
                continue
            if _row_skip(row, cm):
                continue
            w = _cell_amount(row[cm["w"]]) if cm["w"] >= 0 else None
            d = _cell_amount(row[cm["d"]]) if cm["d"] >= 0 else None
            b = _cell_amount(row[cm["bal"]])
            w = w if isinstance(w, float) else None
            d = d if isinstance(d, float) else None
            if b == "X" or w == "X" or d == "X":
                continue  # unparseable = checker coverage limit, never a
                # failure (the audit's zero-break rule); damage is a
                # WRONG number, and that is a break
            if not isinstance(b, float):
                continue
            if prev is None:
                prev = b
                res.checked += 1
                continue
            expect = prev - (w or 0) + (d or 0)
            res.checked += 1
            if abs(expect - b) > 0.011:
                res.failures.append({
                    "kind": "break",
                    "row": row[:4], "prev": prev, "expected": round(expect, 2),
                    "got": b, "w": w, "d": d,
                })
            prev = b
    if res.checked and not res.failures:
        res.status = "pass"
    elif res.failures:
        res.status = "fail"
    return res


def check_totals(content: str) -> CheckResult:
    """Per transaction table: itemized sums vs the table's own Total row
    (when the table carries one). No Total row → unchecked. Separate
    account tables are checked independently."""
    res = CheckResult(name="totals", status="unchecked")
    cum_w = cum_d = 0.0  # cumulative across consecutive segments
    for header, body in iter_tables(content):
        if not _is_transaction_table(header, body):
            continue
        cm = _col_map(header, body)
        ncol = cm["ncol"]
        w_sum = d_sum = 0.0
        n_items = 0
        total_row = None
        for row0 in body:
            row = (list(row0) + [""] * ncol)[:ncol]
            if "balance b/f" in " ".join(c.lower() for c in row):
                continue
            if any(_TOTAL_CELL.match(c.strip()) for c in row[1:]):
                total_row = row
                continue
            if _row_skip(row, cm):
                continue
            w = _cell_amount(row[cm["w"]]) if cm["w"] >= 0 else None
            d = _cell_amount(row[cm["d"]]) if cm["d"] >= 0 else None
            w = w if isinstance(w, float) else None
            d = d if isinstance(d, float) else None
            if w is None and d is None:
                continue
            w_sum += w or 0.0
            d_sum += d or 0.0
            n_items += 1
        if n_items:
            # every segment with items feeds the cumulative — the
            # statement Total usually lives in the LAST segment only
            # (UOB continued-table convention)
            cum_w += w_sum
            cum_d += d_sum
        if total_row is None or n_items == 0:
            continue
        tw = _cell_amount(total_row[cm["w"]]) if cm["w"] >= 0 else None
        td = _cell_amount(total_row[cm["d"]]) if cm["d"] >= 0 else None
        tw = tw if isinstance(tw, float) else None
        td = td if isinstance(td, float) else None
        if tw is None and td is None:
            continue  # a Total row with no W/D stated compares nothing
            # (interest/summary tables state only a balance)
        res.checked += 1
        # the Total may cover this segment alone or all consecutive
        # segments so far
        seg_ok = (tw is None or abs(w_sum - tw) <= 0.011) and \
                 (td is None or abs(d_sum - td) <= 0.011)
        cum_ok = (tw is None or abs(cum_w - tw) <= 0.011) and \
                 (td is None or abs(cum_d - td) <= 0.011)
        if not seg_ok and not cum_ok:
            res.failures.append({
                "kind": "totals_mismatch",
                "itemized": [round(w_sum, 2), round(d_sum, 2)],
                "cumulative": [round(cum_w, 2), round(cum_d, 2)],
                "total_row": [round(tw, 2), round(td, 2)],
            })
        else:
            cum_w = cum_d = 0.0  # consumed — the next Total restarts
    if res.checked and not res.failures:
        res.status = "pass"
    elif res.failures:
        res.status = "fail"
    return res


# ============================================================================
# Cosmetic markers (UOB-calibrated)
# ============================================================================

def header_markers(content: str) -> list[str]:
    """The cosmetic corruption classes, from the operator's verdicts:
    M1 (banner repeated across header cells, real headers demoted to a
    body row) and M2-only (account number merged into header cells with
    no units-in-header anchor). M2-with-units is the accepted clean
    shape and passes. Returns marker strings, [] = structurally clean."""
    m1 = m2 = units = False
    for header, body in iter_tables(content):
        if len(body) < 2:
            continue
        hcells = [c for c in header if c]
        if len(hcells) >= 3 and len(set(hcells)) <= 2 and \
                "transaction details" in " ".join(hcells).lower():
            m1 = True
        acct_hdr = any(_HEADER_CELL_ACCOUNT.search(c)
                       and re.search(r"date|description", c, re.I)
                       for c in hcells)
        hdr_units = any(re.search(r"withdrawal|deposit", c, re.I)
                        and re.search(r"\bSGD\b", c)
                        for c in hcells)
        # calibrated anchor: the statement transaction tables the
        # operator's verdicts covered carry a BALANCE B/F row — card
        # numbers in a credit-card table's headers are that issuer's
        # normal style, not the corruption class
        bf_here = any("balance b/f" in c.lower() for r in body for c in r)
        if acct_hdr and bf_here:
            m2 = True
        if hdr_units:
            units = True
    markers = []
    if m1:
        markers.append("M1_banner_header")
    if m2 and not units:
        units_missing = True
        markers.append("M2_merged_header_no_units")
    return markers


def check_sgd_leak(content: str) -> CheckResult:
    """A standalone 'SGD' as a table body cell under a column whose
    header is not a currency column — the unit-row leak signature (the
    'SGD' sub-header row of the PDF table demoted into data). Only SGD
    counts: other currency codes are the FX rates table's legitimate
    body content on every UOB statement (Code | FX, Gold, Silver)."""
    res = CheckResult(name="sgd_leak", status="pass")
    for header, body in iter_tables(content):
        ncol = max((len(r) for r in body), default=0)
        if not any("balance b/f" in c.lower() for r in body for c in r):
            continue  # the leak signature is calibrated on transaction
            # tables; summary tables state 'SGD' as a currency column
        header = (header + [""] * ncol)[:ncol]
        for row in body:
            for k, cell in enumerate(row):
                if cell == "SGD":
                    hdr = header[k] if k < len(header) else ""
                    if not _CURRENCY_HEADER.search(hdr) and \
                            "sgd" not in hdr.lower():
                        res.failures.append({
                            "kind": "currency_cell", "cell": cell,
                            "header": hdr, "row": row[:4],
                        })
    if res.failures:
        res.status = "fail"
    return res


def is_uob_content(content: str) -> bool:
    """Whether the cosmetic markers are enforced: they are calibrated on
    the UOB corpus; other issuers' layouts get data checks only."""
    return bool(_UOB_CONTENT.search(content[:4000]))


def run_checks(content: str, issuer_gate_cosmetic: bool = True) -> dict:
    """The full check suite. Returns {checks: [CheckResult.to_dict()],
    failed: [names], passed: [names], unchecked: [names]}. Cosmetic
    markers + sgd_leak only enforce for UOB-shaped content (the other
    issuers' tables never fail on layout shapes the checker never saw)."""
    continuity = check_balance_continuity(content)
    totals = check_totals(content)
    leak = check_sgd_leak(content)
    markers = header_markers(content)
    enforce_cosmetic = not issuer_gate_cosmetic or is_uob_content(content)
    checks = [continuity.to_dict(), totals.to_dict(), leak.to_dict()]
    failed = []
    passed = []
    unchecked = []
    for c in checks:
        if c["status"] == "fail":
            failed.append(c["name"])
        elif c["status"] == "pass":
            passed.append(c["name"])
        else:
            unchecked.append(c["name"])
    if enforce_cosmetic:
        if markers:
            failed.append("header_markers:" + "+".join(markers))
        if leak.status == "fail":
            if "sgd_leak" not in failed:
                failed.append("sgd_leak")
    else:
        # cosmetic anomaly on a non-UOB layout = noted, not failing
        if markers or leak.status == "fail":
            unchecked.append("cosmetic_not_enforced")
    if not passed and not failed and not unchecked:
        unchecked.append("no_transaction_tables")
    return {
        "checks": checks,
        "header_markers": markers,
        "failed": failed,
        "passed": passed,
        "unchecked": unchecked,
        "ok": not failed,
    }
