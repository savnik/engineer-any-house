"""Declared material colours (materialer.<navn>.farve) reach the IFC geometry style and the glTF export."""
import json
import pathlib
import struct
import sys
import uuid

import ifcopenshell.guid
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from bimlib.build import CLASS_COLOUR, build  # noqa: E402
from bimlib.draw import STATUS_COLOUR, _colour, _style_colour  # noqa: E402
from bimlib.export import _linear, export_glb  # noqa: E402
from bimlib.geometry import fetch_shapes  # noqa: E402
from bimlib.spec import SpecError, load  # noqa: E402

RED, BLACK, GREEN, BLUE = [0.78, 0.12, 0.10], [0.06, 0.06, 0.06], [0.10, 0.55, 0.20], [0.10, 0.20, 0.80]

SPEC = f"""
model: {{navn: Farvehus}}
materialer:
  rød lak: {{farve: {RED}}}
  sort rør: {{farve: {BLACK}}}
  grøn puds: {{farve: {GREEN}}}
  blå plade: {{farve: {BLUE}, gennemsigtighed: 0.25}}
typer:
  V-GROEN: {{klasse: vaeg, lag: [[grøn puds, 100]]}}
  V-TEGL: {{klasse: vaeg, lag: [[tegl, 108]]}}
etager:
  - {{id: S, navn: Stue, kote: 0, hoejde: 2500}}
vaegge:
  - {{id: V1, etage: S, type: V-GROEN, punkter: [[0, 0], [4000, 0]]}}
  - {{id: V2, etage: S, type: V-TEGL, punkter: [[0, 3000], [4000, 3000]]}}
  - {{id: V3, etage: S, type: V-GROEN, punkter: [[0, 5000], [4000, 5000]], status: ny}}
systemer:
  - {{id: ROEG, navn: Røg, art: andet}}
  - {{id: CV, navn: Varme, art: varme}}
installationer:
  - {{id: SKAB-ROED, etage: S, art: beholder, punkt: [1000, 1500, 0], geometri: {{kasse: [400, 400, 1200]}}, materiale: rød lak}}
  - {{id: SKAB-STAAL, etage: S, art: beholder, punkt: [2000, 1500, 0], geometri: {{kasse: [400, 400, 1200]}}, materiale: stål}}
  - {{id: SKAB-UDEN, etage: S, art: beholder, punkt: [3000, 1500, 0], geometri: {{kasse: [400, 400, 1200]}}}}
roer:
  - {{id: R-SORT, etage: S, system: ROEG, art: kanal, diameter: 130, materiale: sort rør, punkter: [[1000, 1500, 1300], [1000, 1500, 2000]]}}
  - {{id: R-CV, etage: S, system: CV, diameter: 22, materiale: kobber, punkter: [[2000, 1500, 1300], [2000, 1500, 2000]]}}
generisk:
  - {{id: G-BLAA, etage: S, profil: [[500, 2000], [900, 2000], [900, 2400], [500, 2400]], bund: 0, hoejde: 300, materiale: blå plade}}
  - {{id: G-TEGL, etage: S, profil: [[1500, 2000], [1900, 2000], [1900, 2400], [1500, 2400]], bund: 0, hoejde: 300, materiale: tegl}}
"""


def _load(tmp_path, text=SPEC):
    p = tmp_path / "model.yaml"
    p.write_text(text, encoding="utf-8")
    return load(p)


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("farver")
    f, _, sv = build(_load(tmp), tmp / "m.ifc")
    assert not sv["fejl"]
    return f, tmp / "m.ifc"


def _ent(f, tag):
    return next(e for e in f.by_type("IfcElement") if e.Tag == tag or (e.Tag or "").startswith(tag + "."))


def _geometry_style(ent):
    """(rgb, transparency) of the style on the element's Body geometry – the one viewers show."""
    rep = next(r for r in ent.Representation.Representations if r.RepresentationIdentifier == "Body")
    shading = rep.Items[0].StyledByItem[0].Styles[0].Styles[0]
    c = shading.SurfaceColour
    return [c.Red, c.Green, c.Blue], shading.Transparency


@pytest.mark.parametrize("tag, rgb", [("SKAB-ROED", RED), ("R-SORT", BLACK), ("V1", GREEN), ("G-BLAA", BLUE)])
def test_declared_material_colour_is_on_the_geometry(model, tag, rgb):
    f, _ = model
    assert _geometry_style(_ent(f, tag))[0] == pytest.approx(rgb)
    assert list(_style_colour(_ent(f, tag))) == pytest.approx(rgb)  # and in the drawings


def test_declared_transparency_follows_the_colour(model):
    assert _geometry_style(_ent(model[0], "G-BLAA"))[1] == pytest.approx(0.25)


def test_defaults_without_declared_colour_are_unchanged(model):
    f, _ = model
    inst = list(CLASS_COLOUR["installation"][0])
    assert _geometry_style(_ent(f, "SKAB-UDEN"))[0] == pytest.approx(inst)
    assert _geometry_style(_ent(f, "SKAB-STAAL"))[0] == pytest.approx(inst)  # keyword colours do not beat the class colour
    assert _geometry_style(_ent(f, "R-CV"))[0] == pytest.approx([0.85, 0.15, 0.15])  # nor the system colour
    brick = [0.70, 0.36, 0.26]
    assert _geometry_style(_ent(f, "V2"))[0] == pytest.approx(brick)
    assert _geometry_style(_ent(f, "G-TEGL"))[0] == pytest.approx(brick)


def test_status_colour_still_covers_the_element_in_drawings(model):
    import matplotlib.colors as mc
    shapes = {s.tag: s for s in fetch_shapes(model[0])}
    assert shapes["V3"].status == "NEW"
    assert list(_colour(shapes["V3"])) == pytest.approx(mc.to_rgb(STATUS_COLOUR["NEW"]))
    assert list(_colour(shapes["V1"])) == pytest.approx(GREEN)


def test_glb_carries_the_declared_colours(model, tmp_path):
    f, ifc = model
    export_glb(ifc, tmp_path / "m.glb")
    data = (tmp_path / "m.glb").read_bytes()
    doc = json.loads(data[20:20 + struct.unpack_from("<I", data, 12)[0]])
    tags = {f"product-{uuid.UUID(ifcopenshell.guid.expand(e.GlobalId))}-body": e.Tag for e in f.by_type("IfcElement")}
    by_tag = {tags[n["name"]]: doc["materials"][doc["meshes"][n["mesh"]]["primitives"][0]["material"]]
              for n in doc["nodes"] if "mesh" in n}
    for tag, rgb in (("SKAB-ROED", RED), ("R-SORT.1", BLACK), ("V1", GREEN), ("G-BLAA", BLUE)):
        assert by_tag[tag]["pbrMetallicRoughness"]["baseColorFactor"][:3] == pytest.approx([_linear(c) for c in rgb], abs=1e-3), tag
    assert "emissiveFactor" not in by_tag["R-SORT.1"]  # a material colour is not a glowing system colour
    assert "emissiveFactor" in by_tag["R-CV.1"]


@pytest.mark.parametrize("bad, message", [
    ("rød lak: {farve: [200, 30, 25]}", "materialer.rød lak.farve skal være [r, g, b] med værdier 0–1"),
    ("rød lak: {farve: [0.5, 0.5]}", "materialer.rød lak.farve skal være [r, g, b] med værdier 0–1"),
    ("rød lak: {farve: [0.5, 0.5, 0.5], gennemsigtighed: 2}", "materialer.rød lak.gennemsigtighed skal være et tal 0–1"),
    ("rød lak: {farve: [0.5, 0.5, 0.5], colour: red}", "materialer.rød lak: ukendt felt 'colour'"),
])
def test_invalid_material_is_rejected(tmp_path, bad, message):
    with pytest.raises(SpecError) as e:
        _load(tmp_path, SPEC.replace(f"rød lak: {{farve: {RED}}}", bad))
    assert message in str(e.value)
