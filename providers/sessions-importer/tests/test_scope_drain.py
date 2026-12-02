"""manifest.scope → fact scope stamping (SG-7 provider-wins).

begin --scope / `terrarium scope` stamp the manifest; the drain resolves
the ref (uuid / builtin alias / Scope label — parity with the runtime's
policy resolver) and stamps metadata.scopes on every fact it yields.
Unresolved refs drain policy-labeled (triage default) with a warning;
the Session entity itself stays null-scoped (session_entity rule) and
carries scope/task as config attributes only."""

import json

from sessions_importer.importer import SessionsImporter

HOUSEHOLD = "core_scope_household0000000000000000000000000000000000"


def _visit(sdir, seq=1, ts=1.0):
    with (sdir / "events.jsonl").open("a") as f:
        f.write(json.dumps({
            "ts": ts, "seq": seq, "event": "page_visited",
            "url": "https://example/", "title": "Example",
        }) + "\n")


def _stage(sdir, name="statement.pdf", data=b"%PDF-1.5 fake"):
    d = sdir / "downloads"
    d.mkdir(exist_ok=True)
    (d / name).write_bytes(data)


def _stub_resolution(provider, mapping):
    """Swap the Core-backed resolver the way conftest stubs the entity
    lookup — provider tests carry no Core db."""
    provider._resolve_scope_uuid = lambda ref: mapping.get(ref)


def test_scoped_session_stamps_all_fact_kinds(provider, make_session, drain):
    sdir = make_session("scooter")
    manifest_path = sdir / "session.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["scope"] = "Household"
    manifest_path.write_text(json.dumps(manifest))
    _visit(sdir)
    with (sdir / "events.jsonl").open("a") as f:
        f.write(json.dumps({"ts": 1.5, "seq": 2, "event": "session_opened",
                            "pid": 4242}) + "\n")
    _stage(sdir)
    _stub_resolution(provider, {"Household": HOUSEHOLD})

    facts = drain()

    kinds = {f._type: f for f in facts}
    assert set(kinds) == {"File", "PageVisit", "SessionEvent"}
    for fact in facts:
        assert fact.metadata["scopes"] == [HOUSEHOLD], fact._type


def test_unscoped_session_has_no_scopes_key(provider, make_session, drain):
    sdir = make_session("plain")
    _visit(sdir)
    _stage(sdir)

    facts = drain()

    for fact in facts:
        assert "scopes" not in fact.metadata, fact._type


def test_unresolved_scope_drains_policy_labeled(
    provider, make_session, drain,
):
    sdir = make_session("typo")
    manifest_path = sdir / "session.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["scope"] = "Househld"  # typo — nothing matches
    manifest_path.write_text(json.dumps(manifest))
    _visit(sdir)
    _stub_resolution(provider, {"Househld": None})

    facts = drain()

    assert facts, "facts still drain (fail-open to policy, never lost)"
    for fact in facts:
        assert "scopes" not in fact.metadata


def test_builtin_alias_resolves_like_the_runtime(
    provider, make_session, drain, monkeypatch,
):
    """triage/personal resolve through the SHARED alias map
    (utils.scope.BUILTIN_ALIASES) — the same short names the runtime's
    policies use. Single source since the heal removed the mirror."""
    from utils.scope import BUILTIN_ALIASES

    sdir = make_session("priv")
    manifest_path = sdir / "session.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["scope"] = "personal"
    manifest_path.write_text(json.dumps(manifest))
    _visit(sdir)
    seen = {}

    def fake_resolve(ref):
        seen["label"] = BUILTIN_ALIASES.get(ref, ref)
        return "core_scope_p"

    monkeypatch.setattr(provider, "_resolve_scope_uuid", fake_resolve)

    facts = drain()

    assert seen["label"] == "Personal"
    for fact in facts:
        assert fact.metadata["scopes"] == ["core_scope_p"]


def test_scope_cache_is_per_sync(provider, make_session, drain):
    """A second sync re-resolves (cache reset) — instances are not
    assumed single-run."""
    sdir = make_session("twice")
    manifest_path = sdir / "session.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["scope"] = "Household"
    manifest_path.write_text(json.dumps(manifest))
    _visit(sdir)
    calls = []

    provider._resolve_scope_uuid = lambda ref: calls.append(ref) or HOUSEHOLD
    drain()
    _visit(sdir, seq=2, ts=2.0)  # new event — otherwise run 2 is a no-op
    drain()

    assert calls == ["Household", "Household"], "re-resolved on the second sync"


def test_session_upsert_carries_scope_task_but_not_scopes(
    provider, make_session, drain,
):
    """The entity is config: scope/task ride data as attributes; NO
    data.scopes label (session_entity null-scope rule)."""
    sdir = make_session("cfg")
    manifest_path = sdir / "session.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["scope"] = "Household"
    manifest["task"] = {"source": "tada", "source_id": "u1",
                        "url": "https://tada.example/i/u1"}
    manifest_path.write_text(json.dumps(manifest))
    _visit(sdir)
    _stub_resolution(provider, {"Household": HOUSEHOLD})

    drain()

    upsert = drain.last_upserts[-1]
    assert upsert["data"]["scope"] == "Household"
    assert upsert["data"]["task"]["source_id"] == "u1"
    assert "scopes" not in upsert["data"]


def test_resolve_via_real_core_semantics(tmp_path, monkeypatch, caplog):
    """The Core-backed resolver matches the runtime's precedence:
    prefixed uuid → bare uuid → builtin alias → label → None (warn)."""
    import sqlite3
    import sys as _sys

    # minimal fake system.core.get_core over a temp core db shaped just
    # enough for the two SELECTs the resolver makes
    db = tmp_path / "core.db"
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row  # the real core connection uses Row
    conn.execute(
        "CREATE TABLE entity (uuid TEXT PRIMARY KEY, type TEXT, data TEXT)")
    conn.execute(
        "INSERT INTO entity VALUES (?, 'Scope', ?)",
        ("core_scope_hh" + "0" * 32, json.dumps({"label": "Household"})))
    conn.commit()

    fake_core = type("C", (), {"_conn": conn})()
    import contextlib

    @contextlib.contextmanager
    def fake_get_core():
        yield fake_core

    mod = type(_sys)("system.core")
    mod.get_core = fake_get_core
    monkeypatch.setitem(_sys.modules, "system.core", mod)

    p = SessionsImporter(config={})
    prefixed = "core_scope_hh" + "0" * 32
    bare = prefixed.replace("core_", "", 1)
    assert p._resolve_scope_uuid(prefixed) == prefixed
    assert p._resolve_scope_uuid(bare) == prefixed
    assert p._resolve_scope_uuid("Household") == prefixed  # label — exact match
    assert p._resolve_scope_uuid("household") is None      # case-sensitive, like the runtime
    assert p._resolve_scope_uuid("nope") is None
    assert "unresolved" in caplog.text and "nope" in caplog.text


def _download_event(sdir, filename: str, *, annotations: dict | None = None,
                    seq: int = 10, ts: float = 10.0):
    rec = {
        "ts": ts, "seq": seq, "event": "download_captured",
        "filename": filename, "actor": "agent",
    }
    if annotations is not None:
        rec["annotations"] = annotations
    with (sdir / "events.jsonl").open("a") as f:
        f.write(json.dumps(rec) + "\n")


def test_whatsapp_annotated_file_inherits_chat_scopes_over_session_triage(
    provider, make_session, drain,
):
    """Files downloaded from WhatsApp carry metadata.annotations.wa_chat_jid.
    A classified ConversationLog's scopes override the shared whatsapp
    session's manifest.scope = 'triage', while non-annotated facts in the
    same session keep manifest.scope."""
    triage = "core_scope_triage000000000000000000000000000000000000"
    sdir = make_session("whatsapp")
    manifest_path = sdir / "session.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["scope"] = "triage"
    manifest_path.write_text(json.dumps(manifest))

    _stage(sdir, "invoice.pdf", b"%PDF-1.5 invoice")
    _download_event(sdir, "invoice.pdf", annotations={
        "wa_chat_jid": "1069_Voyage", "wa_message_id": "m1",
    }, seq=1, ts=1.0)

    _stage(sdir, "noise.pdf", b"%PDF-1.5 noise")
    _download_event(sdir, "noise.pdf", annotations={
        "wa_chat_jid": "Teresa Chee", "wa_message_id": "m2",
    }, seq=2, ts=2.0)

    _stage(sdir, "unknown.pdf", b"%PDF-1.5 unknown")
    _download_event(sdir, "unknown.pdf", annotations={
        "wa_chat_jid": "Unknown Chat", "wa_message_id": "m3",
    }, seq=3, ts=3.0)

    _visit(sdir, seq=4, ts=4.0)

    _stub_resolution(provider, {"triage": triage})
    calls = []
    chat_map = {
        "1069_Voyage": [HOUSEHOLD],
        "Teresa Chee": [],  # explicitly cleared/noise
    }
    provider._resolve_wa_chat_scopes = lambda cid: calls.append(cid) or chat_map.get(cid)

    facts = drain()
    files = {f.data["filename"]: f for f in facts if f._type == "File"}
    visits = [f for f in facts if f._type == "PageVisit"]

    assert files["invoice.pdf"].metadata["scopes"] == [HOUSEHOLD]
    assert files["noise.pdf"].metadata["scopes"] == []
    assert files["unknown.pdf"].metadata["scopes"] == [triage]
    assert visits[0].metadata["scopes"] == [triage]
    assert calls == ["1069_Voyage", "Teresa Chee", "Unknown Chat"]


def test_whatsapp_chat_scope_cache_is_per_sync(provider, make_session, drain):
    sdir = make_session("whatsapp")
    _stage(sdir, "a.pdf", b"%PDF-1.5 aaa")
    _download_event(sdir, "a.pdf", annotations={"wa_chat_jid": "1069_Voyage"}, seq=1, ts=1.0)
    _stage(sdir, "b.pdf", b"%PDF-1.5 bbb")
    _download_event(sdir, "b.pdf", annotations={"wa_chat_jid": "1069_Voyage"}, seq=2, ts=2.0)

    calls = []
    provider._resolve_wa_chat_scopes = lambda cid: calls.append(cid) or [HOUSEHOLD]

    drain()
    assert calls == ["1069_Voyage"]

    _stage(sdir, "c.pdf", b"%PDF-1.5 ccc")
    _download_event(sdir, "c.pdf", annotations={"wa_chat_jid": "1069_Voyage"}, seq=3, ts=3.0)
    drain()
    assert calls == ["1069_Voyage", "1069_Voyage"]

