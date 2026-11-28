# Offline Agent Incident Reproducer

A local fixture entry point for export a redacted minimal incident bundle with pinned state and deterministic stub tools.

## Current scope

Deterministic recorded-outcome replay, first-failure oracle, offline CLI and redacted metadata report.

Day 1 reproduces a declared recorded outcome. Arbitrary agent code execution, real tool replay, automatic minimization and faithful full-runtime reproduction are planned work.

## Run from source

Python 3.10 or later is required. The fixture command uses the standard library.

```bash
PYTHONPATH=src python3 -m offline_agent_incident --input examples/sample.json
PYTHONPATH=src python3 -m offline_agent_incident --input examples/sample.json --output reports/sample.json
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

An installed package also exposes `offline-agent-incident-reproducer --input examples/sample.json`. Package installation uses the declared setuptools build backend.

The CLI returns 0 for a passed supported evaluation, 1 for a completed evaluation with a failed check, and 2 for invalid input or output failure. JSON reports are deterministic for the same input. An output file is replaced atomically after evaluation. Existing output is retained on input-validation failure. Input and output paths must differ.

## Input and interpretation

Recorded local step identifiers/outcomes plus the expected failure category. The replay reads fixtures and executes no recorded tool code.

The included fixture is original synthetic data. Keep real credentials, private traces and employer source outside public examples. The current local profile and supported behavior are defined by the source and regression tests. The version is a development checkpoint.

## Provenance and related work

Source and examples in this entry point were newly authored for this project. Existing projects inform the comparison and proposed integration scope. Their license obligations apply to any later reused source or fixtures.

- [Langfuse](https://github.com/langfuse/langfuse)
- [Phoenix](https://github.com/Arize-ai/phoenix)
- [LangGraph](https://github.com/langchain-ai/langgraph)

## License

Apache-2.0. See LICENSE.
