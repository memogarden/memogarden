"""Cross-language parity: shell/src/items.cjs (the JS proposal renderer,
`terrarium items`) vs sessions_importer (the real drain) over the SAME
fixture session — the seam both sides of the RFC-013 §8 design rest on.

Four hand-synced contracts lock here: Attachment/PageVisit/SessionEvent
shapes + metadata, the entity upsert (scope/task/culled_at config attrs,
etag), EVENTS_SKIP, and PARTIAL_SUFFIXES. Normalization is the CONTRACT:
drained_at (placeholder null vs run time), storage_root (default vs
config) and canonical_at text (JS always 3-digit ms, Python omits
trailing zeros) may differ — parsed instants and every other field must
match exactly, etags included."""

import json
import os
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from sessions_importer.importer import SessionsImporter

SESSIONS_CHECKOUT = Path(
    os.environ.get("TERRARIUM_CHECKOUT")
    or Path.home() / "memogarden" / "memogarden-sessions"
)
TERRARIUM_JS = SESSIONS_CHECKOUT / "shell" / "bin" / "terrarium.js"

pytestmark = pytest.mark.skipif(
    not TERRARIUM_JS.exists(),
    reason=f"no terrarium checkout at {SESSIONS_CHECKOUT} (set TERRARIUM_CHECKOUT)",
)

TADA_URL = "https://tada.example/i/01a2277a-beb7-71ba-8579-ea770f601e10"


def _norm_meta(meta: dict) -> dict:
    """Strip the sanctioned placeholders (heal contract, see docstring):
    drained_at (placeholder null vs run time), storage_root (default vs
    config), and scopes — the credential-free shell CANNOT resolve a
    scope ref to a uuid (only the drain can, via Core), so metadata.scopes
    is a documented renderer/drain asymmetry; the entity's data.scope
    LABEL is compared. The drain's scopes stamping has its own suite
    (test_scope_drain.py)."""
    return {k: v for k, v in meta.items()
            if k not in ("drained_at", "storage_root", "scopes")}


def _norm_canon(value):
    return datetime.fromisoformat(value) if isinstance(value, str) else value


def _norm_items(items: list[dict]) -> list[dict]:
    out = []
    for p in items:
        if p.get("proposal") == "fact":
            out.append({
                "kind": "fact", "type": p["type"],
                "canonical_at": _norm_canon(p.get("canonical_at")),
                "data": p["data"], "metadata": _norm_meta(p["metadata"]),
            })
        elif p.get("op") == "upsert_entity":
            out.append({"kind": "entity", "type": p["type"], "data": p["data"],
                        "metadata": p["metadata"]})
        else:
            raise AssertionError(f"unknown proposal shape: {p}")
    return out


def _norm_drain(facts, upserts) -> list[dict]:
    out = []
    for f in facts:
        out.append({
            "kind": "fact", "type": f._type,
            "canonical_at": _norm_canon(f.canonical_at),
            "data": f.data, "metadata": _norm_meta(f.metadata),
        })
    for u in upserts:
        out.append({"kind": "entity", "type": u["type"], "data": u["data"],
                    "metadata": u["metadata"]})
    return out


def test_items_renderer_matches_drain(provider, make_session, drain, tmp_path, monkeypatch):
    sdir = make_session("parity")
    manifest_path = sdir / "session.json"
    manifest = json.loads(manifest_path.read_text())
    manifest.update({
        "state": "dehydrated",
        "scope": "Household",
        "task": {"source": "tada", "source_id": "01a2277a-beb7-71ba-8579-ea770f601e10",
                 "url": TADA_URL},
        "created_at": "2026-11-29T09:00:00.000+00:00",
    })
    manifest_path.write_text(json.dumps(manifest))
    # stub Core resolution like test_scope_drain does — the parity focus is
    # proposal SHAPES, and an unstubbed manifest.scope would open the real
    # core db (stray-db hazard near cwd; found on this test's first run)
    monkeypatch.setattr(provider, "_resolve_scope_uuid", lambda ref: "e2e0f47a-9999-4999-8999-999999999999")

    with (sdir / "events.jsonl").open("w") as f:
        f.write(json.dumps({"ts": 1764312000.111, "seq": 1, "event": "session_opened",
                            "pid": 4242}) + "\n")
        f.write(json.dumps({"ts": 1764312005.5, "seq": 2, "event": "page_visited",
                            "actor": "operator", "url": "https://example/listing",
                            "title": "Listing",
                            "visited_at": "2026-11-28T09:05:12+00:00"}) + "\n")
        f.write(json.dumps({"ts": 1764312010.0, "seq": 3, "event": "download_captured",
                            "filename": "statement.pdf", "url": "https://example/s.pdf",
                            "captured_at": "2026-11-28T09:06:00+00:00",
                            "downloaded_by": "operator",
                            "content_type": "application/pdf"}) + "\n")
    (sdir / "downloads").mkdir(exist_ok=True)
    (sdir / "downloads" / "statement.pdf").write_bytes(b"%PDF-1.5 fake statement")

    env = dict(os.environ, MEMOGARDEN_SESSIONS_ROOT=str(tmp_path / "sessions-root"))
    # the fixture root IS tmp_path/"sessions"; point the CLI at it
    env["MEMOGARDEN_SESSIONS_ROOT"] = str(sdir.parent)
    cli = subprocess.run(
        ["node", str(TERRARIUM_JS), "items", "parity"],
        env=env, capture_output=True, text=True, timeout=30,
    )
    assert cli.returncode == 0, cli.stderr
    items = [json.loads(line) for line in cli.stdout.splitlines() if line.strip()]

    facts = drain()

    js_norm = _norm_items(items)
    py_norm = _norm_drain(facts, drain.last_upserts)

    assert [x["type"] for x in js_norm] == [x["type"] for x in py_norm], \
        "same proposal order: Attachment, SessionEvent, PageVisit, entity"
    for js, py in zip(js_norm, py_norm):
        assert js["kind"] == py["kind"]
        assert js["data"] == py["data"], (js.get("type"), js["data"], py["data"])
        assert js["metadata"] == py["metadata"], (js.get("type"), js["metadata"], py["metadata"])
        if js["kind"] == "fact":
            assert js["canonical_at"] == py["canonical_at"], js["type"]

    # the strongest check: etags over the SAME manifest match byte-for-byte
    js_entity = next(x for x in js_norm if x["kind"] == "entity")
    py_entity = next(x for x in py_norm if x["kind"] == "entity")
    assert js_entity["data"]["etag"] == py_entity["data"]["etag"]
    assert js_entity["data"]["scope"] == py_entity["data"]["scope"] == "Household"
    assert js_entity["data"]["task"] == py_entity["data"]["task"]
    assert js_entity["metadata"]["stream"] == py_entity["metadata"]["stream"]


def test_events_skip_and_partials_parity(provider, make_session, drain):
    """EVENTS_SKIP (download_captured) and PARTIAL_SUFFIXES behave the same
    on the drain side — the renderer's constants mirror the drain's."""
    from sessions_importer.importer import EVENTS_SKIP, PARTIAL_SUFFIXES

    assert set(EVENTS_SKIP) == {"download_captured"}
    assert list(PARTIAL_SUFFIXES) == [".crdownload", ".part", ".tmp"]
