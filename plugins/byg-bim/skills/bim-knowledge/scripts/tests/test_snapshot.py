"""The phone snapshot (bim.py snapshot): the files it writes, and the reminder a merge prints once it is published.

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
from bimlib.merge import merge  # noqa: E402
from bimlib.snapshot import PUBLISHED, snapshot  # noqa: E402

LOAD_TIMEOUT = 90_000   # ms: three.js from the CDN and SwiftShader WebGL are slow on a CI runner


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
    assert "ikke offentliggjort endnu" in capsys.readouterr().out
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


# ------------------------------------------------------------------ the page on a phone
@pytest.fixture(params=["files", "single"])
def phone(tmp_path, request):
    sync_api = pytest.importorskip("playwright.sync_api")
    h = _case(tmp_path)
    out = tmp_path / "site"
    assert snapshot(h.parent, out, single=request.param == "single") == 0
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
