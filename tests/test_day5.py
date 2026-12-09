"""Release inventory must detect tampering, missing files and corpus drift."""

import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "release_manifest", ROOT / "tools/release_manifest.py"
)
manifest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(manifest)


class ReleaseTests(unittest.TestCase):
    def test_shipped_fixture_inventory_matches(self):
        self.assertTrue(manifest.validate(ROOT)["passed"])

    def test_tampered_fixture_is_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("examples", "benchmarks", "release"):
                shutil.copytree(ROOT / name, root / name)
            (root / "examples/day5.json").write_text("{}")
            with self.assertRaises(ValueError):
                manifest.validate(root)

    def test_uninventoried_file_is_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("examples", "benchmarks", "release"):
                shutil.copytree(ROOT / name, root / name)
            (root / "examples/unreviewed.json").write_text("{}")
            with self.assertRaises(ValueError):
                manifest.validate(root)

    def test_corpus_denominators_not_inferred_from_status_only(self):
        row = json.loads((ROOT / "release/fixture-manifest.json").read_text())
        self.assertEqual(row["corpus"]["cases"], sum(row["corpus"]["status_counts"].values()))
        self.assertEqual(row["corpus"]["cases"], row["corpus"]["matched_cases"])

    def test_release_versions_match(self):
        matrix = json.loads((ROOT / "release/profile-matrix.json").read_text())
        self.assertEqual(matrix["release_version"], "0.5.0rc2")
        self.assertIn("version = 0.5.0rc2", (ROOT / "setup.cfg").read_text())


class ExportTests(unittest.TestCase):
    def source(self):
        return json.loads((ROOT / "examples/day5.json").read_text())

    def test_export_preserves_failure_and_discloses_retention(self):
        from offline_agent_incident.core import evaluate
        from offline_agent_incident.export import export_bundle

        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "bundle"
            receipt = export_bundle(self.source(), ROOT / "examples", destination)
            self.assertTrue(receipt["passed"])
            self.assertTrue(receipt["failure_signature_preserved"])
            self.assertFalse(receipt["disclosure"]["automatic_redaction"])
            exported = json.loads((destination / "manifest.json").read_text())
            self.assertEqual(len(exported["events"]), 2)
            self.assertTrue(evaluate(exported, root=destination)["passed"])

    def test_existing_destination_is_untouched(self):
        from offline_agent_incident.export import export_bundle

        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp)
            (destination / "keep").write_text("keep")
            with self.assertRaises(ValueError):
                export_bundle(self.source(), ROOT / "examples", destination)
            self.assertEqual((destination / "keep").read_text(), "keep")

    def test_tampered_and_nonreproducible_inputs_publish_nothing(self):
        from offline_agent_incident.export import export_bundle

        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "bundle"
            source = self.source()
            source["inputs"][0]["sha256"] = "0" * 64
            r = export_bundle(source, ROOT / "examples", destination)
            self.assertFalse(r["exported"])
            self.assertFalse(destination.exists())

    def test_partial_write_failure_cleans_only_new_directory(self):
        from unittest.mock import patch

        from offline_agent_incident.export import export_bundle

        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "bundle"
            with patch.object(Path, "write_bytes", side_effect=OSError("synthetic disk error")):
                with self.assertRaises(OSError):
                    export_bundle(self.source(), ROOT / "examples", destination)
            self.assertFalse(destination.exists())

    def test_export_retains_sensitive_payload_instead_of_claiming_redaction(self):
        from offline_agent_incident.bundle import digest
        from offline_agent_incident.export import export_bundle

        with tempfile.TemporaryDirectory() as temp:
            source = self.source()
            source["initial_state"]["secret"] = "SYNTHETIC_EXPORT_PRIVATE"
            source["initial_state_sha256"] = digest(source["initial_state"])
            destination = Path(temp) / "bundle"
            receipt = export_bundle(source, ROOT / "examples", destination)
            self.assertIn("SYNTHETIC_EXPORT_PRIVATE", (destination / "manifest.json").read_text())
            self.assertNotIn("SYNTHETIC_EXPORT_PRIVATE", json.dumps(receipt))
            self.assertFalse(receipt["disclosure"]["automatic_redaction"])
