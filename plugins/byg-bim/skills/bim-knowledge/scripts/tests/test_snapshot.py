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
    assert phone.inner_text("#name") and "Kopi fra" in phone.inner_text("#built")
    # glTF is in metres: the 10,000 mm cellar wall is 10 m long.
    assert phone.evaluate("""(() => { const THREE_box = __bim.meshes.filter((m) => m.userData.info?.tag === 'K-YV.1')
        .map((m) => { m.geometry.computeBoundingBox(); return m.geometry.boundingBox; })[0];
        return Math.round(Math.max(THREE_box.max.x - THREE_box.min.x, THREE_box.max.z - THREE_box.min.z) * 1000); })()""") == 10000
    _tap_until(phone, "__bim.selected.size === 1")
    tag = phone.evaluate("[...__bim.selected][0]")
    assert tag in phone.inner_text("#panel h2")
    phone.click("button[data-do=hide]")
    assert phone.evaluate("[...__bim.hidden]") == [tag] and phone.is_visible("#showall")
    box = phone.evaluate("(() => { const r = document.getElementById('app').getBoundingClientRect(); return [r.width, document.documentElement.scrollWidth]; })()")
    assert box[1] <= box[0]   # nothing sticks out sideways on a phone
    assert not phone.errors, phone.errors


def test_phone_page_measures_between_two_taps(phone):
    phone.click("#measure")
    assert "første punkt" in phone.inner_text("#panel")
    _tap_until(phone, "__bim.points.length === 1")
    box = phone.locator("#view canvas").bounding_box()
    for fx, fy in [(0.35, 0.45), (0.62, 0.58), (0.42, 0.62), (0.58, 0.4)]:
        phone.touchscreen.tap(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)
        phone.wait_for_timeout(500)
        if phone.evaluate("__bim.points.length === 2"):
            break
    assert phone.evaluate("__bim.points.length") == 2
    metres = phone.evaluate("__bim.points[0].point.distanceTo(__bim.points[1].point)")
    shown = int(re.sub(r"\D", "", phone.inner_text("#mlabel")))
    assert metres > 0 and shown == round(metres * 1000)
    assert phone.inner_text("#panel .big") == phone.inner_text("#mlabel") and "Vandret" in phone.inner_text("#panel")
    assert not phone.errors, phone.errors


def test_phone_page_has_a_finger_for_each_keyboard_shortcut(phone):
    """Ctrl-click → hold; G → Fremhæv; H → Skjul; Ctrl+Z → Fortryd."""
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
    phone.click("button[data-do=hide]")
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
