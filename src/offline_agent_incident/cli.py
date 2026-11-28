"""File-based CLI with stable output and explicit evaluation exit codes."""
import argparse
import json
import math
import os
from pathlib import Path
import sys
import tempfile
from .core import evaluate


def reject_constant(value):
    raise ValueError("nonfinite JSON numbers are unsupported")


def finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("nonfinite JSON numbers are unsupported")
    return number


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object keys are unsupported")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.output and args.input.resolve() == args.output.resolve():
            raise ValueError("input and output paths must differ")
        payload = json.loads(args.input.read_text(encoding="utf-8"),
                             parse_constant=reject_constant, parse_float=finite_float,
                             object_pairs_hook=unique_object)
        if not isinstance(payload, dict):
            raise ValueError("the input root must be an object")
        report = evaluate(payload)
        encoded = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                                 dir=args.output.parent, delete=False) as handle:
                    temporary = Path(handle.name)
                    handle.write(encoded)
                os.replace(temporary, args.output)
            finally:
                if temporary and temporary.exists():
                    temporary.unlink()
        else:
            sys.stdout.write(encoded)
        return 0 if report["passed"] else 1
    except (ValueError, TypeError, KeyError, OSError, UnicodeError):
        sys.stderr.write("Input or output validation failed. Check the documented local profile.\n")
        return 2
