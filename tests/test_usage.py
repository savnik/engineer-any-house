#!/usr/bin/env python3
"""Tests scripts/usage.py: agent classification, re-read counting and peak context.

Run:  python3 tests/test_usage.py
"""
import collections
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import usage  # noqa: E402

ERRORS = []


def check(name, actual, expected):
    ok = actual == expected
    print(("OK   " if ok else "FEJL ") + name + ("" if ok else f"  → {actual!r}, forventet {expected!r}"))
    if not ok:
        ERRORS.append(name)


def main() -> int:
    for agent_type, part in [("byg-review:plumbing-review", "kontrolagenter"), ("byg:project-review", "kontrolagenter"),
                             ("byg-review:vvs-kontrol", "kontrolagenter"), ("byg-plumbing:plumber", "fagagenter"),
                             ("byg-bim:bim-comparer", "fagagenter"), ("byg-bim:bim-lookup", "fagagenter"),
                             ("general-purpose", "øvrige"), ("pr-review-toolkit:code-reviewer", "øvrige"), ("", "øvrige")]:
        check(f"{agent_type or '(tom)'} er {part}", usage.part_of(agent_type), part)

    tools = [("Read", {"file_path": "a.md"}),
             ("Read", {"file_path": "a.md"}),                          # full re-read
             ("Read", {"file_path": "a.md", "offset": 10, "limit": 5}),  # targeted re-read
             ("Edit", {"file_path": "a.md"}),
             ("Read", {"file_path": "a.md"}),                          # after the run's own edit: not a re-read
             ("Read", {"file_path": "b.md", "limit": 20}),
             ("Bash", {"command": "cat a.md"}),
             ("Write", {"file_path": "c.md"}),
             ("Read", {"file_path": "c.md"})]
    check("genlæsninger: (læsninger, genlæst, heraf hele filen)", usage.rereads({"tools": tools}), (6, 2, 1))
    check("ingen læsninger", usage.rereads({"tools": []}), (0, 0, 0))

    calls = [collections.Counter(input_tokens=10, cache_read_input_tokens=1000, output_tokens=500),
             collections.Counter(input_tokens=5, cache_creation_input_tokens=200, cache_read_input_tokens=3000)]
    check("topkontekst tæller input og cache, ikke output", usage.peak_context({"calls": calls}), 3205)
    check("topkontekst uden kald", usage.peak_context({"calls": []}), 0)

    print("\nALLE TESTS BESTÅET" if not ERRORS else f"\n{len(ERRORS)} FEJL")
    return 1 if ERRORS else 0


if __name__ == "__main__":
    sys.exit(main())
