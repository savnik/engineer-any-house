#!/usr/bin/env python3
"""Tests scripts/usage.py: agent classification, re-read counting, peak context and list prices.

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

    def near(name, actual, expected):
        check(name, round(actual, 6), round(expected, 6))

    u = collections.Counter(input_tokens=1_000_000)
    near("Opus 5.5: input $4/MTok", usage.price(u, "claude-opus-5-5"), 4.0)
    near("modelnavn med [1m] og datosuffiks", usage.price(u, "claude-opus-4-8-20260101[1m]"), 5.0)
    u = collections.Counter(cache_read_input_tokens=1_000_000)
    near("Opus 5.5: cachelæsning 0,05 ×", usage.price(u, "claude-opus-5-5"), 0.20)
    near("Fable 5.2: cachelæsning 0,025 ×", usage.price(u, "claude-fable-5-2"), 0.20)
    near("Opus 4.8: cachelæsning 0,1 ×", usage.price(u, "claude-opus-4-8"), 0.50)
    u = collections.Counter(cache_creation_input_tokens=1_000_000, cache_1h=600_000)
    near("cache-skrivning: 1 time 2 ×, resten 5 min 1,25 ×", usage.price(u, "claude-opus-5-5"), 0.6 * 8 + 0.4 * 5)
    u = collections.Counter(output_tokens=1_000_000)
    near("Sonnet 5.5: output $10/MTok", usage.price(u, "claude-sonnet-5-5"), 10.0)
    near("Haiku 5.5 op til 100k", usage.price(collections.Counter(input_tokens=100_000), "claude-haiku-5-5"), 0.01)
    near("Haiku 5.5 over 100k: hele kaldet til højere pris",
         usage.price(collections.Counter(input_tokens=1000, cache_read_input_tokens=100_000), "claude-haiku-5-5"),
         (1000 * 0.50 + 100_000 * 0.05) / 1e6)
    usage.UNKNOWN_MODELS.clear()
    near("ukendt model prissættes som Opus 5.5", usage.price(collections.Counter(input_tokens=1_000_000), "claude-x-9"), 4.0)
    check("ukendt model tælles", dict(usage.UNKNOWN_MODELS), {"claude-x-9": 1})
    near("<synthetic> uden forbrug koster 0", usage.price(collections.Counter(), "<synthetic>"), 0.0)
    check("<synthetic> tælles ikke som ukendt", dict(usage.UNKNOWN_MODELS), {"claude-x-9": 1})

    print("\nALLE TESTS BESTÅET" if not ERRORS else f"\n{len(ERRORS)} FEJL")
    return 1 if ERRORS else 0


if __name__ == "__main__":
    sys.exit(main())
