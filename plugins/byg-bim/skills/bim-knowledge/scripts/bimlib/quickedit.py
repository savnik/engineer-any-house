"""Fast path for small edits: `bim.py apply <proposal>` = rebase → build → check → merge → rebuild the main model.

Meant for small, unambiguous changes the user asks for directly (often from the viewer, `bim.py serve`), where the
deterministic check is the gate and the user sees the result at once. The gate: the proposal must build without
errors, and `check` must not give any error that the main model does not already have. Edits that bring in other
trades' content, or that are a basis for decisions, still go through bim-modeller and review (skill drawing-import).
"""
import pathlib
import time

from .merge import _main_of, _read, merge, rebase
from .spec import SpecError, load


def default_ifc(spec_path: pathlib.Path) -> pathlib.Path:
    """The IFC path `bim.py build` uses when --out is not given."""
    sp = pathlib.Path(spec_path).resolve()
    return (sp.parent / "out" / (sp.parent.name if sp.stem == "model" else sp.stem)).with_suffix(".ifc")


def build_quiet(spec_path: pathlib.Path, out: pathlib.Path = None):
    """Build a spec → (ifc path, build errors). Raises SpecError on an invalid spec."""
    from .build import build
    spec = load(spec_path)
    out = out or default_ifc(spec_path)
    _, b, _ = build(spec, out)
    return out, list(b.errors)


def _errors(ifc: pathlib.Path) -> list:
    from .check import run
    _, r = run(ifc)
    return [f"[{k}] {t}" for level, k, t in r.items if level == "FEJL"]


def apply(proposal, note=None) -> int:
    ppath = pathlib.Path(proposal).resolve()
    main = _main_of(ppath)
    if main is None:
        return 1
    t0 = time.time()
    if str(_read(ppath).get("basis_sha256") or "") and rebase(ppath) != 0:
        return 1
    try:
        ifc, build_errors = build_quiet(ppath)
    except SpecError as e:
        print(f"SPEC-FEJL ({len(e.errors)}) – intet flettet:")
        for x in e.errors[:40]:
            print("  - " + x)
        return 1
    if build_errors:
        print(f"BYGGEFEJL ({len(build_errors)}) – intet flettet:")
        for x in build_errors[:25]:
            print("  - " + x)
        return 1
    new_errors = _errors(ifc)
    if new_errors:
        main_ifc, _ = build_quiet(main)
        known = set(_errors(main_ifc))
        new_errors = [x for x in new_errors if x not in known]
    if new_errors:
        print(f"TJEK: forslaget giver {len(new_errors)} nye fejl i forhold til hovedmodellen – intet flettet:")
        for x in new_errors[:25]:
            print("  - " + x)
        print(f"  Ret forslaget ({ppath.name}) og kør apply igen.")
        return 1
    if merge(ppath, note=note or "hurtig rettelse (bim.py apply)", hint=False) != 0:
        return 1
    main_ifc, errors = build_quiet(main)
    print(f"ANVENDT {ppath.name} på {time.time() - t0:.1f} s → {main_ifc}" + (f" ({len(errors)} byggefejl)" if errors else ""))
    return 0
