"""Filesystem boundary, tamper detection and deterministic state-replay regressions."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from offline_agent_incident.artifacts import read_artifact
from offline_agent_incident.bundle import digest
from offline_agent_incident.core import evaluate

ROOT = Path(__file__).resolve().parents[1]


class DayTwoTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads((ROOT / "examples/day2.json").read_text())
        self.root = ROOT / "examples"

    def test_replay_is_deterministic_with_state_hashes(self):
        first = evaluate(self.payload, root=self.root)
        self.assertTrue(first["passed"])
        self.assertEqual(first, evaluate(self.payload, root=self.root))
        self.assertEqual(first["final_state_sha256"], digest({"attempt": 1, "retrieved": True}))
        self.assertEqual(first["external_effects"], 0)
        self.assertNotIn("original synthetic incident", json.dumps(first))

    def test_input_tamper_and_length_mismatch_skip_replay(self):
        for key, value in [("sha256", "0" * 64), ("bytes", 0)]:
            row = deepcopy(self.payload)
            row["inputs"][0][key] = value
            result = evaluate(row, root=self.root)
            self.assertFalse(result["passed"])
            self.assertEqual(result["replayed_steps"], [])

    def test_initial_state_tamper_skips_replay(self):
        self.payload["initial_state"]["attempt"] = 9
        self.assertEqual(
            evaluate(self.payload, root=self.root)["replay_skipped"], "integrity_failure"
        )

    def test_unknown_stub_and_duplicate_ids_rejected(self):
        for update in [
            lambda p: p["steps"][0].update(stub="missing"),
            lambda p: p["steps"][1].update(id="retrieve"),
        ]:
            row = deepcopy(self.payload)
            update(row)
            with self.assertRaises(ValueError):
                evaluate(row, root=self.root)

    def test_no_stub_command_execution_fields(self):
        self.payload["stubs"][0]["command"] = "must never run"
        with self.assertRaises(ValueError):
            evaluate(self.payload, root=self.root)

    def test_wrong_failure_category_fails(self):
        self.payload["expected_failure"] = "denied"
        self.assertFalse(evaluate(self.payload, root=self.root)["passed"])

    def test_traversal_and_windows_paths_rejected(self):
        for path in ["../outside", "/etc/passwd", "a/../b", "a//b", "a/./b", "C:\\data", "a\\b"]:
            with self.assertRaises(ValueError):
                read_artifact(self.root, path)

    def test_symlink_and_directory_escape_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "file").write_text("synthetic")
            (root / "link").symlink_to(root / "file")
            (root / "folder").mkdir()
            (root / "dirlink").symlink_to(root / "folder", target_is_directory=True)
            for path in ["link", "dirlink/file", "folder"]:
                with self.assertRaises((ValueError, OSError)):
                    read_artifact(root, path)

    def test_size_limit_and_non_utf8_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "large").write_bytes(b"x" * 65537)
            (root / "binary").write_bytes(b"\xff")
            for path in ["large", "binary"]:
                with self.assertRaises((ValueError, UnicodeError)):
                    read_artifact(root, path)

    def test_unknown_manifest_and_boolean_size_rejected(self):
        self.payload["inputs"][0]["bytes"] = True
        with self.assertRaises(ValueError):
            evaluate(self.payload, root=self.root)

    def test_canonical_hash_ignores_object_order_not_values(self):
        self.assertEqual(digest({"x": 1, "y": True}), digest({"y": True, "x": 1}))
        self.assertNotEqual(digest({"x": 1}), digest({"x": True}))

    def test_requires_selected_root(self):
        with self.assertRaises(ValueError):
            evaluate(self.payload)
