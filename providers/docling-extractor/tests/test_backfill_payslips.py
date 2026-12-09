"""--payslips re-class mode of backfill_doc_class: the statement ->
payslip flip (operator ruling 2026-12-09 — payslips were mis-stamping
`statement` and polluting the reconciliation corpus).

Pinned against synthetic fixtures in the live data shape: dry-run makes
no writes and reports every flip; apply flips ONLY docs whose CURRENT
rules verdict is payslip (true statements classify statement again and
are never written); tables[], scopes, source, content and review stamps
are preserved; a second apply is a no-op (idempotent).

Run with the api venv:
`PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_backfill_payslips.py -v`
"""

from __future__ import annotations

import json

import pytest

import backfill_doc_class as bfc

NOW = "2026-12-09T00:00:00+00:00"

_MANULIFE_CONTENT = (
    "## Private &amp; Confidential\n\nNG REN JIE RANDY\n\n"
    "Manulife Financial Advisers Pte. Ltd. Reg No. 201435515N\n\n"
    "## INCOME STATEMENT\n\nNOVEMBER 2020\n\n"
    "## FP COMMISSION STATEMENT\n\n"
    "| COMMISSION SUMMARY | FY | RY | Total | BSC Recovery |\n"
    "| First Year Commission (A) | 0.00 | 0.00 | 0.00 | 0.00 |\n"
    "| TOTAL PAYABLE | 0.00 | 0.00 | 0.00 |\n\n"
    "## STATEMENT OF DEDUCTION / MISCELLANEOUS DEDUCTION\n\n"
    "| DATE | DESCRIPTION | AMOUNT DEDUCTED |\n"
    "| 30/11/2020 | MISC DEDUCTION (NO GST) | $511.06 |\n\n"
    "| NET INCOME (USD) | $0.00 | $0.00 |\n"
)

_UOB_CONTENT = (
    "UOB\n\nMR NG JUN SIANG\n\n## Credit Card(s) Statement\n\n"
    "| Post Date | Trans Date | Description of Transaction "
    "| Transaction Amount SGD |\n"
    "| 15 OCT | 15 OCT | PREVIOUS BALANCE | 1,635.06 |\n"
)


def _stamp(review: dict | None = None) -> dict:
    stamp = {
        "method": bfc.RULES_METHOD,
        "confidence": "medium",
        "evidence": ["statement:1 [consolidated statement]"],
        "structure": {"tables": 1, "transaction_tables": 0,
                      "transaction_rows": 0},
        "institution": "DBS POSB",
        "period": "2020-11",
        "classified_at": "2026-12-08T00:00:00+00:00",
    }
    if review is not None:
        stamp["review"] = review
    return stamp


def _row(uuid: str, label: str, content: str, *, review=None,
         review_body: dict | None = None,
         doc_class: str = "statement") -> dict:
    """A live-shaped Artifact row: stamp + reconciliation tables[] +
    scopes + source — everything the flip must preserve."""
    data = {
        "label": label,
        "content": content,
        "doc_class": doc_class,
        "classification": _stamp(
            review_body if review is not None else None),
        "tables": [{"kind": "balance_ledger", "rows": [
            ["01 Nov", "OPENING", "", "", "1.00"]]}],
        "scopes": ["scope_triage"],
        "source": {"document_uuid": "soil_doc-1", "file_uuid": "soil_file-1",
                   "sha256": "abc", "origin_path": f"/docs/{label}"},
    }
    if review is not None:
        data["tables_review"] = {"verdict": "ok"}
    return {"uuid": uuid, "data": json.dumps(data)}


class _RecordingCore:
    """The sliver of Core the reclass path touches."""

    def __init__(self):
        self.updates: list[tuple[str, dict]] = []
        self.entity = self

    def update_data(self, uuid: str, data: dict) -> None:
        self.updates.append((uuid, data))


def _rows() -> list[dict]:
    return [
        _row("uuid-manulife-1", "Nov Payslip.PDF", _MANULIFE_CONTENT),
        _row("uuid-manulife-2", "Dec Payslip.PDF", _MANULIFE_CONTENT,
             review=True, review_body={"verdict": "ok", "by": "operator"}),
        _row("uuid-uob-true", "PERSONAL CREDIT CARD STATEMENT_202611.pdf",
             _UOB_CONTENT),
    ]


class TestDryRun:
    def test_dry_reports_flips_and_writes_nothing(self, capsys):
        core = _RecordingCore()
        bfc._payslips_reclass(_rows(), core, NOW, dry=True)
        assert core.updates == []
        out = capsys.readouterr().out
        assert ("DRY (payslips): 2 statement->payslip flip(s) "
                "would be applied" in out)
        assert "uuid-man" in out
        assert "Nov Payslip.PDF" in out
        assert "1 artifact(s) kept as statement" in out

    def test_dry_lists_each_flip_with_uuid_label_and_direction(self, capsys):
        bfc._payslips_reclass(_rows(), _RecordingCore(), NOW, dry=True)
        out = capsys.readouterr().out
        assert "statement -> payslip" in out
        assert "Dec Payslip.PDF" in out
        assert "PERSONAL CREDIT CARD STATEMENT_202611.pdf" not in out.split(
            "kept")[0]  # true statements are not flip lines


class TestApply:
    def test_apply_flips_only_payslip_verdicts(self):
        core = _RecordingCore()
        bfc._payslips_reclass(_rows(), core, NOW, dry=False)
        assert [u for u, _ in core.updates] == [
            "uuid-manulife-1", "uuid-manulife-2"]

    def test_flipped_data_preserves_everything_but_class_block(self):
        core = _RecordingCore()
        rows = _rows()
        bfc._payslips_reclass(rows, core, NOW, dry=False)
        (uuid, data), = [
            (u, d) for u, d in core.updates if u == "uuid-manulife-2"]
        original = json.loads(rows[1]["data"])
        assert data["doc_class"] == "payslip"
        assert data["label"] == original["label"]
        assert data["content"] == original["content"]
        assert data["tables"] == original["tables"]
        assert data["tables_review"] == original["tables_review"]
        assert data["scopes"] == original["scopes"]
        assert data["source"] == original["source"]
        cls = data["classification"]
        assert cls["method"] == bfc.RULES_METHOD
        assert cls["confidence"] == "high"
        assert any("payslip" in ev for ev in cls["evidence"])
        assert cls["classified_at"] == NOW
        assert cls["review"] == {"verdict": "ok", "by": "operator"}

    def test_true_statement_row_is_never_written(self):
        core = _RecordingCore()
        bfc._payslips_reclass(_rows(), core, NOW, dry=False)
        assert all("uob-true" not in u for u, _ in core.updates)


class TestIdempotency:
    def test_second_run_flips_nothing(self, capsys):
        core = _RecordingCore()
        rows = _rows()
        bfc._payslips_reclass(rows, core, NOW, dry=False)
        assert len(core.updates) == 2
        # live shape after the first run: candidates no longer carry
        # doc_class == 'statement'
        updated_rows = []
        flipped = {u: d for u, d in core.updates}
        for row in rows:
            if row["uuid"] in flipped:
                row = dict(row)
                row["data"] = json.dumps(flipped[row["uuid"]])
            updated_rows.append(row)
        core2 = _RecordingCore()
        bfc._payslips_reclass(updated_rows, core2, NOW, dry=False)
        assert core2.updates == []
        out = capsys.readouterr().out
        assert "0 statement->payslip flip(s) were applied" in out


class TestFlagContract:
    def test_payslips_rejects_other_modes(self, monkeypatch):
        for argv in (["backfill_doc_class.py", "--payslips", "--reclassify"],
                     ["backfill_doc_class.py", "--payslips",
                      "--statements-refresh"],
                     ["backfill_doc_class.py", "--payslips",
                      "--payslips-unknown"]):
            monkeypatch.setattr("sys.argv", argv)
            with pytest.raises(SystemExit) as exc:
                bfc.main()
            assert exc.value.code == 2

    def test_payslips_unknown_rejects_other_modes(self, monkeypatch):
        for argv in (["backfill_doc_class.py", "--payslips-unknown",
                      "--reclassify"],
                     ["backfill_doc_class.py", "--payslips-unknown",
                      "--statements-refresh"]):
            monkeypatch.setattr("sys.argv", argv)
            with pytest.raises(SystemExit) as exc:
                bfc.main()
            assert exc.value.code == 2


_DIGITAL_PAYSLIP_CONTENT = (
    "ABC PTE LTD\n\nEmployee: NG JUN SIANG\n\n"
    "## Payslip\n\nPay Period: Nov 2022\n\n"
    "| Earnings | Amount |\n"
    "| Basic Salary | 4,500.00 |\n\n"
    "Net Pay: 3,600.00\n"
)

_TRUE_UNKNOWN_CONTENT = (
    "lorem ipsum dolor sit amet consectetur adipiscing elit "
    "sed do eiusmod tempor incididunt ut labore et dolore"
)


def _unknown_rows() -> list[dict]:
    return [
        _row("uuid-payslip-unknown-1", "Payslip Nov 2022.pdf",
             _DIGITAL_PAYSLIP_CONTENT, doc_class="unknown"),
        _row("uuid-payslip-unknown-2", "Payslip Dec 2022.pdf",
             _DIGITAL_PAYSLIP_CONTENT, doc_class="unknown"),
        _row("uuid-true-unknown", "mystery_scan.pdf",
             _TRUE_UNKNOWN_CONTENT, doc_class="unknown"),
        # the --payslips corpus from the other mode: verdict payslip but
        # stamped statement — the UNKNOWN pass must leave it alone
        _row("uuid-manulife", "Nov Payslip.PDF", _MANULIFE_CONTENT),
    ]


class TestUnknownPass:
    """--payslips-unknown: the mirror pass (operator sanction
    2026-12-09) — flips only unknown-stamped docs whose CURRENT verdict
    is payslip; statement-stamped docs stay out of its candidate set."""

    def test_dry_reports_flips_and_writes_nothing(self, capsys):
        core = _RecordingCore()
        bfc._payslips_reclass(_unknown_rows(), core, NOW, dry=True,
                              from_class="unknown")
        assert core.updates == []
        out = capsys.readouterr().out
        assert ("DRY (payslips-unknown): 2 unknown->payslip flip(s) "
                "would be applied" in out)
        assert "Payslip Nov 2022.pdf" in out
        assert "unknown -> payslip" in out
        assert "1 artifact(s) kept as unknown" in out

    def test_apply_flips_only_unknown_candidates(self):
        core = _RecordingCore()
        bfc._payslips_reclass(_unknown_rows(), core, NOW, dry=False,
                              from_class="unknown")
        assert [u for u, _ in core.updates] == [
            "uuid-payslip-unknown-1", "uuid-payslip-unknown-2"]

    def test_flip_preserves_everything_but_class_block(self):
        core = _RecordingCore()
        rows = _unknown_rows()
        bfc._payslips_reclass(rows, core, NOW, dry=False,
                              from_class="unknown")
        (uuid, data), = [(u, d) for u, d in core.updates
                         if u == "uuid-payslip-unknown-1"]
        original = json.loads(rows[0]["data"])
        assert data["doc_class"] == "payslip"
        assert data["label"] == original["label"]
        assert data["content"] == original["content"]
        assert data["tables"] == original["tables"]
        assert data["scopes"] == original["scopes"]
        assert data["source"] == original["source"]
        cls = data["classification"]
        assert cls["method"] == bfc.RULES_METHOD
        assert cls["confidence"] == "high"
        assert cls["classified_at"] == NOW

    def test_true_unknown_is_never_written(self):
        core = _RecordingCore()
        bfc._payslips_reclass(_unknown_rows(), core, NOW, dry=False,
                              from_class="unknown")
        assert all("true-unknown" not in u for u, _ in core.updates)

    def test_idempotent_second_run_flips_nothing(self, capsys):
        core = _RecordingCore()
        rows = _unknown_rows()
        bfc._payslips_reclass(rows, core, NOW, dry=False,
                              from_class="unknown")
        assert len(core.updates) == 2
        flipped = {u: d for u, d in core.updates}
        updated_rows = []
        for row in rows:
            if row["uuid"] in flipped:
                row = dict(row)
                row["data"] = json.dumps(flipped[row["uuid"]])
            updated_rows.append(row)
        core2 = _RecordingCore()
        bfc._payslips_reclass(updated_rows, core2, NOW, dry=False,
                              from_class="unknown")
        assert core2.updates == []
        out = capsys.readouterr().out
        assert ("WET (payslips-unknown): 0 unknown->payslip flip(s) "
                "were applied" in out)
