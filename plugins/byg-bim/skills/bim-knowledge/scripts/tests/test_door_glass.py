"""Glass pane in a door (`glas` on door types and on single doors): validation, IFC geometry, style and drawing."""
import copy
import pathlib
import sys

import numpy as np
import pytest
import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import ifcopenshell.util.element as ue  # noqa: E402
import ifcopenshell.util.placement as up  # noqa: E402
from bimlib.build import build  # noqa: E402
from bimlib.draw import raster  # noqa: E402
from bimlib.geometry import fetch_shapes  # noqa: E402
from bimlib.spec import SpecError, load  # noqa: E402

EXAMPLE = pathlib.Path(__file__).resolve().parents[2] / "assets" / "example" / "model.yaml"
GLASS = {"bredde": 600, "hoejde": 1500, "underkant": 300}   # in D2, the front door S-D0 (925 × 2100)


def _load(tmp_path, change=None, name="model"):
    d = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    if change:
        change(d)
    s = tmp_path / f"{name}.yaml"
    s.write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return load(s)


def _build(tmp_path, change=None, name="model"):
    f, _, _ = build(_load(tmp_path, change, name), tmp_path / "out" / f"{name}.ifc")
    return f


def _door(f, tag):
    return next(d for d in f.by_type("IfcDoor") if d.Tag == tag)


def _items(door):
    return list(door.Representation.Representations[0].Items)


def _opening(d, oid):
    return next(a for a in d["aabninger"] if a["id"] == oid)


def _errors(tmp_path, change):
    with pytest.raises(SpecError) as e:
        _load(tmp_path, change)
    return "\n".join(e.value.errors)


def _transparency(item):
    return item.StyledByItem[0].Styles[0].Styles[0].Transparency


def test_door_without_glass_is_unchanged(tmp_path):
    f = _build(tmp_path)  # keep the file alive while its entities are in use
    door = _door(f, "S-D0")
    items = _items(door)
    assert [i.is_a() for i in items] == ["IfcExtrudedAreaSolid"] * 2
    assert not any(i.SweptArea.is_a("IfcArbitraryProfileDefWithVoids") for i in items)
    assert "GlazingAreaFraction" not in ue.get_psets(door)["Pset_DoorCommon"]


def test_type_glass_gives_a_leaf_with_a_hole_and_a_transparent_pane(tmp_path):
    plain = _build(tmp_path, name="plain")
    f = _build(tmp_path, lambda d: d["typer"]["D2"].update(glas=dict(GLASS)), name="glass")
    assert len(f.by_type("IfcDoor")) == len(plain.by_type("IfcDoor"))
    assert len(f.by_type("IfcPlate")) == len(plain.by_type("IfcPlate"))  # the pane is part of the door, not an element
    door, before = _door(f, "S-D0"), _door(plain, "S-D0")
    assert (door.OverallWidth, door.OverallHeight) == (before.OverallWidth, before.OverallHeight) == (925, 2100)
    assert door.OperationType == before.OperationType and door.GlobalId == before.GlobalId
    assert np.allclose(up.get_local_placement(door.ObjectPlacement), up.get_local_placement(before.ObjectPlacement))
    assert door.FillsVoids and len(door.Representation.Representations) == 1

    casing, pane, leaf = _items(door)
    assert leaf.SweptArea.is_a("IfcArbitraryProfileDefWithVoids") and len(leaf.SweptArea.InnerCurves) == 1
    hole = np.array(_curve_points(leaf.SweptArea.InnerCurves[0]))
    assert np.allclose(hole.min(axis=0), [(925 - 600) / 2, 300]) and np.allclose(hole.max(axis=0), [(925 + 600) / 2, 1800])
    assert not pane.SweptArea.is_a("IfcArbitraryProfileDefWithVoids")
    assert _transparency(pane) > 0 and _transparency(leaf) == 0 and _transparency(casing) == 0
    window = next(w for w in f.by_type("IfcWindow") if w.FillsVoids)
    assert pane.StyledByItem[0].Styles[0] == _items(window)[0].StyledByItem[0].Styles[0]  # same glass style as windows
    assert ue.get_psets(door)["Pset_DoorCommon"]["GlazingAreaFraction"] == pytest.approx(600 * 1500 / (925 * 2100), abs=1e-4)
    # the other door type is untouched
    assert len(_items(_door(f, "S-D1"))) == 2


def _curve_points(curve):
    if curve.is_a("IfcIndexedPolyCurve"):
        return [tuple(p) for p in curve.Points.CoordList]
    return [tuple(p.Coordinates) for p in curve.Points]


def test_pane_can_be_seen_through_in_the_geometry(tmp_path):
    f = _build(tmp_path, lambda d: d["typer"]["D2"].update(glas=dict(GLASS)))
    shapes = {s.tag: s for s in fetch_shapes(f, include_spaces=False)}
    door, plain = shapes["S-D0"], shapes["S-D1"]
    assert plain.face_rgb is None and door.face_rgb is not None and len(door.face_rgb) == len(door.f)
    glass = np.array(_window_rgb(f))
    is_glass = np.all(np.isclose(door.face_rgb, glass, atol=1e-3), axis=1)
    assert is_glass.any() and not is_glass.all()
    # the glass triangles span exactly the pane: 600 wide, 1500 high, 300 above the door's bottom edge
    v = door.v[door.f[is_glass]].reshape(-1, 3)
    assert v[:, 2].max() - v[:, 2].min() == pytest.approx(1500, abs=0.5)
    assert v[:, 2].min() - door.zmin == pytest.approx(300, abs=0.5)
    assert max(np.ptp(v[:, 0]), np.ptp(v[:, 1])) == pytest.approx(600, abs=0.5)
    # the wooden leaf does not cover the pane: no opaque triangle of the door has its centre inside the glass field
    c = door.v[door.f[~is_glass]].mean(axis=1)
    lo, hi = v.min(axis=0), v.max(axis=0)
    along = int(np.argmax(hi[:2] - lo[:2]))
    inside = (c[:, along] > lo[along] + 1) & (c[:, along] < hi[along] - 1) & (c[:, 2] > lo[2] + 1) & (c[:, 2] < hi[2] - 1)
    assert not inside.any()


def _window_rgb(f):
    window = next(w for w in f.by_type("IfcWindow") if w.FillsVoids)
    c = _items(window)[0].StyledByItem[0].Styles[0].Styles[0].SurfaceColour
    return c.Red, c.Green, c.Blue


def test_elevation_shows_the_pane(tmp_path):
    def centre_colour(f):
        shapes = [s for s in fetch_shapes(f, include_spaces=False) if s.tag == "S-D0"]
        door = shapes[0]
        n = up.get_local_placement(door.ent.ObjectPlacement)[:3, 1]  # the door's local y: through the wall
        for sign in (1, -1):
            d = sign * n / np.linalg.norm(n)
            u, w = np.cross(d, [0, 0, 1.0]), np.array([0, 0, 1.0])
            x, z = door.v @ u, door.v @ w
            img = raster(shapes, (u, w, d), (x.min(), z.min(), x.max(), z.max()), 0.1)
            row = int(round((1 - (300 + 750) / 2100) * (img.shape[0] - 1)))
            yield img[row, img.shape[1] // 2]

    plain = list(centre_colour(_build(tmp_path, name="plain")))
    glass = list(centre_colour(_build(tmp_path, lambda d: d["typer"]["D2"].update(glas=dict(GLASS)), name="glass")))
    for p, g in zip(plain, glass):  # seen from both sides
        assert p[0] > p[2]              # wood: more red than blue
        assert g[2] > g[0]              # glass: more blue than red


def test_override_on_a_single_door(tmp_path):
    def change(d):
        d["typer"]["D1"]["glas"] = {"bredde": 500, "hoejde": 1000}   # centred in the height
        _opening(d, "S-D1")["glas"] = False                           # this door: solid leaf
        _opening(d, "S-D2")["glas"] = {"bredde": 300, "hoejde": 400, "underkant": 1200}
        _opening(d, "S-D0")["glas"] = dict(GLASS)                     # a pane without one on the type
    f = _build(tmp_path, change)
    assert len(_items(_door(f, "S-D1"))) == 2
    assert "GlazingAreaFraction" not in ue.get_psets(_door(f, "S-D1"))["Pset_DoorCommon"]
    for tag, (x0, z0, x1, z1) in {"K-D1": (162.5, 520, 662.5, 1520), "S-D2": (262.5, 1200, 562.5, 1600),
                                  "S-D0": (162.5, 300, 762.5, 1800)}.items():
        leaf = _items(_door(f, tag))[-1]
        hole = np.array(_curve_points(leaf.SweptArea.InnerCurves[0]))
        assert np.allclose(hole.min(axis=0), [x0, z0]) and np.allclose(hole.max(axis=0), [x1, z1]), tag


def test_type_glass_follows_the_doors_own_size(tmp_path):
    def change(d):
        d["typer"]["D1"]["glas"] = {"bredde": 500, "hoejde": 1000}
        _opening(d, "S-D1").update(bredde=1000, hoejde=2200)
    f = _build(tmp_path, change)
    leaf = _items(_door(f, "S-D1"))[-1]
    hole = np.array(_curve_points(leaf.SweptArea.InnerCurves[0]))
    assert np.allclose(hole.min(axis=0), [250, 600]) and np.allclose(hole.max(axis=0), [750, 1600])


@pytest.mark.parametrize("glas, expected", [
    ({"bredde": 800, "hoejde": 1500, "underkant": 300}, "typer.D2.glas.bredde 800: ruden skal ligge inden for dørbladet"),
    ({"bredde": 600, "hoejde": 1500, "underkant": 550}, "typer.D2.glas: rudens overkant 2050"),
    ({"bredde": 600, "hoejde": 1500, "underkant": 5}, "typer.D2.glas.underkant 5: mindst 20 ramme under ruden"),
    ({"bredde": 600, "hoejde": 2000}, "typer.D2.glas.hoejde 2000: ruden skal ligge inden for dørbladet"),
    ({"bredde": 600}, "typer.D2.glas.hoejde mangler"),
    ({"bredde": 600, "hoejde": -5}, "typer.D2.glas.hoejde: skal være > 0"),
    ({"bredde": 600, "hoejde": 1500, "top": 100}, "typer.D2.glas: ukendt felt 'top'"),
    ("stor", "typer.D2.glas: skal være {bredde, hoejde, underkant}"),
])
def test_validation_of_the_pane(tmp_path, glas, expected):
    assert expected in _errors(tmp_path, lambda d: d["typer"]["D2"].update(glas=copy.deepcopy(glas)))


def test_pane_must_fit_the_single_door_too(tmp_path):
    def change(d):
        d["typer"]["D2"]["glas"] = dict(GLASS)                 # fits the type (925 wide) …
        _opening(d, "S-D0")["bredde"] = 700                    # … but not this narrower door
    assert "aabninger.S-D0: glas fra typen D2 med dørens egne mål.bredde 600" in _errors(tmp_path, change)
    assert "aabninger.S-D0.glas.bredde 900" in _errors(
        tmp_path, lambda d: _opening(d, "S-D0").update(glas={"bredde": 900, "hoejde": 1000}))


def test_a_bad_pane_on_the_type_is_reported_once(tmp_path):
    msg = _errors(tmp_path, lambda d: d["typer"]["D1"].update(glas={"bredde": 800, "hoejde": 1000}))
    assert msg.count("ruden skal ligge inden for dørbladet") == 1 and "typer.D1.glas.bredde" in msg


def test_glass_is_for_doors_only(tmp_path):
    assert "typer.V1.glas: kun for dørtyper" in _errors(tmp_path, lambda d: d["typer"]["V1"].update(glas=dict(GLASS)))
    assert "aabninger.S-V1.glas: kun for døre" in _errors(tmp_path, lambda d: _opening(d, "S-V1").update(glas=dict(GLASS)))


@pytest.mark.parametrize("field, value", [("felter", 2), ("ramme", 100)])
def test_window_fields_on_a_door_type_are_an_error(tmp_path, field, value):
    assert f"typer.D1.{field}: bruges ikke på dørtyper" in _errors(tmp_path, lambda d: d["typer"]["D1"].update({field: value}))
    _load(tmp_path, lambda d: d["typer"]["V2"].update({field: value}))  # still fine on a window type
