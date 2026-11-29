import json
import os
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from offline_agent_incident.core import evaluate

ROOT = Path(__file__).resolve().parents[1]


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads((ROOT / "examples" / "sample.json").read_text())

    def run_cli(self, source, output=None):
        command = [sys.executable, "-m", "offline_agent_incident", "--input", str(source)]
        if output:
            command.extend(["--output", str(output)])
        environment = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        return subprocess.run(command, capture_output=True, text=True, env=environment)

    def test_documented_negative_cli_exit(self):
        run = self.run_cli(ROOT / "examples" / "negative.json")
        self.assertEqual(run.returncode, 1, run.stdout + run.stderr)

    def test_json_exponent_overflow_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "overflow.json"
            source.write_text(json.dumps(self.fixture)[:-1] + ', "extra": 1e400}')
            self.assertEqual(self.run_cli(source).returncode, 2)

    def test_json_nan_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "nan.json"
            source.write_text(json.dumps(self.fixture)[:-1] + ', "extra": NaN}')
            self.assertEqual(self.run_cli(source).returncode, 2)

    def test_original_fixture_passes(self):
        self.assertTrue(evaluate(self.fixture)["passed"])

    def test_cli_and_core_agree(self):
        run = self.run_cli(ROOT / "examples" / "sample.json")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), evaluate(self.fixture))

    def test_invalid_input_preserves_existing_output(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "invalid.json"
            output = Path(folder) / "report.json"
            source.write_text("{invalid-json")
            output.write_text("previous")
            run = self.run_cli(source, output)
            self.assertEqual(run.returncode, 2)
            self.assertEqual(output.read_text(), "previous")

    def test_duplicate_json_keys_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "duplicate.json"
            source.write_text('{"x": 1, "x": 2}')
            self.assertEqual(self.run_cli(source).returncode, 2)

    def test_input_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "sample.json"
            original = json.dumps(self.fixture)
            source.write_text(original)
            self.assertEqual(self.run_cli(source, source).returncode, 2)
            self.assertEqual(source.read_text(), original)

    def test_expected_failure_mismatch(self):
        payload = deepcopy(self.fixture)
        payload["expected_failure"] = "denied"
        self.assertFalse(evaluate(payload)["passed"])

    def test_replay_stops_at_failure(self):
        result = evaluate(self.fixture)
        self.assertEqual(result["replayed_step_ids"], ["retrieve", "tool"])

    def test_duplicate_step_ids_rejected(self):
        payload = deepcopy(self.fixture)
        payload["steps"][1]["id"] = "retrieve"
        with self.assertRaises(ValueError):
            evaluate(payload)


if __name__ == "__main__":
    unittest.main()
