"""Offline export inventory verification; integrity is not signer authenticity.

The selected root and ancestors are trusted. No-follow reads reject symlinks and
hardlinks, but this is not a sandbox against concurrent trusted-root mutation.
"""

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

from .artifacts import read_artifact
from .bundle import identifier
from .cli import finite_float, reject_constant, unique_object
from .importers import evaluate_import

PROFILE = "recorded-bundle-inventory-v1"
MAX_BYTES = 2 * 1024 * 1024


def load_object(data: bytes) -> dict:
    """Parse finite, duplicate-free bounded metadata without echoing its content."""
    value = json.loads(
        data,
        object_pairs_hook=unique_object,
        parse_constant=reject_constant,
        parse_float=finite_float,
    )
    if not isinstance(value, dict):
        raise ValueError("metadata object required")
    return value


def file_names(root: Path) -> set[str]:
    """Enumerate a bounded regular-file tree, rejecting links and special entries."""
    result = set()
    visited = 0
    for directory, directories, files in os.walk(root, followlinks=False):
        visited += 1
        if visited > 8 or len(directories) + len(files) > 64:
            raise ValueError("bundle tree bound exceeded")
        for name in directories:
            if (Path(directory) / name).is_symlink():
                raise ValueError("linked bundle directory")
        for name in files:
            relative = (Path(directory) / name).relative_to(root).as_posix()
            # Even unlisted entries must be safe, bounded regular files.
            read_artifact(root, relative, MAX_BYTES)
            result.add(relative)
            if len(result) > 64:
                raise ValueError("bundle inventory bound exceeded")
    return result


def write_inventory(root: Path, failure: dict) -> None:
    """Write hashes after the exporter has replayed its exclusively new bundle."""
    names = file_names(root)
    if "inventory.json" in names:
        raise ValueError("inventory already exists")
    rows = []
    for name in sorted(names):
        data = read_artifact(root, name, MAX_BYTES)
        rows.append({"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    inventory = {"profile": PROFILE, "files": rows, "failure_signature": failure}
    (root / "inventory.json").write_text(json.dumps(inventory, indent=2, sort_keys=True) + "\n")


def verify_bundle(root: Path) -> dict:
    """Check the exact inventory and replay identity without executing tools.

    Hashes detect disagreement with the supplied inventory. An attacker who can
    rewrite the inventory can recompute them; no signature or trusted origin is
    established. Failure bodies and file content never appear in the receipt.
    """
    root = Path(root)
    inventory = load_object(read_artifact(root, "inventory.json"))
    if (
        set(inventory) != {"profile", "files", "failure_signature"}
        or inventory["profile"] != PROFILE
    ):
        raise ValueError("unsupported inventory envelope")
    failure = inventory["failure_signature"]
    if (
        not isinstance(failure, dict)
        or set(failure) != {"id", "outcome"}
        or not identifier(failure["id"])
        or failure["outcome"] not in {"timeout", "denied", "invalid"}
    ):
        raise ValueError("invalid inventory failure identity")
    rows = inventory["files"]
    if not isinstance(rows, list) or not 2 <= len(rows) <= 63:
        raise ValueError("bounded inventory entries required")
    expected = set()
    for row in rows:
        if (
            not isinstance(row, dict)
            or set(row) != {"path", "bytes", "sha256"}
            or not isinstance(row["path"], str)
            or row["path"] in expected
            or row["path"] == "inventory.json"
            or type(row["bytes"]) is not int
            or not 0 <= row["bytes"] <= MAX_BYTES
            or not isinstance(row["sha256"], str)
            or re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is None
        ):
            raise ValueError("invalid inventory entry")
        # Validate the path even when the file is absent, before tree comparison.
        parts = row["path"].split("/")
        if any(part in ("", ".", "..") for part in parts) or any(
            c in row["path"] for c in ("\\", ":", "\0")
        ):
            raise ValueError("invalid inventory path")
        expected.add(row["path"])
    if not {"manifest.json", "disclosure.json"} <= expected:
        raise ValueError("required bundle metadata missing from inventory")
    if file_names(root) != expected | {"inventory.json"}:
        return {
            "profile": PROFILE,
            "passed": False,
            "reason": "file_set_mismatch",
            "signature_verified": False,
        }
    total = 0
    mismatches = 0
    for row in rows:
        data = read_artifact(root, row["path"], MAX_BYTES)
        total += len(data)
        if total > 4 * MAX_BYTES:
            raise ValueError("bundle aggregate bound exceeded")
        mismatches += int(
            len(data) != row["bytes"] or hashlib.sha256(data).hexdigest() != row["sha256"]
        )
    if mismatches:
        return {
            "profile": PROFILE,
            "passed": False,
            "reason": "content_mismatch",
            "mismatches": mismatches,
            "signature_verified": False,
        }
    payload = load_object(read_artifact(root, "manifest.json", MAX_BYTES))
    input_paths = {row["path"] for row in payload.get("inputs", [])}
    if expected != {"manifest.json", "disclosure.json"} | input_paths:
        raise ValueError("inventory must cover exactly the replay inputs and metadata")
    disclosure = load_object(read_artifact(root, "disclosure.json"))
    if (
        disclosure.get("format") != "recorded-bundle-disclosure-v1"
        or disclosure.get("automatic_redaction") is not False
    ):
        raise ValueError("unsupported retention disclosure")
    report = evaluate_import(payload, root)
    matched = (
        report["passed"] and report["original_replay"]["failure"] == inventory["failure_signature"]
    )
    return {
        "profile": PROFILE,
        "passed": bool(matched),
        "files_verified": len(rows),
        "failure_signature_preserved": bool(matched),
        "signature_verified": False,
        "trust": "caller-supplied-unsigned-inventory",
        "external_tool_calls": 0,
    }


def main() -> int:
    """Return 0 for verified, 1 for mismatch and 2 for malformed/unsafe bundles."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify_bundle(args.bundle)
        print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
        return 0 if report["passed"] else 1
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError):
        sys.stderr.write("Bundle inventory validation failed.\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
