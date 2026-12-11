"""doc_class rules v2 — pinned against the operator-confirmed sample.

The fixtures below are content snippets in the shape of the real corpus
(issuer headers, marker phrases) — the assertions pin the CONFIRMED
classes, content-only (labels are never consulted), per the operator's
rulings: filenames are never a signal (A2).

Semantics are C1 (register, amends A2 — provisional): `mixed` is
retired; a consolidated/multi-section document is a composition, not a
type. Where C1's product-family `statement` redefinition flips a
19-doc-sample confirmation (Consolidated-Statement-titled docs and
Cashline were confirmed `overview` under the old composition-based
definition), the test documents the flip and points at C1.
"""

from doc_class import classify


def _dbls_statement_head(month: str) -> str:
    return (
        "NG JUN SIANG (HUANG JUNXIANG) BLK 239 HOUGANG STREET 22 SINGAPORE\n"
        "## Account Summary as at "
        f"{month}\n\n"
        "## Deposits\n\n## Current and Savings Account\n\n"
        "DBS\n\nPOSB\n\n## Consolidated Statement\n\n"
        "Total: SGD Equivalent 672.35\n\n"
        "## Transaction Details as at "
        f"{month}\n\n"
        "## Supplementary Retirement Scheme\n"
        "| Date | Description | Contract No. | Withdrawal (-) | "
        "Deposit (+) | Balance (SGD) |\n"
        "|---|---|---|---|---|---|\n"
        "| Balance Brought Forward | | | | | SGD 672.35 |\n"
        "| Total Balance Carried Forward: | | | | | SGD 672.35 |\n"
    )


class TestConfirmedSample:
    def test_consolidated_statement_with_ledger_is_statement_high(self):
        """The DBS COMBINE shape (was `mixed` under v1): summary sections
        AND a transaction ledger in one document — C1: the statement
        product family wins; composition lives in structure."""
        r = classify(_dbls_statement_head("30 Jun 2025"))
        assert r["doc_class"] == "statement"
        assert r["confidence"] == "high"   # family marker + structural ledger
        assert r["structure"]["transaction_tables"] >= 1
        assert r["institution"] == "DBS POSB"
        assert r["period"] == "2025-06"    # "as at 30 Jun 2025"

    def test_ledger_without_family_markers_is_statement_medium(self):
        r = classify(
            "## Debit Cards\n\nfor ACCOUNT: 002-38692-5\n\nAs at 09 Jul 2025\n\n"
            "| DATE | DESCRIPTION - TRANSACTION DATE | AMOUNT(S$) |\n"
            "| 10 Jun | EZ-LINK MOTORING SINGAPORE SGP 08 JUN | $ 3.92 |\n"
            "| 24 Jun | SIMPLYGO SINGAPORE SGP 22 JUN | $ 50.00 |\n"
        )
        assert r["doc_class"] == "statement"
        assert r["confidence"] == "medium"   # structural, single marker
        assert r["period"] == "2025-07"

    def test_consolidated_statement_title_only_is_statement_medium(self):
        """Was confirmed `overview` under the old composition-based
        definition — C1 flips title/product-family docs to statement
        (month-to-month stability; the 2026-12-07 DBS 3-page shape)."""
        r = classify(
            "S/N: EN05011103474341\n\nLUCA NG 37 PUNGGOL FIELD SINGAPORE\n\n"
            "## Account Summary as at 31 Oct 2026\n\nDeposits\n\n"
            "## Current and Savings Account\n\nSummary of Currency Breakdown:\n"
            "| Account | Account No. | Balance (Base Currency) |\n"
            "| My Account | 046-208683-5 | SGD 1.00 |\n\n"
            "DBS\n\nPOSB\n\n## Consolidated Statement\n"
        )
        assert r["doc_class"] == "statement"
        assert r["confidence"] == "medium"   # title only, no ledgers
        assert r["structure"]["transaction_tables"] == 0

    def test_uob_credit_card_statement_is_statement_high(self):
        r = classify(
            "UOB\n\nMR NG JUN SIANG\n\n## Credit Card(s) Statement\n\n"
            "| Summary Card Name | Card Number | Total Amount | Minimum Payment |\n"
            "| UOB ONE CARD | 4265-8840-3569-5724 | Due SGD 779.60 | Due SGD 50.00 |\n\n"
            "## UOB ONE CARD\n"
            "| Post Date | Trans Date | Description of Transaction "
            "| Transaction Amount SGD |\n"
            "| 15 OCT | 15 OCT | PREVIOUS BALANCE | 1,635.06 |\n"
        )
        assert r["doc_class"] == "statement"
        assert r["confidence"] == "high"   # two family markers
        assert r["institution"] == "UOB"

    def test_senoko_tax_invoice_is_bill_high(self):
        r = classify(
            "Senoko\n\n## ELECTRICITY TAX INVOICE\n\n"
            "MR NG JUN SIANG 37 PUNGGOL FIELD SINGAPORE\n\n"
            "## BILL OCTOBER 2026\n\nTOTAL DUE (SGD) $82.02\n\n"
            "Invoice No. INV0006714982\n\nBilling Period 14 Sep 2026 to 1 Oct 2026\n"
            "| SUMMARY OF CHARGES | Amount (SGD) |\n"
        )
        assert r["doc_class"] == "bill"
        assert r["confidence"] == "high"
        assert r["institution"] == "Senoko"
        assert r["period"] == "2026-10"    # heading month wins (2026-12-11: gated senoko-bill-heading, above range-end)

    def test_sp_services_utility_bill_is_bill_high(self):
        """2026-12-11 issuer update: an SP bill (Account No. + Total
        Amount Payable block) classifies institution `SP Services` —
        the old `SP Group` stamp came from the 'SP Services Ltd'
        literal, which the SP Services entry now captures at the
        earlier account-block position."""
        r = classify(
            "MR NG JUN SIANG\n\n## September 2026 Bill\n\n"
            "Account No. 8957965646\n\nTotal Amount Payable: $150.43\n\n"
            "Payment Due: 18 Sep 2026\n\nSP Services Ltd\n"
        )
        assert r["doc_class"] == "bill"
        assert r["confidence"] == "high"
        assert r["institution"] == "SP Services"

    def test_uob_cashline_is_statement(self):
        """Was confirmed `overview` — its literal 'Statement of Account'
        heading is statement-family evidence under C1; the payment-due
        language is the credit facility's terms, not the species."""
        r = classify(
            "## Cashline\n\nStatement of Account\n\n"
            "CASHLINE ACCOUNT NO 082-489134-0\n\n"
            "CREDIT LIMIT S$5,750.00\n\nAVAILABLE BALANCE S$5,750.00\n\n"
            "Total Outstanding Balance S$10.00\n"
        )
        assert r["doc_class"] == "statement"
        assert r["confidence"] == "medium"

    def test_aia_change_of_plan_is_notice(self):
        r = classify(
            "AIA Pte Ltd\n\nOct 23, 2026\n\n"
            "Dear Ng Jun Siang (Huang Junxiang),\n\n"
            "Approval of Change of Plan request with Premium Notice enclosed.\n"
        )
        assert r["doc_class"] == "notice"
        assert r["institution"] == "AIA"

    def test_aia_policy_contract_is_policy(self):
        r = classify(
            "Dear Policy Owner\n\n## Policy No. : E234301588\n\n"
            "your Policy has been changed to AIA MAX VITALHEALTH PRO B\n\n"
            "Enclosed is the new Policy contract and an Endorsement.\n\n"
            "Should you decide within the Freelook period\n"
        )
        assert r["doc_class"] == "policy"
        assert r["confidence"] == "high"

    def test_commemorative_book_is_document(self):
        r = classify(
            "## THE FIRST 20 YEARS\n\n## THE STORY OF CSS\n\n"
            "## Message by Founding Commander Combat Service Support Command\n\n"
            "## Foreword by Commander Combat Service Support Command\n"
        )
        assert r["doc_class"] == "document"

    def test_no_text_scan_is_unknown(self):
        r = classify("FRONT\n\n<!-- image -->")
        assert r["doc_class"] == "unknown"
        assert r["confidence"] == "low"
        assert r["period"] is None


class TestC1TagsAndEdges:
    def test_verdict_has_no_mixed_key(self):
        """C1: mixed is retired as a stored value — composition lives in
        classification.structure."""
        r = classify(_dbls_statement_head("30 Jun 2025"))
        assert "mixed" not in r

    def test_empty_ledger_shells_still_count_as_ledgers(self):
        """The DBS Nov-2026 5-page reality: SRS/CPFIS sections present but
        no movements — brought/carried-forward shells. The section exists;
        the month was quiet. Doc stays statement/high (the shell rows ride
        inside _dbls_statement_head's ledger table)."""
        r = classify(_dbls_statement_head("30 Nov 2026"))
        assert r["doc_class"] == "statement"
        assert r["confidence"] == "high"
        assert r["structure"]["transaction_tables"] == 1
        assert r["structure"]["transaction_rows"] == 2
        assert r["period"] == "2026-11"

    def test_overview_and_bill_copresence_is_bill(self):
        # bill outranks overview when no statement-family marker present
        r = classify(
            "## Account Summary as at 31 Oct 2026\n\n"
            "Total Amount Payable: $150.43\n\nPayment Due: 18 Sep 2026\n"
        )
        assert r["doc_class"] == "bill"

    def test_coaching_invoice_with_total_amount_due_is_bill(self):
        """EJC_Invoice_261202: short invoice, 'total amount due' (not
        'payable') + 'invoice no.' — the marker pair makes it bill."""
        r = classify(
            "## Invoice\n\nBilled To\n\nNG JUN SIANG Invoice No. 261202\n\n"
            "30 Nov 2026\n\n## Item 1:\n\nCoaching - Dec session 1 "
            "SGD 300 SGD 300\n\nTotal Amount Due SGD 300\n"
        )
        assert r["doc_class"] == "bill"
        assert r["confidence"] == "high"   # two bill markers (v1 ≥2 convention)

    def test_period_range_end_month_wins(self):
        r = classify(
            "Senoko\n\n## ELECTRICITY TAX INVOICE\n\n"
            "Billing Period 14 Sep 2026 to 1 Oct 2026\n\n"
            "TOTAL DUE (SGD) $82.02\n\nInvoice No. INV0006714982\n\n"
            "Summary of Charges\n\nTax Invoice Grand Total $82.02\n\n"
            "please make payment to United Overseas Bank account 114-127-788-5\n"
        )
        assert r["period"] == "2026-10"
        assert r["institution"] == "Senoko"  # letterhead, not the pay-to bank

    def test_notice_with_ledger_is_statement(self):
        """The notice ladder carries the ledger guard like bill/policy —
        correspondence with an embedded transaction ledger is a
        statement-family document."""
        r = classify(
            "Dear Ms Ng\n\nApproval of Change of Plan\n\n"
            "your premium Notice is enclosed below\n\n"
            "| Date | Description | Contract No. | Withdrawal (-) | "
            "Deposit (+) | Balance (SGD) |\n"
            "|---|---|---|---|---|---|\n"
            "| Balance Brought Forward | | | | | SGD 672.35 |\n"
            "| Total Balance Carried Forward: | | | | | SGD 672.35 |\n"
        )
        assert r["doc_class"] == "statement"

    def test_institution_ignores_lowercase_and_word_fragments(self):
        # 'dbs' only as a word; 'dbss' inside a token must not match
        r = classify(
            "## Statement\n\nDBS Treasures account statement of account\n\n"
            "transactions below\n" + "filler dbss content " * 10
        )
        assert r["institution"] == "DBS POSB"

    def test_no_rule_matched_is_unknown_with_tags(self):
        r = classify("lorem ipsum dolor sit amet consectetur adipiscing elit "
                     "sed do eiusmod tempor incididunt ut labore et dolore")
        assert r["doc_class"] == "unknown"
        assert "no rule matched" in r["evidence"][0]
        assert r["structure"] == {"tables": 0, "transaction_tables": 0,
                                  "transaction_rows": 0}
        assert r["institution"] is None and r["period"] is None


class TestStatementDatePeriod:
    """`statement-date` sits between `as-at` and `range-end` in PERIOD_PATTERNS."""

    def test_uob_credit_card_statement_date_in_markdown_table(self):
        r = classify(
            "UOB\n\nMR NG JUN SIANG\n\n## Credit Card(s) Statement\n\n"
            "## Statement Summary\n\n"
            "| Statement Date | 12 NOV 2021 |\n"
            "|---|---|\n"
            "| Total Credit Limit | SGD 5,000.00 |\n"
        )
        assert r["doc_class"] == "statement"
        assert r["period"] == "2021-11"

    def test_dbs_cashline_statement_printed_on(self):
        r = classify(
            "## Cashline\n\nStatement of Account\n\n"
            "STATEMENT PRINTED ON 20 Mar 2020\n\n"
            "CASHLINE ACCOUNT NO 082-489134-0\n\n"
            "CREDIT LIMIT S$5,750.00\n"
        )
        assert r["doc_class"] == "statement"
        assert r["period"] == "2020-03"

    def test_as_at_wins_over_statement_date(self):
        r = classify(
            "DBS\n\n## Consolidated Statement\n\n"
            "Account Summary as at 30 Oct 2026\n\n"
            "Statement Date 12 NOV 2026\n"
        )
        assert r["period"] == "2026-10"

    def test_range_end_still_wins_when_no_statement_date_present(self):
        r = classify(
            "Senoko\n\n## ELECTRICITY TAX INVOICE\n\n"
            "Billing Period 14 Sep 2026 to 1 Oct 2026\n\n"
            "Total Amount Due $82.02\n\nInvoice No. INV0006714982\n"
        )
        assert r["period"] == "2026-10"

    def test_uob_markdown_split_day_then_month_year(self):
        """36/371 corpus shape: the MARKDOWN rendering puts the day on
        the summary row and MON YEAR on the next row — the one-line
        pattern cannot span rows, so the markdown fallback reassembles
        the date (PERSONAL CREDIT CARD STATEMENT_202611 et al.)."""
        r = classify(
            "UOB\n\nMR NG JUN SIANG\n\n## Credit Card(s) Statement\n\n"
            "## Statement Summary\n\n"
            "| Statement Summary                 | 12        |\n"
            "| Statement Date Total Credit Limit | NOV 2026  |\n"
        )
        assert r["doc_class"] == "statement"
        assert r["period"] == "2026-11"
        assert "statement-date-md" in r["evidence"][-1]

    def test_uob_markdown_split_day_month_then_year(self):
        """Variant split (PERSONAL CREDIT CARD STATEMENT_202201): day MON
        on the summary row, bare YEAR on the next row."""
        r = classify(
            "UOB\n\nMR NG JUN SIANG\n\n## Credit Card(s) Statement\n\n"
            "## Statement Summary\n\n"
            "| Statement Summary                 | 12 JAN    |\n"
            "| Statement Date Total Credit Limit | 2022      |\n"
        )
        assert r["doc_class"] == "statement"
        assert r["period"] == "2022-01"

    def test_dbs_cashline_markdown_two_row_header_value(self):
        """Cashline MARKDOWN shape: the label row and the value row are
        adjacent lines; the printed-on date sits in the value row's cell
        under the STATEMENT PRINTED ON label."""
        r = classify(
            "## Cashline\n\nStatement of Account\n\n"
            "| CASHLINE ACCOUNT NO   | STATEMENT PRINTED ON   | "
            "CREDIT LIMIT | AVAILABLE BALANCE |\n"
            "| 082-489134-0          | 21 Apr 2019            | "
            "S$5,750.00   | S$5,750.00        |\n"
        )
        assert r["period"] == "2019-04"

    def test_uob_markdown_split_month_then_day_year(self):
        """202312 corpus shape: the MARKDOWN rendering splits the printed
        date across THREE cells — month-only on the summary row, DAY YEAR
        on the statement-date row. The fallback reassembles '12 DEC 2023'
        (PERSONAL CREDIT CARD STATEMENT_202312)."""
        r = classify(
            "UOB\n\nMR NG JUN SIANG\n\n## Credit Card(s) Statement\n\n"
            "## Statement Summary\n\n"
            "| Statement Summary                 | DEC       |\n"
            "|-----------------------------------|-----------|\n"
            "| Statement Date Total Credit Limit | 12 2023   |\n"
            "|                                   | SGD 5,000 |\n"
        )
        assert r["doc_class"] == "statement"
        assert r["period"] == "2023-12"
        assert "statement-date-md" in r["evidence"][-1]

    def test_payment_due_date_prose_never_yields_period(self):
        """202312 regression: Payment Advice boilerplate mentions BOTH
        'this statement date' and the due date ('Please pay by 02 JAN
        2024') — neither the boilerplate nor the due date may anchor the
        period (it stays honestly None)."""
        r = classify(
            "UOB\n\n## Payment Advice\n\n"
            "Please settle this statement promptly. If the minimum payment "
            "is not received by the 'Payment Due' date, a late charge will "
            "be levied (please see 'General Information'). Interest will be "
            "assessed from each transaction date on all charges in this "
            "statement and all charges posted after this statement date. "
            "Cash Advances do not qualify for any interest free period.\n\n"
            "----------------------------------------------------------------"
            "----------\n\n"
            "Please detach and send with cheque Please pay by 02 JAN 2024\n"
        )
        assert r["period"] is None

    def test_as_at_wins_over_markdown_split(self):
        """The PERIOD_PATTERNS loop still runs first: an as-at date wins
        even when a row-split statement-date shape is present."""
        r = classify(
            "DBS\n\n## Consolidated Statement\n\n"
            "Account Summary as at 30 Oct 2026\n\n"
            "| Statement Summary                 | 12        |\n"
            "| Statement Date Total Credit Limit | NOV 2026  |\n"
        )
        assert r["period"] == "2026-10"

    def test_markdown_split_without_complement_stays_none(self):
        """A label row whose partial day never finds its complement (and
        no pattern matches) leaves the period honestly None."""
        r = classify(
            "UOB\n\nMR NG JUN SIANG\n\n## Credit Card(s) Statement\n\n"
            "## Statement Summary\n\n"
            "| Statement Summary                 | 12        |\n"
            "| Statement Date Total Credit Limit | SGD 5,000  |\n"
        )
        assert r["period"] is None


class TestPayslip:
    """`payslip` class (operator ruling 2026-12-09): pay documents for a
    person were mis-stamping `statement` and polluting the reconciliation
    corpus. Markers calibrated on the live corpus (2075 artifacts, 0
    false positives); the ladder runs payslip FIRST — a payslip's money
    tables read like bank ledgers, so it must beat the statement branch.
    Filenames are never consulted (A2) — every positive below is won on
    content alone."""

    def test_manulife_income_statement_shape_is_payslip_high(self):
        """The live Manulife adviser corpus shape ('Nov Payslip.PDF' et
        al.): an INCOME/COMMISSION STATEMENT for a person with deduction
        blocks — no 'payslip'/'net pay' wording anywhere in the content,
        so the income-statement + deduction evidence pair carries it."""
        r = classify(
            "Page 1 of 30/11/2020\n\n## Private &amp; Confidential\n\n"
            "NG REN JIE RANDY\n\n"
            "Manulife Financial Advisers Pte. Ltd. Reg No. 201435515N\n\n"
            "## INCOME STATEMENT\n\nNOVEMBER 2020\n\n"
            "## FP COMMISSION STATEMENT\n\n"
            "| COMMISSION SUMMARY | FY | RY | Total | BSC Recovery |\n"
            "| First Year Commission (A) | 0.00 | 0.00 | 0.00 | 0.00 |\n"
            "| TOTAL PAYABLE | 0.00 | 0.00 | 0.00 |\n\n"
            "## STATEMENT OF DEDUCTION / MISCELLANEOUS DEDUCTION\n"
            "NOVEMBER 2020\n"
            "| DATE | DESCRIPTION | AMOUNT DEDUCTED |\n"
            "| 30/11/2020 | MISC DEDUCTION (NO GST) | $511.06 |\n\n"
            "| NET INCOME (USD) | $0.00 | $0.00 |\n"
            "| TOTAL NET INCOME (GIRO/DEFICIT) | -$879.51 |\n"
        )
        assert r["doc_class"] == "payslip"
        assert r["confidence"] == "high"  # >=3 evidence pairs
        assert r["institution"] is None   # no forced employer extraction

    def test_digital_payslip_net_pay_basic_salary_is_payslip_high(self):
        """The 'Payslip Nov 2022.pdf' corpus shape (was `unknown`): a
        pay slip naming the pay money — title + net pay + basic salary."""
        r = classify(
            "ABC PTE LTD\n\nEmployee: NG JUN SIANG\n\n"
            "## Payslip\n\nPay Period: Nov 2022\n\n"
            "| Earnings | Amount |\n"
            "| Basic Salary | 4,500.00 |\n"
            "| Allowance | 200.00 |\n\n"
            "| Employee CPF | 900.00 |\n"
            "| Employer CPF | 990.00 |\n\n"
            "Net Pay: 3,600.00\n"
        )
        assert r["doc_class"] == "payslip"
        assert r["confidence"] == "high"
        assert r["period"] == "2022-11"   # labeled pay-period pattern

    def test_cpf_employee_employer_pair_is_payslip(self):
        """CPF contribution lines (the pair with employee/employer —
        bare 'CPF' is bank CPFIS vocabulary and never flips)."""
        r = classify(
            "SME CORP PAYROLL\n\nWage month Dec 2022\n\n"
            "| Description | Amount |\n"
            "| Employee CPF | 600.00 |\n"
            "| CPF Employer share | 780.00 |\n"
        )
        assert r["doc_class"] == "payslip"

    def test_take_home_gross_pay_pair_is_payslip(self):
        r = classify(
            "PAYSLIP\n\nGross Pay: 5,000.00\n\n"
            "Total Deductions: 800.00\n\nTake-Home Pay: 4,200.00\n"
        )
        assert r["doc_class"] == "payslip"
        assert r["confidence"] == "high"

    def test_weak_pair_only_is_payslip_medium(self):
        """Two weak markers (no strong pay vocabulary) still win the
        species — the evidence pair is the class — but stay medium."""
        r = classify(
            "Income Statement for the month\n\n"
            "Net Income after deductions: 3,200.00\n"
        )
        assert r["doc_class"] == "payslip"
        assert r["confidence"] == "medium"

    def test_single_weak_marker_never_flips(self):
        """One weak marker ('pay period') with a ledger — the guard is
        >=2: a bank statement that merely says 'pay period' stays
        statement exactly as before."""
        r = classify(
            "UOB\n\nMR NG JUN SIANG\n\n## Credit Card(s) Statement\n\n"
            "| Post Date | Trans Date | Description of Transaction "
            "| Transaction Amount SGD |\n"
            "| 15 OCT | 15 OCT | PREVIOUS BALANCE | 1,635.06 |\n\n"
            "pay period 12 NOV 2021\n"
        )
        assert r["doc_class"] == "statement"

    def test_payslip_period_pattern_lowest_priority(self):
        """'pay period' is the LAST period pattern: a doc carrying both
        an as-at date and a pay-period line keeps the as-at month."""
        r = classify(
            "## Payslip\n\nAccount summary as at 30 Nov 2026\n\n"
            "Pay Period: Dec 2026\n\nNet Pay: 1,000.00\n\nGross Pay: 2,000.00\n"
        )
        assert r["doc_class"] == "payslip"
        assert r["period"] == "2026-11"

    def test_payslip_beats_statement_markers_and_ledgers(self):
        """Precedence pin: payslip evidence + statement-family markers +
        a card-ledger-shaped earnings table in one document — payslip
        wins (the whole reason for the class: payslips show periodic
        money tables that read like bank ledgers)."""
        r = classify(
            "ABC PTE LTD\n\n## Payslip\n\n"
            "Transaction Details for pay period Nov 2022\n\n"
            "| Date | Description | Amount |\n"
            "|---|---|---|\n"
            "| 05 Nov | Basic Salary | 4,500.00 |\n"
            "| 05 Nov | Employee CPF | -900.00 |\n\n"
            "Net Pay: 3,600.00\n"
        )
        assert r["doc_class"] == "payslip"
        assert r["confidence"] == "high"
        assert r["structure"]["transaction_tables"] >= 1  # composition preserved


class TestPayslipNonRegression:
    """Statements/bills/other classes WITHOUT payslip markers classify
    EXACTLY as before — including docs that merely mention CPF, salary,
    or employer in benign contexts (the live-corpus proof, pinned as
    fixtures)."""

    def test_dbs_consolidated_statement_with_srs_cpfis_stays_statement(self):
        r = classify(_dbls_statement_head("30 Nov 2026"))
        assert r["doc_class"] == "statement"
        assert r["confidence"] == "high"
        assert r["period"] == "2026-11"

    def test_uob_card_statement_stays_statement(self):
        r = classify(
            "UOB\n\nMR NG JUN SIANG\n\n## Credit Card(s) Statement\n\n"
            "| Summary Card Name | Card Number | Total Amount | Minimum Payment |\n"
            "| UOB ONE CARD | 4265-8840-3569-5724 | Due SGD 779.60 | Due SGD 50.00 |\n\n"
            "## UOB ONE CARD\n"
            "| Post Date | Trans Date | Description of Transaction "
            "| Transaction Amount SGD |\n"
            "| 15 OCT | 15 OCT | PREVIOUS BALANCE | 1,635.06 |\n"
        )
        assert r["doc_class"] == "statement"
        assert r["confidence"] == "high"

    def test_uob_cashline_stays_statement(self):
        r = classify(
            "## Cashline\n\nStatement of Account\n\n"
            "CASHLINE ACCOUNT NO 082-489134-0\n\n"
            "CREDIT LIMIT S$5,750.00\n\nAVAILABLE BALANCE S$5,750.00\n\n"
            "Total Outstanding Balance S$10.00\n"
        )
        assert r["doc_class"] == "statement"
        assert r["confidence"] == "medium"

    def test_cpf_yearly_statement_stays_statement(self):
        """The CPF Yearly Statement of Account: 'your employer' and 'CPF
        contributions' in prose — but no employee/employer CPF LINE pair,
        so no payslip marker fires (verified against the live doc)."""
        r = classify(
            "## NG JUN SIANG\n\n(CPF Account Number: S8521097A)\n\n"
            "## Yearly Statement of Account for 2025\n\n"
            "## 1. Account balances\n\n"
            "You have $558,350.55 in your CPF accounts as at 31 Dec 2025.\n\n"
            "You, your employer, and the Government helped to build your "
            "CPF savings by contributing $57,166.41 in 2025.\n\n"
            "| CPF contributions by you in 2025 | $20,395.00 |\n"
        )
        assert r["doc_class"] == "statement"
        assert r["period"] == "2025-12"

    def test_loan_form_with_salary_and_commission_words_stays_statement(self):
        """Bare 'salary'/'commission'/'employer' words (loan application
        fields, insurance disclosures) are not payslip markers."""
        r = classify(
            "Maybank\n\nRenovation Loan Application Form\n\n"
            "Applicant: LIM HWEE CHIN\n\nEmployer: ABC Corp\n\n"
            "Monthly Salary: 3,000.00  Commission: 500.00\n\n"
            "CPF contribution history attached\n\n"
            "| Description of Transaction | Amount |\n"
            "| 05 Nov | LOAN DISBURSEMENT | 20,000.00 |\n"
        )
        assert r["doc_class"] == "statement"

    def test_senoko_bill_stays_bill(self):
        r = classify(
            "Senoko\n\n## ELECTRICITY TAX INVOICE\n\n"
            "MR NG JUN SIANG 37 PUNGGOL FIELD SINGAPORE\n\n"
            "## BILL OCTOBER 2026\n\nTOTAL DUE (SGD) $82.02\n\n"
            "Invoice No. INV0006714982\n\nBilling Period 14 Sep 2026 to 1 Oct 2026\n"
            "| SUMMARY OF CHARGES | Amount (SGD) |\n"
        )
        assert r["doc_class"] == "bill"
        assert r["confidence"] == "high"
        assert r["period"] == "2026-10"

    def test_medical_official_bill_stays_statement(self):
        """The TMC hospital bill shape ('20210210120435.pdf' et al.):
        pay/receipt vocabulary, no payslip pair — unchanged."""
        r = classify(
            "## TMC Women's Specialist Holdings Sdn Bhd\n\n"
            "## OFFICIAL RECEIPT (ORIGINAL)\n\n"
            "Payor Name: LIM HWEE CHIN\n\nAmount (RM): RM974.30\n\n"
            "Payment For: Medication\n\n"
            "## OFFICIAL BILL (ORIGINAL)\n\n"
            "| Date of Service | Code | Description | QTY | Amount |\n"
            "|---|---|---|---|---|\n"
            "| 17/03/2023 | XXX087 | HOSPITAL FEE | 1 | 3,000.00 |\n"
        )
        assert r["doc_class"] == "statement"

    def test_no_text_scan_stays_unknown(self):
        r = classify("FRONT\n\n<!-- image -->")
        assert r["doc_class"] == "unknown"
        assert r["confidence"] == "low"


class TestIncomeIssuerAndInsurancePeriod:
    """NTUC Income (brand 'income') issuer + insurance coverage ranges.

    SMX2788S 2026-12-08 misfire: the motor-renewal letter's true issuer
    was not a known issuer, so 'United Overseas Bank Limited' in a
    'Hire Purchase Company' cell won the issuer by earliest position and
    the coverage range's END month took the period ('UOB 2027-01')."""

    def _income_letter(self) -> str:
        return (
            "income\n\nMT/RB/PNLOCL/002\n\n21 Nov 2025\n\nDear Customer\n\n"
            "Thank you for insuring with us at Income.\n\n"
            "| Period of Insurance | :05 Jan 2026 to 04 Jan 2027 "
            "| Main Driver | :NG JUN SIANG |\n\n"
            "| Transport Allowance | :No | Hire Purchase Company "
            "| :UNITED OVERSEAS BANK LIMITED |\n\n"
            "log in to https://me.income.com.sg/ to renew your policy.\n\n"
            "Income Insurance LimitedUEN: 202135698W\n"
        )

    def test_income_wins_over_hire_purchase_bank(self):
        r = classify(self._income_letter())
        assert r["institution"] == "Income"

    def test_period_of_insurance_takes_start_month(self):
        r = classify(self._income_letter())
        assert r["period"] == "2026-01"

    def test_hire_purchase_bank_alone_is_not_income(self):
        """A document with only a hire-purchase bank mention still gets
        that bank as issuer (nothing anchored Income here)."""
        r = classify(
            "Vehicle financing summary\n\nHire Purchase Company "
            ":UNITED OVERSEAS BANK LIMITED\n\nIssued On : 13 Jan 2026\n"
        )
        assert r["institution"] == "UOB"

    def test_range_end_wins_without_insurance_label(self):
        """Generic ranges keep closing-month semantics when the range is
        not a 'Period of Insurance' label."""
        r = classify(
            "Billing statement for the month\n\nAccount: savings\n\n"
            "Period covered 01 Nov 2026 to 30 Nov 2026\n\n"
            "Please keep this statement for your records.\n"
        )
        assert r["period"] == "2026-11"

    def test_prose_mention_without_date_does_not_anchor(self):
        """'the period of insurance' in prose must not anchor a period
        (no date within reach of the label gap)."""
        r = classify(
            "Dear Customer\n\nThank you for insuring with us at Income.\n\n"
            "This will protect your NCD during the period of insurance. "
            "However, the NCD protection cannot be transferred to another "
            "insurance company.\n\n"
            "Income Insurance LimitedUEN: 202135698W\n"
        )
        assert r["institution"] == "Income"
        assert r["period"] is None

    def test_bank_statement_income_word_never_matches_issuer(self):
        """A bank statement's incidental 'income' word must never mint an
        Income issuer (phrase-anchored patterns only)."""
        r = classify(
            "UOB\n\n## Credit Card(s) Statement\n\n"
            "Declaration of Annual Income: SGD 90,000\n\n"
            "| Post Date | Description of Transaction |\n"
        )
        assert r["institution"] == "UOB"


class TestSenokoBillHeadingPeriod:
    """Senoko bill-heading period (2026-12-11 corpus): the range-end
    rule grabbed the bill's 'Contract Period: 28 Oct 2025 - 27 Oct 2027'
    line (the LifePower24 contract) and stamped 2027-10 — evidence
    literally 'period: 2027-10 [range-end: 28 oct 2025 - 27 oct 2027]'.
    The TRUE anchor is the bill heading month: 'BILL NOVEMBER 2026'
    (the 530564 batch) or the reversed 'OCTOBER 2026 BILL' (the 828809
    batch). The heading patterns are gated to Senoko-bill content and
    sit ABOVE range-end in PERIOD_PATTERNS — bank statements can never
    fire them."""

    def _senoko_bill(self, heading: str) -> str:
        return (
            "Senoko Energy\n\n## ELECTRICITY TAX INVOICE\n\n"
            "MR NG JUN SIANG 37 PUNGGOL FIELD SINGAPORE\n\n"
            f"{heading}\n\n"
            "Senoko Account No 5305641234\n\n"
            "Contract Period: 28 Oct 2025 - 27 Oct 2027\n\n"
            "Billing Period 14 Oct 2026 to 13 Nov 2026\n\n"
            "TOTAL DUE (SGD) $82.02\n\nInvoice No. INV0005305641\n\n"
            "Summary of Charges\n\nTax Invoice Grand Total $82.02\n"
        )

    def test_forward_heading_beats_contract_and_billing_period(self):
        """'BILL NOVEMBER 2026' wins over BOTH ranges present — the
        contract-period decoy (the old 2027-10 stamp) and the billing
        period range."""
        r = classify(self._senoko_bill("## BILL NOVEMBER 2026"))
        assert r["doc_class"] == "bill"
        assert r["institution"] == "Senoko"
        assert r["period"] == "2026-11"
        assert "senoko-bill-heading: bill november 2026" in r["evidence"][-1]

    def test_reversed_heading_beats_contract_period(self):
        """Reversed word order ('OCTOBER 2026 BILL', the 828809 shape) —
        same precedence slot, same decoy ignored."""
        r = classify(self._senoko_bill("## OCTOBER 2026 BILL"))
        assert r["period"] == "2026-10"
        assert "senoko-bill-heading-rev" in r["evidence"][-1]

    def test_gate_required_heading_words_in_statement_never_fire(self):
        """The gates are load-bearing: a UOB statement that merely
        carries the heading words in payment prose (no Senoko markers)
        keeps its honest period — the bill-heading patterns may never
        fire on bank statements."""
        r = classify(
            "UOB\n\nMR NG JUN SIANG\n\n## Credit Card(s) Statement\n\n"
            "| Post Date | Trans Date | Description of Transaction "
            "| Transaction Amount SGD |\n"
            "| 15 OCT | 15 OCT | PREVIOUS BALANCE | 1,635.06 |\n\n"
            "settle your bill december 2026 by the due date\n"
        )
        assert r["doc_class"] == "statement"
        assert r["period"] is None

    def test_range_end_still_owns_headingless_senoko_bills(self):
        """Without a bill heading, the Senoko bill keeps the range-end
        month (the billing period's closing month) — the chain below
        the heading slot is untouched."""
        r = classify(
            "Senoko Energy\n\n## ELECTRICITY TAX INVOICE\n\n"
            "Billing Period 14 Sep 2026 to 1 Oct 2026\n\n"
            "Total Amount Due $82.02\n\nInvoice No. INV0006714982\n"
        )
        assert r["period"] == "2026-10"
        assert "range-end" in r["evidence"][-1]


class TestSPServicesIssuer:
    """SP consolidated utility bills (2026-12-11 corpus): one SP bill
    carries water (PUB) + gas + electricity sections; the gas section is
    branded 'Gas Services by City Energy Pte. Ltd. (as Trustee of City
    Energy Trust)'. The City Energy match must never win the issuer of
    an SP bill — the bill's own markers (PUB water section, or the
    account block whose Total Amount Payable summary follows) sit at/
    near the bill head and win _institution's earliest-match rule. A
    standalone City Energy document keeps City Energy."""

    def _sp_bill(self, *, with_water: bool = True) -> str:
        head = (
            "## December 2026 Bill\n\nAccount No. 8957965646\n\n"
            "Billing Period 14 Nov 2026 to 13 Dec 2026\n\n"
        )
        water = (
            "Water Services by Public Utilities Board\n\n"
            "Water Charges 42.10\n\n"
        ) if with_water else ""
        gas = (
            "Gas Services by City Energy Pte. Ltd. "
            "(as Trustee of City Energy Trust)\n\n"
            "Gas Charges 18.90\n\n"
        )
        return head + water + gas + "Total Amount Payable: $61.00\n"

    def test_sp_consolidated_bill_institution_is_sp_services(self):
        """The corpus shape: PUB water + City-Energy-branded gas in one
        SP bill — institution SP Services; City Energy stays a section
        brand; the period keeps the billing-period range-end month."""
        r = classify(self._sp_bill())
        assert r["doc_class"] == "bill"
        assert r["institution"] == "SP Services"
        assert r["period"] == "2026-12"

    def test_sp_bill_without_water_section_still_sp_services(self):
        """An SP bill whose water section is absent (electricity+gas
        month) — the account block + Total Amount Payable combo
        identifies it before the gas section's City Energy brand."""
        r = classify(self._sp_bill(with_water=False))
        assert r["institution"] == "SP Services"

    def test_city_energy_phrase_alone_keeps_city_energy(self):
        """A standalone City Energy document (only the phrase — no PUB
        water section, no SP account+payable block) keeps City Energy:
        neither SP marker fires there."""
        r = classify(
            "City Energy Pte. Ltd.\n\n## Gas Bill\n\n"
            "Customer: NG JUN SIANG\n\nInvoice No. CE20261201\n\n"
            "Gas supply for December 2026\n\nTotal Amount Due: $25.40\n\n"
            "Payment Due: 28 Dec 2026\n"
        )
        assert r["doc_class"] == "bill"
        assert r["institution"] == "City Energy"
