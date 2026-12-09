"""Build wheel/sdist, install each path cleanly and execute RC walkthroughs.

Requires requirements-release.txt. No network or credential access is performed;
all pip install operations are --no-index --no-deps from locally built wheels.
"""

import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

from release_manifest import validate

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.5.0rc2"


def run(command, cwd, expected=0):
    """Run a bounded build/CLI command with import paths isolated from this tree."""
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    result = subprocess.run(
        [str(x) for x in command], cwd=cwd, env=env, capture_output=True, text=True, timeout=180
    )
    if result.returncode != expected:
        raise RuntimeError(
            "release command failed: "
            + str(command[:3])
            + "\n"
            + result.stdout[-1500:]
            + result.stderr[-2500:]
        )
    return result


def safe_members(archive, destination):
    """Extract only bounded regular files/directories from our locally built sdist."""
    members = archive.getmembers()
    if len(members) > 5000:
        raise ValueError("sdist member bound exceeded")
    total = 0
    for member in members:
        path = Path(member.name)
        if path.is_absolute() or ".." in path.parts or not (member.isfile() or member.isdir()):
            raise ValueError("unsafe source distribution member")
        if any(
            part in (".planning", "reports", ".git", ".venv") or part.startswith(".env")
            for part in path.parts
        ):
            raise ValueError("private source distribution member")
        total += member.size
        if total > 32 * 1024 * 1024:
            raise ValueError("sdist content bound exceeded")
    # Python 3.10 lacks the tarfile data filter; every member above is prevalidated.
    for member in members:
        target = destination / member.name
        if member.isdir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as source:
                target.write_bytes(source.read())


def walkthrough(command, work, fixtures):
    """Check actual console reports, negative exit, recovery, corpus and atomic errors."""
    records = []
    for name, expected_code, expected_file in (
        ("day5", 0, "day5.expected.json"),
        ("day5-negative", 1, "day5-negative.expected.json"),
        ("day5-recovery", 0, "day5-recovery.expected.json"),
        ("day4", 0, "day4.expected.json"),
    ):
        result = run([command, "--input", fixtures / (name + ".json")], work, expected_code)
        actual = json.loads(result.stdout)
        expected = json.loads((fixtures / expected_file).read_text())
        if actual != expected:
            raise ValueError("installed walkthrough output drift")
        records.append({"fixture": name, "exit": result.returncode, "matched_expected": True})
    if command.name == "offline-agent-incident-reproducer":
        destination = work / ("export-" + command.parent.parent.name)
        exported = run(
            [
                command.with_name("offline-agent-incident-export"),
                "--input",
                fixtures / "day5.json",
                "--destination",
                destination,
                "--include-recorded-content",
            ],
            work,
        )
        receipt = json.loads(exported.stdout)
        replay = json.loads(run([command, "--input", destination / "manifest.json"], work).stdout)
        if not receipt["failure_signature_preserved"] or not replay["passed"]:
            raise ValueError("installed export/replay failed")
        records.append({"fixture": "minimized-export-replay", "exit": 0, "matched_expected": True})
        verifier = command.with_name("offline-agent-incident-verify")
        verified = json.loads(run([verifier, "--bundle", destination], work).stdout)
        if not verified["passed"] or verified["signature_verified"]:
            raise ValueError("installed independent verification failed")
        (destination / "disclosure.json").write_text("{}")
        failed = json.loads(run([verifier, "--bundle", destination], work, 1).stdout)
        if failed["passed"] or failed.get("reason") != "content_mismatch":
            raise ValueError("installed verifier did not reject tampering")
        records.append(
            {
                "fixture": "independent-inventory-positive-and-tamper",
                "exit": 0,
                "matched_expected": True,
            }
        )

    for source in sorted(fixtures.glob("day6*.json")):
        if source.name.endswith(".expected.json"):
            continue
        expected_code = 1 if "negative" in source.stem else 0
        result = run([command, "--input", source], work, expected_code)
        expected = json.loads(source.with_name(source.stem + ".expected.json").read_text())
        if json.loads(result.stdout) != expected:
            raise ValueError("Day 6 installed output drift")
        records.append({"fixture": source.stem, "exit": expected_code, "matched_expected": True})
    duplicate = work / "duplicate.json"
    duplicate.write_text('{"duplicate":1,"duplicate":2}')
    output = work / "preserve.json"
    output.write_text("preserve")
    run([command, "--input", duplicate, "--output", output], work, 2)
    if output.read_text() != "preserve":
        raise ValueError("invalid input replaced prior output")
    return records


def check():
    """Exercise source->wheel and sdist->wheel in two fresh, out-of-tree environments."""
    config = json.loads((ROOT / "release/profile-matrix.json").read_text())
    integrity = validate(ROOT)
    receipt = {
        "release_version": VERSION,
        "fixture_integrity": integrity,
        "build_paths": [],
        "live_provider_requests": 0,
        "network_required": False,
    }
    with tempfile.TemporaryDirectory(prefix="oss-release-check-") as temp:
        work = Path(temp)
        built = work / "artifacts"
        built.mkdir()
        run(
            [
                sys.executable,
                "-m",
                "build",
                "--no-isolation",
                "--sdist",
                "--wheel",
                "--outdir",
                built,
            ],
            ROOT,
        )
        wheels = list(built.glob("*.whl"))
        sdists = list(built.glob("*.tar.gz"))
        if len(wheels) != 1 or len(sdists) != 1:
            raise ValueError("one wheel and sdist required")
        with zipfile.ZipFile(wheels[0]) as archive:
            names = archive.namelist()
            metadata = [n for n in names if n.endswith(".dist-info/METADATA")]
            if (
                len(metadata) != 1
                or ("Version: " + VERSION) not in archive.read(metadata[0]).decode()
            ):
                raise ValueError("wheel version mismatch")
            if not any(n.endswith("LICENSE") for n in names):
                raise ValueError("wheel license missing")
            if config["package"] == "mcp_policy_mutation" and not any(
                n.endswith("adapters/allow.rego") for n in names
            ):
                raise ValueError("bundled Rego omitted from wheel")
        source = work / "source"
        source.mkdir()
        with tarfile.open(sdists[0]) as archive:
            safe_members(archive, source)
        source_roots = list(source.iterdir())
        if len(source_roots) != 1:
            raise ValueError("one sdist root required")
        unpacked = source_roots[0]
        for required in (
            "AGENTS.md",
            "docs/release-candidate.md",
            "release/fixture-manifest.json",
            "examples/day5.json",
            "tools/check_release.py",
        ):
            if not (unpacked / required).is_file():
                raise ValueError("sdist lacks walkthrough content")
        # The sdist must reproduce every inventoried fixture, not just import code.
        validate(unpacked)
        rebuilt = work / "rebuilt"
        rebuilt.mkdir()
        run(
            [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", rebuilt],
            unpacked,
        )
        second = list(rebuilt.glob("*.whl"))
        if len(second) != 1:
            raise ValueError("sdist rebuild failed")
        for index, wheel in enumerate([wheels[0], second[0]]):
            venv = work / ("installed-" + str(index))
            run([sys.executable, "-m", "venv", venv], work)
            python = venv / "bin/python"
            run([python, "-m", "pip", "install", "--no-index", "--no-deps", wheel], work)
            run([python, "-m", "pip", "check"], work)
            run(
                [
                    python,
                    "-c",
                    "import "
                    + config["package"]
                    + " as p; assert p.__version__=='"
                    + VERSION
                    + "'",
                ],
                work,
            )
            console = venv / "bin" / config["console_script"]
            cases = walkthrough(console, work, unpacked / "examples")
            receipt["build_paths"].append(
                {
                    "path": "source-wheel" if index == 0 else "sdist-wheel",
                    "wheel_sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
                    "walkthrough": cases,
                    "invalid_input_atomicity": True,
                    "pip_check_passed": True,
                }
            )
        receipt["sdist_sha256"] = hashlib.sha256(sdists[0].read_bytes()).hexdigest()
    receipt["passed"] = True
    return receipt


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, sort_keys=True))
