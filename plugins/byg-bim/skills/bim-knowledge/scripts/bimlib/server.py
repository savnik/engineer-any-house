"""Local 3D viewer for a case's BIM model: `bim.py serve <case>/bim`.

- Watches model.yaml and proposals/*.yaml. When one changes (an edit from any chat), it is rebuilt into
  out/viewer/<name>.ifc/.glb and the browser reloads it (server-sent events). A proposal is rebuilt when the main model
  changes too, because it is built on top of it.
- A click in the browser selects an element (shift-click: several). The selection is written to bim/selection.json,
  which `bim.py selection <bim dir>` prints with each element's spec, so any chat can act on "the selected wall".
- Binds to 127.0.0.1 only. The page loads three.js from a CDN; everything else is served from here.
"""
import datetime as dt
import hashlib
import http.server
import json
import os
import pathlib
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
import uuid

import ifcopenshell.guid

from .merge import _flow, _read, _touched
from .spec import ID_LISTS, SpecError, load

ASSETS = pathlib.Path(__file__).resolve().parent.parent.parent / "assets"
VIEWER_HTML = ASSETS / "viewer" / "index.html"
MAIN = "hovedmodel"
POLL = 1.0


def node_name(guid: str) -> str:
    """The glTF node name ifcopenshell's serializer gives an element (use-element-names)."""
    return f"product-{uuid.UUID(ifcopenshell.guid.expand(guid))}-body"


def spec_index(spec: dict) -> dict:
    """id → (section, element) for every element in the spec's id lists."""
    out = {}
    for k in ID_LISTS:
        for e in spec.get(k) or []:
            if isinstance(e, dict) and e.get("id") is not None:
                out[str(e["id"])] = (k, e)
    return out


def spec_id(tag: str, index: dict) -> str | None:
    """The spec element an IFC tag comes from: the tag itself, or the tag with segment suffixes ('.1', '.S03') removed."""
    t = tag
    while t:
        if t in index:
            return t
        if "." not in t:
            return None
        t = t.rsplit(".", 1)[0]
    return None


def element_map(sidecar: dict, index: dict) -> dict:
    """glTF node name → what the viewer shows and selects."""
    out = {}
    for tag, v in (sidecar.get("elementer") or {}).items():
        if not isinstance(v, dict) or not v.get("guid"):
            continue
        out[node_name(v["guid"])] = {"tag": tag, "id": spec_id(tag, index), "klasse": v.get("klasse"),
                                     "etage": v.get("etage"), "status": v.get("status"), "sektion": v.get("sektion")}
    return out


def _sha(*paths) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(p.read_bytes() if p.exists() else b"-")
    return h.hexdigest()[:16]


class Viewer:
    def __init__(self, bim_dir: pathlib.Path):
        self.dir = pathlib.Path(bim_dir).resolve()
        self.main = self.dir / "model.yaml"
        self.out = self.dir / "out" / "viewer"
        self.models = {}           # name → state
        self.version = 0
        self.cond = threading.Condition()
        self.build_lock = threading.Lock()
        self.page_version = self._page_version()

    @staticmethod
    def _page_version() -> str:
        """Changes when the viewer page changes, so open browsers reload it (hot reload)."""
        return _sha(VIEWER_HTML)

    @staticmethod
    def code_version() -> str:
        """Changes when the server's own Python code changes (bimlib/*.py)."""
        return _sha(*sorted(pathlib.Path(__file__).resolve().parent.glob("*.py")))

    def check_page(self) -> bool:
        v = self._page_version()
        if v == self.page_version:
            return False
        self.page_version = v
        with self.cond:
            self.version += 1
            self.cond.notify_all()
        return True

    # ---------------------------------------------------------------- models
    def specs(self) -> dict:
        out = {MAIN: self.main} if self.main.exists() else {}
        for p in sorted((self.dir / "proposals").glob("*.yaml")):
            out[p.stem] = p
        return out

    def refresh(self) -> bool:
        """Rebuild what has changed since the last time. True if anything changed."""
        changed = False
        with self.build_lock:
            specs = self.specs()
            for name in [n for n in self.models if n not in specs]:
                del self.models[name]
                changed = True
            for name, path in specs.items():
                sig = _sha(path, self.main)
                st = self.models.get(name)
                if st and st["sig"] == sig:
                    continue
                self.models[name] = self._build(name, path, sig, st)
                changed = True
        if changed:
            with self.cond:
                self.version += 1
                self.cond.notify_all()
        return changed

    def _build(self, name: str, path: pathlib.Path, sig: str, old: dict | None) -> dict:
        from .export import export_glb
        from .quickedit import build_quiet
        st = dict(old or {}, name=name, spec=path, sig=sig, fejl=[], bygget=dt.datetime.now().strftime("%H:%M:%S"))
        t0 = time.time()
        try:
            spec = load(path)
            touched = sorted(_touched(_read(path))) if name != MAIN else []
            ifc, errors = build_quiet(path, self.out / f"{name}.ifc")
            glb = self.out / f"{name}.glb"
            if export_glb(ifc, glb) != 0:
                raise RuntimeError("eksporten gav ingen geometri")
            sidecar = json.loads(ifc.with_suffix(".byg.json").read_text(encoding="utf-8"))
            index = spec_index(spec)
            st.update(glb=glb, ifc=ifc, index=index, sidecar=sidecar, elementer=element_map(sidecar, index),
                      etager=sidecar.get("etager") or {}, aendret=touched, fejl=errors,
                      glb_version=st.get("glb_version", 0) + 1, status="byggefejl" if errors else "ok")
            print(f"[serve] {name}: bygget på {time.time() - t0:.1f} s" + (f", {len(errors)} byggefejl" if errors else ""))
        except SpecError as e:
            st.update(status="fejl", fejl=list(e.errors))
            print(f"[serve] {name}: SPEC-FEJL ({len(e.errors)}) – viser den sidste gode version")
        except Exception as e:  # a broken proposal must not stop the viewer
            st.update(status="fejl", fejl=[f"{type(e).__name__}: {e}"])
            print(f"[serve] {name}: fejl – {e}")
            traceback.print_exc()
        return st

    def summary(self) -> dict:
        models = []
        for name, st in self.models.items():
            models.append({"navn": name, "fil": st["spec"].relative_to(self.dir).as_posix(), "status": st.get("status"),
                           "fejl": st.get("fejl", [])[:20], "bygget": st.get("bygget"), "aendret": st.get("aendret", []),
                           "glb": f"/glb/{urllib.parse.quote(name)}?v={st.get('glb_version', 0)}" if st.get("glb") else None,
                           "etager": st.get("etager", {})})
        return {"version": self.version, "side": self.page_version, "sag": hashlib.sha256(str(self.dir).encode()).hexdigest()[:12], "modeller": models, "valg": self.selection()}

    # ---------------------------------------------------------------- selection
    def selection_path(self) -> pathlib.Path:
        return self.dir / "selection.json"

    def selection(self) -> dict | None:
        p = self.selection_path()
        try:
            return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        except (OSError, ValueError):
            return None

    # ---------------------------------------------------------------- review and approval
    def diff(self, model: str) -> dict:
        """The proposal against the main model, per IFC tag: new, removed, changed (spec element, quantities or status)
        and demolished. Both are the viewer's own builds, so the diff is what the user sees."""
        st, main = self.models.get(model), self.models.get(MAIN)
        if model == MAIN or not st or not main or "elementer" not in st or "elementer" not in main:
            raise ValueError("vælg et forslag, der er bygget")
        p_tags = {v["tag"]: v for v in st["elementer"].values()}
        m_tags = {v["tag"]: v for v in main["elementer"].values()}
        p_side, m_side = st["sidecar"].get("elementer", {}), main["sidecar"].get("elementer", {})

        def spec_of(state, e):
            return state["index"].get(e.get("id") or "", (None, None))[1]

        out = {"ny": [], "fjernet": [], "aendret": [], "nedrives": []}
        for tag, e in p_tags.items():
            if tag not in m_tags:
                out["ny"].append(e)
            elif e.get("status") == "nedrives" and m_tags[tag].get("status") != "nedrives":
                out["nedrives"].append(e)
            elif (spec_of(st, e) != spec_of(main, m_tags[tag]) or e.get("status") != m_tags[tag].get("status")
                  or (p_side.get(tag) or {}).get("qto") != (m_side.get(tag) or {}).get("qto")):
                out["aendret"].append(e)
        out["fjernet"] = [e for tag, e in m_tags.items() if tag not in p_tags]
        return {"model": model, **{k: sorted(v, key=lambda x: x["tag"]) for k, v in out.items()},
                "uaendret": len(p_tags) - sum(len(v) for k, v in out.items() if k != "fjernet")}

    def approve(self, model: str) -> dict:
        """The user approves a proposal in the viewer: the fast path's gate (rebase, build, check) and merge."""
        import contextlib
        import io
        from .quickedit import apply
        st = self.models.get(model)
        if model == MAIN or not st:
            raise ValueError("vælg et forslag")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = apply(st["spec"], note="godkendt af brugeren i visningen")
        text = buf.getvalue().strip()
        print(f"[serve] godkend {model}: {'flettet' if code == 0 else 'afvist'}\n" + text)
        self.refresh()
        return {"ok": code == 0, "tekst": text}

    def element(self, model: str, tag: str) -> dict | None:
        st = self.models.get(model)
        if not st or "elementer" not in st:
            return None
        e = next((v for v in st["elementer"].values() if v["tag"] == tag), None)
        if e is None:
            return None
        out = dict(e)
        if e["id"] and e["id"] in st["index"]:
            section, spec_el = st["index"][e["id"]]
            out.update(sektion=section, spec=_flow(spec_el))
        out["maengder"] = (st["sidecar"].get("elementer", {}).get(tag) or {}).get("qto") or {}
        return out

    def select(self, model: str, tags: list) -> dict:
        st = self.models.get(model)
        if not st or "elementer" not in st:
            raise ValueError(f"ukendt model: {model}")
        by_tag = {v["tag"]: v for v in st["elementer"].values()}
        items = [by_tag[t] for t in tags if t in by_tag]
        data = {"tid": dt.datetime.now().isoformat(timespec="seconds"), "model": model,
                "fil": st["spec"].relative_to(self.dir).as_posix(), "elementer": items}
        tmp = self.selection_path().with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.selection_path())
        with self.cond:
            self.version += 1
            self.cond.notify_all()
        return data

    # ---------------------------------------------------------------- watcher
    def watch(self, stop: threading.Event, on_code_change=None):
        code = self.code_version()
        while not stop.is_set():
            try:
                if on_code_change and self.code_version() != code:
                    on_code_change()
                    return
                self.check_page()
                self.refresh()
            except Exception:
                traceback.print_exc()
            stop.wait(POLL)


def _same_origin(headers) -> bool:
    """POSTs change files (approve merges into the main model), so only the viewer's own page may send them: a page on
    another site in the same browser could otherwise post to 127.0.0.1. Browsers always send Origin on a cross-site
    POST; a missing Origin (curl, tests) is a local process and allowed."""
    origin = headers.get("Origin")
    if not origin:
        return True
    host = urllib.parse.urlparse(origin)
    return host.hostname in ("127.0.0.1", "localhost") and str(host.port) == str(headers.get("Host", "").rsplit(":", 1)[-1])


def _handler(viewer: Viewer):
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _send(self, code: int, body: bytes, ctype: str, extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data, code=200):
            self._send(code, json.dumps(data, ensure_ascii=False, default=str).encode(), "application/json; charset=utf-8")

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            if u.path in ("/", "/index.html"):
                return self._send(200, VIEWER_HTML.read_bytes(), "text/html; charset=utf-8")
            if u.path == "/api/models":
                return self._json(viewer.summary())
            if u.path == "/api/elements":
                st = viewer.models.get((q.get("model") or [""])[0])
                return self._json(st.get("elementer", {}) if st else {}, 200 if st else 404)
            if u.path == "/api/diff":
                try:
                    return self._json(viewer.diff((q.get("model") or [""])[0]))
                except ValueError as e:
                    return self._json({"fejl": str(e)}, 400)
            if u.path == "/api/element":
                e = viewer.element((q.get("model") or [""])[0], (q.get("tag") or [""])[0])
                return self._json(e or {"fejl": "ukendt element"}, 200 if e else 404)
            if u.path.startswith("/glb/"):
                st = viewer.models.get(urllib.parse.unquote(u.path[5:]))
                if not st or not st.get("glb") or not st["glb"].exists():
                    return self._json({"fejl": "ingen model"}, 404)
                return self._send(200, st["glb"].read_bytes(), "model/gltf-binary")
            if u.path == "/api/events":
                return self._events()
            return self._json({"fejl": "ikke fundet"}, 404)

        def do_POST(self):
            # Read the body before any answer: a socket closed with unread data is reset, and the browser then only
            # says "Failed to fetch".
            n = int(self.headers.get("Content-Length") or 0)
            if n > 1_000_000:
                self.close_connection = True
                return self._json({"fejl": "for stor"}, 413)
            raw = self.rfile.read(n) if n else b""
            path = urllib.parse.urlparse(self.path).path
            if path not in ("/api/selection", "/api/approve"):
                return self._json({"fejl": "ikke fundet"}, 404)
            if not _same_origin(self.headers):
                return self._json({"fejl": "kun fra visningen selv"}, 403)
            try:
                body = json.loads(raw or b"{}")
                if path == "/api/approve":
                    return self._json(viewer.approve(str(body.get("model") or "")))
                return self._json(viewer.select(str(body.get("model") or ""), [str(t) for t in body.get("tags") or []]))
            except (ValueError, TypeError) as e:
                return self._json({"fejl": str(e)}, 400)
            except Exception as e:  # never drop the connection: the page shows the error instead
                traceback.print_exc()
                return self._json({"ok": False, "fejl": f"Uventet fejl i bim.py serve: {type(e).__name__}: {e}"}, 500)

        def _events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            seen = -1
            try:
                while True:
                    with viewer.cond:
                        if viewer.version == seen:
                            viewer.cond.wait(15)
                        changed = viewer.version != seen
                        seen = viewer.version
                    msg = f"data: {json.dumps(viewer.summary(), ensure_ascii=False, default=str)}\n\n" if changed else ": hold\n\n"
                    self.wfile.write(msg.encode())
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                return

    return Handler


PORTS_TRIED = 20


def _case_on(port: int):
    """The case hash a viewer on this port serves, or None when nothing (or something else) answers there."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/models", timeout=2) as r:
            return json.load(r).get("sag")
    except Exception:
        return None


def _bind(bim_dir: pathlib.Path, port: int, viewer_factory):
    """(server, None) on the first free port from `port`, or (None, url) when this case is already shown on one."""
    case = hashlib.sha256(str(bim_dir).encode()).hexdigest()[:12]
    viewer = None
    for p in range(port, port + PORTS_TRIED):
        if _case_on(p) == case:
            return None, f"http://127.0.0.1:{p}/"
        viewer = viewer or viewer_factory()
        try:
            return http.server.ThreadingHTTPServer(("127.0.0.1", p), _handler(viewer)), None
        except OSError:
            continue   # taken by another case's viewer or another program
    raise OSError(f"ingen ledig port i {port}–{port + PORTS_TRIED - 1}")


def serve(bim_dir: pathlib.Path, port: int = 8765, open_browser: bool = True) -> int:
    bim_dir = pathlib.Path(bim_dir).resolve()
    if bim_dir.is_file():
        bim_dir = bim_dir.parent
    if not (bim_dir / "model.yaml").exists():
        print(f"Ingen model.yaml i {bim_dir} – angiv sagens bim-mappe")
        return 1
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)   # the build log shows at once, also when redirected
    restarted = os.environ.get("BYG_BIM_SERVE_RESTART")
    if restarted:
        port = int(os.environ.get("BYG_BIM_SERVE_PORT") or port)   # keep the port the open pages use
    holder = {}
    def make_viewer():
        holder["viewer"] = Viewer(bim_dir)
        return holder["viewer"]
    try:
        server, running = _bind(bim_dir, port, make_viewer)
    except OSError as e:
        print(f"Visningen kunne ikke starte: {e}. Angiv en anden med --port.")
        return 1
    if running:
        print(f"VISNING kører allerede {running}  ({bim_dir})")
        if open_browser:
            import webbrowser
            webbrowser.open(running)
        return 0
    viewer = holder["viewer"]
    server.daemon_threads = True
    stop = threading.Event()
    def restart():
        # The server's code changed (a new version of the plugin or the branch): start again with the same arguments,
        # so the page and the server never disagree. Open pages reconnect by themselves.
        print("[serve] koden er ændret – genstarter")
        server.server_close()
        os.environ["BYG_BIM_SERVE_RESTART"] = "1"   # the browser is open already
        os.environ["BYG_BIM_SERVE_PORT"] = str(server.server_address[1])
        os.execv(sys.executable, [sys.executable, *sys.argv])

    threading.Thread(target=viewer.watch, args=(stop, restart), daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"VISNING {url}  ({bim_dir})")
    print("  Klik vælger et element (shift-klik: flere); valget står i selection.json – se det med 'bim.py selection'.")
    print("  Stop med Ctrl+C.")
    if open_browser and not restarted:
        import webbrowser
        threading.Timer(0.5, webbrowser.open, (url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()
    return 0


def print_selection(bim_dir: pathlib.Path) -> int:
    """The elements selected in the viewer, with each element's spec as it is in the file now."""
    bim_dir = pathlib.Path(bim_dir).resolve()
    if bim_dir.is_file():
        bim_dir = bim_dir.parent
    p = bim_dir / "selection.json"
    if not p.exists():
        print(f"Intet valgt: {p} findes ikke. Start visningen med 'bim.py serve {bim_dir}' og klik på et element.")
        return 1
    data = json.loads(p.read_text(encoding="utf-8"))
    items = data.get("elementer") or []
    if not items:
        print("Intet valgt (valget er ryddet i visningen).")
        return 1
    spec_path = bim_dir / data.get("fil", "model.yaml")
    try:
        index = spec_index(load(spec_path)) if spec_path.exists() else {}
    except SpecError as e:
        index = {}
        print(f"  (spec'en kan ikke læses: {e.errors[0]})")
    print(f"VALGT {len(items)} i {data.get('model')} ({data.get('fil')}, {data.get('tid')}):")
    for it in items:
        sid = it.get("id")
        print(f"  {it.get('tag')}  {str(it.get('klasse') or '')[3:]}  etage {it.get('etage')}"
              + (f"  ← spec-element {sid} ({index[sid][0]})" if sid in index else "  (intet spec-element)"))
        if sid in index:
            print(f"    {_flow(index[sid][1])}")
    return 0
