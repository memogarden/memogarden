"""Pure translation from Billy inventory transaction rows to MemoGarden Core
Transaction entity data dicts.

Sign convention: Billy signs expenses negative and income positive — the
same sign convention as ``schemas/types/entities/transaction.schema.json``,
so ``amount`` is preserved verbatim.

Account and category are strings-only (category may be None) per the
drain contract. Billy provenance and FX/source metadata live under the
nested ``billy`` dict (snake_case, nulls preserved) so Billy stays
state-truth without polluting top-level Transaction schema fields.
"""

from __future__ import annotations


def translate_tx(tx: dict) -> dict:
    """Translate one Billy camelCase transaction row into Core Transaction data."""
    return {
        "amount": tx["amount"],
        "currency": tx["currency"],
        "transaction_date": tx["date"],
        "description": tx.get("description") or "",
        "account": tx["account"],
        "category": tx.get("category"),
        "author": "billy-drain",
        "recurrence_id": None,
        "notes": tx.get("notes"),
        "refs": {"billy": tx["uid"]},
        "scopes": [],
        "billy": {
            "kind": tx.get("kind"),
            "source": tx.get("source"),
            "import_key": tx.get("importKey"),
            "recurrence_of": tx.get("recurrenceOf"),
            "occurrence_index": tx.get("occurrenceIndex"),
            "fx_status": tx.get("fxStatus"),
            "exchange_rate": tx.get("exchangeRate"),
            "converted_amount": tx.get("convertedAmount"),
            "base_currency": tx.get("baseCurrency"),
            "fx_date": tx.get("fxDate"),
            "billy_updated_at": tx.get("updatedAt"),
            "billy_created_at": tx.get("createdAt"),
        },
    }


def canonical_snapshot(data: dict) -> tuple:
    """Extract the canonical comparison subset used to detect material changes.

    Only when this tuple differs from the stored entity's snapshot does the
    drain call ``core.entity.update_data``, keeping unchanged entities'
    version chains quiet.
    """
    billy = data.get("billy") if isinstance(data.get("billy"), dict) else {}
    return (
        data.get("amount"),
        data.get("transaction_date"),
        data.get("description"),
        data.get("category"),
        data.get("notes"),
        billy.get("billy_updated_at"),
    )


def merge_transaction_data(existing: dict, translated: dict) -> dict:
    """Merge a fresh Billy snapshot over an existing Transaction entity's data.

    Billy-owned fields and the ``billy`` provenance snapshot take the new
    values (Billy is state-truth). Non-Billy sibling keys in ``refs``, an
    existing Core ``recurrence_id``, and an explicit ``scopes`` list on the
    existing entity are preserved so an upsert does not clobber MemoGarden-
    side links or scope decisions.
    """
    merged = {**existing, **translated}

    existing_refs = existing.get("refs")
    if isinstance(existing_refs, dict):
        merged["refs"] = {**existing_refs, **translated["refs"]}

    if existing.get("recurrence_id") is not None:
        merged["recurrence_id"] = existing["recurrence_id"]

    if isinstance(existing.get("scopes"), list):
        merged["scopes"] = list(existing["scopes"])

    return merged
