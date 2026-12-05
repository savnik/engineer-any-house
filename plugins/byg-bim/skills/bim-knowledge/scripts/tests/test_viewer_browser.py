"""The viewer page in a real browser (headless Chromium via Playwright): it loads the models, a click selects, Ctrl+H
hides and Ctrl+Z undoes, and Approve opens Review first and merges on the second click.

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
