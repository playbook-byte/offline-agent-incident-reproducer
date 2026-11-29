"""Versioned incident bundles and canonical integrity metadata."""

import hashlib
import json
import re
from pathlib import Path

from .artifacts import read_artifact


def digest(value: object) -> str:
    """Hash finite JSON with sorted keys, compact separators and UTF-8 encoding."""

    def validate(item, depth=0):
        if depth > 32:
            raise ValueError("state structural limit exceeded")
        if isinstance(item, dict):
            if any(not isinstance(key, str) for key in item):
                raise ValueError("state keys must be strings")
            for child in item.values():
                validate(child, depth + 1)
        elif isinstance(item, list):
            for child in item:
                validate(child, depth + 1)
        elif type(item) not in (str, int, float, bool, type(None)):
            raise ValueError("state must be JSON")

    validate(value)
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def identifier(value: object) -> str:
    """Validate a local synthetic identifier without reflecting it in errors."""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
        raise ValueError("invalid identifier")
    return value


def validate_manifest(payload: dict, root: Path) -> dict:
    """Verify input and state integrity before the replay loop can start."""
    fields = {
        "schema_version",
        "inputs",
        "initial_state",
        "initial_state_sha256",
        "stubs",
        "steps",
        "expected_failure",
    }
    if (
        set(payload) != fields
        or type(payload["schema_version"]) is not int
        or payload["schema_version"] != 2
    ):
        raise ValueError("unsupported incident manifest")
    if not isinstance(payload["initial_state"], dict):
        raise ValueError("initial state must be an object")
    if not isinstance(payload["initial_state_sha256"], str) or not re.fullmatch(
        "[0-9a-f]{64}", payload["initial_state_sha256"]
    ):
        raise ValueError("invalid state digest")
    inputs = payload["inputs"]
    if not isinstance(inputs, list) or not 1 <= len(inputs) <= 16:
        raise ValueError("bounded nonempty input list required")
    seen = set()
    receipts = []
    valid = True
    for row in inputs:
        if not isinstance(row, dict) or set(row) != {"id", "path", "sha256", "bytes"}:
            raise ValueError("invalid input artifact")
        identity = identifier(row["id"])
        if identity in seen:
            raise ValueError("duplicate artifact identifier")
        seen.add(identity)
        if not isinstance(row["sha256"], str) or not re.fullmatch("[0-9a-f]{64}", row["sha256"]):
            raise ValueError("invalid artifact digest")
        if type(row["bytes"]) is not int or not 0 <= row["bytes"] <= 65536:
            raise ValueError("invalid artifact length")
        data = read_artifact(root, row["path"])
        actual = hashlib.sha256(data).hexdigest()
        match = actual == row["sha256"] and len(data) == row["bytes"]
        valid = valid and match
        receipts.append(
            {"id": identity, "sha256": actual, "bytes": len(data), "integrity_valid": match}
        )
    state_hash = digest(payload["initial_state"])
    return {
        "inputs": receipts,
        "inputs_valid": valid,
        "initial_state_sha256": state_hash,
        "initial_state_valid": state_hash == payload["initial_state_sha256"],
        "manifest_sha256": digest(payload),
    }
