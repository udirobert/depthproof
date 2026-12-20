from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import las_text


def run_cli(*args, input_bytes=None):
    return subprocess.run(
        [sys.executable, "-m", "depthproof", *args],
        input=input_bytes,
        capture_output=True,
        check=False,
        cwd=Path(__file__).resolve().parents[1],
        timeout=10,
    )


class CliTests(unittest.TestCase):
    def test_validate_valid_file_exits_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "valid.las"
            path.write_bytes(las_text().encode("ascii"))
            result = run_cli("validate", str(path))
        self.assertEqual(
            0, result.returncode, result.stderr.decode() + result.stdout.decode()
        )
        self.assertIn(b"VALID", result.stdout)
        self.assertNotIn(b"Traceback", result.stderr)

    def test_validate_malformed_file_exits_one_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.las"
            path.write_bytes(
                las_text().replace(" 100.5 11", " 100.5 BAD").encode("ascii")
            )
            result = run_cli("validate", str(path))
        self.assertEqual(1, result.returncode)
        self.assertIn(b"DP015", result.stdout)
        self.assertNotIn(b"Traceback", result.stderr)
        self.assertEqual(b"", result.stderr)

    def test_missing_file_exits_two_cleanly(self):
        result = run_cli("validate", "does-not-exist.las")
        self.assertEqual(2, result.returncode)
        self.assertIn(b"DP000", result.stdout)
        self.assertNotIn(b"Traceback", result.stderr)

    def test_json_report_has_stable_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "valid.las"
            path.write_bytes(las_text().encode("ascii"))
            result = run_cli("validate", str(path), "--json")
        self.assertEqual(0, result.returncode)
        report = json.loads(result.stdout)
        self.assertEqual("depthproof", report["tool"]["name"])
        self.assertEqual("valid", report["status"])
        self.assertEqual(3, report["summary"]["rowCount"])
        self.assertIn("sha256", report["input"])
        self.assertIn("ruleCatalog", report)

    def test_stdin_input_is_supported(self):
        result = run_cli("validate", "-", input_bytes=las_text().encode("ascii"))
        self.assertEqual(0, result.returncode)
        self.assertIn(b"source: -", result.stdout)

    def test_strict_turns_warnings_into_nonzero(self):
        data = las_text(newline="\n").encode("ascii")
        result = run_cli("validate", "-", "--strict", input_bytes=data)
        self.assertEqual(1, result.returncode)
        self.assertIn(b"WARNING", result.stdout)
        json_result = run_cli("validate", "-", "--strict", "--json", input_bytes=data)
        self.assertEqual(1, json_result.returncode)
        self.assertIn(b'"status": "error"', json_result.stdout)

    def test_diff_identical_exits_zero_and_different_exits_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            left = Path(tmp) / "left.las"
            right = Path(tmp) / "right.las"
            left.write_bytes(las_text().encode("ascii"))
            right.write_bytes(las_text().encode("ascii"))
            same = run_cli("diff", str(left), str(right))
            right.write_bytes(
                las_text().replace(" 100.5 11", " 100.5 12").encode("ascii")
            )
            different = run_cli("diff", str(left), str(right))
        self.assertEqual(0, same.returncode, same.stdout.decode())
        self.assertIn(b"DIFF: SAME", same.stdout.upper())
        self.assertEqual(1, different.returncode)
        self.assertIn(b"DIFFERENT", different.stdout.upper())

    def test_diff_rejects_stdin_for_both_inputs(self):
        result = run_cli("diff", "-", "-", input_bytes=las_text().encode("ascii"))
        self.assertEqual(2, result.returncode)
        self.assertIn(b"one stdin stream", result.stdout)
        self.assertNotIn(b"Traceback", result.stderr)

    def test_rules_json_is_machine_readable(self):
        result = run_cli("rules", "--json")
        self.assertEqual(0, result.returncode)
        catalog = json.loads(result.stdout)
        self.assertTrue(any(item["id"] == "invalid-number" for item in catalog))

    def test_human_color_wraps_severity_and_strips_to_plain(self):
        import re

        from depthproof.report import render_validation_human
        from depthproof.service import load_document

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.las"
            write_path = path.write_bytes(
                las_text().replace(" 100.5 11", " 100.5 BAD").encode("ascii")
            )
            self.assertIsNotNone(write_path)
            doc = load_document(str(path))
        plain = render_validation_human(doc)
        colored = render_validation_human(doc, color=True)
        self.assertIn("\x1b[31mERROR\x1b[0m", colored)
        self.assertEqual(plain, re.sub(r"\x1b\[[0-9;]*m", "", colored))
        self.assertIn("full SHA-256 values are in --json", plain)

    def test_diff_human_labels_fingerprints_pre_tolerance(self):
        from depthproof.diff import diff_files, render_diff_human

        with tempfile.TemporaryDirectory() as tmp:
            left = Path(tmp) / "left.las"
            right = Path(tmp) / "right.las"
            left.write_bytes(las_text().encode("ascii"))
            right.write_bytes(
                las_text().replace(" 100.5 11", " 100.5 11.4").encode("ascii")
            )
            result = diff_files(str(left), str(right), tolerance_text="0.5")
            text = render_diff_human(result)
        self.assertIn("SAME", text)
        self.assertIn("exact semantic fingerprints (pre-tolerance): different", text)

    def test_empty_stdin_is_fatal_report_not_traceback(self):
        result = run_cli("validate", "-", input_bytes=b"")
        self.assertEqual(1, result.returncode)
        self.assertIn(b"DP029", result.stdout)
        self.assertNotIn(b"DP001", result.stdout)
        self.assertIn(b"unavailable", result.stdout)
        self.assertNotIn(b"Traceback", result.stderr)

    def test_reference_validation_matches_golden_snapshot(self):
        result = run_cli("validate", "fixtures/pair/reference.las", "--json")
        self.assertEqual(0, result.returncode, result.stdout.decode())
        report = json.loads(result.stdout)
        subset = {
            "status": report["status"],
            "counts": report["counts"],
            "input": {
                key: report["input"][key] for key in ("bytes", "lines", "sha256")
            },
            "summary": report["summary"],
            "findings": report["findings"],
            "suppressedFindingCounts": report["suppressedFindingCounts"],
        }
        golden_path = (
            Path(__file__).resolve().parents[1]
            / "tests"
            / "golden"
            / "reference_validation.json"
        )
        self.assertEqual(json.loads(golden_path.read_text()), subset)

    def test_bundled_valid_wrapped_fixture_exits_zero(self):
        result = run_cli("validate", "fixtures/wrapped/valid_wrapped.las")
        self.assertEqual(
            0, result.returncode, result.stderr.decode() + result.stdout.decode()
        )
        self.assertIn(b"wrap YES", result.stdout)

    def test_bundled_real_excerpt_validates_with_only_line_ending_warning(self):
        result = run_cli(
            "validate", "fixtures/wvges/4700101200-excerpt.las", "--json"
        )
        self.assertEqual(0, result.returncode, result.stdout.decode())
        report = json.loads(result.stdout)
        self.assertEqual("valid-with-warnings", report["status"])
        self.assertEqual(
            {"nonstandard-line-ending"},
            {finding["rule"] for finding in report["findings"]},
        )


if __name__ == "__main__":
    unittest.main()
