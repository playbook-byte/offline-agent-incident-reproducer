"""File-based CLI with stable output and explicit evaluation exit codes."""

import argparse
import json
import math
import os
import sys
import tempfile
from pathlib import Path

from .core import evaluate


def reject_constant(value):
    """Reject JSON extensions such as NaN rather than silently normalizing them."""
    raise ValueError("nonfinite JSON numbers are unsupported")


def finite_float(value):
    """Reject finite-looking JSON literals that overflow Python floats."""
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("nonfinite JSON numbers are unsupported")
    return number


def unique_object(pairs):
    """Reject duplicate object keys before profile validation can lose evidence."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object keys are unsupported")
        result[key] = value
    return result


def main():
    """Validate input, evaluate offline, and publish a report atomically."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--root", type=Path, help="Selected input bundle root; defaults to manifest directory"
    )
    args = parser.parse_args()
    try:
        if args.output and args.input.resolve() == args.output.resolve():
            raise ValueError("input and output paths must differ")
        with args.input.open("rb") as source:
            raw = source.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("input exceeds the supported size limit")
        payload = json.loads(
            raw.decode("utf-8"),
            parse_constant=reject_constant,
            parse_float=finite_float,
            object_pairs_hook=unique_object,
        )
        if not isinstance(payload, dict):
            raise ValueError("the input root must be an object")
        report = evaluate(payload, root=args.root or args.input.parent)
        if args.output:
            root = args.root or args.input.parent
            bundles = [payload]
            if "corpus_profile" in payload:
                bundles = [case["input"] for case in payload["cases"]]
            for bundle in bundles:
                for artifact in bundle.get("inputs", []):
                    if (root / artifact["path"]).resolve() == args.output.resolve():
                        raise ValueError("output cannot overwrite an input artifact")
        encoded = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", dir=args.output.parent, delete=False
                ) as handle:
                    temporary = Path(handle.name)
                    handle.write(encoded)
                os.replace(temporary, args.output)
            finally:
                if temporary and temporary.exists():
                    temporary.unlink()
        else:
            sys.stdout.write(encoded)
        return 0 if report["passed"] else 1
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError):
        sys.stderr.write("Input or output validation failed. Check the documented local profile.\n")
        return 2
