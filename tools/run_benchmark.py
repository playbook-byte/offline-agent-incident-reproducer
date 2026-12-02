"""Reproduce a labelled offline corpus with optional descriptive latency samples."""

import argparse
import json
import platform
import sys
from pathlib import Path

from offline_agent_incident.cli import finite_float, reject_constant, unique_object
from offline_agent_incident.core import evaluate
from offline_agent_incident.corpus import evaluate_corpus


def main():
    """Read one selected corpus; write nothing implicitly and use no network APIs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("examples/day4.json"))
    parser.add_argument("--timing", action="store_true")
    args = parser.parse_args()
    try:
        with args.input.open("rb") as source:
            raw = source.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("corpus input bound exceeded")
        payload = json.loads(
            raw,
            parse_float=finite_float,
            parse_constant=reject_constant,
            object_pairs_hook=unique_object,
        )
        report = evaluate_corpus(
            payload,
            lambda value: evaluate(value, root=args.input.parent),
            measure_latency=args.timing,
        )
        if args.timing:
            report["measurement_environment"] = {
                "python": platform.python_version(),
                "implementation": platform.python_implementation(),
                "platform": sys.platform,
            }
        print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
        return 0 if report["passed"] else 1
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError):
        sys.stderr.write("Corpus validation failed; see the documented local profile.\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
