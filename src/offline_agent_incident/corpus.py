"""Labelled offline corpus runner with explicit denominators and safe diagnostics.

Labels and checks are authored expectations, never inferred from the evaluator.
Invalid input, completed rejection and successful evaluation remain distinct.
"""

import hashlib
import json
import math
import re
import time
from collections import Counter

PROFILE = "day4-labelled-corpus-v1"


def fingerprint(value):
    """Hash finite canonical JSON to identify exact corpus inputs, not anonymize them."""
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode()
    ).hexdigest()


def validate_tree(value, depth=0, budget=None):
    """Bound corpus envelopes while allowing individual negative-depth fixtures."""
    if budget is None:
        budget = [0]
    budget[0] += 1
    if depth > 96 or budget[0] > 200000:
        raise ValueError("corpus structural limit exceeded")
    if isinstance(value, dict):
        if any(not isinstance(k, str) for k in value):
            raise ValueError("corpus JSON keys must be strings")
        for item in value.values():
            validate_tree(item, depth + 1, budget)
    elif isinstance(value, list):
        for item in value:
            validate_tree(item, depth + 1, budget)
    elif type(value) not in (str, int, float, bool, type(None)) or (
        type(value) is float and not math.isfinite(value)
    ):
        raise ValueError("finite corpus JSON required")


def error_category(error):
    """Map observed validation errors to fixed categories without echoing content."""
    message = str(error).casefold()
    for category, needles in (
        (
            "filesystem_boundary",
            (
                "selected root",
                "inside the selected",
                "relative artifact",
                "symlink",
                "bounded unaliased",
                "descriptor traversal",
            ),
        ),
        ("missing_file", ("no such file",)),
        ("duplicate_identity", ("duplicate",)),
        ("stream_incomplete", ("incomplete",)),
        (
            "stream_order_identity",
            (
                "stream",
                "fragment",
                "sequence",
                "terminal",
                "unordered",
                "completed item",
                "completed response",
            ),
        ),
        (
            "argument_json",
            (
                "argument",
                "expecting",
                "property name",
                "extra data",
                "delimiter",
                "json object keys",
            ),
        ),
        ("graph_invalid", ("parent", "cycle", "dependency", "dependencies")),
        ("resource_bound", ("limit exceeded", "bound exceeded", "structural", "count exceeded")),
        (
            "schema_invalid",
            (
                "unsupported",
                "invalid",
                "required",
                "must",
                "expected",
                "missing",
                "context",
                "binding",
                "finite",
                "unique",
                "bounded",
                "one anyvalue",
                "typed",
            ),
        ),
    ):
        if any(needle in message for needle in needles):
            return category
    return "input_validation"


def lookup(report, pointer):
    """Resolve exact report JSON pointers; no expressions or executable checks."""
    if (
        not isinstance(pointer, str)
        or not pointer.startswith("/")
        or len(pointer) > 512
        or re.search(r"~(?![01])", pointer)
    ):
        raise ValueError("invalid report check pointer")
    current = report
    for part in pointer[1:].split("/"):
        key = part.replace("~1", "/").replace("~0", "~")
        if isinstance(current, list):
            if not re.fullmatch(r"0|[1-9][0-9]*", key):
                return False, None
            index = int(key)
            if index >= len(current):
                return False, None
            current = current[index]
        elif isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return False, None
    return True, current


def evaluate_corpus(payload, evaluate_one, *, measure_latency=False):
    """Execute bounded, pre-labelled cases and count actual status/check matches.

    Reports omit fixture payloads and exception text. Callers must use synthetic
    IDs/categories: those are intentionally public. Hashes are content identity.
    Timing is opt-in, descriptive single-process evidence, never a CI threshold.
    """
    if (
        set(payload) != {"schema_version", "corpus_profile", "cases"}
        or type(payload["schema_version"]) is not int
        or payload["schema_version"] != 4
        or payload["corpus_profile"] != PROFILE
    ):
        raise ValueError("unsupported corpus envelope")
    validate_tree(payload)
    if len(json.dumps(payload, ensure_ascii=False).encode()) > 2 * 1024 * 1024:
        raise ValueError("corpus byte limit exceeded")
    cases = payload["cases"]
    if not isinstance(cases, list) or not 1 <= len(cases) <= 500:
        raise ValueError("bounded nonempty corpus required")
    seen = set()
    for case in cases:
        if (
            not isinstance(case, dict)
            or not {"id", "category", "expected_status", "input", "checks"} <= set(case)
            or set(case)
            - {"id", "category", "expected_status", "input", "checks", "expected_error"}
        ):
            raise ValueError("invalid corpus case fields")
        for key in ("id", "category"):
            if not isinstance(case[key], str) or not re.fullmatch(
                r"[A-Za-z0-9_-]{1,64}", case[key]
            ):
                raise ValueError("invalid corpus identifier")
        if (
            case["id"] in seen
            or not isinstance(case["input"], dict)
            or "corpus_profile" in case["input"]
        ):
            raise ValueError("duplicate case or nested corpus")
        seen.add(case["id"])
        if (
            case["expected_status"] not in ("pass", "fail", "invalid")
            or not isinstance(case["checks"], dict)
            or len(case["checks"]) > 32
        ):
            raise ValueError("invalid corpus expectations")
        for pointer in case["checks"]:
            lookup({}, pointer)
        if "expected_error" in case and (
            case["expected_status"] != "invalid"
            or case["expected_error"]
            not in {
                "filesystem_boundary",
                "missing_file",
                "duplicate_identity",
                "stream_incomplete",
                "stream_order_identity",
                "argument_json",
                "graph_invalid",
                "resource_bound",
                "schema_invalid",
                "input_validation",
            }
        ):
            raise ValueError("invalid error expectation")
    results, observations = [], []
    expected_counts = Counter()
    observed_counts = Counter()
    by_category = {}
    for case in cases:
        start = time.perf_counter_ns()
        report = None
        error = None
        try:
            report = evaluate_one(case["input"])
        except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError) as exc:
            observed = "invalid"
            error = error_category(exc)
        else:
            if not isinstance(report, dict) or type(report.get("passed")) is not bool:
                raise RuntimeError("evaluator violated report contract")
            observed = "pass" if report["passed"] else "fail"
        elapsed = time.perf_counter_ns() - start
        checks_passed = True
        for pointer, expected in case["checks"].items():
            present, actual = lookup(report or {}, pointer)
            checks_passed = (
                checks_passed and present and fingerprint(actual) == fingerprint(expected)
            )
        matched = (
            observed == case["expected_status"]
            and checks_passed
            and ("expected_error" not in case or error == case["expected_error"])
        )
        row = {
            "id": case["id"],
            "category": case["category"],
            "input_sha256": fingerprint(case["input"]),
            "expected_status": case["expected_status"],
            "observed_status": observed,
            "error_category": error,
            "report_checks": len(case["checks"]),
            "checks_passed": checks_passed,
            "matched": matched,
        }
        if measure_latency:
            row["elapsed_ns"] = elapsed
        results.append(row)
        observations.append((case, report))
        expected_counts[case["expected_status"]] += 1
        observed_counts[observed] += 1
        category = by_category.setdefault(case["category"], {"cases": 0, "matched": 0})
        category["cases"] += 1
        category["matched"] += int(matched)
    matched = sum(row["matched"] for row in results)
    result = {
        "profile": PROFILE,
        "passed": matched == len(cases),
        "cases": len(cases),
        "matched_cases": matched,
        "mismatched_cases": len(cases) - matched,
        "status_accuracy": sum(r["expected_status"] == r["observed_status"] for r in results)
        / len(cases),
        "expected_status_counts": dict(sorted(expected_counts.items())),
        "observed_status_counts": dict(sorted(observed_counts.items())),
        "false_accepts": sum(
            r["observed_status"] == "pass" and r["expected_status"] != "pass" for r in results
        ),
        "false_rejects": sum(
            r["observed_status"] != "pass" and r["expected_status"] == "pass" for r in results
        ),
        "by_category": by_category,
        "results": results,
        "corpus_sha256": fingerprint(payload),
        "fixture_provenance": "caller-supplied-labelled-corpus",
        "live_provider_requests": 0,
    }
    add_metrics(result, observations)
    if measure_latency:
        values = sorted(r["elapsed_ns"] for r in results)
        result["latency_ns"] = {
            "measurement": "single process per-case evaluator wall time; includes selected local file I/O",
            "samples": len(values),
            "min": min(values),
            "p50": values[(len(values) - 1) // 2],
            "p95": values[math.ceil(len(values) * 0.95) - 1],
            "max": max(values),
        }
    return result


def add_metrics(result, observations):
    """Extend the common outcome report with this project's measured quantities."""
    from copy import deepcopy

    from .importers import import_events, replay

    reductions = []
    eligible = reproduced = 0
    for case, report in observations:
        if case["expected_status"] == "pass":
            eligible += 1
            reproduced += int(report is not None and report["passed"])
        if report is None or not report["passed"]:
            continue
        original = case["input"]
        ids = set(report["minimized_event_ids"])
        retained = [event for event in original["events"] if event["id"] in ids]
        minimized = deepcopy(original)
        minimized["events"] = retained
        normalized, unsupported = import_events(original["trace_profile"], retained)
        minimized["stub_registry_sha256"] = fingerprint(normalized)
        replayed = replay(normalized, original["initial_state"])
        signature_preserved = (
            replayed["failure"] == report["original_replay"]["failure"] and not unsupported
        )
        before = len(
            json.dumps(original, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        )
        after = len(
            json.dumps(
                minimized, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode()
        )
        reductions.append(
            {
                "id": case["id"],
                "source_events": len(original["events"]),
                "retained_events": len(retained),
                "source_bundle_json_bytes": before,
                "minimized_bundle_json_bytes": after,
                "bundle_json_byte_reduction": (before - after) / before,
                "failure_signature_preserved": signature_preserved,
            }
        )
    result["reproduction"] = {
        "eligible_recordings": eligible,
        "reproduced": reproduced,
        "rate": reproduced / eligible if eligible else None,
        "excluded_cases": "intentionally malformed, tampered or non-reproducing negative controls",
    }
    result["minimization_receipts"] = reductions
    before = sum(r["source_bundle_json_bytes"] for r in reductions)
    after = sum(r["minimized_bundle_json_bytes"] for r in reductions)
    result["aggregate_bundle_json_bytes"] = {
        "before": before,
        "after": after,
        "reduction": (before - after) / before if before else None,
        "measurement": "canonical JSON envelope bytes; referenced external file bytes unchanged and excluded",
    }
    result["no_minimization_baseline"] = {
        "retained_events": sum(r["source_events"] for r in reductions),
        "json_byte_reduction": 0,
    }
    result["passed"] = result["passed"] and all(
        r["failure_signature_preserved"] for r in reductions
    )
