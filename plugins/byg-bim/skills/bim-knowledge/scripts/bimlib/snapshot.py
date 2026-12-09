"""Snapshot of a case's models for a phone: `bim.py snapshot <case>/bim`.

Writes a self-contained copy to out/phone/ – the touch viewer page (assets/viewer/phone.html) as index.html, model.json
with the main model (every element's data and the model itself as base64 glTF: an Artifact serves .json but not .glb)
and one proposal-<name>.json per open proposal in proposals/*.yaml (its model, element data and its diff against the
main model) – which the skill `publish` uploads as one private claude.ai Artifact and updates in place. model.json
lists the proposals (`forslag`), and the page fetches a proposal's file when it is chosen, so the first load is the
main model only. The page talks to no server: it is read-only (no selection.json, no Approve) and shows the models as
they were when the snapshot was taken. A proposal that can not be built is left out and named in the output; a main
model that can not be built stops the snapshot. `--single` writes one index.html with everything inlined, for a
publishing tool that takes only one file.

published.json in the bim folder holds the Artifact's link (written by the skill). While it exists, a merge into the
main model and a new proposal print a reminder that the published copy is out of date.
"""
import base64
import datetime as dt
import hashlib
import json
import pathlib
import re
import shutil

from .server import ASSETS, MAIN, Viewer

PHONE_HTML = ASSETS / "viewer" / "phone.html"
PUBLISHED = "published.json"
INLINE_MARK = "<!--BIM-DATA-->"
DIFF_KINDS = ("ny", "aendret", "nedrives", "fjernet")
DIFF_WORDS = {"ny": "nye", "aendret": "ændrede", "nedrives": "nedrives", "fjernet": "fjernede"}


def stale_notice(main: pathlib.Path, proposal: str | None = None) -> str | None:
    """The reminder a merge (or, with `proposal`, a new proposal) prints when the case has a published phone view."""
    if not (main.parent / PUBLISHED).exists():
        return None
    if proposal:
        return (f"  TELEFONVISNING: forslaget {proposal} ses først på telefonen, når kopien er opdateret – "
                "gør det med skill 'publish' (/byg-bim:publish), når forslaget er klar til at blive set")
    return ("  TELEFONVISNING: den offentliggjorte visning viser den gamle hovedmodel og de gamle forslag – "
            "opdatér den med skill 'publish' (/byg-bim:publish)")


def _elements(viewer: Viewer, name: str, st: dict) -> dict:
    """Per glTF node: the element with its spec text and quantities."""
    out = {}
    for node, e in st["elementer"].items():
        d = viewer.element(name, e["tag"]) or dict(e)
        out[node] = {k: v for k, v in d.items() if v not in (None, {}, "")}
    return out


def _glb(st: dict) -> str:
    return base64.b64encode(st["glb"].read_bytes()).decode()


def model_data(viewer: Viewer, st: dict) -> dict:
    """What the page shows of the main model: storeys and elements."""
    return {"sag": hashlib.sha256(str(viewer.dir).encode()).hexdigest()[:12], "navn": viewer.dir.parent.name,
            "bygget": dt.datetime.now().astimezone().isoformat(timespec="minutes"),
            "model_sha256": hashlib.sha256(viewer.main.read_bytes()).hexdigest(),
            "byggefejl": len(st.get("fejl") or []), "etager": st.get("etager") or {},
            "elementer": _elements(viewer, MAIN, st)}


def proposal_data(viewer: Viewer, name: str, st: dict) -> dict:
    """What the page shows of a proposal: as the main model, and what it changes (tag, class and storey per element)."""
    diff = viewer.diff(name)
    return {"navn": name, "byggefejl": len(st.get("fejl") or []), "etager": st.get("etager") or {},
            "elementer": _elements(viewer, name, st), "uaendret": diff["uaendret"],
            "diff": {k: [{x: e.get(x) for x in ("tag", "klasse", "etage")} for e in diff[k]] for k in DIFF_KINDS}}


def _file_names(names: list) -> dict:
    """proposal name → file name: only characters every host serves, and never two proposals in one file."""
    out, used = {}, set()
    for name in names:
        base = re.sub(r"[^A-Za-z0-9_-]", "_", name) or "_"
        fname, n = f"proposal-{base}.json", 2
        while fname.lower() in used:
            fname, n = f"proposal-{base}-{n}.json", n + 1
        used.add(fname.lower())
        out[name] = fname
    return out


def _inline(html: str, text: str) -> str:
    if INLINE_MARK not in html:
        raise RuntimeError(f"{PHONE_HTML.name} mangler mærket {INLINE_MARK}")
    return html.replace(INLINE_MARK, '<script type="application/json" id="bim-data">' + text.replace("</", "<\\/") + "</script>")


def _dump(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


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
        shutil.rmtree(viewer.out, ignore_errors=True)
        return 1
    viewer.models[MAIN] = st
    data = model_data(viewer, st)
    data["glb"] = _glb(st)

    # Every open proposal (proposals/*.yaml, not its subfolders). One that can not be built never stops the snapshot.
    proposals, left_out = [], []
    for name, path in viewer.specs().items():
        if name == MAIN:
            continue
        try:
            pst = viewer._build(name, path, "", None)
            if pst.get("status") == "fejl" or not pst.get("glb"):
                raise RuntimeError("; ".join((pst.get("fejl") or ["ingen model"])[:3]))
            viewer.models[name] = pst
            proposals.append({**proposal_data(viewer, name, pst), "glb": _glb(pst)})
        except Exception as e:
            viewer.models.pop(name, None)
            left_out.append({"navn": name, "fejl": str(e)})
    names = _file_names([p["navn"] for p in proposals])
    data["forslag"] = [{"navn": p["navn"], "elementer": len(p["elementer"]), "byggefejl": p["byggefejl"],
                        "aendringer": {k: len(p["diff"][k]) for k in DIFF_KINDS},
                        **({"data": p} if single else {"fil": names[p["navn"]]})} for p in proposals]
    data["udeladt"] = left_out

    html = PHONE_HTML.read_text(encoding="utf-8")
    out.mkdir(parents=True, exist_ok=True)
    for old in [out / "model.json", *out.glob("proposal-*.json")]:   # also files of proposals that are gone
        old.unlink(missing_ok=True)
    files = [out / "index.html"]
    if single:
        files[0].write_text(_inline(html, _dump(data)), encoding="utf-8")
    else:
        files[0].write_text(html, encoding="utf-8")
        (out / "model.json").write_text(_dump(data), encoding="utf-8")
        files.append(out / "model.json")
        for p in proposals:
            (out / names[p["navn"]]).write_text(_dump(p), encoding="utf-8")
            files.append(out / names[p["navn"]])
    shutil.rmtree(viewer.out, ignore_errors=True)
    size = sum(f.stat().st_size for f in files)
    print(f"SNAPSHOT {out}  ({len(data['elementer'])} elementer, {size // 1024} kB"
          + (f", {data['byggefejl']} byggefejl" if data["byggefejl"] else "") + ")")
    if not proposals and not left_out:
        print("  forslag: ingen åbne – kun hovedmodellen er med")
    for p in proposals:
        counts = ", ".join(f"{len(p['diff'][k])} {DIFF_WORDS[k]}" for k in DIFF_KINDS if p["diff"][k]) or "ingen ændringer"
        print(f"  forslag med: {p['navn']} ({counts}" + (f"; {p['byggefejl']} byggefejl" if p["byggefejl"] else "") + ")")
    for x in left_out:
        print(f"  forslag UDELADT: {x['navn']} kan ikke bygges – {x['fejl']}")
    for f in files:
        print(f"  {f}")
    link = bim_dir / PUBLISHED
    print(f"  offentliggjort: {json.loads(link.read_text(encoding='utf-8')).get('url')}" if link.exists()
          else f"  ikke offentliggjort endnu ({link.name} findes ikke)")
    return 0
