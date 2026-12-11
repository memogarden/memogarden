"""--realign mode of backfill_doc_class: semantic-drift re-stamping.

Pinned against synthetic fixtures in the live data shape: dry-run makes
no writes and reports every re-stamp; apply re-stamps ONLY rows whose
semantic verdict (doc_class / confidence / institution / period /
structure) differs from the stored stamp under the current rules; review
verdicts, tables[], scopes, source, content and every other data key are
preserved; aligned rows and legacy (non-rules-v2) rows are never
written; a second apply is a no-op (idempotent).

Run with the api venv:
`PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_backfill_realign.py -v`
"""

from __future__ import annotations

import json

import backfill_doc_class as bfc

NOW = "2026-12-11T00:00:00+00:00"

# Classifies unknown (low) / Income / 2026-01 under the current rules —
# the fixed SMX2788S shape (issuer phrase-anchored, coverage start
# month). The stamp below is what the 2026-12-08 rules wrote for it.
_INCOME_CONTENT = (
    "income\n\nMT/RB/PNLOCL/002\n\n21 Nov 2025\n\nDear Customer\n\n"
    "Thank you for insuring with us at Income.\n\n"
    "| Period of Insurance | :05 Jan 2026 to 04 Jan 2027 "
    "| Main Driver | :NG JUN SIANG |\n\n"
    "| Transport Allowance | :No | Hire Purchase Company "
    "| :UNITED OVERSEAS BANK LIMITED |\n\n"
    "log in to https://me.income.com.sg/ to renew your policy.\n\n"
    "Income Insurance LimitedUEN: 202135698W\n"
)

# Classifies statement (high) / UOB / null — aligned with its stamp.
_UOB_CONTENT = (
    "UOB\n\nMR NG JUN SIANG\n\n## Credit Card(s) Statement\n\n"
    "| Post Date | Trans Date | Description of Transaction "
    "| Transaction Amount SGD |\n"
    "| 15 OCT | 15 OCT | PREVIOUS BALANCE | 1,635.06 |\n"
)


def _stamp(institution: str, period: str, confidence: str = "low",
           review: dict | None = None) -> dict:
    stamp = {
        "method": bfc.RULES_METHOD,
        "confidence": confidence,
        "evidence": ["no rule matched"],
        "structure": {"tables": 1, "transaction_tables": 0,
                      "transaction_rows": 0},
        "institution": institution,
        "period": period,
        "classified_at": "2026-12-08T17:44:24+00:00",
    }
    if review is not None:
        stamp["review"] = review
    return stamp


def _aligned_stamp() -> dict:
    """A stamp equal to the current verdict of _UOB_CONTENT by
    construction — the fixture pins the ALIGNMENT mechanics (which rows
    get written), not the UOB verdict values."""
    verdict = bfc.doc_class.classify(_UOB_CONTENT)
    stamp = {
        "method": bfc.RULES_METHOD,
        "confidence": verdict["confidence"],
        "evidence": verdict["evidence"],
        "structure": verdict["structure"],
        "institution": verdict["institution"],
        "period": verdict["period"],
        "classified_at": "2026-12-08T17:44:24+00:00",
    }
    return stamp


def _row(uuid: str, label: str, content: str, *, doc_class: str = "unknown",
         stamp: dict | None = None, legacy: bool = False) -> dict:
    data = {
        "label": label,
        "content": content,
        "doc_class": doc_class,
        "classification": stamp if stamp is not None else {},
        "tables": [{"kind": "ledger", "rows": [["01 Nov", "OPENING", "1"]]}],
        "scopes": ["scope_triage"],
        "source": {"document_uuid": "soil_doc-1", "file_uuid": "soil_file-1",
                   "sha256": "abc", "origin_path": f"/docs/{label}"},
    }
    if legacy:
        data["classification"] = {"confidence": "low"}  # no method key
    return {"uuid": uuid, "data": json.dumps(data)}


def _rows() -> list[dict]:
    return [
        _row("uuid-drift-smx", "SMX2788S.pdf", _INCOME_CONTENT,
             doc_class="unknown", stamp=_stamp("UOB", "2027-01")),
        _row("uuid-drift-review", "SMX2788S (1).pdf", _INCOME_CONTENT,
             doc_class="unknown",
             stamp=_stamp("UOB", "2027-01",
                          review={"verdict": "ok", "by": "operator"})),
        _row("uuid-aligned-uob", "CARD STATEMENT.pdf", _UOB_CONTENT,
             doc_class="statement", stamp=_aligned_stamp()),
        _row("uuid-legacy", "OLD v1 DOC.pdf", _INCOME_CONTENT,
             doc_class="unknown", legacy=True),
    ]


class _RecordingCore:
    """The sliver of Core the realign path touches."""

    def __init__(self):
        self.updates: list[tuple[str, dict]] = []
        self.entity = self

    def update_data(self, uuid: str, data: dict) -> None:
        self.updates.append((uuid, data))


def _verdict() -> dict:
    return bfc.doc_class.classify(_INCOME_CONTENT)


class TestDryRun:
    def test_dry_reports_only_drifted_rows_and_writes_nothing(self, capsys):
        core = _RecordingCore()
        bfc._realign(_rows(), core, NOW, dry=True)
        assert core.updates == []
        out = capsys.readouterr().out
        assert "DRY (realign): 2 artifact(s) would be re-stamped" in out
        assert "1 already aligned" in out  # legacy row is out of scope, not aligned
        assert "uuid-dri" in out
        assert "SMX2788S.pdf" in out
        assert "SMX2788S (1).pdf" in out
        assert "UOB/2027-01 -> unknown/Income/2026-01" in out
        assert "CARD STATEMENT.pdf" not in out
        assert "OLD v1 DOC.pdf" not in out

    def test_dry_preserves_review_line(self, capsys):
        bfc._realign(_rows(), _RecordingCore(), NOW, dry=True)
        assert "review stamps preserved: 1" in capsys.readouterr().out


class TestApply:
    def test_apply_restamps_only_drifted_rules_v2_rows(self):
        core = _RecordingCore()
        bfc._realign(_rows(), core, NOW, dry=False)
        assert [u for u, _ in core.updates] == [
            "uuid-drift-smx", "uuid-drift-review"]

        by_uuid = {u: d for u, d in core.updates}
        fixed = by_uuid["uuid-drift-smx"]
        verdict = _verdict()
        assert fixed["doc_class"] == verdict["doc_class"]
        assert fixed["classification"]["institution"] == "Income"
        assert fixed["classification"]["period"] == "2026-01"
        assert fixed["classification"]["method"] == bfc.RULES_METHOD
        assert fixed["classification"]["classified_at"] == NOW
        # every other data key preserved
        assert fixed["tables"] == [{"kind": "ledger",
                                    "rows": [["01 Nov", "OPENING", "1"]]}]
        assert fixed["scopes"] == ["scope_triage"]
        assert fixed["content"] == _INCOME_CONTENT
        assert fixed["source"]["sha256"] == "abc"

    def test_review_stamp_survives_restamp(self):
        core = _RecordingCore()
        bfc._realign(_rows(), core, NOW, dry=False)
        by_uuid = {u: d for u, d in core.updates}
        review_row = by_uuid["uuid-drift-review"]
        assert review_row["classification"]["review"] == {
            "verdict": "ok", "by": "operator"}

    def test_aligned_and_legacy_rows_never_written(self):
        core = _RecordingCore()
        bfc._realign(_rows(), core, NOW, dry=False)
        assert "uuid-aligned-uob" not in {u for u, _ in core.updates}
        assert "uuid-legacy" not in {u for u, _ in core.updates}

    def test_second_apply_is_a_noop(self):
        core = _RecordingCore()
        rows = _rows()
        bfc._realign(rows, core, NOW, dry=False)
        # fold the updates back into the rows (as the live DB would be)
        updated = {u: d for u, d in core.updates}
        folded = [
            {"uuid": r["uuid"],
             "data": updated.get(r["uuid"], json.loads(r["data"]))
             if r["uuid"] in updated else r["data"]}
            for r in rows
        ]
        folded = [
            {"uuid": r["uuid"],
             "data": json.dumps(updated[r["uuid"]])
             if r["uuid"] in updated else r["data"]}
            for r in folded
        ]
        core2 = _RecordingCore()
        bfc._realign(folded, core2, NOW, dry=False)
        assert core2.updates == []
