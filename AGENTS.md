# Agent instructions

## Repository scope

Offline Agent Incident Reproducer is a Python 3.10+ package. Read README.md and the current source profile before editing. Maintain the source and installed CLI behavior together. Runtime dependencies are currently standard-library only.

## Entry points and layout

- `src/offline_agent_incident/core.py` implements the supported local evaluator.
- `src/offline_agent_incident/cli.py` owns strict JSON, file output and exit codes.
- `examples/` contains original public synthetic fixtures and observed expected output.
- `tests/test_regression.py` covers domain failures and the normal CLI.
- `docs/images/` contains the original README visual.
- `pyproject.toml` and `setup.cfg` define packaging and the console command.

## Verification

Run `PYTHONPATH=src python3 -m unittest discover -s tests -v` and the sample CLI. Verify the negative fixture’s documented exit code. For package changes, build a wheel, install it in a temporary virtual environment, and exercise the installed command from outside the checkout.

Preserve exit codes 0 for passed evaluation, 1 for completed evaluation failure and 2 for malformed input or I/O failure. Keep output replacement atomic and preserve existing output on input errors. JSON duplicate keys, NaN, Infinity and exponent overflow are invalid.

## Claims and source provenance

Describe only supported profiles and observed results. Preserve exact versions and fixture provenance when adding adapters. Keep recorded-fixture and live-provider evidence distinguishable. External APIs require explicit selected access and budget. Author original fixtures or record compatible licenses and attribution for reused material.

## Privacy and publication

Keep `.planning/`, `reports/`, credentials, personal traces and generated local state ignored. Use original synthetic inputs for public examples. The root README, AGENTS, contribution and security instructions are intentionally tracked Markdown. Inspect the staged file list before a commit or push and retain unrelated user edits.

## Day 2 quality requirements

Use the pinned Ruff formatter and linter in requirements-dev.txt. Run both
`python -m ruff format --check .` and `python -m ruff check .`, followed by unittest,
source examples and the installed wheel CLI. Public source functions and types
should explain the supported profile and security invariants in docstrings.
Version 2 dispatch is explicit; preserve unversioned Day 1 compatibility.
Input JSON is limited to 2 MiB and malformed/over-deep inputs retain exit code 2.
Keep live integrations out of offline profiles. Do not publish .planning or local receipts.

## Day 3 import invariants

Validate artifact/state/stub identity before replay. Minimized runs must retain failing event identity/category and satisfy typed guards/dependencies. Never equate recorded reproduction with live remediation. Unsupported event content prevents replay; do not publish payload values in receipts.

## Day 4 corpus integrity

Keep fixture labels independent of evaluator output. A benchmark pass means all labelled statuses and report checks matched; expected negative/invalid cases are not successful domain evaluations. Preserve exact denominators, input hashes, baseline limitations and descriptive timing. Never tune labels to conceal a failed case or publish real private inputs. No live requests are authorized by an offline benchmark.

## Day 5 release invariants

Keep 0.5.0rc2, profile selectors, manifest hashes, source/sdist contents and console commands consistent. Verify both wheel build paths outside the checkout. Preserve negative/recovery exit codes and existing outputs. Do not move a published tag, claim unexecuted live probes, vendor third-party code without provenance, or mark unsupported signature modes verified. Private plans and raw receipts remain ignored; public matrices/manifests contain only intentionally sanitized data.

## Day 6 compatibility

Document opt-in maintenance profiles and malformed-input boundaries. Preserve previous fixture outputs, root confinement and masked diagnostics. Candidate version is 0.5.0rc2; published v0.5.0rc1 stays immutable. Independently test regressions and installed CLI behavior.
