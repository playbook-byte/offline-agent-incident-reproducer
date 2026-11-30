"""Import, pinned replay and state-dependent minimization contracts."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from offline_agent_incident.bundle import digest
from offline_agent_incident.core import evaluate
from offline_agent_incident.importers import import_events, replay

ROOT = Path(__file__).resolve().parents[1]


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.p = json.loads((ROOT / "examples/day3.json").read_text())
        self.root = ROOT / "examples"

    def pin(self):
        self.p["stub_registry_sha256"] = digest(
            import_events(self.p["trace_profile"], self.p["events"])[0]
        )

    def test_failure_and_required_preparation_preserved(self):
        r = evaluate(self.p, root=self.root)
        self.assertTrue(r["passed"])
        self.assertEqual(r["minimized_event_ids"], ["prepare", "fail"])
        self.assertEqual(r["original_replay"]["failure"], r["minimized_replay"]["failure"])
        self.assertTrue(r["deletion_one_minimal"])

    def test_actual_deletion_one_minimal(self):
        r = evaluate(self.p, root=self.root)
        events = import_events(self.p["trace_profile"], self.p["events"])[0]
        selected = [e for e in events if e["id"] in r["minimized_event_ids"]]
        for i in range(len(selected)):
            self.assertNotEqual(
                replay(selected[:i] + selected[i + 1 :], self.p["initial_state"])["failure"],
                r["original_replay"]["failure"],
            )

    def test_repeatable_report_and_no_input_mutation(self):
        original = deepcopy(self.p)
        self.assertEqual(evaluate(self.p, root=self.root), evaluate(self.p, root=self.root))
        self.assertEqual(self.p, original)

    def test_state_dependency_without_explicit_edge_is_preserved(self):
        self.p["events"][2]["requires"] = []
        self.pin()
        self.assertEqual(
            evaluate(self.p, root=self.root)["minimized_event_ids"], ["prepare", "fail"]
        )

    def test_typed_state_guard(self):
        self.p["events"][1]["requires_state"] = {"attempt": False}
        self.pin()
        self.assertFalse(evaluate(self.p, root=self.root)["passed"])

    def test_pin_tamper_skips(self):
        self.p["events"][2]["outcome"] = "denied"
        r = evaluate(self.p, root=self.root)
        self.assertFalse(r["passed"])
        self.assertIn("replay_skipped", r)

    def test_artifact_tamper_skips(self):
        self.p["inputs"][0]["sha256"] = "0" * 64
        self.assertFalse(evaluate(self.p, root=self.root)["passed"])

    def test_unknown_fields_preserved_as_masked_locations(self):
        self.p["events"][0]["private-command"] = "never execute"
        self.pin()
        r = evaluate(self.p, root=self.root)
        self.assertFalse(r["passed"])
        self.assertTrue(r["unsupported_fields"])
        self.assertNotIn("private-command", json.dumps(r))

    def test_mcp_pair_import_and_identity(self):
        self.p = json.loads((ROOT / "examples/day3-mcp.json").read_text())
        self.assertTrue(evaluate(self.p, root=self.root)["passed"])
        self.p["events"][0]["response"]["id"] = 99
        with self.assertRaises(ValueError):
            evaluate(self.p, root=self.root)

    def test_missing_future_and_duplicate_dependencies(self):
        for requires in [["missing"], ["fail"], ["noise", "noise"]]:
            self.p["events"][1]["requires"] = requires
            with self.assertRaises(ValueError):
                evaluate(self.p, root=self.root)

    def test_no_minimization_retains_all_events(self):
        self.p["minimize"] = False
        r = evaluate(self.p, root=self.root)
        self.assertTrue(r["passed"])
        self.assertEqual(r["minimized_events"], 4)
        self.assertFalse(r["deletion_one_minimal"])

    def test_wrong_failure_does_not_minimize(self):
        self.p["expected_failure"] = "denied"
        r = evaluate(self.p, root=self.root)
        self.assertFalse(r["passed"])
        self.assertEqual(r["minimization_attempts"], 0)

    def test_profile_and_count_limits(self):
        self.p["trace_profile"] = "unknown"
        with self.assertRaises(ValueError):
            evaluate(self.p, root=self.root)
        self.p["trace_profile"] = "recorded-state-events-v1"
        self.p["events"] *= 129
        with self.assertRaises(ValueError):
            evaluate(self.p, root=self.root)
