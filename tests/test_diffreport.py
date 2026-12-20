from __future__ import annotations

import tempfile
import unittest
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

from depthproof.diff import diff_files
from depthproof.diffreport import render_diff_html
from depthproof.service import load_document
from tests.helpers import las_text
from tests.test_cli import run_cli


class TagCheck(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)


def write_pair(tmp, ref_text, cand_text):
    ref = Path(tmp) / "ref.las"
    cand = Path(tmp) / "cand.las"
    ref.write_bytes(ref_text.encode("ascii"))
    cand.write_bytes(cand_text.encode("ascii"))
    return ref, cand


def render_pair(ref_path, cand_path, tolerance=Decimal(0)):
    result = diff_files(str(ref_path), str(cand_path), tolerance_text=str(tolerance))
    ref_doc = load_document(str(ref_path))
    cand_doc = load_document(str(cand_path))
    return render_diff_html(ref_doc, cand_doc, result, tolerance), result


class DiffReportTests(unittest.TestCase):
    def test_overlay_report_is_wellformed_and_selfcontained(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref, cand = write_pair(tmp, las_text(), las_text())
            html, _result = render_pair(ref, cand)
        parser = TagCheck()
        parser.feed(html)
        self.assertIn("svg", parser.tags)
        self.assertNotIn("<script", html)
        self.assertNotIn("https://", html)
        self.assertIn("reference", html)
        self.assertIn("candidate", html)

    def test_index_curve_is_not_plotted_as_a_track(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref, cand = write_pair(tmp, las_text(), las_text())
            html, _ = render_pair(ref, cand)
        self.assertNotIn('aria-label="diff DEPT"', html)
        self.assertIn('aria-label="diff GR"', html)

    def test_numeric_and_null_differences_are_marked(self):
        with tempfile.TemporaryDirectory() as tmp:
            changed = las_text().replace(" 100.5 11", " 100.5 11.4").replace(
                " 101 12", " 101 -999.25"
            )
            # rows in helper use format_value: 101.0 renders as 101
            if "101 -999.25" not in changed:
                changed = las_text().replace(" 100.5 11", " 100.5 11.4").replace(
                    " 101.0 12", " 101.0 -999.25"
                )
            ref, cand = write_pair(tmp, las_text(), changed)
            html, result = render_pair(ref, cand)
        self.assertEqual("different", result["status"])
        self.assertIn("difference", html)
        # red difference markers present in the GR track
        self.assertIn("#e5484d", html)

    def test_identical_files_report_zero_differences(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref, cand = write_pair(tmp, las_text(), las_text())
            html, result = render_pair(ref, cand)
        self.assertEqual("same", result["status"])
        self.assertIn("0 value differences", html)

    def test_tolerance_hides_small_differences_in_plot_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            changed = las_text().replace(" 100.5 11", " 100.5 11.2")
            ref, cand = write_pair(tmp, las_text(), changed)
            html_zero, _ = render_pair(ref, cand, Decimal(0))
            html_tol, _ = render_pair(ref, cand, Decimal("0.5"))
        self.assertIn("1 value difference", html_zero)
        self.assertIn("0 value differences", html_tol)

    def test_mismatch_indexes_cover_every_difference_not_just_examples(self):
        rows_count = 40
        rows = tuple((100.0 + 0.5 * i, 10.0 + i) for i in range(rows_count))
        base = las_text(rows=rows)
        lines = base.split("\r\n")
        # perturb every seventh row: differences beyond the 5-example cap
        for i in range(len(lines)):
            if lines[i].startswith(" 1") and " " in lines[i].strip():
                parts = lines[i].split()
                if len(parts) == 2 and int(float(parts[1])) % 7 == 0:
                    parts[1] = str(float(parts[1]) + 5)
                    lines[i] = " " + " ".join(parts)
        changed = "\r\n".join(lines)
        with tempfile.TemporaryDirectory() as tmp:
            ref, cand = write_pair(tmp, base, changed)
            result = diff_files(str(ref), str(cand))
            channel = result["differences"]["channels"][0]
            plotted = channel["numericMismatches"]
        self.assertGreaterEqual(plotted, 5)
        self.assertGreater(plotted, len(channel["examples"]))

    def test_cli_diff_report_writes_file_and_preserves_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref, cand = write_pair(tmp, las_text(), las_text())
            out = Path(tmp) / "diff.html"
            result = run_cli("diff", str(ref), str(cand), "--report", str(out))
            self.assertEqual(0, result.returncode)
            self.assertTrue(out.exists())
            self.assertIn(b"overlay", out.read_bytes().lower())

    def test_cli_diff_report_rejected_for_stdin(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / "ref.las"
            ref.write_bytes(las_text().encode("ascii"))
            out = Path(tmp) / "diff.html"
            result = run_cli(
                "diff",
                "-",
                str(ref),
                "--report",
                str(out),
                input_bytes=las_text().encode("ascii"),
            )
            self.assertEqual(2, result.returncode)
            self.assertNotIn(b"Traceback", result.stderr)

    def test_output_is_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref, cand = write_pair(tmp, las_text(), las_text())
            first, _ = render_pair(ref, cand)
            second, _ = render_pair(ref, cand)
        self.assertEqual(first, second)

    def test_inventory_notes_for_curves_only_in_one_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            from tests.helpers import three_curve_text

            ref, cand = write_pair(tmp, three_curve_text(), las_text())
            html, _ = render_pair(ref, cand)
        self.assertIn("only in reference", html)


if __name__ == "__main__":
    unittest.main()
