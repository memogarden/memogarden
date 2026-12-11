"""Pure transaction-row extractor from DoclingDocument JSON.

Extracts structured transaction tables (`tables[]`) from a DoclingDocument
JSON dict (docling 2.153.0 `document.model_dump_json()`) into the embedded
artifact `tables[]` shape ratified in the transaction reconciliation
workflow specification:

    {
        "table_fp": "<3-char base36>",
        "ord": 0,
        "page": 2,
        "rows": [
            {
                "row_key": "<3-char base36>",
                "ord": 0,
                "date": "2021-12-02",
                "desc": "One Bonus Interest",
                "amount": 0.38,
                "direction": "credit",
                "balance": 1159.75,
                "currency": "SGD",
                "raw_cells": ["02 Dec", "One Bonus Interest", "", "0.38", "1,159.75"],
            },
            ...
        ],
    }

Design invariants:
  - Pure function: zero DB, filesystem, or network access.
  - Reuses `content_checks.classify_ledger_table` (the shared per-table
    ledger detector also called by `doc_class._structure`) — never
    re-derives table classification independently.
  - Content-addressed identity mirroring `memogarden-artifact-handler/handler/ids.py`:
      * `table_fp`: 3-char base36 of sha256(header-cells + col-count)[:2],
        collision-bumped within the artifact via a taken set.
      * `row_key`: 3-char base36 of sha256(date|desc-norm|amount-2dp|direction|currency)[:2].
        Duplicate rows within a table and hash collisions in the 16-bit hash
        space receive deterministic occurrence salts (`#1`, `#2`, ...) against
        the table's taken set so every row has a strictly unique `row_key`
        within its table while remaining shift-resistant against unrelated rows.
  - FX amounts stay as-statemented (statement currency); never re-denominated.
  - Wrapped-cell Ref-No rectification (issue #30): a docling loose `texts[]`
    item "Ref No. : <digits>" sitting just below a ledger table's bbox is
    folded into the nearest eligible ref-less row's desc + raw_cells BEFORE
    row_key derivation; `extract_tables()` keeps its bare-list return,
    `extract_tables_detailed()` additionally surfaces fold/continuation
    anomalies.
"""

from __future__ import annotations

import calendar
import datetime as _dt
import hashlib
import re
from typing import Any

from content_checks import _CURRENCIES, classify_ledger_table

_BASE36 = "0123456789abcdefghijklmnopqrstuvwxyz"
_ID_SPACE = 36 ** 3  # 46,656 — mirrors memogarden-artifact-handler/handler/ids.py

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
_MONTH_RE = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"

_PERIOD_PATTERNS = (
    ("as-at", re.compile(
        r"as at\s+(?P<day>\d{1,2})\s+(?P<mon>" + _MONTH_RE
        + r")\.?\s+(?P<year>\d{4})", re.I,
    )),
    ("statement-date", re.compile(
        r"statement\s+date\b[^0-9\n]{0,40}(?P<day>\d{1,2})\s+(?P<mon>"
        + _MONTH_RE + r")\.?\s+(?P<year>\d{4})", re.I,
    )),
    ("range-end", re.compile(
        r"\d{1,2}\s+(?:" + _MONTH_RE + r")\.?\s+\d{4}\s*(?:to|-|–|—)\s*"
        r"(?P<day>\d{1,2})\s+(?P<mon>" + _MONTH_RE
        + r")\.?\s+(?P<year>\d{4})", re.I,
    )),
)
_SPLIT_SUMMARY_PATTERNS = (
    re.compile(
        r"statement\s+summary\s+(?P<day>\d{1,2})\s+statement\s+date\b"
        r"[^0-9\n]{0,40}(?P<mon>" + _MONTH_RE + r")\.?\s+(?P<year>20\d{2})",
        re.I,
    ),
    re.compile(
        r"statement\s+summary\s+(?P<day>\d{1,2})\s+(?P<mon>" + _MONTH_RE
        + r")\.?\s+statement\s+date\b[^0-9\n]{0,40}(?P<year>20\d{2})",
        re.I,
    ),
    # Month donated by the summary row, day+year by the statement-date row
    # (UOB card months, docling 2026-12 era):
    #   ['Statement Summary', 'DEC']
    #   ['Statement Date Total Credit Limit', '12 2023']
    re.compile(
        r"statement\s+summary\s+(?P<mon>" + _MONTH_RE + r")\.?\s+"
        r"statement\s+date\b[^0-9\n]{0,60}(?P<day>\d{1,2})\s+(?P<year>20\d{2})",
        re.I,
    ),
)
_PRINTED_ON_RE = re.compile(
    r"statement\s+printed\s+on\b[^0-9]{0,60}(?P<day>\d{1,2})\s+(?P<mon>"
    + _MONTH_RE + r")\.?\s+(?P<year>20\d{2})",
    re.I,
)
_LEAKED_MON_PREFIX_RE = re.compile(
    r"^(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\s+(?=s?\$)",
    re.I,
)
_FULL_DATE_RE = re.compile(
    r"\b(?P<day>\d{1,2})\s+(?P<mon>" + _MONTH_RE + r")\.?\s+(?P<year>20\d{2})\b",
    re.I
)
# A full date directly preceded by an effective-date stamp is a CHANGE
# date, not the document's closing date (last-resort head scan guard).
_EFFECTIVE_DATE_PREFIX_RE = re.compile(
    r"(?:w\.?\s?e\.?\s?f\.?|effective(?:\s+(?:from|as\s+of|on))?|as\s+of)"
    r"\s*[,:]?\s*$",
    re.I,
)
_DMY_SLASH_RE = re.compile(
    r"\b(?P<day>\d{1,2})/(?P<month>\d{1,2})/(?P<year>20\d{2})\b"
)
_ISO_DATE_RE = re.compile(
    r"\b(?P<year>20\d{2})-(?P<month>\d{2})-(?P<day>\d{2})\b"
)
_DAY_MON_RE = re.compile(
    r"\b(?P<day>\d{1,2})\s+(?P<mon>" + _MONTH_RE + r")\.?\b", re.I
)
_DAY_SLASH_MON_RE = re.compile(r"\b(?P<day>\d{1,2})/(?P<month>\d{1,2})\b")

_CUR_SET = set(_CURRENCIES)
_AMOUNT_NUM_RE = re.compile(r"^\(?-?\d+(?:,\d{3})*(?:\.\d{1,2})?\)?$")

_SUMMARY_PHRASES = (
    "balance b/f",
    "balance brought forward",
    "balance carried forward",
    "total balance carried forward",
    "previous balance",
    "closing balance",
    "minimum payment due",
    "total balance for ",
    "end of transaction",
    "new transactions",
)
_TOTAL_LABEL_RE = re.compile(
    r"^(?:grand\s+|sub[\s-]*)?total(?:\s*(?:\$|\(|sgd|balance|grand\s+total|:|\d|$))",
    re.I,
)

# Wrapped-cell Ref-No rectification (issue #30): docling emits the wrapped
# "Ref No. : <digits>" continuation of a transaction desc as a loose
# `texts[]` item directly below the table bbox (BOTTOMLEFT origin, y grows
# up) instead of a grid cell — tables-only extraction used to silently drop
# it. Corpus-wide label/value shape from the recon scan (scan.py H6).
_WRAP_REF_VALUE_RE = re.compile(
    r"ref\s*(?:no|number)?\.?\s*[:.]?\s*(\d{6,})\b", re.I,
)
_WRAP_SLACK_PT = 8.0
# Ref-less row kinds that legitimately lack a Ref No. tail (payment /
# rebate / fee rows) — never fold targets (scan H1 FP families).
_REFLESS_ROW_EXCLUDE_RE = re.compile(
    r"\bpaymt\b|\bpayment\b|\bpay(?:ment)?\s+thru\b|\bthank\s+you\b"
    r"|\brebate\b|\bfees?\b",
    re.I,
)


# ============================================================================
# Content-addressed IDs (mirrors memogarden-artifact-handler/handler/ids.py)
# ============================================================================

def _b36_3(digest_prefix: bytes) -> str:
    value = int.from_bytes(digest_prefix, "big") % _ID_SPACE
    out = ""
    while value > 0:
        out = _BASE36[value % 36] + out
        value //= 36
    return out.zfill(3)


def base36_id(text: str, taken: set[str] | None = None) -> str:
    """3-char lowercase base36 hash of utf-8 text via sha256[:2] big-endian,
    collision-bumped with `#1`, `#2`, ... against `taken` when provided."""
    base = _b36_3(hashlib.sha256(text.encode("utf-8")).digest()[:2])
    if not taken or base not in taken:
        return base
    salt = 1
    while True:
        candidate = _b36_3(
            hashlib.sha256(f"{text}#{salt}".encode("utf-8")).digest()[:2]
        )
        if candidate not in taken:
            return candidate
        salt += 1


def _norm_cell(text: Any) -> str:
    return " ".join(str(text or "").split())


def _row_has_bf_marker(row: list[dict[str, Any]]) -> bool:
    joined = " ".join(_norm_cell(cell.get("text")).lower() for cell in row)
    return "balance brought forward" in joined or "balance b/f" in joined


def _header_end(grid: list[list[dict[str, Any]]]) -> int:
    """Count leading `column_header=True` rows, backing out trailing
    Balance Brought Forward / BALANCE B/F rows misflagged as headers."""
    hdr_end = 0
    for row in grid:
        if any(cell.get("column_header") for cell in row):
            hdr_end += 1
        else:
            break
    while hdr_end > 1 and _row_has_bf_marker(grid[hdr_end - 1]):
        hdr_end -= 1
    return hdr_end


def table_fingerprint(
    grid: list[list[dict[str, Any]]],
    taken: set[str] | None = None,
) -> str:
    """Content fingerprint for a Docling table grid: leading header-row cells
    (or first grid row when headerless) plus column count."""
    if not grid:
        return base36_id("|cols=0", taken)
    ncol = len(grid[0])
    hdr_end = _header_end(grid)
    if hdr_end:
        hdr_rows = [
            [_norm_cell(cell.get("text")) for cell in row]
            for row in grid[:hdr_end]
        ]
    else:
        hdr_rows = [[_norm_cell(cell.get("text")) for cell in grid[0]]]
    canonical = "\n".join("|".join(r) for r in hdr_rows) + f"|cols={ncol}"
    return base36_id(canonical, taken)


def row_canonical(
    date: str | None,
    desc: str,
    amount: float,
    direction: str,
    currency: str,
) -> str:
    """Canonical identity string for a transaction row."""
    desc_norm = " ".join(desc.lower().split())
    return f"{date or ''}|{desc_norm}|{amount:.2f}|{direction}|{currency}"


# ============================================================================
# Date & period parsing
# ============================================================================

def _parse_period_str(period: str | None) -> tuple[int, int] | None:
    if not period:
        return None
    m = re.match(r"^\s*(\d{4})-(\d{2})\s*$", period)
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    if 1 <= mo <= 12:
        return (y, mo)
    return None


def infer_statement_period(
    doc: dict[str, Any],
    fallback_period: str | None = None,
) -> tuple[int, int] | None:
    """Infer statement closing (year, month) from DoclingDocument JSON,
    falling back to `fallback_period` (YYYY-MM) when provided."""
    # Assemble document text stream (texts + flattened table rows)
    chunks: list[str] = []
    for t in doc.get("texts") or []:
        txt = _norm_cell(t.get("text"))
        if txt:
            chunks.append(txt)
    for tbl in doc.get("tables") or []:
        grid = (tbl.get("data") or {}).get("grid") or []
        for row in grid:
            line = " ".join(_norm_cell(c.get("text")) for c in row if _norm_cell(c.get("text")))
            if line:
                chunks.append(line)
        # Also join adjacent header/value rows for split Statement Date tables
        # (e.g. row 0 ['Statement Summary', '12'], row 1 ['Statement Date ...', 'NOV 2026'])
        if len(grid) <= 4:
            flat = " ".join(
                _norm_cell(c.get("text"))
                for r in grid for c in r
                if _norm_cell(c.get("text"))
            )
            if "statement date" in flat.lower():
                chunks.append(flat)

    haystack = "\n".join(chunks)

    # First try explicit statement-closing patterns
    for _name, pat in _PERIOD_PATTERNS:
        m = pat.search(haystack)
        if m:
            mon = _MONTHS[m.group("mon").lower()[:3]]
            return (int(m.group("year")), mon)

    # Handle both split-cell UOB Statement Summary layouts:
    #   row 0 ['Statement Summary', '12']     / row 1 ['Statement Date ...', 'NOV 2026']
    #   row 0 ['Statement Summary', '12 JAN'] / row 1 ['Statement Date ...', '2022']
    for pat in _SPLIT_SUMMARY_PATTERNS:
        m_split = pat.search(haystack)
        if m_split:
            mon = _MONTHS[m_split.group("mon").lower()[:3]]
            return (int(m_split.group("year")), mon)

    # Fallback period hint (e.g. classification.period from doc_class v2)
    hint = _parse_period_str(fallback_period)
    if hint is not None:
        return hint

    # Cashline / "STATEMENT PRINTED ON" date support (when explicit closing
    # patterns did not match and fallback_period is None)
    for tbl in doc.get("tables") or []:
        grid = (tbl.get("data") or {}).get("grid") or []
        for r_idx, row in enumerate(grid):
            for c_idx, cell in enumerate(row):
                cell_txt = _norm_cell(cell.get("text"))
                if "statement printed on" in cell_txt.lower():
                    probe = (
                        [cell_txt]
                        + [_norm_cell(c.get("text")) for c in row[c_idx + 1:]]
                        + [_norm_cell(r[c_idx].get("text")) for r in grid[r_idx + 1:] if c_idx < len(r)]
                        + [_norm_cell(c.get("text")) for r in grid for c in r]
                    )
                    for txt in probe:
                        m_cell = _FULL_DATE_RE.search(txt)
                        if m_cell:
                            mon = _MONTHS[m_cell.group("mon").lower()[:3]]
                            return (int(m_cell.group("year")), mon)

    m_printed = _PRINTED_ON_RE.search(haystack)
    if m_printed:
        mon = _MONTHS[m_printed.group("mon").lower()[:3]]
        return (int(m_printed.group("year")), mon)

    # Last resort: explicit full date in the first ~60 chunks (e.g. Cashline).
    # Effective-dated notices embedded in statement front matter ("W.E.F
    # 1 Jun 2023, the prevailing interest rate ...") are NOT the closing
    # date — a match riding such a prefix is skipped (202312 UOB card
    # statement anchored to a rate-revision notice and year-shifted its
    # Nov/Dec rows by one).
    head = "\n".join(chunks[:60])
    for m_full in _FULL_DATE_RE.finditer(head):
        if _EFFECTIVE_DATE_PREFIX_RE.search(head[max(0, m_full.start() - 24):m_full.start()]):
            continue
        break
    else:
        m_full = None
    if m_full:
        mon = _MONTHS[m_full.group("mon").lower()[:3]]
        return (int(m_full.group("year")), mon)

    return None


def _valid_iso_date(year: int, month: int, day: int) -> str | None:
    if not (1 <= month <= 12):
        return None
    max_day = calendar.monthrange(year, month)[1]
    if not (1 <= day <= max_day):
        return None
    return _dt.date(year, month, day).isoformat()


def _resolve_year(month: int, stmt_period: tuple[int, int] | None) -> int | None:
    if stmt_period is None:
        return None
    stmt_year, stmt_month = stmt_period
    # Dec/Nov rows on Jan/Feb closing statements belong to the previous year.
    if month > stmt_month + 1:
        return stmt_year - 1
    return stmt_year


def parse_row_date(
    raw: str,
    stmt_period: tuple[int, int] | None,
) -> str | None:
    """Parse a table date cell to ISO YYYY-MM-DD, using `stmt_period` to
    resolve the year on DD Mon / DD/MM dates."""
    s = _norm_cell(raw)
    if not s:
        return None

    m = _ISO_DATE_RE.search(s)
    if m:
        return _valid_iso_date(int(m.group("year")), int(m.group("month")), int(m.group("day")))

    m = _FULL_DATE_RE.search(s)
    if m:
        mon = _MONTHS[m.group("mon").lower()[:3]]
        return _valid_iso_date(int(m.group("year")), mon, int(m.group("day")))

    m = _DMY_SLASH_RE.search(s)
    if m:
        return _valid_iso_date(int(m.group("year")), int(m.group("month")), int(m.group("day")))

    m = _DAY_MON_RE.search(s)
    if m:
        mon = _MONTHS[m.group("mon").lower()[:3]]
        year = _resolve_year(mon, stmt_period)
        if year is not None:
            return _valid_iso_date(year, mon, int(m.group("day")))

    m = _DAY_SLASH_MON_RE.search(s)
    if m:
        mon = int(m.group("month"))
        year = _resolve_year(mon, stmt_period)
        if year is not None:
            return _valid_iso_date(year, mon, int(m.group("day")))

    return None


# ============================================================================
# Amount parsing & row filtering
# ============================================================================

def _parse_amount(cell: str) -> tuple[float | None, bool, str | None, bool]:
    """Parse a monetary table cell.

    Returns `(amount, is_cr, currency_override, unparseable)`:
      - `amount`: non-negative float rounded to 2dp, or None if cell is blank/dash/bare unit.
      - `is_cr`: True when cell carries an explicit CR/OD suffix or leading negative/parens.
      - `currency_override`: 3-letter ISO code if prefixed in cell, else None.
      - `unparseable`: True when non-empty text could not be parsed cleanly.
    """
    s = _norm_cell(cell)
    if not s or s in ("-", "–", "—", "$", "S$", "N/A", "NA"):
        return None, False, None, False
    if s.upper() in _CUR_SET:
        return None, False, None, False

    is_cr = False
    if re.search(r"\bCR\s*$", s, re.I):
        is_cr = True
        s = re.sub(r"\s*\bCR\s*$", "", s, flags=re.I).strip()
    elif re.search(r"\bDR\s*$", s, re.I):
        s = re.sub(r"\s*\bDR\s*$", "", s, flags=re.I).strip()
    elif re.search(r"\d\s*OD\s*$", s, re.I):
        is_cr = True
        s = re.sub(r"\s*OD\s*$", "", s, flags=re.I).strip()

    s = _LEAKED_MON_PREFIX_RE.sub("", s)

    cur_override = None
    for cur in _CURRENCIES:
        if s.upper().startswith(cur + " "):
            cur_override = cur
            s = s[len(cur) + 1:].strip()
            break
    if s.upper().startswith("S$"):
        cur_override = cur_override or "SGD"
        s = s[2:].strip()
    elif s.startswith("$"):
        s = s[1:].strip()

    if not s or s in ("-", "–", "—"):
        return None, is_cr, cur_override, False

    if (s.startswith("(") and s.endswith(")")) or s.startswith("-"):
        is_cr = True
        s = s.strip("()").lstrip("-").strip()

    if not _AMOUNT_NUM_RE.match(s):
        return None, is_cr, cur_override, True

    val = round(float(s.replace(",", "")), 2)
    return val, is_cr, cur_override, False


_FIRST_AMT_RE = re.compile(r"\d[\d,]*\.\d{2}")


def _first_amount(cell: str) -> float | None:
    """First monetary figure anywhere inside a (possibly fused) cell.

    Scans for `\\d[\\d,]*\\.\\d{2}` and returns the FIRST match as a
    comma-stripped float, or None when the cell holds no figure. Used as a
    fallback when `_parse_amount` rejects a cell that docling fused from two
    source lines (e.g. `'1,765.38 0.30 CR'` = previous balance + a lost row's
    movement).
    """
    m = _FIRST_AMT_RE.search(_norm_cell(cell))
    if m is None:
        return None
    return round(float(m.group(0).replace(",", "")), 2)


def _is_banner_row(cells: list[str]) -> bool:
    non_empty = [c for c in cells if c]
    if len(non_empty) >= 2 and len(set(non_empty)) == 1:
        return True
    joined = " ".join(non_empty).lower()
    if "card no" in joined and ("'s card" in joined or "©s card" in joined or "card no.:" in joined):
        return True
    if non_empty and all(c.upper() in _CUR_SET or c in ("$", "S$") for c in non_empty):
        return True
    return False


def _is_summary_row(cells: list[str], date_cell: str) -> bool:
    joined = " ".join(c.lower() for c in cells)
    for phrase in _SUMMARY_PHRASES:
        if phrase in joined:
            return True
    dc = _norm_cell(date_cell)
    if _TOTAL_LABEL_RE.match(dc):
        return True
    if not re.search(r"\d", dc):
        for c in cells:
            if _TOTAL_LABEL_RE.match(_norm_cell(c)):
                return True
    return False


def _split_merged_date_desc(cell: str, stmt_period: tuple[int, int] | None) -> tuple[str | None, str]:
    s = _norm_cell(cell)
    for pat in (_ISO_DATE_RE, _FULL_DATE_RE, _DMY_SLASH_RE, _DAY_MON_RE, _DAY_SLASH_MON_RE):
        m = pat.match(s)
        if m:
            iso = parse_row_date(m.group(0), stmt_period)
            rest = s[m.end():].strip(" -–—:")
            return iso, rest
    return None, s


def _grid_to_header_body(
    grid: list[list[dict[str, Any]]],
) -> tuple[list[str], list[list[str]]]:
    """Convert Docling `data.grid` to `(header, body)` cell-text rows for
    `classify_ledger_table`."""
    text_grid = [[_norm_cell(c.get("text")) for c in row] for row in grid]
    hdr_end = _header_end(grid)
    if hdr_end == 0:
        return text_grid[0], text_grid[1:]
    # Multi-row Docling headers have banner row(s) first and column names last.
    return text_grid[hdr_end - 1], text_grid[hdr_end:]


def _table_page(tbl: dict[str, Any]) -> int | None:
    prov = tbl.get("prov") or []
    if prov and isinstance(prov[0], dict):
        pg = prov[0].get("page_no")
        if isinstance(pg, int) and pg >= 1:
            return pg
    return None


def _bbox_edges(
    prov_entry: dict[str, Any],
) -> tuple[float, float, float, float] | None:
    """`(l, b, r, t)` page edges of a docling prov entry, or None.

    Accepts the dumped bbox dict shape; a 4-list is read as docling's
    `[l, t, r, b]` order. Returns None for absent/unusable bboxes and for
    explicit non-BOTTOMLEFT origins — the wrapped-node association below is
    only defined for the BOTTOMLEFT convention (y grows up)."""
    bb = prov_entry.get("bbox") if isinstance(prov_entry, dict) else None
    if isinstance(bb, dict):
        origin = bb.get("coord_origin")
        if origin is not None and str(origin).upper() != "BOTTOMLEFT":
            return None
        try:
            return (float(bb["l"]), float(bb["b"]), float(bb["r"]), float(bb["t"]))
        except (KeyError, TypeError, ValueError):
            return None
    if isinstance(bb, (list, tuple)) and len(bb) == 4:
        try:
            l, t, r, b = (float(v) for v in bb)
        except (TypeError, ValueError):
            return None
        return (l, b, r, t)
    return None


def _apply_wrapped_refno_folds(
    doc: dict[str, Any],
    page_no: int,
    tbl_bbox: tuple[float, float, float, float],
    grid_blob: str,
    drafts: list[dict[str, Any]],
    *,
    tbl_ord: int,
    anomalies: list[dict[str, Any]],
    claimed_digits: set[str],
) -> None:
    """Fold loose wrapped Ref-No `texts[]` nodes into eligible ref-less draft
    rows of one ledger table (issue #30).

    Association rule (from the recon scan, report.md H6): a node is adjacent
    to the table when it sits on the same page, its x-range overlaps the
    table bbox's x-range, and its top edge is at/below the table bbox's
    bottom edge (+8pt slack — the known nodes straddle slightly). Nodes are
    processed in reading order (descending `t`); each claims the bottom-most
    still-unclaimed eligible row (loose nodes sit at/below the table, so the
    nearest row is the lowest remaining one).

    Guards for a fold: node is Ref-No-shaped; its digit run is absent from
    the table's grid text and every draft desc (fused/claimed) and from
    earlier folds (doc-level `claimed_digits`); the table carries the
    sibling ref convention (>=1 non-excluded row with a full ref tail); and
    an eligible target exists (ref-less, not payment/rebate/fee-kind).
    Unclaimed nodes with no eligible target leave a flag-only
    `wrapped_refno_unmatched` anomaly; all other guard failures skip
    silently. The fold appends `" Ref No. : <digits>"` to the target's desc
    and to its equal-text raw_cells entry — NEVER to date/amount/balance/
    currency/direction.
    """
    tbl_l, tbl_b, tbl_r, _ = tbl_bbox
    nodes: list[tuple[float, str, str]] = []
    for tnode in doc.get("texts") or []:
        if not isinstance(tnode, dict):
            continue
        txt = _norm_cell(tnode.get("text"))
        if not txt:
            continue
        m = _WRAP_REF_VALUE_RE.search(txt)
        if m is None:
            continue
        prov = tnode.get("prov") or []
        if not prov or not isinstance(prov[0], dict):
            continue  # no provenance — cannot associate spatially
        if prov[0].get("page_no") != page_no:
            continue
        edges = _bbox_edges(prov[0])
        if edges is None:
            continue
        n_l, _n_b, n_r, n_t = edges
        if n_t > tbl_b + _WRAP_SLACK_PT:
            continue  # node top edge above the table bottom edge + slack
        if n_l > tbl_r or n_r < tbl_l:
            continue  # x-ranges do not overlap
        nodes.append((n_t, m.group(1), txt))

    if not nodes:
        return

    # Sibling convention: >=1 non-extracted-excluded row already carries a
    # full ref tail (the row-level convention this statement family shows).
    non_excluded = [
        d for d in drafts if not _REFLESS_ROW_EXCLUDE_RE.search(d["desc"])
    ]
    if not any(_WRAP_REF_VALUE_RE.search(d["desc"]) for d in non_excluded):
        return  # table lacks the ref convention — silent no-op

    # Eligible targets: ref-less, not payment/rebate/fee-kind, in row order.
    eligible = [
        i for i, d in enumerate(drafts)
        if d["desc"]
        and not _WRAP_REF_VALUE_RE.search(d["desc"])
        and not _REFLESS_ROW_EXCLUDE_RE.search(d["desc"])
    ]

    nodes.sort(key=lambda item: -item[0])  # reading order: topmost first
    folded_digits: set[str] = set()
    for _n_t, digits, txt in nodes:
        if digits in grid_blob:
            continue  # fused into a grid cell; not dropped
        if any(digits in d["desc"] for d in drafts):
            continue  # already claimed by an extracted desc
        if digits in folded_digits or digits in claimed_digits:
            continue  # duplicate of an earlier fold
        if not eligible:
            anomalies.append({
                "kind": "wrapped_refno_unmatched",
                "table_ord": tbl_ord,
                "node_text": txt,
            })
            continue
        target = eligible.pop()  # bottom-most remaining eligible row
        draft = drafts[target]
        tail = f"Ref No. : {digits}"
        old_desc = draft["desc"]
        draft["desc"] = f"{old_desc} {tail}"
        for ci, cell in enumerate(draft["raw_cells"]):
            if cell.strip() == old_desc:
                draft["raw_cells"][ci] = f"{cell} {tail}"
                break
        draft["fold_digits"] = digits
        folded_digits.add(digits)
        claimed_digits.add(digits)


# ============================================================================
# Public extractor
# ============================================================================

def extract_tables(
    doc: dict[str, Any],
    *,
    period: str | None = None,
    institution: str | None = None,
    default_currency: str = "SGD",
) -> list[dict[str, Any]]:
    """Extract typed, content-addressed transaction tables from DoclingDocument JSON.

    Reuses `content_checks.classify_ledger_table` for every table verdict so
    table classification stays single-sourced with `doc_class`. Thin wrapper
    over `_extract_tables_impl` returning only the `tables[]` list
    (backfill_tables compatibility); use `extract_tables_detailed` when the
    wrapped-Ref-No fold / continuation anomaly list is needed too.
    """
    return _extract_tables_impl(
        doc, period=period, institution=institution,
        default_currency=default_currency,
    )[0]


def extract_tables_detailed(
    doc: dict[str, Any],
    *,
    period: str | None = None,
    institution: str | None = None,
    default_currency: str = "SGD",
) -> dict[str, Any]:
    """Like `extract_tables`, but also returns extraction anomalies:
    `{"tables": [...], "anomalies": [...]}`.

    Anomaly kinds (flat dicts, `audit_tables` convention):
      - `wrapped_refno_folded`: a loose wrapped Ref-No text node was folded
        into an eligible ref-less row's desc + raw_cells (carries table_ord,
        row_ord, row_key, raw_cells).
      - `wrapped_refno_unmatched`: a Ref-No-shaped loose node adjacent to a
        ref-convention ledger table had no eligible target row (carries
        table_ord, node_text).
      - `ingrid_continuation_suspect`: flag-only audit anomaly for an in-grid
        body row skipped with empty date cells + empty movement cells + a
        populated ref-less desc directly beneath a numbered row in a
        ref-convention table (carries table_ord, raw_cells). Never folded.
    """
    tables, anomalies = _extract_tables_impl(
        doc, period=period, institution=institution,
        default_currency=default_currency,
    )
    return {"tables": tables, "anomalies": anomalies}


def _extract_tables_impl(
    doc: dict[str, Any],
    *,
    period: str | None = None,
    institution: str | None = None,
    default_currency: str = "SGD",
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Shared extraction body: `(tables, anomalies)`."""
    del institution  # reserved for future per-issuer overrides; currency/polarity derive from headers
    stmt_period = infer_statement_period(doc, fallback_period=period)
    taken_fps: set[str] = set()
    claimed_digits: set[str] = set()  # doc-level folded Ref-No digit runs
    extracted_tables: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []

    for tbl in doc.get("tables") or []:
        grid = (tbl.get("data") or {}).get("grid") or []
        if not grid:
            continue
        header, body = _grid_to_header_body(grid)
        verdict = classify_ledger_table(header, body)
        if verdict is None:
            continue

        tfp = table_fingerprint(grid, taken_fps)
        taken_fps.add(tfp)

        data_rows = body[verdict["header_rows_consumed"]:]
        ncol = verdict["ncol"]
        table_currency = verdict.get("currency") or default_currency
        cols = verdict["cols"]

        # Cheap ref-convention gate for the in-grid continuation flag: any
        # grid cell in this table carrying a Ref-No tail.
        grid_blob = " ".join(
            _norm_cell(c.get("text")) for row in grid for c in row
        )
        tbl_has_ref_convention = _WRAP_REF_VALUE_RE.search(grid_blob) is not None

        # Phase 1: draft rows. desc/raw_cells are finalized here but row_key
        # derivation is deferred so the wrapped-Ref-No fold below can mutate
        # desc BEFORE `row_canonical()` runs — the fold is content, and
        # content-addressed keys must see it or they churn.
        drafts: list[dict[str, Any]] = []
        prev_numbered = False  # previous data row had a parseable date

        for raw0 in data_rows:
            raw_cells = (list(raw0) + [""] * ncol)[:ncol]
            if _is_banner_row(raw_cells):
                prev_numbered = False
                continue

            if verdict["kind"] == "balance_ledger":
                date_idx = cols["date"]
                date_cell = raw_cells[date_idx] if date_idx is not None else ""
                if _is_summary_row(raw_cells, date_cell):
                    prev_numbered = False
                    continue

                if cols["merged_date_desc"] is not None:
                    iso_date, desc = _split_merged_date_desc(date_cell, stmt_period)
                else:
                    iso_date = parse_row_date(date_cell, stmt_period)
                    desc_idx = cols["desc"]
                    desc = raw_cells[desc_idx] if desc_idx is not None else ""

                w_idx = cols["withdrawal"]
                d_idx = cols["deposit"]
                b_idx = cols["balance"]

                w_val, _, w_cur, w_bad = (
                    _parse_amount(raw_cells[w_idx]) if w_idx is not None
                    else (None, False, None, False)
                )
                d_val, _, d_cur, d_bad = (
                    _parse_amount(raw_cells[d_idx]) if d_idx is not None
                    else (None, False, None, False)
                )
                b_val, b_cr, b_cur, _ = (
                    _parse_amount(raw_cells[b_idx]) if b_idx is not None
                    else (None, False, None, False)
                )
                if b_val is not None and b_cr:
                    b_val = -b_val

                row_numbered = iso_date is not None

                if w_val is not None and d_val is None:
                    amount = w_val
                    direction = "debit"
                    cur = w_cur or b_cur or table_currency
                elif d_val is not None and w_val is None:
                    amount = d_val
                    direction = "credit"
                    cur = d_cur or b_cur or table_currency
                elif w_val is not None and d_val is not None:
                    # Both columns populated on one row: skip rather than guess
                    prev_numbered = row_numbered
                    continue
                else:
                    # No movement (blank / continuation / unparseable)
                    if (
                        tbl_has_ref_convention
                        and prev_numbered
                        and not date_cell
                        and desc
                        and not _WRAP_REF_VALUE_RE.search(desc)
                    ):
                        anomalies.append({
                            "kind": "ingrid_continuation_suspect",
                            "table_ord": len(extracted_tables),
                            "raw_cells": raw_cells,
                        })
                    prev_numbered = row_numbered
                    continue

                balance = b_val

            else:  # card_ledger
                date_idx = cols["date"]
                post_idx = cols["post_date"]
                date_cell = raw_cells[date_idx] if date_idx is not None else ""
                if not date_cell and post_idx is not None:
                    date_cell = raw_cells[post_idx]
                if _is_summary_row(raw_cells, date_cell):
                    prev_numbered = False
                    continue

                iso_date = parse_row_date(date_cell, stmt_period)
                desc_parts = []
                for di in cols["desc_cols"]:
                    part = raw_cells[di]
                    if not part or part in ("$", "S$"):
                        continue
                    # Strip stray trailing '$' leaked from a split currency column
                    part = re.sub(r"\s+\$$", "", part).strip()
                    if part:
                        desc_parts.append(part)
                desc = " ".join(desc_parts)
                row_numbered = iso_date is not None

                amt_idx = cols["amount"]
                amt_val, is_cr, amt_cur, amt_bad = _parse_amount(raw_cells[amt_idx])
                if amt_val is None or amt_bad:
                    if (
                        tbl_has_ref_convention
                        and prev_numbered
                        and not date_cell
                        and desc
                        and not _WRAP_REF_VALUE_RE.search(desc)
                    ):
                        anomalies.append({
                            "kind": "ingrid_continuation_suspect",
                            "table_ord": len(extracted_tables),
                            "raw_cells": raw_cells,
                        })
                    prev_numbered = row_numbered
                    continue

                amount = amt_val
                direction = "credit" if is_cr else "debit"
                cur = amt_cur or table_currency
                balance = None

            prev_numbered = row_numbered
            drafts.append({
                "date": iso_date,
                "desc": desc,
                "amount": amount,
                "direction": direction,
                "currency": cur,
                "balance": balance,
                "raw_cells": raw_cells,
                "fold_digits": None,
            })

        # Phase 2: fold loose wrapped Ref-No nodes into eligible ref-less
        # drafts (desc + raw_cells) BEFORE key derivation.
        tbl_prov = tbl.get("prov") or []
        page_no = _table_page(tbl)
        tbl_bbox = _bbox_edges(tbl_prov[0]) if tbl_prov else None
        if page_no is not None and tbl_bbox is not None:
            _apply_wrapped_refno_folds(
                doc, page_no, tbl_bbox, grid_blob, drafts,
                tbl_ord=len(extracted_tables),
                anomalies=anomalies,
                claimed_digits=claimed_digits,
            )

        # Phase 3: content-addressed row keys over the (possibly folded) descs.
        rows_out: list[dict[str, Any]] = []
        taken_row_keys: set[str] = set()
        for draft in drafts:
            canon = row_canonical(
                draft["date"], draft["desc"], draft["amount"],
                draft["direction"], draft["currency"],
            )
            rkey = base36_id(canon, taken_row_keys)
            taken_row_keys.add(rkey)
            row = {
                "row_key": rkey,
                "ord": len(rows_out),
                "date": draft["date"],
                "desc": draft["desc"],
                "amount": draft["amount"],
                "direction": draft["direction"],
                "balance": draft["balance"],
                "currency": draft["currency"],
                "raw_cells": draft["raw_cells"],
            }
            rows_out.append(row)
            if draft["fold_digits"] is not None:
                anomalies.append({
                    "kind": "wrapped_refno_folded",
                    "table_ord": len(extracted_tables),
                    "row_ord": row["ord"],
                    "row_key": rkey,
                    "raw_cells": draft["raw_cells"],
                })

        extracted_tables.append({
            "table_fp": tfp,
            "ord": len(extracted_tables),
            "page": _table_page(tbl),
            "rows": rows_out,
        })

    return extracted_tables, anomalies


# ============================================================================
# Mathematical self-verification audit (Step 3 accuracy helper)
# ============================================================================

def audit_tables(
    doc: dict[str, Any],
    tables: list[dict[str, Any]],
    *,
    period: str | None = None,
) -> dict[str, Any]:
    """Cross-check extracted `tables[]` against control totals and running
    balances present in the source DoclingDocument JSON.

    Returns:
      {
        "status": "pass" | "fail" | "unchecked",
        "checks_passed": int,
        "checks_failed": int,
        "total_tables": int,
        "total_rows": int,
        "failures": [...],
        "anomalies": [...],
      }
    """
    stmt_period = infer_statement_period(doc, fallback_period=period)
    failures: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []
    passed = 0
    failed = 0

    # Pair Docling ledger grids with extracted tables in order
    ledger_grids: list[tuple[dict[str, Any], list[list[str]]]] = []
    for tbl in doc.get("tables") or []:
        grid = (tbl.get("data") or {}).get("grid") or []
        if not grid:
            continue
        header, body = _grid_to_header_body(grid)
        verdict = classify_ledger_table(header, body)
        if verdict is None:
            continue
        ledger_grids.append((verdict, body[verdict["header_rows_consumed"]:]))

    if len(ledger_grids) != len(tables):
        failures.append({
            "kind": "table_count_mismatch",
            "docling_ledgers": len(ledger_grids),
            "extracted_tables": len(tables),
        })
        failed += 1

    # Cumulative trackers across continued tables within one statement
    bal_cum_w = 0.0
    bal_cum_d = 0.0
    bal_prev_running: float | None = None

    card_prev_bal: float | None = None
    card_cum_net = 0.0
    card_has_rows = False
    card_kind_seen: str | None = None  # "credit_card" | "debit_card" | "cashline"

    for idx, (ext_tbl, (verdict, data_rows)) in enumerate(zip(tables, ledger_grids)):
        ncol = verdict["ncol"]
        cols = verdict["cols"]
        rows = ext_tbl["rows"]

        # Check row-level anomalies (missing date)
        for r in rows:
            if r["date"] is None:
                anomalies.append({
                    "kind": "missing_date",
                    "table_ord": idx,
                    "row_ord": r["ord"],
                    "raw_cells": r["raw_cells"],
                })

        if verdict["kind"] == "balance_ledger":
            if cols["merged_wd"] is not None:
                # Check if any non-summary row had data in merged_wd
                for raw0 in data_rows:
                    rc = (list(raw0) + [""] * ncol)[:ncol]
                    if not _is_summary_row(rc, rc[cols["date"]]):
                        val, _, _, bad = _parse_amount(rc[cols["merged_wd"]])
                        if val is not None or bad:
                            anomalies.append({
                                "kind": "merged_wd_column",
                                "table_ord": idx,
                                "raw_cells": rc,
                            })

            # Seed B/F from data_rows OR header (fused One Account_202506 shape)
            bf_val: float | None = None
            hdr_joined = " ".join(verdict["header"]).lower()
            if "balance b/f" in hdr_joined or "balance brought forward" in hdr_joined:
                m_bf = re.search(r"(\d[\d,]*\.\d{2})\s*$", verdict["header"][cols["balance"]])
                if m_bf:
                    bf_val = float(m_bf.group(1).replace(",", ""))
            total_w: float | None = None
            total_d: float | None = None
            for raw0 in data_rows:
                rc = (list(raw0) + [""] * ncol)[:ncol]
                joined = " ".join(c.lower() for c in rc)
                date_cell = _norm_cell(rc[cols["date"]]) if cols["date"] is not None else ""
                if "balance b/f" in joined or "balance brought forward" in joined:
                    v, v_cr, _, _ = _parse_amount(rc[cols["balance"]])
                    if v is not None:
                        bf_val = -v if v_cr else v
                        bal_cum_w = 0.0
                        bal_cum_d = 0.0
                        bal_prev_running = bf_val
                    continue
                if (
                    (_TOTAL_LABEL_RE.match(date_cell) or not re.search(r"\d", date_cell))
                    and any(_TOTAL_LABEL_RE.match(_norm_cell(c)) for c in rc)
                    and "carried forward" not in joined
                ):
                    if cols["withdrawal"] is not None:
                        tw, _, _, tw_bad = _parse_amount(rc[cols["withdrawal"]])
                        if tw_bad:
                            anomalies.append({"kind": "unparseable_total_w", "table_ord": idx, "raw_cells": rc})
                        elif tw is not None:
                            total_w = tw
                    if cols["deposit"] is not None:
                        td, _, _, td_bad = _parse_amount(rc[cols["deposit"]])
                        if td_bad:
                            anomalies.append({"kind": "unparseable_total_d", "table_ord": idx, "raw_cells": rc})
                        elif td is not None:
                            total_d = td
                    continue
                if _is_banner_row(rc) or _is_summary_row(rc, date_cell):
                    continue
                # Detect unparseable or double-sided movement cells that extractor skipped
                w_v, _, _, w_b = _parse_amount(rc[cols["withdrawal"]]) if cols["withdrawal"] is not None else (None, False, None, False)
                d_v, _, _, d_b = _parse_amount(rc[cols["deposit"]]) if cols["deposit"] is not None else (None, False, None, False)
                if w_b or d_b:
                    anomalies.append({"kind": "unparseable_amount", "table_ord": idx, "raw_cells": rc})
                if w_v is not None and d_v is not None:
                    anomalies.append({"kind": "both_wd_populated", "table_ord": idx, "raw_cells": rc})

            # 1. Running balance continuity
            prev = bf_val if bf_val is not None else bal_prev_running
            for r in rows:
                b = r["balance"]
                if b is None:
                    continue
                if prev is not None:
                    delta = -r["amount"] if r["direction"] == "debit" else r["amount"]
                    expect = round(prev + delta, 2)
                    if abs(expect - b) > 0.011:
                        failed += 1
                        failures.append({
                            "kind": "balance_continuity",
                            "table_ord": idx,
                            "row_ord": r["ord"],
                            "prev": prev,
                            "expected": expect,
                            "got": b,
                            "row": r["raw_cells"][:5],
                        })
                    else:
                        passed += 1
                prev = b
            bal_prev_running = prev

            # 2. Table totals (segment or cumulative)
            seg_w = round(sum(r["amount"] for r in rows if r["direction"] == "debit"), 2)
            seg_d = round(sum(r["amount"] for r in rows if r["direction"] == "credit"), 2)
            if rows:
                bal_cum_w = round(bal_cum_w + seg_w, 2)
                bal_cum_d = round(bal_cum_d + seg_d, 2)
            if total_w is not None or total_d is not None:
                seg_ok = (
                    (total_w is None or abs(seg_w - total_w) <= 0.011)
                    and (total_d is None or abs(seg_d - total_d) <= 0.011)
                )
                cum_ok = (
                    (total_w is None or abs(bal_cum_w - total_w) <= 0.011)
                    and (total_d is None or abs(bal_cum_d - total_d) <= 0.011)
                )
                if seg_ok or cum_ok:
                    passed += 1
                    bal_cum_w = 0.0
                    bal_cum_d = 0.0
                else:
                    failed += 1
                    failures.append({
                        "kind": "balance_totals_mismatch",
                        "table_ord": idx,
                        "seg": [seg_w, seg_d],
                        "cum": [bal_cum_w, bal_cum_d],
                        "stated": [total_w, total_d],
                    })

        else:  # card_ledger
            hdr_low = " ".join(c.lower() for c in verdict["header"])
            if "post date" in hdr_low:
                card_kind_seen = "credit_card"
            elif "transaction activity" in hdr_low:
                card_kind_seen = "cashline"
            else:
                card_kind_seen = "debit_card"

            amt_idx = cols["amount"]
            seg_net = round(
                sum(r["amount"] if r["direction"] == "debit" else -r["amount"] for r in rows),
                2,
            )
            if rows:
                card_has_rows = True
                card_cum_net = round(card_cum_net + seg_net, 2)

            stated_subtotal: float | None = None
            stated_total: float | None = None
            stated_closing: float | None = None
            for raw0 in data_rows:
                rc = (list(raw0) + [""] * ncol)[:ncol]
                joined = " ".join(c.lower() for c in rc)
                date_cell = _norm_cell(rc[cols["date"]]) if cols["date"] is not None else ""
                if not date_cell and cols["post_date"] is not None:
                    date_cell = _norm_cell(rc[cols["post_date"]])
                if "previous balance" in joined:
                    v, v_cr, _, _ = _parse_amount(rc[amt_idx])
                    fused_fallback = False
                    if v is None:
                        # Docling may fuse the PREVIOUS BALANCE summary line
                        # with a following transaction row into one grid cell
                        # (e.g. '1,765.38 0.30 CR' = prev balance + a lost
                        # 0.30 CR movement). The trailing CR belongs to the
                        # lost row, so the first figure seeds the prev balance
                        # un-negated.
                        v = _first_amount(rc[amt_idx])
                        if v is not None:
                            fused_fallback = True
                            anomalies.append({
                                "kind": "fused_prev_balance_cell",
                                "table_ord": idx,
                                "raw_cells": rc,
                            })
                    if v is not None:
                        card_prev_bal = (
                            -v if (v_cr and not fused_fallback) else v
                        )
                        card_cum_net = seg_net  # reset for new card section
                    continue
                if "closing balance" in joined:
                    v, v_cr, _, _ = _parse_amount(rc[amt_idx])
                    if v is not None:
                        stated_closing = -v if v_cr else v
                    continue
                if "sub total" in joined or "sub-total" in joined:
                    v, v_cr, _, _ = _parse_amount(rc[amt_idx])
                    if v is not None:
                        stated_subtotal = -v if v_cr else v
                    continue
                if "total balance for " in joined or (
                    (_TOTAL_LABEL_RE.match(date_cell) or not re.search(r"\d", date_cell))
                    and any(_TOTAL_LABEL_RE.match(_norm_cell(c)) for c in rc)
                ):
                    # Handle fused cell 'TOTAL $ 21.80'
                    cell_txt = rc[amt_idx]
                    m_tot = re.search(r"(\d[\d,]*\.\d{2})(\s*CR)?\s*$", cell_txt, re.I)
                    if m_tot:
                        tv = float(m_tot.group(1).replace(",", ""))
                        stated_total = -tv if m_tot.group(2) else tv
                    continue
                if not _is_banner_row(rc) and not _is_summary_row(rc, date_cell):
                    _, _, _, bad = _parse_amount(rc[amt_idx])
                    if bad:
                        anomalies.append({"kind": "unparseable_amount", "table_ord": idx, "raw_cells": rc})

            # Verify card control total when a closing/subtotal/total row closed this card section
            target = (
                stated_closing if stated_closing is not None
                else (stated_subtotal if stated_subtotal is not None else stated_total)
            )
            if target is not None and (card_has_rows or card_prev_bal is not None):
                base = card_prev_bal if card_prev_bal is not None else 0.0
                expected_with_prev = round(base + card_cum_net, 2)
                expected_no_prev = round(card_cum_net, 2)
                if abs(expected_with_prev - target) <= 0.011 or (
                    card_kind_seen in ("debit_card", "cashline")
                    and abs(expected_no_prev - target) <= 0.011
                ):
                    passed += 1
                    card_prev_bal = None
                    card_cum_net = 0.0
                    card_has_rows = False
                else:
                    failed += 1
                    failures.append({
                        "kind": f"{card_kind_seen}_total_mismatch",
                        "table_ord": idx,
                        "prev_balance": card_prev_bal,
                        "itemized_net": card_cum_net,
                        "expected": expected_with_prev,
                        "stated": target,
                    })
                    card_prev_bal = None
                    card_cum_net = 0.0
                    card_has_rows = False

    if failed:
        status = "fail"
    elif passed:
        status = "pass"
    else:
        status = "unchecked"

    return {
        "status": status,
        "checks_passed": passed,
        "checks_failed": failed,
        "total_tables": len(tables),
        "total_rows": sum(len(t["rows"]) for t in tables),
        "stmt_period": f"{stmt_period[0]}-{stmt_period[1]:02d}" if stmt_period else None,
        "failures": failures,
        "anomalies": anomalies,
    }
