"""Snapshot of the main model for a phone: `bim.py snapshot <case>/bim`.

Writes a self-contained copy of the model to out/phone/ – the touch viewer page (assets/viewer/phone.html) as
index.html and model.json with every element's data and the model itself (glTF binary as base64: an Artifact serves
.json but not .glb) – which the skill `publish` uploads as one private claude.ai Artifact and updates in place. The
page talks to no server: it is read-only (no selection.json, no Approve) and shows the model as it was when the
snapshot was taken. `--single` writes one index.html with model.json inlined, for a publishing tool that takes only
one file.

published.json in the bim folder holds the Artifact's link (written by the skill). While it exists, a merge into the
main model prints a reminder that the published copy is out of date.
"""
import base64
import datetime as dt
import hashlib
import json
import pathlib
import shutil

from .server import ASSETS, MAIN, Viewer

PHONE_HTML = ASSETS / "viewer" / "phone.html"
PUBLISHED = "published.json"
INLINE_MARK = "<!--BIM-DATA-->"


def stale_notice(main: pathlib.Path) -> str | None:
    """The reminder a merge prints when the case has a published phone view."""
    if not (main.parent / PUBLISHED).exists():
        return None
    return "  TELEFONVISNING: den offentliggjorte visning viser den gamle model – opdatér den med skill 'publish' (/byg-bim:publish)"


def model_data(viewer: Viewer, st: dict) -> dict:
    """What the page shows: storeys and, per glTF node, the element with its spec text and quantities."""
    elements = {}
    for node, e in st["elementer"].items():
        d = viewer.element(MAIN, e["tag"]) or dict(e)
        elements[node] = {k: v for k, v in d.items() if v not in (None, {}, "")}
    return {"sag": hashlib.sha256(str(viewer.dir).encode()).hexdigest()[:12], "navn": viewer.dir.parent.name,
            "bygget": dt.datetime.now().astimezone().isoformat(timespec="minutes"),
            "model_sha256": hashlib.sha256(viewer.main.read_bytes()).hexdigest(),
            "byggefejl": len(st.get("fejl") or []), "etager": st.get("etager") or {}, "elementer": elements}


def _inline(html: str, text: str) -> str:
    if INLINE_MARK not in html:
        raise RuntimeError(f"{PHONE_HTML.name} mangler mærket {INLINE_MARK}")
    return html.replace(INLINE_MARK, '<script type="application/json" id="bim-data">' + text.replace("</", "<\\/") + "</script>")


def snapshot(bim_dir: pathlib.Path, out: pathlib.Path | None = None, single: bool = False) -> int:
    bim_dir = pathlib.Path(bim_dir).resolve()
    if bim_dir.is_file():
        bim_dir = bim_dir.parent
    if not (bim_dir / "model.yaml").exists():
        print(f"Ingen model.yaml i {bim_dir} – angiv sagens bim-mappe")
        return 1
    out = pathlib.Path(out).resolve() if out else bim_dir / "out" / "phone"
    viewer = Viewer(bim_dir)
    viewer.out = out / "build"          # its own build files: a running `serve` writes out/viewer/ at the same time
    st = viewer._build(MAIN, viewer.main, "", None)
    if st.get("status") == "fejl" or not st.get("glb"):
        print(f"SNAPSHOT-FEJL: {viewer.main.name} kan ikke bygges – intet skrevet:")
        for x in (st.get("fejl") or [])[:25]:
            print("  - " + x)
        return 1
    viewer.models[MAIN] = st
    data = model_data(viewer, st)
    text = json.dumps({**data, "glb": base64.b64encode(st["glb"].read_bytes()).decode()}, ensure_ascii=False, default=str)
    html = PHONE_HTML.read_text(encoding="utf-8")
    files = [out / "index.html"]
    (out / "model.json").unlink(missing_ok=True)
    if single:
        files[0].write_text(_inline(html, text), encoding="utf-8")
    else:
        files[0].write_text(html, encoding="utf-8")
        (out / "model.json").write_text(text, encoding="utf-8")
        files.append(out / "model.json")
    shutil.rmtree(viewer.out, ignore_errors=True)
    size = sum(f.stat().st_size for f in files)
    print(f"SNAPSHOT {out}  ({len(data['elementer'])} elementer, {size // 1024} kB"
          + (f", {data['byggefejl']} byggefejl" if data["byggefejl"] else "") + ")")
    for f in files:
        print(f"  {f}")
    link = bim_dir / PUBLISHED
    print(f"  offentliggjort: {json.loads(link.read_text(encoding='utf-8')).get('url')}" if link.exists()
          else f"  ikke offentliggjort endnu ({link.name} findes ikke)")
    return 0
