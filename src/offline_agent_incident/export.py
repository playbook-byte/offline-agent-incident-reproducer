"""Export a verified minimized recorded bundle into an exclusively new directory.

Contents are copied intentionally, not anonymized. Source root/parent are trusted
caller selections; this is not a sandbox against hostile concurrent directory edits.
"""

import argparse
import hashlib
import json
import shutil
import sys
from copy import deepcopy
from pathlib import Path

from .artifacts import read_artifact
from .bundle import digest
from .cli import finite_float, reject_constant, unique_object
from .importers import evaluate_import, import_events


def export_bundle(payload, root, destination):
    """Verify, minimize, copy exact bounded bytes, and replay before accepting output.

    No existing destination is overwritten. All source files are read and checked
    before directory creation; partial files in our newly created directory are
    removed on failure. Retained raw data is explicitly disclosed, not redacted.
    """
    root, destination = Path(root), Path(destination)
    if destination.exists() or destination.is_symlink():
        raise ValueError("export destination must be a new path")
    report = evaluate_import(payload, root)
    if not report["passed"]:
        return {
            "passed": False,
            "exported": False,
            "reason": "source_not_reproducible",
            "external_effects": 0,
        }
    selected = set(report["minimized_event_ids"])
    output = deepcopy(payload)
    output["events"] = [event for event in payload["events"] if event["id"] in selected]
    normalized, unsupported = import_events(output["trace_profile"], output["events"])
    if unsupported:
        raise ValueError("unsupported retained event")
    output["stub_registry_sha256"] = digest(normalized)
    output["minimize"] = False
    files = []
    for index, row in enumerate(output["inputs"]):
        data = read_artifact(root, row["path"])
        if hashlib.sha256(data).hexdigest() != row["sha256"] or len(data) != row["bytes"]:
            raise ValueError("source changed during export")
        path = f"inputs/artifact-{index:03d}.txt"
        row["path"] = path
        files.append((path, data))
    disclosure = {
        "format": "recorded-bundle-disclosure-v1",
        "automatic_redaction": False,
        "raw_input_files": "retained byte-for-byte",
        "initial_state": "retained",
        "retained_event_bodies": "retained",
        "removed_events": len(payload["events"]) - len(output["events"]),
        "report_payload_values_emitted": False,
        "warning": "Use synthetic data for public sharing; hashes do not anonymize private content.",
    }
    destination.mkdir(mode=0o700)
    try:
        (destination / "inputs").mkdir(mode=0o700)
        for relative, data in files:
            (destination / relative).write_bytes(data)
        (destination / "manifest.json").write_text(
            json.dumps(output, indent=2, sort_keys=True, allow_nan=False) + "\n"
        )
        (destination / "disclosure.json").write_text(
            json.dumps(disclosure, indent=2, sort_keys=True) + "\n"
        )
        replay = evaluate_import(output, destination)
        if (
            not replay["passed"]
            or replay["original_replay"]["failure"] != report["original_replay"]["failure"]
        ):
            raise ValueError("exported failure signature changed")
        from .inventory import verify_bundle, write_inventory

        write_inventory(destination, replay["original_replay"]["failure"])
        if not verify_bundle(destination)["passed"]:
            raise ValueError("export inventory verification failed")
    except BaseException:
        # Only the exclusively created destination belongs to this operation.
        shutil.rmtree(destination)
        raise
    return {
        "passed": True,
        "exported": True,
        "bundle_manifest": "manifest.json",
        "source_manifest_sha256": digest(payload),
        "exported_manifest_sha256": digest(output),
        "failure_signature_preserved": True,
        "source_events": len(payload["events"]),
        "retained_events": len(output["events"]),
        "copied_inputs": len(files),
        "disclosure": disclosure,
        "external_effects": 0,
    }


def main():
    """Require explicit content retention and emit a value-free export receipt."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument(
        "--include-recorded-content",
        action="store_true",
        required=True,
        help="Retain copied inputs/state/event bodies; this is not anonymization",
    )
    args = parser.parse_args()
    try:
        with args.input.open("rb") as source:
            raw = source.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("input bound exceeded")
        payload = json.loads(
            raw,
            parse_constant=reject_constant,
            parse_float=finite_float,
            object_pairs_hook=unique_object,
        )
        if not isinstance(payload, dict):
            raise ValueError("recorded bundle object required")
        result = export_bundle(payload, args.root or args.input.parent, args.destination)
        print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
        return 0 if result["passed"] else 1
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError):
        sys.stderr.write("Bundle export validation failed; existing destinations are preserved.\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
