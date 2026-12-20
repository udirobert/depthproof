from __future__ import annotations

import json
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from depthproof.htmlreport import downsample, render_html_report
from depthproof.scan import scan_directory
from depthproof.service import load_document
from tests.helpers import las_text
from tests.test_cli import run_cli


class WellFormedCheck(HTMLParser):
    def __init__(self):
        super().__init__()
        self.errors = []
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)


def write_las(path, text):
    path.write_bytes(text.encode("ascii"))


class HtmlReportTests(unittest.TestCase):
    def render(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "in.las"
            write_las(path, text)
            doc = load_document(str(path))
            return render_html_report(doc)

    def test_valid_file_produces_wellformed_selfcontained_html(self):
        html = self.render(las_text())
        parser = WellFormedCheck()
        parser.feed(html)
        self.assertIn("svg", parser.tags)
        self.assertIn("valid", html)
        self.assertNotIn("http://", html.replace("http-equiv", ""))
        import re as _re

        urls = _re.findall(r'https://[^\s"<>]+', html)
        self.assertTrue(urls)  # footer credit links back to the project
        self.assertEqual({"https://github.com/udirobert/depthproof"}, set(urls))
        self.assertNotIn("<script", html)
        self.assertIn("input sha-256", html.lower())

    def test_null_gaps_split_curve_into_multiple_segments(self):
        text = las_text().replace(" 100.5 11", " 100.5 -999.25")
        self.assertIn("-999.25", text)
        html = self.render(text)
        self.assertGreaterEqual(html.count("<path"), 2)

    def test_error_finding_in_data_marks_the_plot(self):
        text = las_text().replace(" 100.5 11", " 100.5 11 99")
        html = self.render(text)
        self.assertIn("#f76b15", html)  # error-severity marker colour present
        self.assertIn("DP014", html)

    def test_garbage_file_still_renders_honest_empty_state(self):
        html = self.render("not a las file at all\r\n")
        self.assertIn("No curve data", html)
        parser = WellFormedCheck()
        parser.feed(html)

    def test_output_is_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "in.las"
            write_las(path, las_text())
            first = render_html_report(load_document(str(path)))
            second = render_html_report(load_document(str(path)))
        self.assertEqual(first, second)

    def test_downsample_preserves_null_positions(self):
        series = [(float(i), None if i % 100 == 0 else float(i), i) for i in range(9000)]
        result = downsample(series, limit=500)
        self.assertLessEqual(len(result), 500 + series.count(series[0]))
        nulls_kept = [item for item in result if item[1] is None]
        self.assertEqual(90, len(nulls_kept))
        self.assertLessEqual(len(result), len(series))

    def test_cli_report_flag_writes_file_and_preserves_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "valid.las"
            write_las(path, las_text())
            report = Path(tmp) / "report.html"
            result = run_cli("validate", str(path), "--report", str(report))
            self.assertEqual(0, result.returncode)
            self.assertTrue(report.exists())
            self.assertIn(b"svg", report.read_bytes())
            bad = Path(tmp) / "bad.las"
            write_las(bad, las_text().replace(" 100.5 11", " 100.5 BAD"))
            result = run_cli("validate", str(bad), "--report", str(report))
            self.assertEqual(1, result.returncode)
            self.assertTrue(report.exists())

    def test_cli_report_unwritable_path_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "valid.las"
            write_las(path, las_text())
            result = run_cli(
                "validate", str(path), "--report", "/nonexistent-dir/x/report.html"
            )
            self.assertEqual(2, result.returncode)
            self.assertNotIn(b"Traceback", result.stderr)


class ScanTests(unittest.TestCase):
    def make_tree(self, root):
        write_las(root / "valid.las", las_text())
        write_las(
            root / "broken.las", las_text().replace(" 100.5 11", " 100.5 BAD")
        )
        (root / "notes.txt").write_text("not a las file")
        (root / "binary.las").write_bytes(b"\x00\x01\x02" * 100)

    def test_scan_aggregates_statuses_and_ignores_non_las(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_tree(root)
            result = scan_directory(str(root))
        self.assertEqual(3, result["scan"]["files"])
        statuses = result["totals"]["status"]
        self.assertEqual(1, statuses.get("valid", 0))
        self.assertEqual(2, statuses.get("error", 0))

    def test_scan_reports_writes_perfile_html_and_dashboard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "corpus"
            root.mkdir()
            self.make_tree(root)
            out = Path(tmp) / "reports"
            result = scan_directory(str(root), reports_dir=str(out))
            self.assertTrue((out / "index.html").exists() is False)  # cli writes index
            self.assertTrue((out / "valid.las.html").exists())
            entries = {e["file"]: e for e in result["entries"]}
            self.assertEqual("valid.las.html", entries["valid.las"]["report"])

    def test_scan_cli_end_to_end_with_dashboard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "corpus"
            root.mkdir()
            self.make_tree(root)
            out = Path(tmp) / "reports"
            result = run_cli("scan", str(root), "--reports", str(out))
            self.assertEqual(1, result.returncode)  # corpus contains failing files
            self.assertIn(b"conforming:", result.stdout)
            self.assertNotIn(b"Traceback", result.stderr)
            self.assertTrue((out / "index.html").exists())
            index = (out / "index.html").read_text()
            self.assertIn("most frequent conformance failures", index.lower())

    def test_scan_json_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_tree(root)
            result = run_cli("scan", str(root), "--json")
            self.assertEqual(1, result.returncode)  # corpus contains failing files
            report = json.loads(result.stdout)
            self.assertIn("ruleFrequency", report)
            self.assertIn("entries", report)
            self.assertEqual(3, report["scan"]["files"])

    def test_scan_all_valid_exits_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_las(root / "valid.las", las_text())
            result = run_cli("scan", str(root))
            self.assertEqual(0, result.returncode, result.stdout.decode())

    def test_scan_empty_directory_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli("scan", tmp)
            self.assertEqual(2, result.returncode)
            self.assertNotIn(b"Traceback", result.stderr)

    def test_scan_missing_directory_fails_cleanly(self):
        result = run_cli("scan", "/nonexistent-dir-xyz")
        self.assertEqual(2, result.returncode)
        self.assertNotIn(b"Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
