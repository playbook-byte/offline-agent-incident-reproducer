"""Replay declared outcomes without evaluating tool code or importing plugins."""

OUTCOMES = {"ok", "timeout", "denied", "invalid"}


def evaluate_legacy(payload):
    """Preserve the original inline recorded-outcome fixture."""
    steps = payload.get("steps")
    expected = payload.get("expected_failure")
    if (
        not isinstance(steps, list)
        or not steps
        or not isinstance(expected, str)
        or expected not in OUTCOMES - {"ok"}
    ):
        raise ValueError("steps and a supported expected_failure are required")
    seen = set()
    for step in steps:
        if not isinstance(step, dict) or not isinstance(step.get("id"), str) or not step["id"]:
            raise ValueError("every step requires a nonempty id")
        if (
            step["id"] in seen
            or not isinstance(step.get("outcome"), str)
            or step["outcome"] not in OUTCOMES
        ):
            raise ValueError("step IDs must be unique and outcomes supported")
        seen.add(step["id"])
    replayed = []
    observed = None
    for step in steps:
        replayed.append(step["id"])
        if step["outcome"] != "ok":
            observed = step["outcome"]
            break
    return {
        "profile": "recorded-outcome-replay-v1",
        "passed": observed == expected,
        "expected_failure": expected,
        "observed_failure": observed,
        "replayed_step_ids": replayed,
        "external_effects": 0,
    }


def evaluate(payload: dict, *, root=None) -> dict:
    """Dispatch v2 bundles; their input root must be explicitly selected."""
    if "corpus_profile" in payload:
        from .corpus import evaluate_corpus

        return evaluate_corpus(payload, lambda value: evaluate(value, root=root))
    if "adapter_profile" in payload:
        from .importers import evaluate_import

        if root is None:
            raise ValueError("a selected artifact root is required")
        return evaluate_import(payload, root)
    if "schema_version" in payload:
        from .replay import evaluate_bundle

        if root is None:
            raise ValueError("a selected artifact root is required")
        return evaluate_bundle(payload, root)
    return evaluate_legacy(payload)
