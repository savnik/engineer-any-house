"""The phone snapshot (bim.py snapshot): the files it writes for the main model and each open proposal, and the
reminder a merge or a new proposal prints once it is published.

The page itself is tested in a real browser at phone size, with touch (skipped when Playwright is not installed; CI job
`viewer`). It loads three.js from jsdelivr, so it needs the net.
"""
import base64
import functools
import http.server
import json
import os
import re
import threading

import pytest

from test_parallel import _case, _proposal  # noqa: E402
from bimlib.merge import create, merge  # noqa: E402
from bimlib.snapshot import PUBLISHED, snapshot  # noqa: E402

LOAD_TIMEOUT = 90_000   # ms: three.js from the CDN and SwiftShader WebGL are slow on a CI runner
# A proposal with one of each: a moved wall (changed, and the rooms beside it), a new wall, a demolished wall and a
# deleted door.
KITCHEN = ("vaegge:\n  - {id: S-IV1, punkter: [[5600, 300], [5600, 8200]]}\n"
           "  - {id: S-IV3, etage: S, type: IV-let, punkter: [[5600, 6000], [9700, 6000]], kilde: B, status: ny}\n"
           "nedrives: [S-IV2]\nslet: [S-D2]\n")


def test_snapshot_writes_page_model_and_element_data(tmp_path, capsys):
    h = _case(tmp_path)
    assert snapshot(h.parent) == 0
    out = h.parent / "out" / "phone"
    assert {p.name for p in out.iterdir()} == {"index.html", "model.json"}   # the build files are removed
    data = json.loads((out / "model.json").read_text(encoding="utf-8"))
    assert base64.b64decode(data["glb"])[:4] == b"glTF"
    assert data["navn"] == tmp_path.name and set(data["etager"]) == {"K", "S", "1"} and data["byggefejl"] == 0
    wall = next(e for e in data["elementer"].values() if e["tag"] == "K-YV.1")
    assert wall["id"] == "K-YV" and wall["maengder"]["Length"] == 10000.0 and "kilde: D" in wall["spec"]
    assert data["forslag"] == [] and data["udeladt"] == []
    text = capsys.readouterr().out
    assert "ikke offentliggjort endnu" in text and "forslag: ingen åbne" in text
    assert not (h.parent / "selection.json").exists() and not (h.parent / "out" / "viewer").exists()


def test_single_file_snapshot_inlines_the_data(tmp_path):
    h = _case(tmp_path)
    out = tmp_path / "one"
    assert snapshot(h.parent, out, single=True) == 0
    assert [p.name for p in out.iterdir()] == ["index.html"]
    html = (out / "index.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script type="application/json" id="bim-data">(.*?)</script>', html, re.S).group(1))
    assert any(e["tag"] == "K-YV.1" for e in data["elementer"].values())
    assert base64.b64decode(data["glb"])[:4] == b"glTF"


def test_snapshot_takes_each_open_proposal_with_its_diff(tmp_path, capsys):
    h = _case(tmp_path)
    _proposal(h, "køkken 2", KITCHEN)
    _proposal(h, "bad", "vaegge:\n  - {id: S-IV2, kilde: B}\n")
    gone = h.parent / "proposals" / "withdrawn"
    gone.mkdir()
    (h.parent / "proposals" / "bad.yaml").rename(gone / "bad.yaml")          # a withdrawn proposal is not open
    out = h.parent / "out" / "phone"
    out.mkdir(parents=True)
    (out / "proposal-old.json").write_text("{}", encoding="utf-8")           # from a proposal that is gone
    assert snapshot(h.parent) == 0
    assert {p.name for p in out.iterdir()} == {"index.html", "model.json", "proposal-k_kken_2.json"}
    main = json.loads((out / "model.json").read_text(encoding="utf-8"))
    assert main["forslag"] == [{"navn": "køkken 2", "elementer": main["forslag"][0]["elementer"], "byggefejl": 0,
                                "aendringer": {"ny": 1, "aendret": 4, "nedrives": 1, "fjernet": 1},
                                "fil": "proposal-k_kken_2.json"}]
    assert any(e["tag"] == "S-D2" for e in main["elementer"].values())       # the main model is still the main model
    prop = json.loads((out / "proposal-k_kken_2.json").read_text(encoding="utf-8"))
    assert base64.b64decode(prop["glb"])[:4] == b"glTF" and prop["navn"] == "køkken 2"
    tags = {k: [e["tag"] for e in v] for k, v in prop["diff"].items()}
    assert tags["ny"] == ["S-IV3"] and tags["nedrives"] == ["S-IV2"] and tags["fjernet"] == ["S-D2"] and "S-IV1" in tags["aendret"]
    assert prop["diff"]["ny"][0] == {"tag": "S-IV3", "klasse": "IfcWall", "etage": "S"}
    new = next(e for e in prop["elementer"].values() if e["tag"] == "S-IV3")
    assert new["maengder"]["Length"] == 4036.0 and "kilde: B" in new["spec"]
    assert not any(e["tag"] == "S-D2" for e in prop["elementer"].values())
    assert "forslag med: køkken 2 (1 nye, 4 ændrede, 1 nedrives, 1 fjernede)" in capsys.readouterr().out


def test_a_proposal_that_can_not_be_built_is_left_out_and_named(tmp_path, capsys):
    h = _case(tmp_path)
    _proposal(h, "good", "vaegge:\n  - {id: S-IV2, kilde: B}\n")
    _proposal(h, "broken", "vaegge: 7\n")
    assert snapshot(h.parent) == 0
    out = h.parent / "out" / "phone"
    assert {p.name for p in out.iterdir()} == {"index.html", "model.json", "proposal-good.json"}
    main = json.loads((out / "model.json").read_text(encoding="utf-8"))
    assert [p["navn"] for p in main["forslag"]] == ["good"] and [p["navn"] for p in main["udeladt"]] == ["broken"]
    text = capsys.readouterr().out
    assert "forslag med: good" in text and "forslag UDELADT: broken kan ikke bygges" in text and "SNAPSHOT-FEJL" not in text


def test_single_file_snapshot_inlines_the_proposals_too(tmp_path):
    h = _case(tmp_path)
    _proposal(h, "kitchen", KITCHEN)
    out = tmp_path / "one"
    assert snapshot(h.parent, out, single=True) == 0
    assert [p.name for p in out.iterdir()] == ["index.html"]
    html = (out / "index.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script type="application/json" id="bim-data">(.*?)</script>', html, re.S).group(1))
    (entry,) = data["forslag"]
    assert "fil" not in entry and base64.b64decode(entry["data"]["glb"])[:4] == b"glTF"
    assert [e["tag"] for e in entry["data"]["diff"]["ny"]] == ["S-IV3"]


def test_snapshot_of_a_broken_model_writes_nothing(tmp_path, capsys):
    h = _case(tmp_path)
    h.write_text(h.read_text(encoding="utf-8") + "\nvaegge: 7\n", encoding="utf-8")
    assert snapshot(h.parent) == 1
    assert "SNAPSHOT-FEJL" in capsys.readouterr().out
    assert not (h.parent / "out" / "phone" / "index.html").exists()


def test_merge_reminds_about_a_published_snapshot(tmp_path, capsys):
    h = _case(tmp_path)
    assert merge(_proposal(h, "a", "vaegge:\n  - {id: S-IV2, kilde: B}\n")) == 0
    assert "TELEFONVISNING" not in capsys.readouterr().out
    (h.parent / PUBLISHED).write_text('{"url": "https://claude.ai/x"}', encoding="utf-8")
    assert merge(_proposal(h, "b", "vaegge:\n  - {id: S-IV1, kilde: B}\n")) == 0
    assert "TELEFONVISNING" in capsys.readouterr().out
    # A new proposal is not on the phone until the copy is updated.
    assert create(h, "c") == 0
    assert "TELEFONVISNING: forslaget c" in capsys.readouterr().out


# ------------------------------------------------------------------ the page on a phone
def _open(tmp_path, single, proposal=None):
    sync_api = pytest.importorskip("playwright.sync_api")
    h = _case(tmp_path)
    if proposal:
        _proposal(h, "kitchen", proposal)
    out = tmp_path / "site"
    assert snapshot(h.parent, out, single=single) == 0
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(out))
    handler.log_message = lambda *a: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_api.sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.environ.get("BYG_TEST_BROWSER") or None,
                                     args=["--use-gl=angle", "--use-angle=swiftshader"])
        pg = browser.new_context(viewport={"width": 390, "height": 760}, has_touch=True, is_mobile=True).new_page()
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.on("console", lambda m: m.type == "error" and pg.errors.append(m.text))
        pg.goto(f"http://127.0.0.1:{server.server_address[1]}/", wait_until="domcontentloaded")
        pg.wait_for_function("window.__bim && window.__bim.ready", timeout=LOAD_TIMEOUT)
        yield pg
        browser.close()
    server.shutdown()
    server.server_close()


@pytest.fixture(params=["files", "single"])
def phone(tmp_path, request):
    yield from _open(tmp_path, request.param == "single")


@pytest.fixture(params=["files", "single"])
def phone_with_proposal(tmp_path, request):
    yield from _open(tmp_path, request.param == "single", KITCHEN)


def _tap_until(pg, done):
    box = pg.locator("#view canvas").bounding_box()
    for fx, fy in [(0.5, 0.5), (0.45, 0.55), (0.55, 0.45), (0.4, 0.4), (0.6, 0.6), (0.5, 0.35), (0.5, 0.65)]:
        pg.touchscreen.tap(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)
        pg.wait_for_timeout(500)   # apart, so two tries never count as a double tap
        if pg.evaluate(done):
            return
    pytest.fail("no tap hit the model")


def test_phone_page_shows_the_model_and_a_tap_shows_the_element(phone):
    assert phone.inner_text("#name") and "Copy from" in phone.inner_text("#built")
    # Without proposals there is no model picker and no badge.
    assert not phone.is_visible("#modelbar") and not phone.is_visible("#badge")
    # glTF is in metres: the 10,000 mm cellar wall is 10 m long.
    assert phone.evaluate("""(() => { const THREE_box = __bim.meshes.filter((m) => m.userData.info?.tag === 'K-YV.1')
        .map((m) => { m.geometry.computeBoundingBox(); return m.geometry.boundingBox; })[0];
        return Math.round(Math.max(THREE_box.max.x - THREE_box.min.x, THREE_box.max.z - THREE_box.min.z) * 1000); })()""") == 10000
    _tap_until(phone, "__bim.selected.size === 1")
    tag = phone.evaluate("[...__bim.selected][0]")
    assert tag in phone.inner_text("#panel h2")
    phone.click("#hidesel")
    assert phone.evaluate("[...__bim.hidden]") == [tag] and phone.is_visible("#showall")
    box = phone.evaluate("(() => { const r = document.getElementById('app').getBoundingClientRect(); return [r.width, document.documentElement.scrollWidth]; })()")
    assert box[1] <= box[0]   # nothing sticks out sideways on a phone
    # Every button is in the bar just below the model, and the details come below the bar.
    tops = phone.evaluate("""(() => { const b = (id) => document.getElementById(id).getBoundingClientRect();
        return { view: b('view').bottom, tools: [b('tools').top, b('tools').bottom], panel: b('panel').top,
                 outside: [...document.querySelectorAll('button')].filter((x) => !x.closest('#tools')).length }; })()""")
    assert tops["view"] <= tops["tools"][0] < tops["tools"][1] <= tops["panel"] and tops["outside"] == 0
    # An icon button says what it does to a screen reader; no button is empty.
    assert phone.evaluate("""[...document.querySelectorAll('#tools button')].every((b) =>
        b.querySelector('svg') ? !!b.getAttribute('aria-label') : !!b.textContent.trim())""")
    assert not phone.errors, phone.errors


def test_phone_page_measures_between_two_taps(phone):
    phone.click("#measure")
    assert "first point" in phone.inner_text("#panel")
    _tap_until(phone, "__bim.points.length === 1")
    box = phone.locator("#view canvas").bounding_box()
    for fx, fy in [(0.35, 0.45), (0.62, 0.58), (0.42, 0.62), (0.58, 0.4)]:
        phone.touchscreen.tap(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)
        phone.wait_for_timeout(500)
        if phone.evaluate("__bim.points.length === 2"):
            break
    assert phone.evaluate("__bim.points.length") == 2
    metres = phone.evaluate("__bim.span[0].distanceTo(__bim.span[1])")
    shown = int(re.sub(r"\D", "", phone.inner_text("#mlabel")))
    assert shown == round(metres * 1000)
    assert phone.inner_text("#panel .big") == phone.inner_text("#mlabel") and "Horizontal" in phone.inner_text("#panel")
    assert not phone.errors, phone.errors


def test_phone_page_has_a_finger_for_each_keyboard_shortcut(phone):
    """Ctrl-click → hold; G → Highlight; H → hide; Ctrl+Z → undo."""
    box = phone.locator("#view canvas").bounding_box()
    for fx, fy in [(0.5, 0.5), (0.45, 0.55), (0.55, 0.45), (0.4, 0.4), (0.6, 0.6)]:
        phone.mouse.move(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)
        phone.mouse.down()
        phone.wait_for_timeout(700)   # held still: adds the element to the selection
        phone.mouse.up()
        if phone.evaluate("__bim.selected.size"):
            break
    tag = phone.evaluate("[...__bim.selected]")
    assert len(tag) == 1 and phone.is_visible("#undo")
    phone.click("#ghost")
    assert phone.get_attribute("#ghost", "aria-pressed") == "true"
    assert phone.evaluate("__bim.meshes.filter((m) => m.material.opacity < 0.2).length") > 100   # the rest is see-through
    phone.click("#hidesel")
    assert phone.evaluate("[...__bim.hidden]") == tag and not phone.evaluate("__bim.selected.size")
    phone.click("#undo")                                         # the hide
    assert phone.evaluate("[...__bim.selected]") == tag and not phone.evaluate("__bim.hidden.size")
    phone.click("#undo")                                         # the highlight
    assert phone.get_attribute("#ghost", "aria-pressed") == "false"
    phone.keyboard.press("Escape")                               # opened on a computer: the desktop viewer's keys work
    assert not phone.evaluate("__bim.selected.size")
    phone.keyboard.press("Control+z")
    assert phone.evaluate("[...__bim.selected]") == tag
    assert not phone.errors, phone.errors


def test_measuring_snaps_to_corners_and_edges_also_from_just_outside(phone):
    box = phone.locator("#view canvas").bounding_box()
    found = phone.evaluate("""([x0, y0, w, h]) => { const out = {};
        for (let fy = 0.2; fy < 0.8; fy += 0.02) for (let fx = 0.15; fx < 0.85; fx += 0.02) {
          const x = x0 + w * fx, y = y0 + h * fy, s = __bim.snap(x, y, true);
          if (!s || out[s.kind]) continue;
          const p = s.point.clone().project(__bim.camera);
          out[s.kind] = { x, y, sx: x0 + (p.x + 1) / 2 * w, sy: y0 + (1 - p.y) / 2 * h, point: s.point.toArray() };
        }
        return out; }""", [box["x"], box["y"], box["width"], box["height"]])
    assert {"corner", "edge", "face"} <= set(found)
    for kind in ("corner", "edge"):   # the snapped point is within a finger's reach of the tap
        f = found[kind]
        assert ((f["sx"] - f["x"]) ** 2 + (f["sy"] - f["y"]) ** 2) ** 0.5 <= 26.5
    # A tap a few pixels beside a corner gives exactly that corner; the same beside an edge gives a point on the edge.
    phone.click("#measure")
    c = found["corner"]
    phone.touchscreen.tap(c["sx"] + 5, c["sy"] + 4)
    phone.wait_for_timeout(500)
    got = phone.evaluate("({kind: __bim.points[0].kind, point: __bim.points[0].point.toArray()})")
    assert got["kind"] == "corner" and got["point"] == pytest.approx(c["point"], abs=1e-6)
    assert "(corner)" in phone.inner_text("#panel")
    # Emptiness beside the model: nothing to snap to from far away.
    assert phone.evaluate("__bim.snap(3, arguments[0], true)" .replace("arguments[0]", str(box["y"] + 3))) is None
    assert not phone.errors, phone.errors


def test_measuring_gives_the_shortest_distance_and_lights_up_the_edge(phone):
    # Two parallel edges 2.4 m apart, tapped at different places along them: the distance straight across, not between the taps.
    got = phone.evaluate("""() => { const V = __bim.camera.position.constructor, v = (x, y, z) => new V(x, y, z);
        const edge = (y, x) => ({ kind: "edge", a: v(0, y, 0), b: v(10, y, 0), point: v(x, y, 0) });
        const face = (n, at) => ({ kind: "face", normal: n, point: at });
        const len = (p, q) => { const [a, b, exact] = __bim.ends(p, q); return [Math.round(a.distanceTo(b) * 1000), exact]; };
        return { edges: len(edge(0, 2), edge(2.4, 7)),
                 cornerEdge: len({ kind: "corner", point: v(3, 1, 0) }, edge(0, 9)),
                 faces: len(face(v(1, 0, 0), v(0, 1, 5)), face(v(-1, 0, 0), v(3.6, 2, 1))),
                 crossing: len({ kind: "edge", a: v(0, 0, 0), b: v(4, 0, 0), point: v(1, 0, 0) },
                               { kind: "edge", a: v(2, 1, -3), b: v(2, 1, 3), point: v(2, 1, 2) }),
                 angled: len(face(v(1, 0, 0), v(0, 0, 0)), face(v(0, 0, 1), v(3, 0, 4))) }; }""")
    assert got == {"edges": [2400, True], "cornerEdge": [1000, True], "faces": [3600, True], "crossing": [2449, False],
                   "angled": [5000, False]}
    # In the page: a tap near an edge picks it and lights it up along its whole length.
    box = phone.locator("#view canvas").bounding_box()
    at = phone.evaluate("""([x0, y0, w, h]) => { for (let fy = 0.2; fy < 0.8; fy += 0.02) for (let fx = 0.15; fx < 0.85; fx += 0.02) {
          const s = __bim.snap(x0 + w * fx, y0 + h * fy, true);
          if (s && s.kind === "edge") return [x0 + w * fx, y0 + h * fy]; } return null; }""", [box["x"], box["y"], box["width"], box["height"]])
    phone.click("#measure")
    phone.touchscreen.tap(*at)
    phone.wait_for_timeout(500)
    assert phone.evaluate("[__bim.points[0].kind, __bim.highlights[0].visible, __bim.highlights[1].visible]") == ["edge", True, False]
    phone.click("#measure")   # leaving the tool takes the highlight away
    assert phone.evaluate("__bim.highlights.some((h) => h.visible)") is False
    assert not phone.errors, phone.errors


def test_a_tap_on_the_selected_element_deselects_it(phone):
    box = phone.locator("#view canvas").bounding_box()
    x, y = box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5
    phone.touchscreen.tap(x, y)
    phone.wait_for_timeout(500)   # apart, so the taps never count as a double tap
    tag = phone.evaluate("[...__bim.selected]")
    assert len(tag) == 1 and phone.is_visible("#hidesel")
    phone.touchscreen.tap(x, y)
    phone.wait_for_timeout(500)
    assert phone.evaluate("__bim.selected.size") == 0 and not phone.is_visible("#hidesel")
    phone.touchscreen.tap(x, y)
    phone.wait_for_timeout(500)
    assert phone.evaluate("[...__bim.selected]") == tag
    # A double tap only moves the point the view turns around: the selection stays as it was.
    phone.touchscreen.tap(x, y)
    phone.wait_for_timeout(80)
    phone.touchscreen.tap(x, y)
    phone.wait_for_timeout(500)
    assert phone.evaluate("[...__bim.selected]") == tag
    assert not phone.errors, phone.errors


def test_measuring_with_an_element_selected_starts_from_that_element(phone):
    box = phone.locator("#view canvas").bounding_box()
    phone.touchscreen.tap(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5)
    phone.wait_for_timeout(500)
    tag = phone.evaluate("[...__bim.selected][0]")
    phone.click("#measure")
    # Its dimensions come first, and it is marked in the model.
    assert f"{tag} dimensions" in phone.inner_text("#panel h2") and "Overall size" in phone.inner_text("#panel")
    assert phone.evaluate("[__bim.points.length, __bim.points[0].kind, __bim.from.info.tag]") == [1, "centre", tag]
    assert phone.get_attribute("#copy", "aria-label") == "Copy the dimensions" and phone.is_visible("#copy")
    # A tap on an edge or a face: the shortest distance to it from the element's centre. The next tap measures to that instead.
    for fx, fy in [(0.5, 0.7), (0.4, 0.62)]:
        phone.touchscreen.tap(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)
        phone.wait_for_timeout(500)
        got = phone.evaluate("""(() => { const [a, b, exact] = __bim.span, p = __bim.points;
            return { n: p.length, from: p[0].kind, exact, atCentre: a.distanceTo(__bim.from.point) < 1e-9,
                     mm: Math.round(a.distanceTo(b) * 1000) }; })()""")
        assert got["n"] == 2 and got["from"] == "centre" and got["exact"] and got["atCentre"]
        assert int(re.sub(r"\D", "", phone.inner_text("#mlabel"))) == got["mm"] and f"{tag} (centre)" in phone.inner_text("#panel")
    phone.click("#again")   # a plain two-point measurement again
    assert phone.evaluate("[__bim.points.length, __bim.from]") == [0, None]
    assert not phone.errors, phone.errors


def test_the_view_does_not_freeze_on_a_lost_finger_or_an_error_in_a_frame(phone):
    box = phone.locator("#view canvas").bounding_box()
    x, y = box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5

    cdp = phone.context.new_cdp_session(phone)

    def drag():   # one finger across the model, as real touch events
        phone.wait_for_timeout(700)   # the last movement has died out
        before = phone.evaluate("__bim.camera.position.toArray()")
        cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
        for i in range(1, 7):
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x + 10 * i, "y": y + 4 * i}]})
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        phone.wait_for_timeout(300)
        after = phone.evaluate("__bim.camera.position.toArray()")
        return sum((a - b) ** 2 for a, b in zip(after, before)) ** 0.5 > 0.5   # metres: the camera really turned

    assert drag()
    # Three fingers that went down and never lifted (the phone took the touches): the controls read any new finger as
    # the fourth and do nothing. The next finger down clears them, and the model turns again.
    phone.evaluate("__bim.controls._pointers.push(91, 92, 93)")
    assert drag()
    assert phone.evaluate("__bim.controls._pointers.length") == 0
    # An error in a frame: the next frames are still drawn, and the error is shown.
    phone.evaluate("(() => { const real = __bim.controls.update.bind(__bim.controls); let once = true;"
                   " __bim.controls.update = () => { if (once) { once = false; throw new Error('boom'); } return real(); }; })()")
    phone.wait_for_timeout(300)
    frames = phone.evaluate("__bim.frames")
    phone.wait_for_timeout(300)
    assert phone.evaluate("__bim.frames") > frames and "view error: boom" in phone.inner_text("#built")
    assert drag()


def test_a_proposal_is_shown_marked_and_as_not_approved(phone_with_proposal):
    pg = phone_with_proposal
    colours = """(() => { const hex = (tag, from) => [...new Set((from || __bim.meshes).filter((m) => m.visible && m.userData.info?.tag === tag)
        .map((m) => (m.material.emissive.getHex() || m.material.color.getHex()).toString(16)))].join(); return {
        ny: hex('S-IV3'), aendret: hex('S-IV1'), nedrives: hex('S-IV2'), fjernet: hex('S-D2', __bim.old), gammel: hex('S-IV1', __bim.old) }; })()"""
    # The page opens in the main model, with the picker to the proposal.
    assert pg.is_visible("#modelbar") and not pg.is_visible("#badge") and pg.input_value("#model") == "hovedmodel"
    assert pg.evaluate("[__bim.model, __bim.meshes.some((m) => m.userData.info?.tag === 'S-IV3'), __bim.old.length]") == ["hovedmodel", False, 0]
    assert "kitchen (not approved)" in pg.inner_text("#model")
    pg.select_option("#model", "kitchen")
    pg.wait_for_function("__bim.model === 'kitchen' && __bim.ready", timeout=LOAD_TIMEOUT)
    # Which model, and that it is not approved: on the model, in the top bar and in the details.
    assert pg.is_visible("#badge") and pg.inner_text("#badge") == "Proposal kitchen · not approved"
    assert "Proposal kitchen (not approved)" in pg.inner_text("#built")
    assert "Not approved" in pg.inner_text("#unapproved") and "Proposal kitchen" in pg.inner_text("#panel h2")
    box = pg.evaluate("(() => { const b = document.getElementById('badge').getBoundingClientRect(), v = document.getElementById('view').getBoundingClientRect(); return [b.left >= v.left, b.right <= v.right, b.top >= v.top]; })()")
    assert box == [True, True, True]
    # The marking: new green, changed orange, to be demolished red, and from the main model the removed door and the
    # old place of the moved wall in red.
    assert pg.evaluate(colours) == {"ny": "16a34a", "aendret": "d97706", "nedrives": "dc2626", "fjernet": "dc2626", "gammel": "dc2626"}
    text = pg.inner_text("#changes")
    assert "New (1)" in text and "To be demolished (1)" in text and "Removed (1)" in text and "Changed (4)" in text
    # Read-only: nothing to approve, review or send.
    assert not pg.evaluate("[...document.querySelectorAll('button, a')].some((b) => /approve|review/i.test(b.textContent + (b.getAttribute('aria-label') || '')))")
    assert pg.evaluate("[...document.querySelectorAll('button')].filter((x) => !x.closest('#tools')).length") == 0
    # A line in the list selects the element; its data is the proposal's, and the copied text names the proposal.
    pg.click("#changes details:first-of-type summary")
    pg.click("#changes a[data-tag='S-IV3']")
    assert pg.evaluate("[...__bim.selected]") == ["S-IV3"] and "S-IV3" in pg.inner_text("#panel h2")
    assert "new in this proposal" in pg.inner_text("#panel") and "4,036 mm" in pg.inner_text("#panel")
    # Highlight: the unchanged parts turn see-through, the changes stay.
    pg.click("#ghost")
    assert pg.evaluate("__bim.meshes.filter((m) => m.material.opacity < 0.2).length") > 100
    assert pg.evaluate("__bim.meshes.filter((m) => m.userData.info?.tag === 'S-IV1').every((m) => m.material.opacity === 1)")
    pg.click("#undo")
    # Measuring works in the proposal: the new wall's dimensions.
    pg.click("#measure")
    assert "S-IV3 dimensions" in pg.inner_text("#panel h2")
    pg.click("#measure")
    # Back to the main model: no marks, no badge, and the door is there again.
    pg.select_option("#model", "hovedmodel")
    pg.wait_for_function("__bim.model === 'hovedmodel' && __bim.ready")
    assert not pg.is_visible("#badge") and "Proposal" not in pg.inner_text("#built") and not pg.is_visible("#unapproved")
    assert pg.evaluate("[__bim.old.length, Object.keys(__bim.kind).length, __bim.selected.size]") == [0, 0, 0]
    assert pg.evaluate("__bim.meshes.some((m) => m.userData.info?.tag === 'S-D2') && !__bim.meshes.some((m) => m.userData.info?.tag === 'S-IV3')")
    assert pg.evaluate("__bim.meshes.every((m) => m.material === m.userData.base)")
    _tap_until(pg, "__bim.selected.size === 1")   # the main model takes taps as before
    assert not pg.errors, pg.errors
