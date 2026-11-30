"""Recorded event import and deterministic state-dependent failure minimization."""

from copy import deepcopy

from .bundle import digest, identifier, validate_manifest
from .replay import OUTCOMES

PROFILES = {"recorded-state-events-v1", "mcp-tool-pairs-2025-06-18-v1"}


def checked_fields(row, required, allowed, path, unsupported):
    """Require known semantics and preserve unknown field locations in receipts."""
    if not isinstance(row, dict) or not set(required) <= set(row):
        raise ValueError("invalid recorded fields")
    unsupported.extend(path + "/" + str(i) for i, _ in enumerate(sorted(set(row) - set(allowed))))


def import_events(profile, rows):
    """Normalize fixed outcomes and shallow patches; never import executable tools."""
    if profile not in PROFILES or not isinstance(rows, list) or not 1 <= len(rows) <= 128:
        raise ValueError("unsupported trace profile or event count")
    events, unsupported, seen = [], [], set()
    for index, row in enumerate(rows):
        common = {"id", "requires", "requires_state", "state_patch"}
        extra = {"outcome"} if profile == "recorded-state-events-v1" else {"request", "response"}
        checked_fields(row, common | extra, common | extra, f"/events/{index}", unsupported)
        identity = identifier(row["id"])
        if identity in seen:
            raise ValueError("duplicate event identity")
        requires = row["requires"]
        if (
            not isinstance(requires, list)
            or len(requires) > 128
            or any(not isinstance(x, str) or x not in seen for x in requires)
            or len(set(requires)) != len(requires)
        ):
            raise ValueError("dependencies must identify unique preceding events")
        for field in ("requires_state", "state_patch"):
            if not isinstance(row[field], dict):
                raise ValueError("state conditions and patches must be objects")
            digest(row[field])
        if profile == "recorded-state-events-v1":
            outcome = row["outcome"]
        else:
            request, response = row["request"], row["response"]
            checked_fields(
                request,
                {"jsonrpc", "id", "method", "params"},
                {"jsonrpc", "id", "method", "params"},
                f"/events/{index}/request",
                unsupported,
            )
            checked_fields(
                response,
                {"jsonrpc", "id", "result"},
                {"jsonrpc", "id", "result"},
                f"/events/{index}/response",
                unsupported,
            )
            if (
                request["jsonrpc"] != "2.0"
                or response["jsonrpc"] != "2.0"
                or type(request["id"]) not in (str, int)
                or type(response["id"]) is not type(request["id"])
                or response["id"] != request["id"]
                or request["method"] != "tools/call"
            ):
                raise ValueError("mismatched MCP request/result pair")
            params, result = request["params"], response["result"]
            checked_fields(
                params,
                {"name", "arguments"},
                {"name", "arguments"},
                f"/events/{index}/params",
                unsupported,
            )
            checked_fields(
                result,
                {"content", "isError"},
                {"content", "isError"},
                f"/events/{index}/result",
                unsupported,
            )
            if (
                not isinstance(params["name"], str)
                or not params["name"]
                or not isinstance(params["arguments"], dict)
                or not isinstance(result["content"], list)
                or type(result["isError"]) is not bool
            ):
                raise ValueError("unsupported MCP tool pair")
            for ci, content in enumerate(result["content"]):
                checked_fields(
                    content,
                    {"type", "text"},
                    {"type", "text"},
                    f"/events/{index}/content/{ci}",
                    unsupported,
                )
                if content["type"] != "text" or not isinstance(content["text"], str):
                    raise ValueError("only text tool results supported")
            outcome = "invalid" if result["isError"] else "ok"
        if not isinstance(outcome, str) or outcome not in OUTCOMES:
            raise ValueError("unsupported pinned outcome")
        events.append(
            {
                "id": identity,
                "requires": requires,
                "requires_state": deepcopy(row["requires_state"]),
                "state_patch": deepcopy(row["state_patch"]),
                "outcome": outcome,
            }
        )
        seen.add(identity)
    return events, unsupported


def replay(events, initial):
    """Replay immutable stubs with typed state guards and dependency requirements."""
    state = deepcopy(initial)
    seen, replayed = set(), []
    for event in events:
        if not set(event["requires"]) <= seen:
            return {
                "failure": None,
                "blocked": "dependency",
                "replayed": replayed,
                "state_sha256": digest(state),
            }
        if any(
            k not in state or digest(state[k]) != digest(v)
            for k, v in event["requires_state"].items()
        ):
            return {
                "failure": None,
                "blocked": "state_guard",
                "replayed": replayed,
                "state_sha256": digest(state),
            }
        state.update(deepcopy(event["state_patch"]))
        seen.add(event["id"])
        replayed.append(event["id"])
        if event["outcome"] != "ok":
            return {
                "failure": {"id": event["id"], "outcome": event["outcome"]},
                "blocked": None,
                "replayed": replayed,
                "state_sha256": digest(state),
            }
    return {"failure": None, "blocked": None, "replayed": replayed, "state_sha256": digest(state)}


def minimize(events, initial, target):
    """Find a deterministic deletion-1-minimal replay preserving event/outcome identity.

    This does not promise globally smallest traces or real-system causal fidelity.
    At most 128 events bounds the quadratic deletion search; no live effects occur.
    """
    current = list(events)
    attempts = 0
    while True:
        changed = False
        for index in range(len(current)):
            candidate = current[:index] + current[index + 1 :]
            attempts += 1
            if replay(candidate, initial)["failure"] == target:
                current = candidate
                changed = True
                break
        if not changed:
            break
    return current, attempts


def evaluate_import(payload, root):
    """Verify artifacts/state/stub pin, import and reproduce before minimizing."""
    required = {
        "schema_version",
        "adapter_profile",
        "trace_profile",
        "events",
        "inputs",
        "initial_state",
        "initial_state_sha256",
        "stub_registry_sha256",
        "expected_failure",
        "minimize",
    }
    if (
        set(payload) != required
        or type(payload["schema_version"]) is not int
        or payload["schema_version"] != 2
        or payload["adapter_profile"] != "recorded-incident-import-v1"
        or type(payload["minimize"]) is not bool
        or payload["expected_failure"] not in OUTCOMES - {"ok"}
    ):
        raise ValueError("unsupported import envelope")
    digest(payload)  # Reject nonfinite/non-JSON values before touching the filesystem.
    events, unsupported = import_events(payload["trace_profile"], payload["events"])
    pin = digest(events)
    if (
        not isinstance(payload["stub_registry_sha256"], str)
        or len(payload["stub_registry_sha256"]) != 64
    ):
        raise ValueError("invalid stub pin")
    manifest = {
        k: payload[k]
        for k in (
            "schema_version",
            "inputs",
            "initial_state",
            "initial_state_sha256",
            "expected_failure",
        )
    }
    manifest.update(
        stubs=[
            {"id": e["id"], "outcome": e["outcome"], "state_patch": e["state_patch"]}
            for e in events
        ],
        steps=[{"id": e["id"], "stub": e["id"]} for e in events],
    )
    receipt = validate_manifest(manifest, root)
    result = dict(
        receipt,
        profile="recorded-incident-import-v1",
        trace_profile=payload["trace_profile"],
        source_sha256=digest(payload["events"]),
        stub_registry_sha256=pin,
        stub_pin_valid=pin == payload["stub_registry_sha256"],
        unsupported_fields=unsupported,
        external_effects=0,
        passed=False,
        source_events=len(events),
        minimized_event_ids=[],
        minimization_attempts=0,
        deletion_one_minimal=False,
    )
    if (
        not receipt["inputs_valid"]
        or not receipt["initial_state_valid"]
        or not result["stub_pin_valid"]
        or unsupported
    ):
        result["replay_skipped"] = "integrity_or_unsupported_fields"
        return result
    original = replay(events, payload["initial_state"])
    result["original_replay"] = original
    if original["failure"] is None or original["failure"]["outcome"] != payload["expected_failure"]:
        return result
    selected = events
    if payload["minimize"]:
        selected, attempts = minimize(events, payload["initial_state"], original["failure"])
        result["minimization_attempts"] = attempts
        result["deletion_one_minimal"] = True
    final = replay(selected, payload["initial_state"])
    result.update(
        passed=final["failure"] == original["failure"],
        minimized_replay=final,
        minimized_event_ids=[e["id"] for e in selected],
        minimized_events=len(selected),
        minimized_stub_sha256=digest(selected),
    )
    return result
