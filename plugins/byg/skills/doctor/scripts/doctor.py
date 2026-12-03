#!/usr/bin/env python3
"""Read-only readiness check for the byg plugins: Python, installed plugins, hooks, review state, tool
environments and the case folder.

Usage:  python3 doctor.py [--case-dir <byg-cases>]

Prints one table with a status per check and a conclusion. Changes nothing: it installs nothing, creates no
folders and runs no hook. Exit code 1 when a required check is blocked.
Standard library only and Python 3.9-compatible: it runs with the system python3, also when that is the problem.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
PLUGIN_ROOT = HERE.parents[2]             # …/byg
REQUIRED_PLUGINS = ("byg", "byg-review")  # the project manager and the review hooks
MIN_TOOL_PYTHON = (3, 11)                 # shared/environment.py: MIN_PYTHON for the tool environments
OK, WARN, BLOCKED, UNCHECKED = "klar", "advarsel", "blokeret", "ikke kontrolleret"
# (plugin, venv folder name, env var that overrides the venv path, lock file, tool script) – as in bim.py and fem.py
ENVIRONMENTS = [
    ("byg-bim", "byg-bim", "BYG_BIM_VENV", "skills/bim-knowledge/scripts/requirements.txt",
     "skills/bim-knowledge/scripts/bim.py"),
    ("byg-structural", "byg-structural", "BYG_STATIK_VENV", "skills/structural-knowledge/scripts/requirements-fem.txt",
     "skills/structural-knowledge/scripts/fem.py"),
]
CLOSED = {"godkendt", "vurderet_ekstern", "rca_udfoert", "ikke_udtaget", "udeladt"}
HOOK_SCRIPT_RE = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/([^\s\"']+\.py)")
LOCK_RE = re.compile(r"^([A-Za-z0-9._-]+)==([^\s;\\]+)\s*(;.*)?$")


def read_json(path: pathlib.Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def plugins_dir() -> pathlib.Path:
    return pathlib.Path.home() / ".claude" / "plugins"


def installed() -> dict | None:
    """{plugin name: {"version", "path", "marketplace"}} for the byg plugins, or None if the list cannot be read."""
    data = read_json(plugins_dir() / "installed_plugins.json")
    if not isinstance(data, dict) or not isinstance(data.get("plugins"), dict):
        return None
    found = {}
    for key, entries in data["plugins"].items():
        name, _, marketplace = key.partition("@")
        if not name.startswith("byg") or not isinstance(entries, list) or not entries:
            continue
        e = entries[0]
        found[name] = {"version": str(e.get("version") or "?"), "path": pathlib.Path(str(e.get("installPath") or "")),
                       "marketplace": marketplace}
    return found


def marketplace_plugin(marketplace: str, name: str) -> tuple:
    """(version, source folder or None) of the plugin in the local copy of the marketplace – what an update installs."""
    known = read_json(plugins_dir() / "known_marketplaces.json") or {}
    location = (known.get(marketplace) or {}).get("installLocation") if isinstance(known, dict) else None
    root = pathlib.Path(location) if location else plugins_dir() / "marketplaces" / marketplace
    manifest = read_json(root / ".claude-plugin" / "marketplace.json") or {}
    for entry in manifest.get("plugins") or []:
        if entry.get("name") != name:
            continue
        source = entry.get("source")
        if isinstance(source, str) and (root / source).is_dir():
            own = read_json(root / source / ".claude-plugin" / "plugin.json") or {}
            return (str(own["version"]) if own.get("version") else None), root / source
        return (str(entry["version"]) if entry.get("version") else None), None
    return None, None


def differing_files(source: pathlib.Path, installed_path: pathlib.Path) -> int:
    """Files in the marketplace's plugin folder that are missing or different in the installed copy."""
    count = 0
    for f in source.rglob("*"):
        if not f.is_file() or "__pycache__" in f.parts or "results" in f.parts or f.name == ".DS_Store":
            continue
        other = installed_path / f.relative_to(source)
        try:
            count += not other.is_file() or other.read_bytes() != f.read_bytes()
        except OSError:
            count += 1
    return count


def plugin_root(name: str, inst: dict | None) -> pathlib.Path | None:
    """The plugin's folder: next to this plugin (repo checkout, --plugin-dir), otherwise the installed path."""
    sibling = PLUGIN_ROOT.parent / name
    if (sibling / ".claude-plugin" / "plugin.json").is_file():
        return sibling
    path = (inst or {}).get(name, {}).get("path")
    if path and (path / ".claude-plugin" / "plugin.json").is_file():
        return path
    # The combined Cowork package (scripts/package.py) holds every plugin in this one folder
    return PLUGIN_ROOT if (PLUGIN_ROOT / "hooks" / "trade-registry.json").is_file() else None


def check_python() -> tuple:
    version = ".".join(map(str, sys.version_info[:3]))
    uv = shutil.which("uv")
    if sys.version_info >= MIN_TOOL_PYTHON:
        return OK, f"python3 {version}" + (" · uv fundet" if uv else "")
    if uv:
        return OK, f"python3 {version} (hooks) · uv henter selv en nyere Python til BIM- og FEM-miljøet"
    need = ".".join(map(str, MIN_TOOL_PYTHON))
    return WARN, (f"python3 {version}: hooks og overslag virker, men BIM- og FEM-miljøet kræver Python {need} "
                  "eller uv. Installér en af dem før `setup`")


def check_plugins(inst: dict | None) -> tuple:
    own = (read_json(PLUGIN_ROOT / ".claude-plugin" / "plugin.json") or {}).get("version", "?")
    if inst is None:
        return UNCHECKED, (f"kører byg {own} fra {PLUGIN_ROOT}; listen over installerede plugins "
                           f"({plugins_dir() / 'installed_plugins.json'}) kunne ikke læses")
    missing = [n for n in REQUIRED_PLUGINS if n not in inst and plugin_root(n, inst) is None]
    if missing:
        return BLOCKED, f"mangler: {', '.join(missing)}. Installér `byg-team` (trækker alle med) og genstart sessionen"
    gone = [n for n, e in sorted(inst.items()) if not e["path"].is_dir()]
    if gone:
        return BLOCKED, f"installeret, men mappen findes ikke: {', '.join(gone)}. Geninstallér pluginet"
    stale, changed = [], []
    for name, e in sorted(inst.items()):
        latest, source = marketplace_plugin(e["marketplace"], name)
        if latest and latest != e["version"]:
            stale.append(f"{name} {e['version']} → {latest}")
        elif source and source.resolve() != e["path"].resolve():
            n = differing_files(source, e["path"])
            if n:
                changed.append(f"{name} ({n} filer)")
    if stale:
        return WARN, ("ældre end marketplacet: " + ", ".join(stale) + ". Opdatér i `/plugin`, og kør derefter "
                      "`/reload-plugins` eller start en ny session")
    if changed:
        return WARN, ("samme version som marketplacet, men indholdet afviger: " + ", ".join(changed) + ". Ændringer uden "
                      "versionsløft installeres ikke af en opdatering: udgiv en version (`scripts/release.py`), eller "
                      "geninstallér pluginet")
    return OK, f"{len(inst)} byg-plugins installeret (byg {inst.get('byg', {}).get('version', own)})"


def check_hooks(name: str, root: pathlib.Path | None, required: bool) -> tuple | None:
    if root is None:
        return (BLOCKED, f"{name} er ikke fundet, så dens hooks kører ikke") if required else None
    hooks = read_json(root / "hooks" / "hooks.json")
    if not isinstance(hooks, dict) or not hooks.get("hooks"):
        return BLOCKED if required else WARN, f"{root / 'hooks' / 'hooks.json'} mangler eller er ikke gyldig JSON"
    scripts = sorted(set(HOOK_SCRIPT_RE.findall(json.dumps(hooks))))
    problems = []
    for rel in scripts:
        path = root / rel
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")   # in memory: writes no .pyc
        except FileNotFoundError:
            problems.append(f"{rel} mangler")
        except SyntaxError as err:
            problems.append(f"{rel} kan ikke køre med denne python3 (linje {err.lineno}: {err.msg})")
    registry = root / "hooks" / "trade-registry.json"
    if registry.exists() and read_json(registry) is None:
        problems.append("trade-registry.json er ikke gyldig JSON")
    if problems:
        return BLOCKED if required else WARN, "; ".join(problems)
    events = ", ".join(sorted(hooks["hooks"]))
    return OK, f"{len(scripts)} hook-scripts kan indlæses ({events})"


def check_state() -> tuple:
    """Same lookup as review_gate.py data_dir(), but without creating anything."""
    root = os.environ.get("CLAUDE_PLUGIN_DATA")
    candidates = [pathlib.Path(root) / "review" / "state.json"] if root else sorted(
        (plugins_dir() / "data").glob("*/review/state.json"), key=lambda f: f.stat().st_mtime, reverse=True)
    candidates.append(pathlib.Path.home() / ".claude" / "byg-review-data" / "review" / "state.json")
    state = next((c for c in candidates if c.exists()), None)
    if state is None:
        return OK, "ingen kontroltilstand endnu (oprettes ved det første fagkald)"
    data = read_json(state)
    if not isinstance(data, dict) or not isinstance(data.get("leverancer"), dict):
        return BLOCKED, (f"{state} kan ikke læses som tilstand. Hooken ville starte forfra uden leverancernes "
                         "status: gem en kopi af filen, før du fortsætter")
    if not os.access(state, os.W_OK) or not os.access(state.parent, os.W_OK):
        return BLOCKED, f"{state} er skrivebeskyttet, så hooken kan ikke registrere leverancer og domme"
    open_count = sum(1 for e in data["leverancer"].values() if isinstance(e, dict) and e.get("status") not in CLOSED)
    return OK, f"{len(data['leverancer'])} leverancer, heraf {open_count} åbne ({state})"


def lock_versions(lock: pathlib.Path) -> dict:
    """{normalised package name: {"versions": set, "always": bool}}; "always" = at least one line without a marker."""
    packages = {}
    for line in lock.read_text(encoding="utf-8").splitlines():
        m = LOCK_RE.match(line.strip())
        if m:
            p = packages.setdefault(re.sub(r"[-_.]+", "-", m.group(1)).lower(), {"versions": set(), "always": False})
            p["versions"].add(m.group(2))
            p["always"] = p["always"] or not m.group(3)
    return packages


def check_environment(plugin: str, folder: str, envvar: str, lock_rel: str, tool_rel: str, root: pathlib.Path) -> tuple:
    venv = pathlib.Path(os.environ.get(envvar) or pathlib.Path.home() / ".local" / "share" / folder / "venv")
    python, lock, setup = venv / "bin" / "python", root / lock_rel, f"`python3 {root / tool_rel} setup`"
    if not python.exists():
        return WARN, f"miljøet mangler ({venv}). Kør {setup}, før værktøjet bruges"
    if not lock.is_file():
        return WARN, f"låsefilen {lock} mangler, så miljøet kan ikke sammenlignes"
    code = ("import json, re\nfrom importlib.metadata import distributions\n"
            "print(json.dumps({re.sub(r'[-_.]+', '-', d.metadata['Name']).lower(): d.version "
            "for d in distributions() if d.metadata['Name']}))")
    try:
        out = subprocess.run([str(python), "-c", code], capture_output=True, text=True, timeout=60)
        have = json.loads(out.stdout)
    except Exception as err:
        return WARN, f"miljøets Python svarer ikke ({type(err).__name__}). Kør {setup}"
    wanted = lock_versions(lock)
    wrong = sorted(f"{n} {have[n]} (lås: {'/'.join(sorted(p['versions']))})" for n, p in wanted.items()
                   if n in have and have[n] not in p["versions"])
    missing = sorted(n for n, p in wanted.items() if n not in have and p["always"])
    if wrong or missing:
        parts = ([f"{len(wrong)} afviger: {', '.join(wrong[:3])}" + (" …" if len(wrong) > 3 else "")] if wrong else []) + \
                ([f"{len(missing)} mangler: {', '.join(missing[:3])}" + (" …" if len(missing) > 3 else "")] if missing else [])
        return WARN, f"miljøet følger ikke låsen ({'; '.join(parts)}). Kør {setup}"
    return OK, f"{len(wanted)} pakker som i låsen ({venv})"


def check_cases(case_dir: str | None) -> tuple:
    cwd = pathlib.Path.cwd()
    candidates = [pathlib.Path(case_dir).expanduser()] if case_dir else [
        c for c in (cwd, cwd / "byg-cases", cwd.parent) if c.name == "byg-cases"]
    root = next((c for c in candidates if c.is_dir()), None)
    if root is None:
        where = case_dir or f"{cwd} (hverken den, en undermappe eller mappen over hedder byg-cases)"
        return UNCHECKED, f"ingen sagsmappe fundet i {where}. Den oprettes af `/byg:new-project`"
    cases = [c for c in root.iterdir() if c.is_dir() and (c / "status.md").is_file()]
    if not (root / ".git").exists():
        return WARN, (f"{root} har {len(cases)} sager, men er ikke et git-repo: hooken kan ikke committe "
                      "afleveringer og domme, så ændringer mellem forsøg kan ikke vises")
    if not os.access(root, os.W_OK):
        return BLOCKED, f"{root} er skrivebeskyttet"
    return OK, f"{root}: {len(cases)} sager, revisionsstyret med git"


def main() -> int:
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        print(__doc__)
        return 0
    case_dir = args[args.index("--case-dir") + 1] if "--case-dir" in args and args.index("--case-dir") + 1 < len(args) else None
    inst = installed()
    rows = [("Python", True, *check_python()), ("Plugins", True, *check_plugins(inst))]
    for name, required in (("byg-review", True), ("byg-bim", False)):
        result = check_hooks(name, plugin_root(name, inst), required)
        if result:
            rows.append((f"Hooks ({name})", required, *result))
    rows.append(("Kontroltilstand", True, *check_state()))
    for plugin, folder, envvar, lock_rel, tool_rel in ENVIRONMENTS:
        root = plugin_root(plugin, inst)
        if root:
            rows.append((f"Miljø ({plugin})", False, *check_environment(plugin, folder, envvar, lock_rel, tool_rel, root)))
    rows.append(("Sagsmappe", False, *check_cases(case_dir)))

    print("| Kontrol | Status | Belæg eller næste skridt |\n|---|---|---|")
    for name, _, status, evidence in rows:
        print(f"| {name} | {status} | {evidence} |")
    blocked = [n for n, _, s, _ in rows if s == BLOCKED]
    unverified = [n for n, required, s, _ in rows if required and s == UNCHECKED]
    skipped = [n for n, required, s, _ in rows if not required and s == UNCHECKED]
    warnings = [n for n, _, s, _ in rows if s == WARN]
    if blocked:
        print(f"\nIKKE KLAR – blokeret: {', '.join(blocked)}.")
    elif unverified:
        print(f"\nIKKE BEKRÆFTET – kunne ikke kontrolleres: {', '.join(unverified)}.")
    else:
        tail = f" Ikke kontrolleret: {', '.join(skipped)}." if skipped else ""
        print((f"\nKLAR MED ADVARSLER – {', '.join(warnings)}." if warnings else "\nKLAR.") + tail)
    return 1 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
