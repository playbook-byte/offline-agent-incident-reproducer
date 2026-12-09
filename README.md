# Offline Agent Incident Reproducer

Replay a recorded failure category through a deterministic local workflow.

![Implemented Day 1 workflow and observed CLI result](docs/images/day1-workflow.png)

## What works today

Versioned filesystem bundles, verified input/state hashes and a deterministic outcome/state-patch stub registry. The original inline outcome profile remains supported.

This development checkpoint provides a local input-to-report workflow, original fixtures, positive and negative regressions, package installation and CI. Python 3.10+ is required. The runtime uses the Python standard library.

## Quick start

```bash
git clone https://github.com/playbook-byte/offline-agent-incident-reproducer.git
cd offline-agent-incident-reproducer
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
offline-agent-incident-reproducer --input examples/sample.json
```

Windows users can activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell. The installed CLI arguments are the same.

For source development, use the supported source entry point.

```bash
PYTHONPATH=src python3 -m offline_agent_incident --input examples/sample.json
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## End-to-end example

The original sample input is [examples/sample.json](examples/sample.json).

```json
{
  "steps": [
    {
      "id": "retrieve",
      "outcome": "ok"
    },
    {
      "id": "tool",
      "outcome": "timeout"
    },
    {
      "id": "respond",
      "outcome": "ok"
    }
  ],
  "expected_failure": "timeout"
}
```

The observed result is also saved in [examples/expected.json](examples/expected.json).

```json
{
  "expected_failure": "timeout",
  "external_effects": 0,
  "observed_failure": "timeout",
  "passed": true,
  "profile": "recorded-outcome-replay-v1",
  "replayed_step_ids": [
    "retrieve",
    "tool"
  ]
}
```

Write the same report to a local output file.

```bash
offline-agent-incident-reproducer --input examples/sample.json --output reports/sample.json
```

Output replacement is atomic after successful evaluation and serialization. Invalid input preserves an existing report. Input and output paths must differ. The JSON reader rejects duplicate object keys and nonfinite numbers, including numeric exponent overflow.

## Failure example

[examples/negative.json](examples/negative.json) contains an original deliberate failure case. The observed denial differs from the expected timeout. The expected process exit code is **1**.

```bash
offline-agent-incident-reproducer --input examples/negative.json
```

| Exit code | Meaning |
| --- | --- |
| 0 | The supported evaluation completed and passed. |
| 1 | The evaluation completed with a failed check. |
| 2 | Input/profile validation or file output failed. |

## Architecture

```mermaid
flowchart LR
    A[Original JSON fixture] --> B[Strict profile validation]
    B --> C[Deterministic evaluator]
    C --> D[Expected outcome checks]
    D --> E[JSON report and exit code]
```

`core.py` implements the local evaluation, and `cli.py` handles decoding, files and process status. The tests exercise the normal CLI as well as domain-specific failures. The README image was rendered from the sample command output for this checkpoint.

## Verification

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
python -m pip wheel --no-deps --wheel-dir dist .
```

The CI matrix runs Python 3.10 and 3.12, the regression suite, source example and installed console command. Local verification records the actual interpreter used. Larger fixture corpora and compatibility results will be reported with their versions and denominators when implemented.

## Supported scope and next milestones

Version 2 verifies declared input hashes and lengths, verifies initial state, then replays only the selected bundle’s fixed JSON stubs. Full agent-runtime execution, tool execution, minimization and export adapters remain future work.

| Milestone | Declared scope |
| --- | --- |
| Day 1 | Deterministic recorded-outcome replay, first-failure oracle, offline CLI and redacted metadata report. |
| Day 2 | Versioned bundle manifest, input/state hashes, deterministic stub registry and safe path/content validation. |
| Day 3 | Two recorded trace import profiles, replay with pinned stub outcomes, and failure-preserving event minimization. |
| Day 4 | Twenty original failed runs with malformed, missing, reordered and sensitive-content cases. Measure reproduction and bundle-size reduction. |
| Day 5 | Fresh-install bundle export/replay walkthrough, redaction report, minimized example corpus and release candidate. |

Days 1–5 are implemented within the pinned offline profiles documented below. Version 0.5.0rc2 is a release candidate; read the acceptance walkthrough and known limits. Keep measured compatibility, security and performance tied to the exact code and fixtures used.

## Contributing and security

Read [CONTRIBUTING.md](CONTRIBUTING.md), [AGENTS.md](AGENTS.md) and [SECURITY.md](SECURITY.md). A useful contribution includes a reproducible input, expected result and regression check. Use original synthetic data or record the source and license of any reused fixture.

## Related work and provenance

The entry source, examples and diagram were newly authored for this project. These projects inform the proposed integration and comparison scope.

- [Langfuse](https://github.com/langfuse/langfuse)
- [Phoenix](https://github.com/Arize-ai/phoenix)
- [LangGraph](https://github.com/langchain-ai/langgraph)

## License

Apache-2.0. See [LICENSE](LICENSE).

## Day 2 versioned incident bundles

```bash
offline-agent-incident-reproducer --input examples/day2.json
# An explicit artifact root is optional; by default it is the manifest directory.
offline-agent-incident-reproducer --input examples/day2.json --root examples
python -m pip install -r requirements-dev.txt
python -m ruff format --check .
python -m ruff check .
PYTHONPATH=src python -m unittest discover -s tests -v
```

The version 2 manifest requires `schema_version`, `inputs`, `initial_state`,
`initial_state_sha256`, `stubs`, `steps` and `expected_failure`. Input records
require unique `id`, relative `path`, lowercase SHA-256 and exact UTF-8 byte
length. At most sixteen input files of 64 KiB each are read. The root must be
selected by the caller; the CLI defaults to the manifest's parent directory.

The descriptor-based reader rejects parent traversal, absolute/Windows paths,
empty/dot components, symlinks at every manifest-path component, hard links,
directories, special files, invalid UTF-8 and excessive content. It reads at
most limit+1 bytes even when a file grows. It requires POSIX no-follow and
relative-descriptor support and explicitly refuses unsupported platforms.
The caller-selected root and its ancestors must be trusted; this is not a
sandbox against a hostile process changing regular-file content.

Each stub is exactly `{id, outcome, state_patch}`. Supported outcomes are `ok`,
`timeout`, `denied` and `invalid`; patches are finite JSON object updates. Steps
reference registered stub IDs and stop at the first non-OK result. Unknown
fields, duplicate IDs, missing stubs and executable command/plugin declarations
are rejected. No stub imports code, invokes a shell, contacts a provider or
produces external effects. The replay is a JSON state machine, not an agent runtime.

The report records raw input-byte hashes, initial/final/per-step state hashes,
the canonical manifest hash and stub-registry hash. Canonical metadata uses
sorted keys, compact separators and UTF-8 with nonfinite numbers forbidden.
State/fixture values and input paths are absent from reports; IDs, outcomes,
lengths and hashes remain visible. Integrity mismatch returns a failed
evaluation (exit 1) and skips replay. Invalid paths/schema/I/O return 2.
The output cannot replace the manifest or an input artifact.

The [original bundle](examples/day2.json) and
[observed report](examples/day2.expected.json) reproduce a timeout after one
successful retrieval and one deterministic tool stub. Tampering, wrong failure
category, traversal, symlinks, content limits and state-hash changes are covered
by regression tests. Signatures, trace importers and minimization are not implemented.

## Day 3 — imported incidents and failure-preserving minimization

Run `offline-agent-incident-reproducer --input examples/day3.json` or `examples/day3-mcp.json`. [Import profiles, stub pinning and deletion-1-minimal semantics](docs/adapter-profiles.md) describe what reproduction establishes and its causal-model limits.

## Day 4 — labelled corpus and measured results

Run `offline-agent-incident-reproducer --input examples/day4.json` for the deterministic corpus report. 20 labelled suite cases matched their status and report checks in the observed run. Read [method, baseline, denominators and limitations](docs/day4-benchmarks.md), [sanitized corpus](examples/day4.json), [deterministic expected report](examples/day4.expected.json) and [measured local results](benchmarks/day4-results.json).

`PYTHONPATH=src python tools/run_benchmark.py --timing` reproduces descriptive per-case latency. A corpus pass includes correctly rejected negative/invalid cases; it does not mean every underlying operation succeeded. Inputs are original synthetic fixtures. No live-provider probes or production-performance claims are included.

## Day 5 — original release-candidate walkthrough

Follow the [clean-clone, install, negative/recovery and packaging walkthrough](docs/release-candidate.md). The [fixture manifest](release/fixture-manifest.json), [profile matrix](release/profile-matrix.json) and [provenance record](release/provenance.json) define this candidate. `python tools/release_manifest.py` checks inventory; `python tools/check_release.py` builds and exercises both source-wheel and sdist-wheel installs. Private vulnerability reporting is configured in [SECURITY.md](SECURITY.md).

## Day 6 — 0.5.0rc2 maintenance candidate

Export inventory and independent bundle verification. Read the [profile contract, examples, failure semantics and limits](docs/day6-maintenance.md). This is a compatible maintenance milestone after the completed five-day offline scope. Existing `v0.5.0rc1` tags remain immutable. Run the full regression suite and `python tools/check_release.py` to verify fresh source-wheel and sdist-wheel installs, including Day 6 behavior.
