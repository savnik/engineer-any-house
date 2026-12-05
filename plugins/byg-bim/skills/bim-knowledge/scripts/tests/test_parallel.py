"""Parallel chats on one model: merge lock, rebase, apply (fast path) and the viewer (bim.py serve / selection)."""
import http.server
import json
import pathlib
import shutil
import struct
import sys
import threading
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from bimlib import merge as merge_mod  # noqa: E402
from bimlib import quickedit  # noqa: E402
from bimlib.merge import _locked, _sha, create, merge, rebase  # noqa: E402
from bimlib.server import MAIN, Viewer, _handler, _same_origin, element_map, print_selection, spec_id, spec_index  # noqa: E402
from bimlib.spec import load  # noqa: E402

EXAMPLE = pathlib.Path(__file__).resolve().parents[2] / "assets" / "example" / "model.yaml"


def _case(tmp_path):
    d = tmp_path / "bim"
    d.mkdir()
    h = d / "model.yaml"
    shutil.copy(EXAMPLE, h)
    return h


def _proposal(h, name, text):
    assert create(h, name) == 0
    f = h.parent / "proposals" / f"{name}.yaml"
    f.write_text(f.read_text(encoding="utf-8") + text, encoding="utf-8")
    return f


def _basis_sha(f):
    return next(x.split(":", 1)[1].strip() for x in f.read_text(encoding="utf-8").splitlines() if x.startswith("basis_sha256:"))


# ------------------------------------------------------------------ lock and rebase
def test_merge_waits_for_lock_and_stops_without_writing(tmp_path, monkeypatch, capsys):
    h = _case(tmp_path)
    f = _proposal(h, "a", "vaegge:\n  - {id: S-IV2, kilde: B}\n")
    before = h.read_text(encoding="utf-8")
    monkeypatch.setattr(merge_mod, "LOCK_TIMEOUT", 0.3)
    with _locked(h):
        assert merge(f) == 1
    assert "flettes af en anden proces" in capsys.readouterr().out
    assert h.read_text(encoding="utf-8") == before and f.exists()
    assert merge(f) == 0   # the lock is released again


def test_two_chats_on_different_elements_both_merge(tmp_path):
    h = _case(tmp_path)
    a = _proposal(h, "a", "vaegge:\n  - {id: S-IV2, kilde: B}\n")
    b = _proposal(h, "b", "vaegge:\n  - {id: S-IV1, kilde: B}\n")
    assert merge(a) == 0
    assert merge(b) == 0
    walls = {w["id"]: w for w in load(h)["vaegge"]}
    assert walls["S-IV1"]["kilde"] == "B" and walls["S-IV2"]["kilde"] == "B"


def test_rebase_moves_clean_proposal_to_current_main(tmp_path):
    h = _case(tmp_path)
    a = _proposal(h, "a", "vaegge:\n  - {id: S-IV2, kilde: B}\n")
    b = _proposal(h, "b", "vaegge:\n  - {id: S-IV1, kilde: B}\n")
    assert merge(a) == 0
    assert _basis_sha(b) != _sha(h)
    assert rebase(b) == 0
    assert _basis_sha(b) == _sha(h)
    assert rebase(b) == 0   # already up to date


def test_rebase_stops_on_conflict_and_force_moves_it(tmp_path, capsys):
    h = _case(tmp_path)
    a = _proposal(h, "a", "vaegge:\n  - {id: S-IV2, kilde: B}\n")
    b = _proposal(h, "b", "vaegge:\n  - {id: S-IV2, kilde: M}\n")
    assert merge(a) == 0
    old = _basis_sha(b)
    assert rebase(b) == 1
    assert "S-IV2" in capsys.readouterr().out
    assert _basis_sha(b) == old
    assert rebase(b, force=True) == 0
    assert _basis_sha(b) == _sha(h)
    assert merge(b) == 0   # after a forced rebase the proposal wins on purpose


# ------------------------------------------------------------------ apply (fast path)
def test_apply_merges_and_builds_main(tmp_path):
    h = _case(tmp_path)
    other = _proposal(h, "other", "vaegge:\n  - {id: S-IV1, kilde: B}\n")
    f = _proposal(h, "a", "vaegge:\n  - {id: S-IV3, etage: S, type: IV-let, punkter: [[5000, 6000], [9700, 6000]]}\n")
    assert merge(other) == 0          # 'a' is now behind the main model, but on other elements
    assert quickedit.apply(f) == 0
    assert not f.exists()
    assert "S-IV3" in {w["id"] for w in load(h)["vaegge"]}
    assert quickedit.default_ifc(h).exists()


def test_apply_stops_on_spec_error(tmp_path):
    h = _case(tmp_path)
    f = _proposal(h, "a", "vaegge:\n  - {id: S-IV9, etage: S, type: FINDES-IKKE, punkter: [[0, 0], [1000, 0]]}\n")
    before = h.read_text(encoding="utf-8")
    assert quickedit.apply(f) == 1
    assert h.read_text(encoding="utf-8") == before and f.exists()


def test_apply_stops_on_new_check_error_but_not_on_known(tmp_path, monkeypatch):
    h = _case(tmp_path)
    f = _proposal(h, "a", "vaegge:\n  - {id: S-IV2, kilde: B}\n")
    before = h.read_text(encoding="utf-8")
    known = "[regel] fejl, hovedmodellen allerede har"
    monkeypatch.setattr(quickedit, "_errors", lambda ifc: [known, "[geometri] ny kollision"] if ifc.stem == "a" else [known])
    assert quickedit.apply(f) == 1
    assert h.read_text(encoding="utf-8") == before
    monkeypatch.setattr(quickedit, "_errors", lambda ifc: [known])
    assert quickedit.apply(f) == 0


# ------------------------------------------------------------------ viewer
def test_spec_id_strips_segment_suffixes():
    index = {"K-YV": None, "TAG1": None}
    assert spec_id("K-YV.1", index) == "K-YV"
    assert spec_id("TAG1.side1.S03", index) == "TAG1"
    assert spec_id("K-YV", index) == "K-YV"
    assert spec_id("UKENDT.1", index) is None


@pytest.fixture(scope="module")
def viewer(tmp_path_factory):
    h = _case(tmp_path_factory.mktemp("serve"))
    _proposal(h, "chat-a", "vaegge:\n  - {id: S-IV2, kilde: B}\n")
    v = Viewer(h.parent)
    assert v.refresh()
    return v


def _glb_nodes(path):
    data = path.read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    return {x.get("name") for x in json.loads(data[20:20 + n]).get("nodes", [])}


def test_viewer_builds_main_and_proposals_with_clickable_nodes(viewer):
    assert set(viewer.models) == {MAIN, "chat-a"}
    main = viewer.models[MAIN]
    assert main["status"] == "ok" and main["glb"].exists()
    nodes = _glb_nodes(main["glb"])
    mapped = [k for k in main["elementer"] if k in nodes]
    assert len(mapped) > 100   # the GLB nodes can be traced back to the elements
    wall = next(v for v in main["elementer"].values() if v["tag"] == "K-YV.1")
    assert wall["id"] == "K-YV" and wall["etage"] == "K"
    assert viewer.models["chat-a"]["aendret"] == ["S-IV2"]
    assert not viewer.refresh()   # nothing changed → nothing rebuilt


def test_viewer_keeps_last_good_model_on_broken_proposal(viewer):
    p = viewer.dir / "proposals" / "chat-a.yaml"
    good = p.read_text(encoding="utf-8")
    glb = viewer.models["chat-a"]["glb"]
    try:
        p.write_text(good + "vaegge: [ikke: gyldig\n", encoding="utf-8")
        assert viewer.refresh()
        st = viewer.models["chat-a"]
        assert st["status"] == "fejl" and st["fejl"] and st["glb"] == glb
    finally:
        p.write_text(good, encoding="utf-8")
        viewer.refresh()


def test_selection_is_written_and_printed(viewer, capsys):
    data = viewer.select(MAIN, ["K-YV.1", "findes-ikke"])
    assert [e["tag"] for e in data["elementer"]] == ["K-YV.1"]
    saved = json.loads((viewer.dir / "selection.json").read_text(encoding="utf-8"))
    assert saved["model"] == MAIN and saved["fil"] == "model.yaml"
    assert print_selection(viewer.dir) == 0
    out = capsys.readouterr().out
    assert "K-YV.1" in out and "spec-element K-YV (vaegge)" in out and "YV-beton" in out


def test_http_api(viewer):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _handler(viewer))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        models = json.load(urllib.request.urlopen(base + "/api/models"))
        assert {m["navn"] for m in models["modeller"]} == {MAIN, "chat-a"}
        el = json.load(urllib.request.urlopen(base + "/api/element?model=hovedmodel&tag=K-YV.1"))
        assert el["id"] == "K-YV" and "YV-beton" in el["spec"] and el["maengder"]["Length"] == 10000.0
        glb = urllib.request.urlopen(base + models["modeller"][0]["glb"]).read()
        assert glb[:4] == b"glTF"
        req = urllib.request.Request(base + "/api/selection", data=json.dumps({"model": MAIN, "tags": ["K-YV.2"]}).encode(),
                                     headers={"Content-Type": "application/json"})
        assert json.load(urllib.request.urlopen(req))["elementer"][0]["tag"] == "K-YV.2"
        assert b"BIM-visning" in urllib.request.urlopen(base + "/").read()
    finally:
        server.shutdown()
        server.server_close()


def test_page_change_bumps_version_for_hot_reload(viewer, monkeypatch, tmp_path):
    from bimlib import server
    page = tmp_path / "index.html"
    page.write_text("v1", encoding="utf-8")
    monkeypatch.setattr(server, "VIEWER_HTML", page)
    viewer.check_page()
    v, side = viewer.version, viewer.summary()["side"]
    assert not viewer.check_page()
    page.write_text("v2", encoding="utf-8")
    assert viewer.check_page()
    assert viewer.version == v + 1 and viewer.summary()["side"] != side


def test_element_map_skips_entries_without_guid():
    index = spec_index({"vaegge": [{"id": "A"}]})
    m = element_map({"elementer": {"A.1": {"guid": "1uPrPGqWvIdgVr$z5MAvBs", "klasse": "IfcWall", "etage": "S"},
                                   "_intern": {}, "B": {"klasse": "IfcSpace"}}}, index)
    assert [v["tag"] for v in m.values()] == ["A.1"] and next(iter(m.values()))["id"] == "A"


# ------------------------------------------------------------------ review and approve
@pytest.fixture()
def review_case(tmp_path):
    h = _case(tmp_path)
    _proposal(h, "r", "vaegge:\n  - {id: S-IV2, kilde: B}\n"
                      "  - {id: S-IV9, etage: S, type: IV-let, punkter: [[1000, 7000], [4000, 7000]]}\n"
                      "nedrives: [S-IV1]\nslet: [K-S1]\n")
    v = Viewer(h.parent)
    v.refresh()
    return h, v


def test_diff_classifies_new_changed_demolished_and_removed(review_case):
    _, v = review_case
    d = v.diff("r")
    tags = {k: [e["tag"] for e in d[k]] for k in ("ny", "aendret", "nedrives", "fjernet")}
    assert tags["ny"] == ["S-IV9"]
    assert "S-IV2" in tags["aendret"]   # a spec change without new geometry still counts; S.02 changes as the new wall splits it
    assert tags["nedrives"] == ["S-IV1"]
    assert tags["fjernet"] == ["K-S1"]
    assert d["uaendret"] > 100
    with pytest.raises(ValueError):
        v.diff(MAIN)


def test_approve_merges_proposal_and_refreshes(review_case):
    h, v = review_case
    r = v.approve("r")
    assert r["ok"], r["tekst"]
    assert "r" not in v.models and not (h.parent / "proposals" / "r.yaml").exists()
    assert "S-IV9" in {w["id"] for w in load(h)["vaegge"]}
    assert "godkendt af brugeren i visningen" in (h.parent / "history" / "merge-log.md").read_text(encoding="utf-8")


def test_approve_refuses_a_proposal_with_a_new_clash(review_case):
    h, v = review_case
    clash = _proposal(h, "clash", "vaegge:\n  - {id: S-IV2, punkter: [[5000, 3000], [5000, 6000]]}\n")
    v.refresh()
    d = v.diff("clash")
    assert "S-IV2" in [e["tag"] for e in d["aendret"]]   # rooms whose area changes are listed too
    r = v.approve("clash")
    assert not r["ok"] and "kollision" in r["tekst"] and clash.exists()


def test_approve_refuses_a_proposal_that_does_not_build(review_case):
    h, v = review_case
    bad = _proposal(h, "bad", "vaegge:\n  - {id: S-IV8, etage: S, type: FINDES-IKKE, punkter: [[0, 0], [1000, 0]]}\n")
    v.refresh()
    before = h.read_text(encoding="utf-8")
    r = v.approve("bad")
    assert not r["ok"] and "SPEC-FEJL" in r["tekst"]
    assert h.read_text(encoding="utf-8") == before and bad.exists()


def test_only_the_viewer_page_may_post():
    assert _same_origin({"Host": "127.0.0.1:8765"})
    assert _same_origin({"Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:8765"})
    assert not _same_origin({"Host": "127.0.0.1:8765", "Origin": "https://example.com"})
    assert not _same_origin({"Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:9999"})


def test_post_errors_are_answered_not_dropped(viewer, monkeypatch):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _handler(viewer))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def post(path, body):
        req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        try:
            return urllib.request.urlopen(req).status, None
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    try:
        assert post("/api/ukendt", {"x": "y" * 5000})[0] == 404
        monkeypatch.setattr(viewer, "approve", lambda model: (_ for _ in ()).throw(RuntimeError("boom")))
        code, body = post("/api/approve", {"model": "chat-a"})
        assert code == 500 and "boom" in body["fejl"] and body["ok"] is False
    finally:
        server.shutdown()
        server.server_close()


def test_code_version_follows_the_server_code(viewer):
    assert viewer.code_version() == viewer.code_version() and len(viewer.code_version()) == 16


def test_serve_reuses_a_running_viewer_and_skips_taken_ports(viewer):
    from bimlib import server as server_mod
    running = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _handler(viewer))
    threading.Thread(target=running.serve_forever, daemon=True).start()
    port = running.server_address[1]
    try:
        made = []
        srv, url = server_mod._bind(viewer.dir, port, lambda: made.append(1) or viewer)
        assert srv is None and url == f"http://127.0.0.1:{port}/" and not made   # same case: reused, nothing built
        other = viewer.dir.parent / "other" / "bim"
        srv, url = server_mod._bind(other, port, lambda: viewer)
        try:
            assert url is None and srv.server_address[1] > port                    # another case: next free port
        finally:
            srv.server_close()
    finally:
        running.shutdown(); running.server_close()
