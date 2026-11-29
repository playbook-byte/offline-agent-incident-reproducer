"""Deterministic shallow-state stubs; no plugins, eval, commands or network I/O."""

from copy import deepcopy
from pathlib import Path

from .bundle import digest, identifier, validate_manifest

OUTCOMES = frozenset({"ok", "timeout", "denied", "invalid"})


def stub_registry(value: object) -> dict[str, dict]:
    """Validate immutable outcome/patch definitions from the current bundle."""
    if not isinstance(value, list) or not 1 <= len(value) <= 100:
        raise ValueError("bounded stub definitions required")
    result = {}
    for row in value:
        if not isinstance(row, dict) or set(row) != {"id", "outcome", "state_patch"}:
            raise ValueError("unsupported stub fields")
        identity = identifier(row["id"])
        if (
            identity in result
            or not isinstance(row["outcome"], str)
            or row["outcome"] not in OUTCOMES
            or not isinstance(row["state_patch"], dict)
        ):
            raise ValueError("invalid or duplicate stub")
        digest(row["state_patch"])
        result[identity] = deepcopy(row)
    return result


def evaluate_bundle(payload: dict, root: Path) -> dict:
    """Replay hash-verified inputs with pinned stubs and stop on first failure."""
    receipt = validate_manifest(payload, root)
    stubs = stub_registry(payload["stubs"])
    steps = payload["steps"]
    expected = payload["expected_failure"]
    if not isinstance(expected, str) or expected not in OUTCOMES - {"ok"}:
        raise ValueError("unsupported expected failure")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 500:
        raise ValueError("bounded nonempty steps required")
    seen = set()
    for step in steps:
        if not isinstance(step, dict) or set(step) != {"id", "stub"}:
            raise ValueError("invalid step")
        identity = identifier(step["id"])
        if identity in seen or not isinstance(step["stub"], str) or step["stub"] not in stubs:
            raise ValueError("duplicate step or missing stub")
        seen.add(identity)
    state = deepcopy(payload["initial_state"])
    result = dict(
        receipt,
        profile="incident-bundle-replay-v2",
        passed=False,
        replayed_steps=[],
        observed_failure=None,
        expected_failure=expected,
        external_effects=0,
        stub_registry_sha256=digest(payload["stubs"]),
    )
    if not receipt["inputs_valid"] or not receipt["initial_state_valid"]:
        result["replay_skipped"] = "integrity_failure"
    else:
        for step in steps:
            stub = stubs[step["stub"]]
            # State changes are bounded JSON merges, never executable instructions.
            state.update(deepcopy(stub["state_patch"]))
            result["replayed_steps"].append(
                {
                    "id": step["id"],
                    "stub": step["stub"],
                    "outcome": stub["outcome"],
                    "state_sha256": digest(state),
                }
            )
            if stub["outcome"] != "ok":
                result["observed_failure"] = stub["outcome"]
                break
        result["passed"] = result["observed_failure"] == expected
    result["final_state_sha256"] = digest(state)
    return result
