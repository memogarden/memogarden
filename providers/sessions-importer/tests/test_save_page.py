"""Save-page drain (spec P3, rulings R3/R4/R6): the terrarium shell's
HTMLComplete save lands the main HTML in downloads/ plus Chromium's
resources in `<picked-stem>_files/` (stem = picked basename without
extension; nested subdirs happen). The sweep learns one-level subdir
traversal, resources mint like downloads with R4 provenance
(capture/mode/page url/relative path — stream stays downloads), and each
resource gains `contained_by` → the main File (relations.md row 3,
item → item — no new kind, no schema change). Edges are written in the
post-loop backfill lane (b99de98 deadlock lesson), keyed by the drain's
natural (session, sha256) so deduped resources/mains still edge to the
existing facts. Ack-delete covers the whole bundle — downloads/ holds no
husk after a full drain."""

import hashlib
import json

PAGE_URL = "https://example.com/deep/page"
CAPTURED_AT = "2026-12-17T10:00:00"

HTML = b"<html><body>saved page</body></html>"
CSS = b"body { color: teal }"
PNG = b"\x89PNG fake resource"
JS = b"console.log('bundle asset')"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _emit(sdir, **fields):
    with (sdir / "events.jsonl").open("a") as f:
        f.write(json.dumps(
            {"ts": 1.0, "seq": 1, "event": "download_captured",
             **fields}) + "\n")


def _emit_main(sdir, filename, sha, url=PAGE_URL, mode="html+assets"):
    """The shell P1 main event (tabs.cjs savePage): no `path`, no
    `resource` marker."""
    _emit(sdir, filename=filename, url=url, size=len(HTML),
          content_type="text/html", mime="text/html", sha256=sha,
          capture="save_page", mode=mode, actor="operator",
          captured_at=CAPTURED_AT)


def _emit_resource(sdir, basename, path, sha, size, url=PAGE_URL):
    """The shell P1 resource event: filename = staged basename, url = the
    PAGE url (R4: no per-resource URL), path = downloads-relative."""
    _emit(sdir, filename=basename, url=url, size=size,
          content_type="application/octet-stream", sha256=sha,
          capture="save_page", mode="html+assets", resource=True,
          path=path, actor="operator", captured_at=CAPTURED_AT)


def _stage(sdir, rel, data):
    p = sdir / "downloads" / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def _stage_bundle(sdir, main_name, resources, main_data=HTML,
                  url=PAGE_URL, emit=True):
    """Stage an html+assets bundle the way the landed shell writes it:
    main flat in downloads/, resources under `<stem>_files/` (stem =
    picked basename without extension, ` (i)` suffix included). Returns
    ({rel_path: sha}, main_sha)."""
    stem = main_name.rsplit(".", 1)[0]
    main_sha = _sha(main_data)
    _stage(sdir, main_name, main_data)
    shas = {}
    for rel, data in resources.items():
        staged_rel = f"{stem}_files/{rel}"
        _stage(sdir, staged_rel, data)
        shas[staged_rel] = _sha(data)
    if emit:
        _emit_main(sdir, main_name, main_sha, url=url)
        for rel, data in resources.items():
            basename = rel.rsplit("/", 1)[-1]
            _emit_resource(sdir, basename, f"{stem}_files/{rel}",
                           _sha(data), len(data), url=url)
    return shas, main_sha


def _item_edges(provider):
    """contained_by edges with BOTH endpoints items — the resource →
    page shape (session-entity containment is item → entity)."""
    with provider._soil_factory() as soil:
        return soil._get_connection().execute(
            """SELECT kind, source, target FROM system_relation
               WHERE kind = 'contained_by'
                 AND source_type = 'item' AND target_type = 'item'"""
        ).fetchall()


def _edge_pairs(provider):
    return {(r["source"], r["target"]) for r in _item_edges(provider)}


# ----------------------------------------------------------- subdir sweep

def test_bundle_drains_main_and_resources(provider, make_session, drain):
    """R6: the resources dir drains (today `staged.is_file()` skipped it)
    — flat AND nested bundle files mint File facts of the same stream."""
    sdir = make_session("sp")
    shas, main_sha = _stage_bundle(sdir, "page.html", {
        "style.css": CSS,
        "js/app.js": JS,          # nested subdir inside the bundle
        "img/logo.png": PNG,
    })

    facts = drain()

    by_name = {f.data["filename"]: f for f in facts}
    assert set(by_name) == {"page.html", "style.css", "app.js", "logo.png"}
    assert all(f.metadata["stream"] == "downloads" for f in facts)
    assert by_name["page.html"].data["sha256"] == main_sha
    assert by_name["app.js"].data["sha256"] == shas["page_files/js/app.js"]
    # everything acked
    assert not (sdir / "downloads" / "page.html").exists()
    assert not (sdir / "downloads" / "page_files").exists()


def test_partial_inside_resources_never_drains(provider, make_session, drain):
    sdir = make_session("sp")
    _stage_bundle(sdir, "page.html", {"style.css": CSS})
    _stage(sdir, "page_files/js/app.js.crdownload", b"half")

    facts = drain()

    assert [f.data["filename"] for f in facts] == ["page.html", "style.css"]
    assert (sdir / "downloads" / "page_files" / "js"
            / "app.js.crdownload").exists()


def test_non_bundle_dir_drains_as_stream_items(provider, make_session, drain):
    """Sanity: any staged DIRECTORY sweeps the same way, bundle or not —
    its files drain as plain downloads (no containment edges, no R4
    stamps)."""
    sdir = make_session("sp")
    _stage(sdir, "manual-notes/note.txt", b"scratched here")

    facts = drain()

    assert len(facts) == 1
    m = facts[0].metadata
    assert m["stream"] == "downloads"
    assert "capture" not in m and "mode" not in m and "path" not in m
    assert _item_edges(provider) == []


# ------------------------------------------------------ resource facts

def test_resource_fact_metadata_r4(provider, make_session, drain):
    """R4 via the _fact forward list: capture/mode stamp both facts; the
    resource additionally carries the bundle-relative path and the PAGE
    url (no per-resource URL). Stream stays downloads."""
    sdir = make_session("sp")
    _stage_bundle(sdir, "page.html", {"style.css": CSS})

    facts = drain()

    main = next(f for f in facts if f.data["filename"] == "page.html")
    res = next(f for f in facts if f.data["filename"] == "style.css")
    for f in (main, res):
        assert f.metadata["capture"] == "save_page"
        assert f.metadata["mode"] == "html+assets"
        assert f.metadata["stream"] == "downloads"
        assert f.metadata["url"] == PAGE_URL
    assert res.metadata["path"] == "page_files/style.css"
    assert "path" not in main.metadata


def test_legacy_download_gains_no_save_page_keys(provider, make_session, drain):
    """A plain download_captured (pre-save-page field set) drains exactly
    as before — no capture/mode/path stamps."""
    sdir = make_session("dbs")
    _emit(sdir, filename="stmt.pdf", url="https://x/stmt.pdf",
          captured_at="2026-11-18T09:00:00", downloaded_by="operator")
    _stage(sdir, "stmt.pdf", b"%PDF legacy")

    facts = drain()

    assert len(facts) == 1
    m = facts[0].metadata
    for absent in ("capture", "mode", "path"):
        assert absent not in m, f"legacy drain must not stamp {absent}"
    assert _item_edges(provider) == []


def test_event_path_disambiguates_same_basename(provider, make_session, drain):
    """Pinned match key: the staged file's downloads-relative path finds
    its own event when bundle subdirs reuse a basename; the basename
    fallback (latest event) would mix the provenance up."""
    sdir = make_session("sp")
    a, b = b"img a bytes", b"img b bytes"
    stem = "page_files"
    _stage(sdir, f"{stem}/a/img.png", a)
    _stage(sdir, f"{stem}/b/img.png", b)
    _emit_main(sdir, "page.html", _sha(HTML))
    _emit_resource(sdir, "img.png", f"{stem}/a/img.png", _sha(a), len(a))
    _emit_resource(sdir, "img.png", f"{stem}/b/img.png", _sha(b), len(b))

    facts = drain()

    by_path = {f.metadata["path"]: f for f in facts}
    assert set(by_path) == {f"{stem}/a/img.png", f"{stem}/b/img.png"}
    assert by_path[f"{stem}/a/img.png"].data["sha256"] == _sha(a)
    assert by_path[f"{stem}/b/img.png"].data["sha256"] == _sha(b)


# ------------------------------------------------------- contained_by edges

def test_contained_by_fresh_bundle(provider, make_session, drain):
    """Registry row 3 AS-IS: resource File contained_by main File
    (item → item); resources ALSO originate_from the Session entity from
    the unchanged backfill split (stream stays downloads — two different
    questions, rows 11 and 3)."""
    sdir = make_session("sp")
    _stage_bundle(sdir, "page.html", {"style.css": CSS, "img/logo.png": PNG})

    facts = drain()

    main = next(f for f in facts if f.data["filename"] == "page.html")
    res = {f.data["filename"]: f for f in facts
           if f.data["filename"] != "page.html"}
    edges = _edge_pairs(provider)
    assert edges == {(res["style.css"].uuid, main.uuid),
                     (res["logo.png"].uuid, main.uuid)}
    entity_uuid = "core_session_sp-box"
    with provider._soil_factory() as soil:
        origins = soil._get_connection().execute(
            """SELECT source FROM system_relation
               WHERE kind = 'originated_from' AND target = ?""",
            (entity_uuid,)).fetchall()
    assert {r["source"] for r in origins} == {f.uuid for f in facts}


def test_contained_by_deduped_resource(provider, make_session, drain):
    """R6 dedupe interplay: a byte-identical resource dedupes to the
    EXISTING fact (no new fact) but edges from that existing fact's uuid
    to the NEW main."""
    sdir = make_session("sp")
    shas1, _ = _stage_bundle(sdir, "page.html", {"a.css": CSS, "b.css": JS})
    run1 = drain()
    css1 = next(f for f in run1 if f.data["filename"] == "a.css")
    js1 = next(f for f in run1 if f.data["filename"] == "b.css")
    main1 = next(f for f in run1 if f.data["filename"] == "page.html")

    other_url = "https://example.com/other"
    _stage_bundle(sdir, "other.html", {"a.css": CSS, "c.css": PNG},
                  main_data=b"<html>other</html>", url=other_url)
    run2 = drain()

    # a.css deduped: no new fact for it
    names = sorted(f.data["filename"] for f in run2)
    assert names == ["c.css", "other.html"]
    main2 = next(f for f in run2 if f.data["filename"] == "other.html")
    css2 = next(f for f in run2 if f.data["filename"] == "c.css")
    # edges: run-1 pair + a.css (EXISTING uuid) → new main + c.css → new main
    assert _edge_pairs(provider) == {
        (css1.uuid, main1.uuid),
        (js1.uuid, main1.uuid),
        (css1.uuid, main2.uuid),
        (css2.uuid, main2.uuid),
    }


def test_contained_by_static_resave_noop(provider, make_session, drain):
    """R6: a fully static re-save (all shas already drained) is a no-op
    fact-wise, with only edge no-ops remaining."""
    sdir = make_session("sp")
    _stage_bundle(sdir, "page.html", {"style.css": CSS})
    drain()
    with provider._soil_factory() as soil:
        before = soil._get_connection().execute(
            "SELECT kind, source, target FROM system_relation "
            "ORDER BY kind, source").fetchall()

    _stage_bundle(sdir, "page.html", {"style.css": CSS})  # identical bytes
    facts = drain()

    assert facts == []
    with provider._soil_factory() as soil:
        after = soil._get_connection().execute(
            "SELECT kind, source, target FROM system_relation "
            "ORDER BY kind, source").fetchall()
    assert [tuple(r) for r in before] == [tuple(r) for r in after]
    assert not (sdir / "downloads").exists()


def test_contained_by_main_deduped(provider, make_session, drain):
    """Main dedupe: the main sha already drained → no new main fact →
    fresh resources still edge to the EXISTING main fact's uuid. The
    re-save's unique target carries ` (1)` — part of the bundle stem
    (shell planTarget)."""
    sdir = make_session("sp")
    _stage_bundle(sdir, "page.html", {"a.css": CSS})
    run1 = drain()
    a1 = next(f for f in run1 if f.data["filename"] == "a.css")
    main1 = next(f for f in run1 if f.data["filename"] == "page.html")

    _stage_bundle(sdir, "page (1).html", {"b.css": PNG},
                  main_data=HTML)  # byte-identical main, new name
    run2 = drain()

    assert [f.data["filename"] for f in run2] == ["b.css"]
    assert len([f for f in run1 if f.data["filename"] == "page.html"]) == 1
    b = run2[0]
    # a.css → main (run 1) + fresh b.css → the EXISTING main fact's uuid
    assert _edge_pairs(provider) == {(a1.uuid, main1.uuid),
                                     (b.uuid, main1.uuid)}


# ------------------------------------------------------------- ack + lane

def test_bundle_ack_delete_no_husk(provider, make_session, drain):
    """Ack-delete covers the whole bundle; `_discard`'s prune cascades —
    after a full drain downloads/ holds neither the main, the resources
    dir, nor any husk (F2 parity with the flat-drain prune)."""
    sdir = make_session("sp")
    _stage_bundle(sdir, "page.html", {
        "style.css": CSS,
        "js/app.js": JS,       # nested subdir must cascade too
    })

    drain()

    assert not (sdir / "downloads" / "page.html").exists()
    assert not (sdir / "downloads" / "page_files").exists()
    assert not (sdir / "downloads").exists()


def test_edge_lane_stays_post_loop(provider, make_session, drain):
    """Regression pin (b99de98 deadlock lesson, R6): containment edge
    INSERTs must never run inside the yield loop — a backfill INSERT
    upgrades the importer's deferred transaction to the write lock, held
    across every later yield, and a later session's fact insert on the
    runtime's own connection fails with `database is locked`. Session
    `aaa` (bundle, edges to write) sorts before `zzz` (plain download)."""
    sdir_a = make_session("aaa")
    _stage_bundle(sdir_a, "page.html", {"style.css": CSS})
    sdir_z = make_session("zzz")
    _stage(sdir_z, "late.pdf", b"%PDF late")

    facts = drain()  # pre-fix shape: `database is locked` on late.pdf

    sessions = {f.metadata["session"] for f in facts}
    assert sessions == {"aaa", "zzz"}
    main = next(f for f in facts if f.data["filename"] == "page.html")
    css = next(f for f in facts if f.data["filename"] == "style.css")
    assert _edge_pairs(provider) == {(css.uuid, main.uuid)}


# --------------------------------------------- visit origins (FG-8, slice 6)

def _emit_visit(sdir, url, visited_at, seq, ts=2.0):
    """A session-history page_visited event (the daemon logs one per
    navigation; the drain mints a PageVisit fact per undrained line)."""
    with (sdir / "events.jsonl").open("a") as f:
        f.write(json.dumps({
            "ts": ts, "seq": seq, "event": "page_visited",
            "url": url, "visited_at": visited_at, "title": "page",
        }) + "\n")


def _visit_origin_edges(provider):
    """originated_from edges with BOTH endpoints items — the
    File → PageVisit shape (session-entity origin is item → entity)."""
    with provider._soil_factory() as soil:
        return soil._get_connection().execute(
            """SELECT source, target, source_type, target_type
               FROM system_relation
               WHERE kind = 'originated_from'
                 AND source_type = 'item' AND target_type = 'item'"""
        ).fetchall()


def _visit_origin_pairs(provider):
    return {(r["source"], r["target"]) for r in _visit_origin_edges(provider)}


def test_visit_origin_fresh_save_page(provider, make_session, drain):
    """FG-8 (slice 6): save_page Files mint originated_from → the live
    PageVisit of their page url at import time (item → item) — main AND
    resources both carry capture=save_page + the page url (R4)."""
    sdir = make_session("sp")
    _emit_visit(sdir, PAGE_URL, "2026-12-16T09:00:00", seq=10)
    _stage_bundle(sdir, "page.html", {"style.css": CSS})

    facts = drain()

    by_name = {f.data["filename"]: f for f in facts if f._type == "File"}
    visit = next(f for f in facts if f._type == "PageVisit")
    assert _visit_origin_pairs(provider) == {
        (by_name["page.html"].uuid, visit.uuid),
        (by_name["style.css"].uuid, visit.uuid),
    }
    types = {(r["source_type"], r["target_type"])
             for r in _visit_origin_edges(provider)}
    assert types == {("item", "item")}


def test_plain_download_gains_no_visit_edge(provider, make_session, drain):
    """Ordinary downloads (no capture=save_page) keep File→Session only —
    even when a live PageVisit of the same url exists."""
    sdir = make_session("pd")
    _emit(sdir, filename="stmt.pdf", url="https://x/stmt.pdf",
          captured_at="2026-11-18T09:00:00", downloaded_by="operator")
    _emit_visit(sdir, "https://x/stmt.pdf", "2026-12-16T09:00:00", seq=10)
    _stage(sdir, "stmt.pdf", b"%PDF plain")

    facts = drain()

    assert [f.data["filename"] for f in facts if f._type == "File"] == [
        "stmt.pdf"]
    assert _visit_origin_edges(provider) == []
    # File→Session origin still minted by the unchanged backfill split
    with provider._soil_factory() as soil:
        origins = soil._get_connection().execute(
            """SELECT target, target_type FROM system_relation
               WHERE kind = 'originated_from' AND source = ?""",
            (facts[0].uuid,)).fetchall()
    assert [(r["target"], r["target_type"]) for r in origins] == [
        ("core_session_pd-box", "entity")]


def test_visit_origin_idempotent(provider, make_session, drain):
    """Second sync of the same bundle mints nothing new — the re-drain
    dedupes (no intents appended) and the NOT EXISTS probe backs the
    lane; the edge set is byte-stable across runs."""
    sdir = make_session("sp")
    _emit_visit(sdir, PAGE_URL, "2026-12-16T09:00:00", seq=10)
    _stage_bundle(sdir, "page.html", {"style.css": CSS})
    drain()
    before = _visit_origin_edges(provider)

    _stage_bundle(sdir, "page.html", {"style.css": CSS})  # identical bytes
    facts = drain()

    assert facts == []
    assert [tuple(r) for r in _visit_origin_edges(provider)] == [
        tuple(r) for r in before]
    assert len(before) == 2


def test_visit_origin_trailing_slash_matches(provider, make_session, drain):
    """URL match normalizes trailing slashes BOTH ways (rstrip('/') on
    both sides; scheme/host/path otherwise exact): visit has the slash /
    file doesn't, and the reverse."""
    sdir_a = make_session("sa")
    _emit_visit(sdir_a, PAGE_URL + "/", "2026-12-16T09:00:00", seq=10)
    _stage_bundle(sdir_a, "page.html", {"style.css": CSS})
    facts_a = drain()
    visit_a = next(f for f in facts_a if f._type == "PageVisit")
    main_a = next(f for f in facts_a if f.data["filename"] == "page.html")
    css_a = next(f for f in facts_a if f.data["filename"] == "style.css")
    assert _visit_origin_pairs(provider) == {
        (main_a.uuid, visit_a.uuid), (css_a.uuid, visit_a.uuid),
    }

    other_url = "https://example.com/other/page/"
    sdir_b = make_session("sb")
    _emit_visit(sdir_b, "https://example.com/other/page",
                "2026-12-16T09:00:00", seq=11)
    _stage_bundle(sdir_b, "other.html", {"b.css": PNG},
                  main_data=b"<html>other</html>", url=other_url)
    facts_b = drain()
    visit_b = next(f for f in facts_b if f._type == "PageVisit")
    main_b = next(f for f in facts_b if f.data["filename"] == "other.html")
    css_b = next(f for f in facts_b if f.data["filename"] == "b.css")
    assert _visit_origin_pairs(provider) == {
        (main_a.uuid, visit_a.uuid), (css_a.uuid, visit_a.uuid),
        (main_b.uuid, visit_b.uuid), (css_b.uuid, visit_b.uuid),
    }


def test_visit_origin_earliest_wins(provider, make_session, drain):
    """Multiple live visits of the url: earliest (visited_at, seq) wins —
    events emitted out of chronological order so ORDER BY, not file
    order, decides."""
    sdir = make_session("sp")
    _emit_visit(sdir, PAGE_URL, "2026-12-17T10:00:00", seq=30, ts=3.0)
    _emit_visit(sdir, PAGE_URL, "2026-12-15T08:00:00", seq=10, ts=1.0)
    _emit_visit(sdir, PAGE_URL, "2026-12-16T09:00:00", seq=20, ts=2.0)
    _stage_bundle(sdir, "page.html", {"style.css": CSS})

    facts = drain()

    earliest = next(f for f in facts if f._type == "PageVisit"
                    and f.data["visited_at"] == "2026-12-15T08:00:00")
    edges = _visit_origin_edges(provider)
    assert len(edges) == 2
    assert {r["target"] for r in edges} == {earliest.uuid}


def test_visit_origin_no_live_visit_skips_clean(provider, make_session, drain):
    """No live PageVisit of the url → no edge, sync completes clean
    (warning logged, no exception)."""
    sdir = make_session("sp")
    _stage_bundle(sdir, "page.html", {"style.css": CSS})  # no page_visited

    facts = drain()

    assert {f.data["filename"] for f in facts} == {"page.html", "style.css"}
    assert _visit_origin_edges(provider) == []


def test_visit_edge_lane_stays_post_loop(provider, make_session, drain):
    """b99de98 pin extended to the visit-origin lane (slice 6): the
    resolve+INSERT must run after the yield loop — inside it the write
    lock held across later yields locks the NEXT session's fact insert
    with `database is locked`. Session `aaa` (save_page bundle + visit,
    edges to write) sorts before `zzz` (plain download)."""
    sdir_a = make_session("aaa")
    _emit_visit(sdir_a, PAGE_URL, "2026-12-16T09:00:00", seq=10)
    _stage_bundle(sdir_a, "page.html", {"style.css": CSS})
    sdir_z = make_session("zzz")
    _stage(sdir_z, "late.pdf", b"%PDF late")

    facts = drain()  # pre-fix shape: `database is locked` on late.pdf

    sessions = {f.metadata["session"] for f in facts}
    assert sessions == {"aaa", "zzz"}
    main = next(f for f in facts if f.data["filename"] == "page.html")
    visit = next(f for f in facts if f._type == "PageVisit")
    assert (main.uuid, visit.uuid) in _visit_origin_pairs(provider)
