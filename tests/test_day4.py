"""Twenty incident cases, real minimization receipts and protected source outputs."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from offline_agent_incident.core import evaluate

ROOT = Path(__file__).resolve().parents[1]


class DayFourTests(unittest.TestCase):
    def setUp(self):
        self.p = json.loads((ROOT / "examples/day4.json").read_text())

    def test_twenty_distinct_recordings_and_expected_outcomes(self):
        self.assertEqual(len(self.p["cases"]), 20)
        self.assertEqual(len({json.dumps(c["input"], sort_keys=True) for c in self.p["cases"]}), 20)
        r = evaluate(self.p, root=ROOT / "examples")
        self.assertTrue(r["passed"], [x for x in r["results"] if not x["matched"]])
        self.assertEqual(r["reproduction"]["eligible_recordings"], 10)
        self.assertEqual(r["reproduction"]["rate"], 1)

    def test_byte_reduction_and_signature_receipts(self):
        r = evaluate(self.p, root=ROOT / "examples")
        self.assertGreater(r["aggregate_bundle_json_bytes"]["reduction"], 0)
        for receipt in r["minimization_receipts"]:
            self.assertTrue(receipt["failure_signature_preserved"])
            self.assertLess(
                receipt["minimized_bundle_json_bytes"], receipt["source_bundle_json_bytes"]
            )

    def test_sensitive_values_absent_from_aggregate_report(self):
        text = json.dumps(evaluate(self.p, root=ROOT / "examples"))
        self.assertNotIn("SYNTHETIC_INCIDENT_PRIVATE", text)
        self.assertNotIn("SYNTHETIC_TOOL_PRIVATE", text)

    def test_false_reproduction_annotation_fails(self):
        self.p["cases"][10]["expected_status"] = "pass"
        self.assertFalse(evaluate(self.p, root=ROOT / "examples")["passed"])

    def test_corpus_output_cannot_overwrite_nested_input(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "preserve.txt"
            source.write_text("preserve")
            self.p["cases"] = self.p["cases"][:1]
            self.p["cases"][0]["input"]["inputs"][0]["path"] = "preserve.txt"
            manifest = root / "corpus.json"
            manifest.write_text(json.dumps(self.p))
            env = os.environ.copy()
            env["PYTHONPATH"] = str(ROOT / "src")
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "offline_agent_incident",
                    "--input",
                    str(manifest),
                    "--output",
                    str(source),
                ],
                env=env,
                capture_output=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(source.read_text(), "preserve")

    def test_typed_guards_are_expected_non_reproduction(self):
        row = next(c for c in self.p["cases"] if c["category"] == "typed_guard_negative")
        r = evaluate(row["input"], root=ROOT / "examples")
        self.assertFalse(r["passed"])
        self.assertEqual(r["original_replay"]["blocked"], "state_guard")
