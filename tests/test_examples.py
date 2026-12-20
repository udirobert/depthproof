"""The README claims the committed example reports reproduce byte-exactly.

If this test fails after a version bump or renderer change, run
scripts/regenerate_examples.py and commit the refreshed artifacts.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REAL = "examples/wvges-4700101200.las"
REPROCESSED = "examples/wvges-4700101200-reprocessed.las"


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "depthproof", *args],
        capture_output=True,
        check=False,
        cwd=PROJECT_ROOT,
        timeout=60,
    )


class ExampleReproductionTests(unittest.TestCase):
    def test_validation_report_reproduces_byte_exactly(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.html"
            result = run_cli("validate", REAL, "--report", str(out))
            self.assertEqual(0, result.returncode)
            committed = (PROJECT_ROOT / "examples/wvges-4700101200.report.html").read_bytes()
            self.assertEqual(committed, out.read_bytes())

    def test_diff_report_reproduces_byte_exactly(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "diff.html"
            result = run_cli("diff", REAL, REPROCESSED, "--report", str(out))
            self.assertEqual(1, result.returncode)  # files differ by design
            committed = (PROJECT_ROOT / "examples/wvges-4700101200.diff.html").read_bytes()
            self.assertEqual(committed, out.read_bytes())

    def test_reprocessed_pair_diff_isolates_exactly_two_changes(self):
        result = run_cli("diff", REAL, REPROCESSED, "--json")
        self.assertEqual(1, result.returncode)
        import json

        report = json.loads(result.stdout)
        channels = {
            c["curve"]: c for c in report["differences"]["channels"]
        }
        self.assertEqual(1, channels["GR"]["numericMismatches"])
        self.assertEqual(0, channels["GR"]["nullMismatches"])
        self.assertEqual(0, channels["RHOB"]["numericMismatches"])
        self.assertEqual(1, channels["RHOB"]["nullMismatches"])
        self.assertEqual(0, channels["CALI"]["numericMismatches"])
        self.assertEqual(0, channels["DPHI"]["numericMismatches"])
        self.assertEqual("12.5", channels["GR"]["maxDifference"])


if __name__ == "__main__":
    unittest.main()
