"""Independent export checks detect file drift and replay-identity disagreement."""

import json
import tempfile
import unittest
from pathlib import Path

from offline_agent_incident.export import export_bundle
from offline_agent_incident.inventory import verify_bundle

ROOT = Path(__file__).resolve().parents[1]


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bundle = Path(self.temp.name) / "bundle"
        payload = json.loads((ROOT / "examples/day5.json").read_text())
        export_bundle(payload, ROOT / "examples", self.bundle)

    def test_independent_verification(self):
        report = verify_bundle(self.bundle)
        self.assertTrue(report["passed"])
        self.assertFalse(report["signature_verified"])
        self.assertEqual(report["external_tool_calls"], 0)

    def test_manifest_tamper(self):
        (self.bundle / "manifest.json").write_text("{}")
        self.assertEqual(verify_bundle(self.bundle)["reason"], "content_mismatch")

    def test_disclosure_tamper(self):
        (self.bundle / "disclosure.json").write_text("{}")
        self.assertFalse(verify_bundle(self.bundle)["passed"])

    def test_missing_and_added_files(self):
        (self.bundle / "unlisted.txt").write_text("synthetic")
        self.assertEqual(verify_bundle(self.bundle)["reason"], "file_set_mismatch")
        (self.bundle / "unlisted.txt").unlink()
        (self.bundle / "disclosure.json").unlink()
        self.assertEqual(verify_bundle(self.bundle)["reason"], "file_set_mismatch")

    def test_input_tamper(self):
        next((self.bundle / "inputs").iterdir()).write_text("changed")
        self.assertFalse(verify_bundle(self.bundle)["passed"])

    def test_signature_mismatch_even_with_matching_file_hashes(self):
        path = self.bundle / "inventory.json"
        inventory = json.loads(path.read_text())
        inventory["failure_signature"] = {"id": "other", "outcome": "timeout"}
        path.write_text(json.dumps(inventory))
        self.assertFalse(verify_bundle(self.bundle)["passed"])

    def test_duplicate_inventory_paths(self):
        path = self.bundle / "inventory.json"
        inventory = json.loads(path.read_text())
        inventory["files"].append(inventory["files"][0])
        path.write_text(json.dumps(inventory))
        with self.assertRaises(ValueError):
            verify_bundle(self.bundle)

    def test_symlink_and_hardlink_rejected(self):
        link = self.bundle / "linked"
        link.symlink_to("manifest.json")
        with self.assertRaises((ValueError, OSError)):
            verify_bundle(self.bundle)
        link.unlink()
        link.hardlink_to(self.bundle / "manifest.json")
        with self.assertRaises(ValueError):
            verify_bundle(self.bundle)

    def test_duplicate_json_inventory_rejected(self):
        (self.bundle / "inventory.json").write_text('{"files":[],"files":[]}')
        with self.assertRaises(ValueError):
            verify_bundle(self.bundle)
