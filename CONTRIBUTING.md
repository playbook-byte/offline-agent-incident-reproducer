# Contributing

Start with a reproducible fixture and the supported local profile. Include the expected outcome, a regression for a specific failure and commands to reproduce it. Keep synthetic inputs original and state any source or license used. Run the unittest suite and the sample CLI before proposing a change. Use the public repository issues and pull requests for ordinary contributions; report vulnerabilities privately through SECURITY.md.

## Formatting, lint and API documentation

Install `python -m pip install -r requirements-dev.txt`, then run
`python -m ruff format .`, `python -m ruff format --check .`, and
`python -m ruff check .` before the unittest suite. Ruff is pinned for reproducibility.
Runtime dependencies remain standard-library only.

Document public profiles, types and functions with their validation rules,
return values, failure behavior and execution boundaries. Inline comments should
explain an invariant or non-obvious decision; avoid narrating straightforward code.
Every new feature needs a positive fixture and a regression for the failure it prevents.
Use explicit version dispatch for incompatible contracts. Existing unversioned
Day 1 examples remain supported and their regression tests must keep passing.

## Release-candidate changes

Install requirements-release.txt for packaging checks. Run `python tools/release_manifest.py` to detect fixture drift and `python tools/check_release.py` to exercise both wheel paths and the out-of-tree CLI. Intentional fixture changes require reviewed labels, observed expected reports and explicit manifest regeneration with --write. Preserve profile pins and the documented unsupported modes. A release tag must identify the exact tested commit; never move an existing tag.
