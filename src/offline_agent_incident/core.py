"""Replay declared outcomes without evaluating tool code or importing plugins."""
OUTCOMES = {"ok", "timeout", "denied", "invalid"}


def evaluate(payload):
    steps = payload.get("steps")
    expected = payload.get("expected_failure")
    if not isinstance(steps, list) or not steps or not isinstance(expected, str) or expected not in OUTCOMES - {"ok"}:
        raise ValueError("steps and a supported expected_failure are required")
    seen = set()
    for step in steps:
        if not isinstance(step, dict) or not isinstance(step.get("id"), str) or not step["id"]:
            raise ValueError("every step requires a nonempty id")
        if step["id"] in seen or not isinstance(step.get("outcome"), str) or step["outcome"] not in OUTCOMES:
            raise ValueError("step IDs must be unique and outcomes supported")
        seen.add(step["id"])
    replayed = []
    observed = None
    for step in steps:
        replayed.append(step["id"])
        if step["outcome"] != "ok":
            observed = step["outcome"]
            break
    return {"profile": "recorded-outcome-replay-v1", "passed": observed == expected,
            "expected_failure": expected, "observed_failure": observed,
            "replayed_step_ids": replayed, "external_effects": 0}
