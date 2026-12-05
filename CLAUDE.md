# Engineer Any House (byg-eksperter)

Claude Code plugins for Danish building and renovation projects: a project manager (`byg`), one plugin per trade (`byg-<trade>`), independent review of every deliverable (`byg-review`), property data (`byg-data`) and BIM (`byg-bim`). Design and the reasons behind it: `ARCHITECTURE.md` (Danish). Developer overview: `README.da.md`, section "Udvikling".

## Structure
- `plugins/<plugin>/` – agents, skills, hooks and evals. `plugins/byg-review/hooks/review_gate.py` enforces the review loop; `trade-registry.json` maps trade → review agent, write permissions and limits.
- `shared/` – the single source for text and code that is copied into several plugins (`protocol.md`, `review-protocol.md`, `environment.py`). Plugins are installed separately and cannot import from each other.
- `exam/` – exam sets per trade (development + holdout). Outside `plugins/`, so it is never packaged.
- `scripts/` – repo tooling. `tests/` – one script per area, run by `scripts/validate.py`.
- `template/` – what `scripts/new_trade.py` creates a new trade from.

## Rules
- **Language:** code, identifiers, comments, CLI commands and flags are English. User-facing text (agent prompts, skills, hook messages, knowledge bases) and data formats (state keys, verdict fields, registry keys) are Danish.
- **One user, no compatibility layer:** breaking renames are fine; do not add aliases or migrations.
- **Hooks and start-up scripts use the standard library only** and must run on the system `python3` (`validate.py` rejects other imports). Hooks are fail-safe: an unexpected error is logged and never blocks.
- **Edit shared text in `shared/`, not in the copies.** Then run `python3 scripts/sync_protocol.py` (protocols into the agents) or `python3 scripts/sync_environment.py` (environment module next to each tool).
- **Holdout is for measuring only.** Never use holdout tasks, their answers or their IDs as a basis for knowledge-base or prompt text (`exam/README.md`; read its "Erfaringer" before extending a knowledge base or measuring a plugin).
- **Never raise versions on a feature branch.** Add one note `release-notes/<topic>.md` instead (`release-notes/README.md`). Versions and `CHANGELOG.md` are written by `scripts/release.py` on a `release/<version>` branch.
- **No case data in the repo:** no cases, addresses, private terms or keys (`scripts/check_data.py`, also in pre-commit). Output from `scripts/usage.py` may contain case IDs.
- **Enforce with a hook or a script when a rule matters; prose alone is advisory.** A new rule in the review loop gets a test in `tests/test_review_gate.py`.
- **Measure before optimising:** `scripts/usage.py` for tokens in real cases, `scripts/exam.py` and `scripts/experiment.py` for answer quality. Improvement experiments go through the `ci-improvement` agent and its log (`exam/experiments.json`).
- A new trade is created with `python3 scripts/new_trade.py`, not by hand.

## Validation
```bash
python3 scripts/sync_protocol.py && python3 scripts/validate.py   # structure, protocols, version notes, all tests, data separation
python3 scripts/validate.py --claude                              # also `claude plugin validate` (as CI)
ruff check                                                        # lint (as CI)
```
`main` is protected: every change goes through a pull request with green CI.
