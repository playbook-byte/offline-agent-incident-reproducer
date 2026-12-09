"""Build/check local fixture inventory; checksums establish identity, not trust."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def inventory(root):
    """Enumerate every regular example/benchmark file, refusing links and escapes."""
    records = []
    for directory in ("examples", "benchmarks"):
        for path in sorted((root / directory).rglob("*")):
            if path.is_symlink():
                raise ValueError("release fixtures cannot contain symbolic links")
            if not path.is_file():
                continue
            data = path.read_bytes()
            records.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            )
    return records


def generate(root):
    """Create a manifest from current shipped artifacts, without guessing labels."""
    corpus = json.loads((root / "examples/day4.json").read_text())
    result = json.loads((root / "examples/day4.expected.json").read_text())
    if not result["passed"] or len(corpus["cases"]) != result["cases"]:
        raise ValueError("corpus/report disagreement")
    return {
        "manifest_version": 1,
        "release_version": "0.5.0rc2",
        "fixtures": inventory(root),
        "source_provenance": "shipped examples are authored synthetic fixtures or locally captured synthetic SDK exports",
        "fixture_license": "Apache-2.0 for original fixture content; upstream code is not vendored",
        "corpus": {
            "schema_version": 4,
            "profile": corpus["corpus_profile"],
            "cases": len(corpus["cases"]),
            "matched_cases": result["matched_cases"],
            "status_counts": result["expected_status_counts"],
            "canonical_input_sha256": result["corpus_sha256"],
        },
        "live_provider_probes": {
            "status": "not-run",
            "reason": "no selected access or paid-request budget",
        },
    }


def validate(root):
    """Compare exact inventory and corpus facts, detecting added/missing/tampered files."""
    actual = json.loads((root / "release/fixture-manifest.json").read_text())
    expected = generate(root)
    if actual != expected:
        raise ValueError("release fixture manifest drift")
    return {
        "passed": True,
        "files": len(expected["fixtures"]),
        "corpus_cases": expected["corpus"]["cases"],
    }


def main():
    """Explicit --write regenerates the authored release inventory; default only checks."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.write:
        (ROOT / "release").mkdir(exist_ok=True)
        (ROOT / "release/fixture-manifest.json").write_text(
            json.dumps(generate(ROOT), indent=2, sort_keys=True) + "\n"
        )
    print(json.dumps(validate(ROOT), sort_keys=True))


if __name__ == "__main__":
    main()
