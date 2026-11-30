"""Content checks — fixtures in the shape of the real corpus (the UOB
statement table shapes the operator's 121 verdicts calibrated, plus the
One Account_202509 dropped-row shape verified against the source PDF).
Content-only, never labels — same rule as doc_class."""

from content_checks import (
    check_balance_continuity,
    check_sgd_leak,
    check_totals,
    header_markers,
    run_checks,
)

CLEAN = """UOB

| One Account - Date | 456-368-095-9 - Description | Withdrawals SGD | Deposits SGD | Balance SGD |
|---|---|---|---|---|
| 01 Jan | BALANCE B/F | | | 1,772.75 |
| 03 Jan | Inward Credit-FAST | | 500.00 | 2,272.75 |
| 04 Jan | Bill Payment | 500.00 | | 1,772.75 |
| | Total | 500.00 | 500.00 | 1,772.75 |
"""

M1_CORRUPT = """UOB

| Account Transaction Details | Account Transaction Details | Account Transaction Details |
|---|---|---|
| One Account Date | 456-368-095-9 Description | Withdrawals |
| 01 Dec | BALANCE B/F | SGD |
| 02 Dec | One Bonus Interest | 0.29 |
"""

CLEAN_NON_UOB = """## Portfolio

| Date | Description | Withdrawal (-) | Deposit (+) | Balance (SGD) |
|---|---|---|---|---|
| 24/11 | Opening balance | | | 29,793.39 |
| 25/11 | GIRO deduction | 64.86 | | 29,728.53 |
"""

BREAK = """UOB

| One Account - Date | 456-368-095-9 - Description | Withdrawals SGD | Deposits SGD | Balance SGD |
|---|---|---|---|---|
| 01 Sep | BALANCE B/F | | | 1,711.37 |
| 03 Sep | Bill Payment | 500.00 | | 1,211.37 |
| 11 Sep | Inward DR - GIRO Cor SP Services | | 64.86 | 1,211.37 |
| 11 Sep | Service Charge | 10.00 | | 1,201.37 |
"""

TOTALS_BAD = """UOB

| Date | Description | Withdrawals SGD | Deposits SGD | Balance SGD |
|---|---|---|---|---|
| 01 Jan | BALANCE B/F | | | 1,000.00 |
| 02 Jan | Bill Payment | 100.00 | | 900.00 |
| 05 Jan | Funds Transfer | 50.00 | | 850.00 |
| | Total | 120.00 | 0.00 | 850.00 |
"""


class TestBalanceContinuity:
    def test_clean_chain_passes(self):
        r = check_balance_continuity(CLEAN)
        assert r.status == "pass"
        assert r.checked >= 2

    def test_dropped_row_breaks_chain(self):
        r = check_balance_continuity(BREAK)
        assert r.status == "fail"
        assert any(f["kind"] == "break" for f in r.failures)

    def test_totals_mismatch_detected(self):
        r = check_totals(TOTALS_BAD)
        assert r.status == "fail"

    def test_totals_clean_passes(self):
        r = check_totals(CLEAN)
        assert r.status == "pass"

    def test_no_tables_is_unchecked_not_fail(self):
        r = check_balance_continuity("plain text only, no tables")
        assert r.status == "unchecked"
        assert r.checked == 0


class TestCosmeticMarkers:
    def test_m1_and_leak_fire_on_banner_shape(self):
        markers = header_markers(M1_CORRUPT)
        assert "M1_banner_header" in markers
        leak = check_sgd_leak(M1_CORRUPT)
        assert leak.status == "fail"

    def test_clean_units_in_header_passes(self):
        assert header_markers(CLEAN) == []
        assert check_sgd_leak(CLEAN).status == "pass"

    def test_deposits_summary_table_is_not_a_transaction_table(self):
        # the Interest Earned value in the summary table must not enter
        # the transaction sums (the batch-6 eval finding)
        with_summary = CLEAN + """
| Deposits | Currency Credit | Interest Earned^ | Charged^ | Balance |
|---|---|---|---|---|
| Current One Account 456-368-095-9 | SGD | 0.09 | - | 1,772.75 |
| | Total (SGD) | | | 1,772.75 |
"""
        r = check_totals(with_summary)
        assert r.status != "fail"
        b = check_balance_continuity(with_summary)
        assert b.status != "fail"

    def test_fx_rate_currency_codes_are_not_leaks(self):
        fx = CLEAN + """
| Code | FX, Gold, Silver | Unit | FX/Price |
|---|---|---|---|
| USD | US DOLLAR | 1 | 1.3065 |
| CHF | SWISS FRANC | 100 | 16.6050 |
"""
        assert check_sgd_leak(fx).status == "pass"

    def test_non_uob_cosmetic_not_enforced(self):
        r = run_checks(CLEAN_NON_UOB)
        assert r["ok"] is True
        assert r["unchecked"] == ["totals"]  # honest-unchecked, never a fail

    def test_uob_gate_blocks_non_uob_cosmetic(self):
        # leak present but content is not UOB -> unchecked-noted, not failed
        r = run_checks(CLEAN_NON_UOB + "\n\n| A | SGD |\n|---|---|\n| x | SGD |\n")
        assert r["ok"] is True


class TestRunChecks:
    def test_ok_document(self):
        r = run_checks(CLEAN)
        assert r["ok"] is True
        assert "balance_continuity" in r["passed"]
        assert "totals" in r["passed"]

    def test_continuity_break_fails_everything(self):
        r = run_checks(BREAK)
        assert r["ok"] is False
        assert any(f.startswith("balance_continuity") for f in r["failed"])

    def test_m1_shape_fails(self):
        r = run_checks(M1_CORRUPT)
        assert r["ok"] is False
        assert any(f.startswith("header_markers:") for f in r["failed"])
        assert "sgd_leak" in r["failed"]
