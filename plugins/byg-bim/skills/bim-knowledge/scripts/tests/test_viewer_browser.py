"""The viewer page in a real browser (headless Chromium via Playwright): it loads the models, a click selects, Ctrl+H
hides and Ctrl+Z undoes, the measuring tape snaps to corners and shows the distance in mm, and Approve opens Review first
and merges on the second click.

Skipped when Playwright is not installed (CI job `viewer`). The page loads three.js from jsdelivr, so it needs the net.
BYG_TEST_BROWSER=chrome uses the installed Google Chrome instead of Playwright's own Chromium.
"""
import http.server
import os
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

from test_parallel import _case, _proposal  # noqa: E402
from bimlib.spec import load  # noqa: E402
from bimlib.server import Viewer, _handler  # noqa: E402

LOAD_TIMEOUT = 90_000   # ms: three.js from the CDN and SwiftShader WebGL are slow on a CI runner


@pytest.fixture()
def site(tmp_path):
    h = _case(tmp_path)
    p = _proposal(h, "chat-a", "vaegge:\n  - {id: S-IV9, etage: S, type: IV-let, punkter: [[1000, 7000], [4000, 7000]]}\n")
    viewer = Viewer(h.parent)
    assert viewer.refresh()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _handler(viewer))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/", h, p, viewer
    server.shutdown()
    server.server_close()


@pytest.fixture()
def page(site):
    channel = os.environ.get("BYG_TEST_BROWSER") or None
    with sync_api.sync_playwright() as pw:
        browser = pw.chromium.launch(channel=channel, args=["--use-gl=angle", "--use-angle=swiftshader"])
        pg = browser.new_page(viewport={"width": 1200, "height": 800})
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.on("console", lambda m: m.type == "error" and pg.errors.append(m.text))
        pg.goto(site[0], wait_until="domcontentloaded")   # never "load"/"networkidle": the event stream stays open
        pg.wait_for_function("window.__bim && window.__bim.meshes.length > 0", timeout=LOAD_TIMEOUT)
        yield pg
        browser.close()


def _state(pg):
    return pg.evaluate("({model: __bim.model, selected: [...__bim.selected], hidden: [...__bim.hidden],"
                       " review: !!__bim.review, models: [...document.querySelectorAll('#model option')].map(o => o.value)})")


def _click_an_element(pg):
    box = pg.locator("#view canvas").bounding_box()
    for fx, fy in [(0.5, 0.5), (0.45, 0.55), (0.55, 0.45), (0.4, 0.4), (0.6, 0.6), (0.5, 0.35), (0.5, 0.65)]:
        pg.mouse.click(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)
        pg.wait_for_timeout(600)   # apart, so two tries never count as a double-click
        if _state(pg)["selected"]:
            return _state(pg)["selected"]
    pytest.fail("no click hit an element")


def test_viewer_loads_selects_hides_and_undoes(site, page):
    s = _state(page)
    assert s["model"] == "hovedmodel" and {"hovedmodel", "chat-a"} <= set(s["models"])
    tags = _click_an_element(page)
    assert len(tags) == 1
    page.wait_for_function(f"fetch('/api/models').then(r => r.json()).then(d => JSON.stringify(d.valg).includes('{tags[0]}'))",
                           timeout=10_000)   # the selection reaches the server (selection.json), so a chat can read it
    page.keyboard.press("Control+h")
    s = _state(page)
    assert s["hidden"] == tags and not s["selected"]
    page.keyboard.press("Control+z")
    s = _state(page)
    assert not s["hidden"] and s["selected"] == tags
    assert not page.errors, page.errors


# Two corners the tape can snap to, at least half a metre apart: screen positions (2 px off the corner) and the points.
_TWO_CORNERS = """() => {
  const S = window.__bim, r = document.querySelector('#view canvas').getBoundingClientRect(), found = [];
  const v = new S.camera.position.constructor();
  for (const m of S.meshes) {
    const pos = m.geometry.getAttribute('position');
    for (let i = 0; i < pos.count && found.length < 2; i++) {
      v.fromBufferAttribute(pos, i).applyMatrix4(m.matrixWorld);
      const world = v.clone(), s = v.clone().project(S.camera);
      const x = r.left + (s.x + 1) / 2 * r.width + 2, y = r.top + (1 - s.y) / 2 * r.height + 2;
      if (s.z > 1 || x < r.left + 20 || x > r.right - 20 || y < r.top + 20 || y > r.bottom - 20) continue;
      if (found.length && found[0].world.distanceTo(world) < 0.5) continue;
      const snap = S.measure.snapAt(x, y);
      if (snap && snap.kind === 'hjoerne' && snap.point.distanceTo(world) < 1e-6) found.push({ x, y, world });
    }
  }
  return found.map((f) => ({ x: f.x, y: f.y, p: f.world.toArray() }));
}"""


def test_measuring_tape_snaps_to_corners_and_shows_mm(site, page):
    # The glb is in metres: the proposal's 3000 mm wall is about 3 units long.
    page.select_option("#model", "chat-a")
    page.wait_for_function("__bim.model === 'chat-a' && __bim.meshes.some(m => m.userData.info && m.userData.info.tag === 'S-IV9')",
                           timeout=LOAD_TIMEOUT)
    length = page.evaluate("""() => { const S = __bim, V = S.camera.position.constructor, lo = new V(Infinity, Infinity, Infinity),
        hi = new V(-Infinity, -Infinity, -Infinity);
      for (const m of S.meshes.filter(m => m.userData.info && m.userData.info.tag === 'S-IV9')) {
        m.geometry.computeBoundingBox();
        for (const c of [m.geometry.boundingBox.min, m.geometry.boundingBox.max]) { const w = c.clone().applyMatrix4(m.matrixWorld); lo.min(w); hi.max(w); } }
      return Math.max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z); }""")
    assert 2.5 < length < 3.5

    page.keyboard.press("m")
    assert page.evaluate("__bim.measure.on") and "on" in page.get_attribute("#measure", "class")
    a, b = page.evaluate(_TWO_CORNERS)
    page.mouse.click(a["x"], a["y"])
    page.wait_for_timeout(600)   # apart, so the two clicks never count as a double-click
    page.mouse.move(b["x"], b["y"])
    page.wait_for_function("__bim.measure.hover && !document.getElementById('mlabel').hidden", timeout=10_000)   # live tape
    page.mouse.click(b["x"], b["y"])
    page.wait_for_function("!!__bim.measure.b", timeout=10_000)
    expected = round(sum((p - q) ** 2 for p, q in zip(a["p"], b["p"])) ** 0.5 * 1000)
    assert expected >= 500
    page.wait_for_function(f"document.getElementById('mlabel').textContent === '{expected} mm'", timeout=10_000)
    assert f"{expected} mm" in page.inner_text("#meas") and "hjørne" in page.inner_text("#meas")
    assert page.evaluate("[__bim.measure.a.kind, __bim.measure.b.kind]") == ["hjoerne", "hjoerne"]
    assert not _state(page)["selected"]                        # the tool measures; it does not select
    # Point to point is the default; with "Vinkelret" on (P) the face end is the foot of the normal from the other point.
    assert page.evaluate("!__bim.measure.square") and page.is_visible("#msquarewrap")
    page.keyboard.press("p")
    assert page.evaluate("__bim.measure.square && document.getElementById('msquare').checked")
    off = page.evaluate("""() => { const r = document.querySelector('#view canvas').getBoundingClientRect(), M = __bim.measure;
      for (let x = r.left + 40; x < r.right - 40; x += 9) for (let y = r.top + 40; y < r.bottom - 40; y += 9) {
        const f = M.snapAt(x, y);
        if (!f || f.kind !== 'flade') continue;
        const [p, q] = M.tape(M.a, f), d = q.clone().sub(p);
        if (d.length() < 0.2) continue;
        return [d.clone().cross(f.normal).length() / d.length(), Math.abs(q.clone().sub(f.point).dot(f.normal))]; }
      return null; }""")
    assert off and off[0] < 1e-6 and off[1] < 1e-6
    page.keyboard.press("p")
    assert page.evaluate("(() => { const M = __bim.measure, f = { kind: 'flade', point: M.b.point, normal: M.b.point.clone().normalize() };"
                         " const [p, q] = M.tape(M.a, f); return p === M.a.point && q === f.point; })()")
    # What the cursor has hold of glows green, in lines only: a face along its rim, an edge along its whole run.
    page.keyboard.press("Escape")       # start over, so the cursor's own point is the only glow
    for kind in ("flade", "kant"):
        x, y = page.evaluate("""(kind) => { const r = document.querySelector('#view canvas').getBoundingClientRect();
          for (let x = r.left + 40; x < r.right - 40; x += 5) for (let y = r.top + 40; y < r.bottom - 40; y += 5) {
            const s = __bim.measure.snapAt(x, y); if (s && s.kind === kind) return [x, y]; }
          return null; }""", kind)
        page.mouse.move(x + 30, y + 30)
        page.mouse.move(x, y)
        page.wait_for_function(f"__bim.measure.hover && __bim.measure.hover.kind === '{kind}' && __bim.measure.glow.children.length === 2"
                               " && __bim.measure.glow.children.every(o => o.isLineSegments2)", timeout=10_000)
        segments = page.evaluate("__bim.measure.glow.children[0].geometry.instanceCount")
        assert segments >= (3 if kind == "flade" else 1)       # a face has at least a triangle's rim
    page.mouse.click(x, y)
    page.wait_for_function("!!__bim.measure.a", timeout=10_000)
    page.keyboard.press("Escape")                              # first Esc drops the measurement …
    assert page.evaluate("__bim.measure.on && !__bim.measure.a")
    page.wait_for_function("document.getElementById('mlabel').hidden", timeout=10_000)   # gone with the next frame
    page.keyboard.press("Escape")                              # … the second puts the tool away
    assert not page.evaluate("__bim.measure.on") and page.is_hidden("#measwrap")
    assert not page.errors, page.errors


def test_approve_opens_review_first_and_merges_on_the_second_click(site, page):
    _, h, proposal, _ = site
    page.select_option("#model", "chat-a")
    page.wait_for_function("__bim.model === 'chat-a' && !document.getElementById('approve').disabled", timeout=LOAD_TIMEOUT)
    page.click("#approve")
    page.wait_for_function("!!__bim.review", timeout=LOAD_TIMEOUT)
    assert "flet chat-a ind" in page.inner_text("#approve")
    assert proposal.exists()                                   # the first click only opened Review
    assert "S-IV9" in page.text_content("#diffwrap")             # and the change is listed
    page.click("#approve")
    page.wait_for_function("document.getElementById('msg').className === 'ok'", timeout=LOAD_TIMEOUT)
    assert not proposal.exists()
    assert "S-IV9" in {w["id"] for w in load(h)["vaegge"]}
    assert not page.errors, page.errors
