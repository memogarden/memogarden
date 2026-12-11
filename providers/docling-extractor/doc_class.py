"""doc_class — content-only document classification for ingested documents.

Stage-2 v2 (register C1, amends A2 — provisional until operator-ratified):
`mixed` is retired as a stored class value; a consolidated/multi-section
document is a COMPOSITION, not a type. doc_class answers the species
(product family) with month-to-month stability; the classification object
carries composition (structure), institution, and period as item metadata.

Species decision ladder (evidence-carrying throughout — "today's sorting
= tomorrow's audit trail"):
  payslip   — payslip markers ≥2 (pay document for a person: net/gross
              pay, salary items, CPF contribution lines, or an employer
              income/commission statement with a deduction block). Runs
              FIRST: a payslip's periodic money tables look like bank
              ledgers, so payslip wins over statement when both match.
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
    "payslip", "statement", "overview", "bill", "notice", "policy",
    "document", "unknown",
)

# Content-only species markers. The statement family carries the bank
# product titles (C1: a doc issued as the account's statement product is
# `statement` regardless of this month's composition); the overview
# markers shrink to point-in-time account state.
RULES = (
    # Pay documents. Two positive shapes calibrated on the live corpus
    # (2026-12-09, 2075 artifacts, 0 false positives — see ladder guard
    # ≥2): (a) employer pay slips — net/gross/take-home pay, salary
    # items, CPF contribution lines (the pair with employee/employer is
    # required: bare "CPF" is bank-statement CPFIS and the CPF yearly
    # statement's vocabulary); (b) adviser INCOME/COMMISSION STATEMENT
    # + deduction blocks (the Manulife payslip shape: commission pay
    # with clawback/misc deductions, currently mis-stamped statement).
    # Weak singles ("pay period", "net income") never flip alone — the
    # bank/insurance corpus carries each in benign contexts.
    ("payslip", (
        "payslip", "pay slip", "salary slip",
        "net pay", "gross pay", "take-home pay", "take home pay",
        "basic salary", "basic pay",
        "employee cpf", "employer cpf", "cpf employee", "cpf employer",
        "income statement", "commission statement",
        "statement of deduction", "miscellaneous deduction",
        "net income", "pay period",
    )),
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

# Payslip evidence that names pay money or the pay-slip document itself.
# ≥1 strong marker lifts confidence to high even at the 2-marker guard
# (a weak-weak pair like "net income"+"pay period" stays medium).
_PAYSLIP_STRONG = frozenset((
    "payslip", "pay slip", "salary slip",
    "net pay", "gross pay", "take-home pay", "take home pay",
    "basic salary", "basic pay",
    "employee cpf", "employer cpf", "cpf employee", "cpf employer",
))

# Content-only issuer identification (D10's classification triad, now
# built). Word-boundary regexes (case-insensitive — classify() sees the
# lowercased text) to avoid substring false positives; unknown (None) is
# the honest fallback. Extend on evidence.
ISSUERS = (
    ("DBS POSB", re.compile(r"\b(DBS|POSB)\b", re.I)),
    ("UOB", re.compile(r"\bUOB\b|United Overseas Bank", re.I)),
    ("OCBC", re.compile(r"\bOCBC\b", re.I)),
    ("SP Group", re.compile(r"\bSP\s+(Services|Group)\b", re.I)),
    # SP consolidated utility bills (water + gas + electricity sections
    # in one document): the City Energy string is a SECTION brand inside
    # the bill ("Gas Services by City Energy Pte. Ltd. (as Trustee of
    # City Energy Trust)"), never the issuer. The SP bill's own identity
    # markers — the PUB water section, or the account block whose Total
    # Amount Payable summary follows — sit at/near the bill head, BEFORE
    # the gas section, so they win _institution's earliest-match rule
    # (2026-12-11 corpus: SP bills stamped City Energy off the gas
    # brand). A document carrying ONLY the City Energy phrase (a genuine
    # standalone City Energy document) matches neither marker and keeps
    # City Energy.
    ("SP Services", re.compile(
        r"water\s+services\s+by\s+public\s+utilities\s+board"
        r"|account\s+no\.\s*:?\s*\d{9,}"
        r"(?=[\s\S]{0,6000}\btotal\s+amount\s+payable\b)", re.I)),
    ("Senoko", re.compile(r"\bSenoko\b", re.I)),
    ("Singtel", re.compile(r"\bSingtel\b", re.I)),
    ("StarHub", re.compile(r"\bStarHub\b", re.I)),
    ("AIA", re.compile(r"\bAIA\b", re.I)),
    ("City Energy", re.compile(r"\bCity\s+Energy\b", re.I)),
    ("Great Eastern", re.compile(r"\bGreat\s+Eastern\b", re.I)),
    ("Prudential", re.compile(r"\bPrudential\b", re.I)),
    # NTUC Income Insurance (brand "income") — phrase-anchored so a
    # bank statement's incidental "income" never matches; the
    # hire-purchase bank named inside a motor-renewal letter must not
    # win the issuer (SMX2788S 2026-12-08: "United Overseas Bank
    # Limited" in a 'Hire Purchase Company' cell classified UOB).
    ("Income", re.compile(
        r"income\s+insurance|me\.income\.com\.sg"
        r"|insuring\s+with\s+us\s+at\s+income|ntuc\s+income", re.I)),
)

# Content-only period extraction, normalized to YYYY-MM (the month the
# document attests to). "as at" anchors statements; range forms take the
# END month (the bill's closing month). Named groups: _MONTH_RE carries
# its own capture, so patterns address months/years BY NAME. Entries are
# (name, gates, pattern) and run in priority order; a gates tuple holds
# lowercase substrings (the RULES idiom) of which ANY must be present or
# the rule is skipped — document-gated patterns can never fire outside
# their content family.
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun",
           "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH_RE = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
# Full English month names: the Senoko bill heading spells months out
# ("BILL NOVEMBER 2026"); _month_num's prefix mapping consumes them.
_FULL_MONTHS = (r"january|february|march|april|may|june|july|august"
                r"|september|october|november|december")
# Gate markers for the Senoko bill-heading period patterns: a Senoko
# electricity bill always names its species (ELECTRICITY TAX INVOICE)
# or its issuer account (Senoko Account No / Senoko Energy letterhead).
# With none present the heading words must not anchor a period — a bank
# statement can carry "bill <month> <year>" in payment-reminder prose.
_SENOKO_BILL_GATES = (
    "electricity tax invoice", "senoko account no", "senoko energy",
)
PERIOD_PATTERNS = (
    # "as at 30 Nov 2026" / "as at 30 November 2026"
    ("as-at", None, re.compile(
        r"as at\s+(?P<day>\d{1,2})\s+(?P<mon>" + _MONTH_RE
        + r")\.?\s+(?P<year>\d{4})", re.I)),
    # "Statement Date ... 12 NOV 2021" / "STATEMENT PRINTED ON 20 Mar 2020"
    # (card/credit-line closing stamps — the closing month is the period).
    ("statement-date", None, re.compile(
        r"(?:statement\s+date|statement\s+printed\s+on)\b[^0-9\n]{0,40}"
        r"(?P<day>\d{1,2})\s+(?P<mon>" + _MONTH_RE + r")\.?\s+(?P<year>\d{4})",
        re.I)),
    # "Period of Insurance :05 Jan 2026 to 04 Jan 2027" (insurance
    # renewal coverage) — the START month is the renewal event the
    # document attests to; the generic range-end rule's closing-month
    # semantics are bill-specific and would take the coverage END
    # month (SMX2788S 2026-12-08: the renewal letter classified
    # 2027-01, a year past its renewal).
    ("insurance-start", None, re.compile(
        r"period\s+of\s+insurance[^\n\d]{0,40}"
        r"(?P<day>\d{1,2})\s+(?P<mon>" + _MONTH_RE
        + r")\.?\s+(?P<year>\d{4})", re.I)),
    # "## BILL NOVEMBER 2026" (Senoko bill heading, forward word order,
    # full month names) — the bill month is the month the bill attests
    # to. Sits ABOVE the generic range-end rule, whose closing-month
    # semantics otherwise grab the bill's "Contract Period: 28 Oct 2025
    # - 27 Oct 2027" (LifePower24) line: the 2026-12-11 Senoko corpus
    # stamped 2027-10 off the contract END (evidence literally
    # "[range-end: 28 oct 2025 - 27 oct 2027]") — the true anchor is
    # the heading (the 530564 batch). Gated to Senoko-bill content.
    ("senoko-bill-heading", _SENOKO_BILL_GATES, re.compile(
        r"\bbill\s+(?P<mon>" + _FULL_MONTHS
        + r")\s+(?P<year>20\d{2})\b", re.I)),
    # Reversed heading word order: "## OCTOBER 2026 BILL" (the 828809
    # batch). Same gate, same precedence slot as senoko-bill-heading.
    ("senoko-bill-heading-rev", _SENOKO_BILL_GATES, re.compile(
        r"\b(?P<mon>" + _FULL_MONTHS
        + r")\s+(?P<year>20\d{2})\s+bill\b", re.I)),
    # "01 Nov 2026 to 30 Nov 2026" (statement/billing period ranges) —
    # the END month wins.
    ("range-end", None, re.compile(
        r"\d{1,2}\s+(?:" + _MONTH_RE + r")\.?\s+\d{4}\s*(?:to|-|–|—)\s*"
        r"(?P<day>\d{1,2})\s+(?P<mon>" + _MONTH_RE
        + r")\.?\s+(?P<year>\d{4})", re.I)),
    # "Pay Period: Nov 2022" / "pay month DECEMBER 2021" (labeled pay
    # periods) — LAST so every statement/bill pattern keeps winning;
    # unlabeled month stamps ("INCOME STATEMENT NOVEMBER 2020") are not
    # clean enough and stay None (honest fallback).
    ("pay-period", None, re.compile(
        r"pay\s+(?:period|month)\b[^0-9\n]{0,20}(?P<mon>" + _MONTH_RE
        + r")\.?\s+(?P<year>\d{4})", re.I)),
)

# Markdown row-split fallback (runs only after every PERIOD_PATTERN
# missed): the docling MARKDOWN rendering of some statements (UOB card
# months, DBS Cashline) puts the statement-date label and its value in
# DIFFERENT table rows/cells — day on one row, MON YEAR on the next —
# a gap the one-line pattern cannot span (it forbids \n). The label row
# plus its next 1-3 meaningful lines are searched for the complementary
# parts (_period_markdown_statement_date). Due-date rows are never
# candidates nor complements.
_MD_LABEL = re.compile(
    r"statement\s+(?:date|summary)|statement\s+printed\s+on", re.I)
# Due-date context in any form: 'Payment Due Date', the boilerplate
# "…the 'Payment Due' date…" (apostrophe between), and prose instructions
# like 'Please pay by 02 JAN 2024' (Payment Advice sections). Lines/cells
# matching this never anchor a period nor donate a date — the UOB 202312
# card statement classified 2024-01 off its payment DUE date this way.
_MD_DUE_DATE = re.compile(
    r"due\s*['’]?\s*date|pay(?:ment)?\s+by\b", re.I)
_MD_SEP_LINE = re.compile(r"^\s*\|[\s:|-]+\|\s*$")
_MD_DAY_CELL = re.compile(r"^\s*(?P<day>\d{1,2})\s*$", re.I)
_MD_DAY_MON_CELL = re.compile(
    r"^\s*(?P<day>\d{1,2})\s+(?P<mon>" + _MONTH_RE + r")\.?\s*$", re.I)
_MD_MON_YEAR_CELL = re.compile(
    r"^\s*(?P<mon>" + _MONTH_RE + r")\.?\s+(?P<year>20\d{2})\s*$", re.I)
# Month-only summary cell ('| Statement Summary | DEC |') and the DAY YEAR
# value cell it pairs with ('| Statement Date … | 12 2023 |') — the UOB
# card-month shape where the docling markdown splits the printed date
# across THREE cells (month in the summary row, day+year in the next).
_MD_MON_CELL = re.compile(
    r"^\s*(?P<mon>" + _MONTH_RE + r")\.?\s*$", re.I)
_MD_DAY_YEAR_CELL = re.compile(
    r"^\s*(?P<day>\d{1,2})\s+(?P<year>20\d{2})\s*$", re.I)
_MD_YEAR_CELL = re.compile(r"^\s*(?P<year>20\d{2})\s*$", re.I)
_MD_FULL_DATE = re.compile(
    r"(?<!\d)(?P<day>\d{1,2})\s+(?P<mon>" + _MONTH_RE
    + r")\.?\s+(?P<year>20\d{2})(?!\w)", re.I)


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


def _month_num(mon: str) -> int | None:
    """Month name (abbreviation or full word, any case) → 1-12; None if
    not a month. The single mapping for every period extractor below."""
    m = mon.lower()
    return next((i + 1 for i, m0 in enumerate(_MONTHS) if m.startswith(m0)),
                None)


def _period(text: str) -> tuple:
    """Issue period YYYY-MM from content; returns (period, evidence).

    PERIOD_PATTERNS run in priority order (as-at, one-line
    statement-date, insurance-start, the gated Senoko bill-heading
    pair, range-end; evidence names which matched) — gated entries
    require their content markers before they may fire. When every
    pattern misses, a markdown fallback reassembles statement dates
    whose label and value the MARKDOWN rendering split across table
    rows.
    """
    for name, gates, pat in PERIOD_PATTERNS:
        if gates and not any(g in text for g in gates):
            continue  # gated rule: content markers absent — never fires
        m = pat.search(text)
        if m:
            mm = _month_num(m.group("mon"))
            if mm is not None:
                year = int(m.group("year"))
                return f"{year}-{mm:02d}", [f"{name}: {m.group(0)[:60]}"]
    return _period_markdown_statement_date(text)


def _md_cells(line: str) -> list | None:
    """Pipe cells of a markdown table row (stripped), else None for
    non-row lines."""
    s = line.strip()
    if not s.startswith("|"):
        return None
    return [c.strip() for c in s.strip("|").split("|")]


def _md_period(
    day_s: str, mon_s: str, year_s: str, combined: str,
) -> tuple | None:
    """Validated (YYYY-MM, evidence) from recombined date parts, else
    None (day/month must actually be one)."""
    mm = _month_num(mon_s)
    day = int(day_s)
    if mm is None or not 1 <= day <= 31:
        return None
    return (f"{int(year_s)}-{mm:02d}",
            [f"statement-date-md: {combined!r}"[:60]])


def _period_markdown_statement_date(text: str) -> tuple:
    """Statement period from a date split across markdown table rows.

    Earliest label row that reassembles a date wins (the _institution
    earliest-offset convention). The shapes (label row on top):
      | Statement Summary                 | 12        |
      | Statement Date Total Credit Limit | NOV 2026  |  day + MON YEAR
      | Statement Summary                 | 12 JAN    |
      | Statement Date Total Credit Limit | 2022      |  DD MON + YEAR
      | CASHLINE ACCOUNT NO | STATEMENT PRINTED ON | CREDIT LIMIT |
      | 082-489134-0        | 21 Apr 2019           | S$5,750.00   |
    (label-only row: the full date sits in a cell of the value row
    below it). Returns (None, []) when nothing reassembles.
    """
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if not _MD_LABEL.search(line):
            continue
        # The due-date guard is PER-CELL, not per-line: the Cashline
        # header row legitimately carries 'PAYMENT DUE DATE' in ANOTHER
        # column than the statement-date stamp; only rows whose own
        # date-bearing cell is a due-date cell are rejected.
        cells = _md_cells(line) or []
        # Date segments carried by the label ROW. When a statement-date
        # label cell exists, only cells AFTER it are scanned — the shape
        # '| Statement Date | 13 | MAR 2022 |' puts the day and MON YEAR
        # in the cells following the label, and scanning the whole row
        # indiscriminately would lose the day→MON YEAR pairing.
        label_col = None
        for idx, c in enumerate(cells):
            if _MD_LABEL.search(c) and not _MD_DUE_DATE.search(c):
                label_col = idx
                break
        scan_cells = cells[label_col + 1:] if label_col is not None else cells
        parts = []  # partial date segments carried by the label row
        for c in scan_cells:
            if _MD_DUE_DATE.search(c):
                continue
            m = _MD_DAY_CELL.match(c)
            if m:
                parts.append((m.group("day"), None))
                continue
            m = _MD_DAY_MON_CELL.match(c)
            if m:
                parts.append((m.group("day"), m.group("mon")))
                continue
            m = _MD_MON_YEAR_CELL.match(c)
            if m:
                parts.append((None, (m.group("mon"), m.group("year"))))
                continue
            m = _MD_MON_CELL.match(c)
            if m:
                parts.append((None, (m.group("mon"), None)))
        if cells and label_col is None:
            # no statement-date cell on this line at all (the label hit
            # came from a due-date cell) — not a candidate row
            continue
        window = []  # next 1-3 meaningful lines (blank/sep/due skipped)
        for nxt in lines[i + 1:]:
            s = nxt.strip()
            if not s or _MD_SEP_LINE.match(nxt):
                continue
            nxt_cells = _md_cells(nxt)
            if nxt_cells and all(_MD_DUE_DATE.search(c) for c in nxt_cells if c):
                continue
            if _MD_DUE_DATE.search(nxt) and not nxt_cells:
                continue
            window.append(nxt)
            if len(window) == 3:
                break
        # When the label row IS a full header (Cashline shape), pick the
        # value cell sitting under the statement-date LABEL column rather
        # than the first full date anywhere on the row (which would grab
        # the PAYMENT DUE DATE value, '16 May 2019').
        for day_s, mon_s in parts:
            if day_s is None:
                continue  # MON YEAR segment — pairs with a day segment
            # Same-row completion first: day from one cell, MON YEAR from
            # the next ('| Statement Date | 13 | MAR 2022 |').
            if mon_s is None:
                my = next((p[1] for p in parts
                           if p[0] is None and p[1] is not None), None)
                if my is not None:
                    got = _md_period(day_s, my[0], my[1],
                                     f"{day_s} {my[0]} {my[1]}")
                    if got:
                        return got
            for nxt in window:
                row_cells = _md_cells(nxt) or []
                candidates = []
                if label_col is not None and label_col < len(row_cells):
                    candidates.append(row_cells[label_col])
                candidates.extend(row_cells)
                for c in candidates:
                    if _MD_DUE_DATE.search(c):
                        continue
                    if mon_s is None:
                        m = _MD_MON_YEAR_CELL.match(c)
                        if m:
                            got = _md_period(
                                day_s, m.group("mon"), m.group("year"),
                                f"{day_s} {m.group('mon')} "
                                f"{m.group('year')}")
                            if got:
                                return got
                    else:
                        m = _MD_YEAR_CELL.match(c)
                        if m:
                            got = _md_period(
                                day_s, mon_s, m.group("year"),
                                f"{day_s} {mon_s} {m.group('year')}")
                            if got:
                                return got
        # Month-only label row + DAY YEAR value row ('| Statement Summary |
        # DEC |' then '| Statement Date … | 12 2023 |'): the month rides the
        # label row, day+year the value row underneath (UOB card months).
        float_mon = next((p[1][0] for p in parts
                          if p[0] is None and p[1] is not None
                          and p[1][1] is None), None)
        if float_mon is not None:
            for nxt in window:
                for c in (_md_cells(nxt) or []):
                    if _MD_DUE_DATE.search(c):
                        continue
                    m = _MD_DAY_YEAR_CELL.match(c)
                    if m:
                        got = _md_period(
                            m.group("day"), float_mon, m.group("year"),
                            f"{m.group('day')} {float_mon} {m.group('year')}")
                        if got:
                            return got
        if not parts and label_col is None and not cells:
            if _MD_DUE_DATE.search(line):
                # Boilerplate prose can mention BOTH dates ("…all charges
                # posted after this statement date" right beside a
                # 'Payment Due' mention) — it is a usage note, never the
                # closing stamp; don't anchor on it.
                continue
            # Text-flow shape (no markdown table): 'Statement Date' as a
            # bare prose line, the date reassembling from the next 1–3
            # non-empty prose lines ('12 DEC 2022' split by blank lines).
            prose = []
            for nxt in lines[i + 1:]:
                s = nxt.strip()
                if not s or _MD_SEP_LINE.match(nxt) or s.startswith("|"):
                    continue
                if _MD_DUE_DATE.search(s):
                    continue
                prose.append(s)
                if len(prose) == 3:
                    break
            joined = " ".join(prose)
            m = _MD_FULL_DATE.search(joined)
            if m:
                got = _md_period(m.group("day"), m.group("mon"),
                                 m.group("year"), m.group(0))
                if got:
                    return got
            continue
        if not parts and label_col is not None:
            # label-only row (Cashline): the full date sits in the value
            # cell directly UNDER the statement-date label column
            for nxt in window:
                row_cells = _md_cells(nxt)
                if row_cells is None or label_col >= len(row_cells):
                    continue
                c = row_cells[label_col]
                if _MD_DUE_DATE.search(c):
                    continue
                m = _MD_FULL_DATE.match(c.strip())
                if not m:
                    m = _MD_FULL_DATE.search(c)
                if m:
                    got = _md_period(m.group("day"), m.group("mon"),
                                     m.group("year"), m.group(0).strip())
                    if got:
                        return got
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

    if scores.get("payslip", 0) >= 2:
        # FIRST: a payslip's earnings/deductions tables read like bank
        # ledgers (card_ledger shape), so payslip outranks the statement
        # branch unconditionally when its evidence pair is present.
        strong = [m for m in evidence["payslip"] if m in _PAYSLIP_STRONG]
        conf = ("high" if (scores["payslip"] >= 3 or strong) else "medium")
        return result("payslip", conf, [ev_line("payslip")])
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
