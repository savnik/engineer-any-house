#!/usr/bin/env python3
"""Tests /byg:doctor (plugins/byg/skills/doctor/scripts/doctor.py) against a temporary home folder.

Run:  python3 tests/test_doctor.py
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCTOR = ROOT / "plugins" / "byg" / "skills" / "doctor" / "scripts" / "doctor.py"
ERRORS = []


def run(home: pathlib.Path, *args: str) -> tuple:
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PLUGIN_DATA", "BYG_BIM_VENV", "BYG_STATIK_VENV")}
    env["HOME"] = str(home)
    r = subprocess.run([sys.executable, str(DOCTOR), *args], capture_output=True, text=True, env=env, cwd=str(home), timeout=120)
    return r.returncode, r.stdout + r.stderr


def row(out: str, name: str) -> str:
    return next((line for line in out.splitlines() if line.startswith(f"| {name} |")), "")


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("OK   " if ok else "FEJL ") + name + ("" if ok else f"  → {detail}"))
    if not ok:
        ERRORS.append(name)


def snapshot(folder: pathlib.Path) -> dict:
    return {str(f.relative_to(folder)): (f.stat().st_mtime_ns, f.stat().st_size) for f in sorted(folder.rglob("*"))}


def write_plugin(folder: pathlib.Path, name: str, version: str, extra: str = "x") -> None:
    (folder / ".claude-plugin").mkdir(parents=True, exist_ok=True)
    (folder / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": name, "version": version}), encoding="utf-8")
    (folder / "file.md").write_text(extra, encoding="utf-8")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="doctor-") as tmp:
        home = pathlib.Path(tmp).resolve() / "home"
        plugins = home / ".claude" / "plugins"
        plugins.mkdir(parents=True)

        code, out = run(home)
        check("uden plugin-liste: Plugins er ikke kontrolleret", "ikke kontrolleret" in row(out, "Plugins"), out)
        check("uden plugin-liste: konklusionen er IKKE BEKRÆFTET og exit 0", "IKKE BEKRÆFTET" in out and code == 0, out)
        check("hooks i byg-review kan indlæses", "| klar |" in row(out, "Hooks (byg-review)"), out)
        check("uden tilstand: klar (oprettes ved første fagkald)", "ingen kontroltilstand endnu" in row(out, "Kontroltilstand"), out)
        check("uden miljø: advarsel med setup-kommando",
              "advarsel" in row(out, "Miljø (byg-bim)") and "bim.py setup" in row(out, "Miljø (byg-bim)"), out)
        check("uden sagsmappe: ikke kontrolleret", "ikke kontrolleret" in row(out, "Sagsmappe"), out)

        # Installed plugins that match the marketplace
        market = home / "market"
        (market / ".claude-plugin").mkdir(parents=True)
        installed = {}
        entries = []
        for name in ("byg", "byg-review"):
            write_plugin(plugins / "cache" / "m" / name / "1.0.0", name, "1.0.0")
            write_plugin(market / "plugins" / name, name, "1.0.0")
            installed[f"{name}@m"] = [{"version": "1.0.0", "installPath": str(plugins / "cache" / "m" / name / "1.0.0")}]
            entries.append({"name": name, "source": f"./plugins/{name}"})
        installed["other@m"] = [{"version": "9", "installPath": "/nowhere"}]
        (market / ".claude-plugin" / "marketplace.json").write_text(json.dumps({"name": "m", "plugins": entries}), encoding="utf-8")
        (plugins / "known_marketplaces.json").write_text(json.dumps({"m": {"installLocation": str(market)}}), encoding="utf-8")
        (plugins / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": installed}), encoding="utf-8")

        before = snapshot(home)
        code, out = run(home)
        check("installeret som marketplacet: Plugins er klar", "| klar | 2 byg-plugins" in row(out, "Plugins"), out)
        check("advarsler alene blokerer ikke: KLAR MED ADVARSLER, exit 0", "KLAR MED ADVARSLER" in out and code == 0, out)
        check("konklusionen nævner det, der ikke er kontrolleret", "Ikke kontrolleret: Sagsmappe" in out, out)
        check("tjekket ændrer intet i hjemmemappen", snapshot(home) == before)

        (market / "plugins" / "byg" / "file.md").write_text("changed", encoding="utf-8")
        _, out = run(home)
        check("samme version, andet indhold: advarsel", "indholdet afviger: byg (1 filer)" in row(out, "Plugins"), out)
        write_plugin(market / "plugins" / "byg-review", "byg-review", "1.1.0")
        _, out = run(home)
        check("ældre end marketplacet: advarsel med versionerne", "byg-review 1.0.0 → 1.1.0" in row(out, "Plugins"), out)

        (plugins / "cache" / "m" / "byg" / "1.0.0" / "file.md").unlink()
        (plugins / "cache" / "m" / "byg" / "1.0.0" / ".claude-plugin" / "plugin.json").unlink()
        (plugins / "cache" / "m" / "byg" / "1.0.0" / ".claude-plugin").rmdir()
        (plugins / "cache" / "m" / "byg" / "1.0.0").rmdir()
        code, out = run(home)
        check("installeret mappe mangler: blokeret, IKKE KLAR, exit 1",
              "blokeret" in row(out, "Plugins") and "IKKE KLAR" in out and code == 1, out)
        write_plugin(plugins / "cache" / "m" / "byg" / "1.0.0", "byg", "1.0.0")

        # Review state
        state = plugins / "data" / "byg-review-m" / "review" / "state.json"
        state.parent.mkdir(parents=True)
        state.write_text(json.dumps({"version": 1, "leverancer": {
            "sag/plumbing/01": {"status": "godkendt"}, "sag/plumbing/02": {"status": "afventer_kontrol"}}}), encoding="utf-8")
        _, out = run(home)
        check("tilstand: tæller leverancer og åbne", "2 leverancer, heraf 1 åbne" in row(out, "Kontroltilstand"), out)
        state.write_text("{ikke json", encoding="utf-8")
        code, out = run(home)
        check("ødelagt tilstand: blokeret og exit 1", "blokeret" in row(out, "Kontroltilstand") and code == 1, out)
        state.unlink()

        # Tool environment compared with the lock file
        venv = home / ".local" / "share" / "byg-bim" / "venv"
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True)
        _, out = run(home)
        check("tomt miljø: advarsel om pakker, der mangler", "mangler" in row(out, "Miljø (byg-bim)"), out)

        # Case folder
        cases = home / "byg-cases"
        (cases / "2026-01-01-bad").mkdir(parents=True)
        (cases / "2026-01-01-bad" / "status.md").write_text("# Status", encoding="utf-8")
        _, out = run(home)
        check("sagsmappe uden git: advarsel", "advarsel" in row(out, "Sagsmappe") and "1 sager" in row(out, "Sagsmappe"), out)
        (cases / ".git").mkdir()
        _, out = run(home, "--case-dir", str(cases))
        check("sagsmappe med git: klar", "| klar |" in row(out, "Sagsmappe"), out)

    print("\nALLE TESTS BESTÅET" if not ERRORS else f"\n{len(ERRORS)} FEJL")
    return 1 if ERRORS else 0


if __name__ == "__main__":
    sys.exit(main())
