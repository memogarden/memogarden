"""Pure unit tests for billy_importer.translate."""

from __future__ import annotations

from conftest import make_tx

from billy_importer.translate import (
    canonical_snapshot,
    merge_transaction_data,
    translate_tx,
)

EXPECTED_TOP_LEVEL_KEYS = {
    "amount",
    "currency",
    "transaction_date",
    "description",
    "account",
    "category",
    "author",
    "recurrence_id",
    "notes",
    "refs",
    "scopes",
    "billy",
}

EXPECTED_BILLY_KEYS = {
    "kind",
    "source",
    "import_key",
    "recurrence_of",
    "occurrence_index",
    "fx_status",
    "exchange_rate",
    "converted_amount",
    "base_currency",
    "fx_date",
    "billy_updated_at",
    "billy_created_at",
}


def test_translate_expense_full_mapping():
    tx = make_tx(
        uid="tx-exp-1",
        kind="expense",
        date="2026-12-03",
        amount=-128.40,
        currency="JPY",
        baseCurrency="SGD",
        exchangeRate=0.0089,
        convertedAmount=-1.14,
        fxStatus="resolved",
        fxDate="2026-12-03",
        account="Travel Card",
        category="Dining",
        description="Ramen dinner",
        notes="Shinjuku",
        source="statement",
        importKey="imp-001",
        recurrenceOf="rec-9",
        occurrenceIndex=4,
        createdAt="2026-12-03T14:00:00Z",
        updatedAt="2026-12-04T08:15:00Z",
    )

    out = translate_tx(tx)

    assert set(out.keys()) == EXPECTED_TOP_LEVEL_KEYS
    assert out["amount"] == -128.40  # negative expense preserved verbatim
    assert out["currency"] == "JPY"
    assert out["transaction_date"] == "2026-12-03"
    assert out["description"] == "Ramen dinner"
    assert out["account"] == "Travel Card"
    assert out["category"] == "Dining"
    assert out["author"] == "billy-drain"
    assert out["recurrence_id"] is None
    assert out["notes"] == "Shinjuku"
    assert out["refs"] == {"billy": "tx-exp-1"}
    assert out["scopes"] == []

    billy = out["billy"]
    assert set(billy.keys()) == EXPECTED_BILLY_KEYS
    assert billy == {
        "kind": "expense",
        "source": "statement",
        "import_key": "imp-001",
        "recurrence_of": "rec-9",
        "occurrence_index": 4,
        "fx_status": "resolved",
        "exchange_rate": 0.0089,
        "converted_amount": -1.14,
        "base_currency": "SGD",
        "fx_date": "2026-12-03",
        "billy_updated_at": "2026-12-04T08:15:00Z",
        "billy_created_at": "2026-12-03T14:00:00Z",
    }


def test_translate_income_preserves_positive_sign():
    tx = make_tx(
        uid="tx-inc-1",
        kind="income",
        amount=4500.00,
        category="Salary",
        description="December salary",
    )
    out = translate_tx(tx)
    assert out["amount"] == 4500.00
    assert out["billy"]["kind"] == "income"


def test_translate_null_category_notes_description_and_fx_fields():
    tx = make_tx(
        uid="tx-null-1",
        category=None,
        categoryId=None,
        notes=None,
        description=None,
        source=None,
        importKey=None,
        recurrenceOf=None,
        occurrenceIndex=None,
        fxStatus=None,
        exchangeRate=None,
        convertedAmount=None,
        baseCurrency=None,
        fxDate=None,
    )
    out = translate_tx(tx)
    assert out["category"] is None
    assert out["notes"] is None
    assert out["description"] == ""
    assert out["refs"] == {"billy": "tx-null-1"}
    assert out["scopes"] == []
    assert out["billy"]["import_key"] is None
    assert out["billy"]["recurrence_of"] is None
    assert out["billy"]["occurrence_index"] is None
    assert out["billy"]["fx_status"] is None
    assert out["billy"]["exchange_rate"] is None
    assert out["billy"]["converted_amount"] is None
    assert out["billy"]["base_currency"] is None
    assert out["billy"]["fx_date"] is None


def test_canonical_snapshot_detects_each_tracked_field():
    base = translate_tx(make_tx(uid="tx-snap"))
    base_snap = canonical_snapshot(base)

    for overrides in (
        {"amount": -99.99},
        {"date": "2026-12-05"},
        {"description": "Updated description"},
        {"category": "Transport"},
        {"notes": "Edited note"},
        {"updatedAt": "2026-12-09T01:00:00Z"},
    ):
        changed = translate_tx(make_tx(uid="tx-snap", **overrides))
        assert canonical_snapshot(changed) != base_snap

    # Identical fields produce identical snapshot
    identical = translate_tx(make_tx(uid="tx-snap"))
    assert canonical_snapshot(identical) == base_snap


def test_merge_transaction_data_preserves_sibling_refs_recurrence_and_scopes():
    existing = {
        "amount": -10.0,
        "currency": "SGD",
        "transaction_date": "2026-12-01",
        "description": "Old",
        "account": "Personal",
        "category": None,
        "author": "system",
        "recurrence_id": "core_12345678-1234-1234-1234-123456789abc",
        "notes": None,
        "refs": {"billy": "tx-1", "statement": "stmt-row-7"},
        "scopes": ["scope-finances-uuid"],
    }
    fresh = translate_tx(
        make_tx(uid="tx-1", amount=-12.5, description="Corrected", category="Food")
    )
    merged = merge_transaction_data(existing, fresh)

    assert merged["amount"] == -12.5
    assert merged["description"] == "Corrected"
    assert merged["category"] == "Food"
    assert merged["author"] == "billy-drain"
    assert merged["refs"] == {"billy": "tx-1", "statement": "stmt-row-7"}
    assert merged["recurrence_id"] == "core_12345678-1234-1234-1234-123456789abc"
    assert merged["scopes"] == ["scope-finances-uuid"]
    assert merged["billy"]["billy_updated_at"] == fresh["billy"]["billy_updated_at"]
