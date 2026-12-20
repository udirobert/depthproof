from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from depthproof.parser import parse_las_bytes
from depthproof.validate import validate_document
from tests.helpers import codes, las_text


def validate_text(text, **kwargs):
    return validate_document(
        parse_las_bytes(text.encode("ascii"), source="adversarial.las", **kwargs)
    )


class IndexShapeTests(unittest.TestCase):
    def test_decreasing_depth_grid_is_valid(self):
        rows = ((101.0, 1), (100.5, 2), (100.0, 3))
        text = las_text(rows=rows)
        text = text.replace(
            " STRT.FT                       100.0",
            " STRT.FT                       101.0",
        )
        text = text.replace(
            " STOP.FT                       101.0",
            " STOP.FT                       100.0",
        )
        text = text.replace(
            " STEP.FT                         0.5",
            " STEP.FT                        -0.5",
        )
        doc = validate_text(text)
        self.assertEqual([], [(f.rule, f.message) for f in doc.findings.findings])

    def test_time_index_is_not_subjected_to_depth_unit_whitelist(self):
        curve_lines = [
            " TIME.SEC                             : TIME INDEX",
            " GR  .GAPI                            : GAMMA RAY",
        ]
        text = las_text(curve_lines=curve_lines)
        text = (
            text.replace("STRT.FT", "STRT.SEC")
            .replace("STOP.FT", "STOP.SEC")
            .replace("STEP.FT", "STEP.SEC")
        )
        doc = validate_text(text)
        self.assertNotIn("invalid-index-unit", codes(doc))
        self.assertNotIn("index-unit-mismatch", codes(doc))

    def test_fixed_width_run_on_numbers_are_not_silently_repaired(self):
        text = las_text().replace(" 100.5 11", " 100.511")
        doc = validate_text(text)
        self.assertIn("data-row-width", codes(doc))

    def test_tab_is_not_a_data_column_separator(self):
        text = las_text().replace(" 100.5 11", " 100.5\t11")
        doc = validate_text(text)
        self.assertIn("invalid-character", codes(doc))
        self.assertIn("data-row-width", codes(doc))
        self.assertIn("invalid-number", codes(doc))

    def test_step_sign_mismatch_does_not_cascade_into_false_monotonic_errors(self):
        text = las_text().replace(
            " STEP.FT                         0.5",
            " STEP.FT                        -0.5",
        )
        doc = validate_text(text)
        self.assertIn("metadata-direction-mismatch", codes(doc))
        self.assertNotIn("index-not-monotonic", codes(doc))

    def test_parenthesized_null_and_comma_decimal_are_invalid_numeric_text(self):
        for bad in ("(null)", "11,5"):
            text = las_text().replace(" 100.5 11", f" 100.5 {bad}")
            doc = validate_text(text)
            self.assertIn("invalid-number", codes(doc), bad)

    def test_plus_sign_and_leading_decimal_point_are_valid_numeric_forms(self):
        text = las_text().replace(" 100.5 11", " 100.5 +.5")
        doc = validate_text(text)
        self.assertNotIn("invalid-number", codes(doc))


class StructureAdversaryTests(unittest.TestCase):
    def test_duplicate_standard_sections_are_errors(self):
        text = las_text().replace(
            "~CURVE INFORMATION", "~WELL INFORMATION\n~CURVE INFORMATION"
        )
        doc = validate_text(text)
        self.assertIn("duplicate-section", codes(doc))

    def test_nonalphabetic_section_header_is_malformed(self):
        text = las_text().replace("~WELL INFORMATION", "~1 WELL INFORMATION")
        doc = validate_text(text)
        self.assertIn("malformed-section-header", codes(doc))

    def test_lowercase_reserved_section_is_not_silently_normalized(self):
        text = las_text().replace("~WELL INFORMATION", "~wELL INFORMATION")
        doc = validate_text(text)
        self.assertIn("nonstandard-section-case", codes(doc))
        self.assertIn("missing-section", codes(doc))

    def test_tab_before_tilde_does_not_create_a_section_header(self):
        text = las_text().replace("~WELL INFORMATION", "\t~WELL INFORMATION")
        doc = validate_text(text)
        self.assertIn("invalid-character", codes(doc))
        self.assertIn("missing-section", codes(doc))

    def test_data_before_first_section_is_stray_content(self):
        text = " 100.0 11\r\n" + las_text()
        doc = validate_text(text)
        self.assertIn("stray-content", codes(doc))

    def test_high_null_ratio_is_warning(self):
        rows = ((100.0, -999.25), (100.5, -999.25), (101.0, 12.0))
        doc = validate_text(las_text(rows=rows))
        finding = next(f for f in doc.findings.findings if f.rule == "high-null-ratio")
        self.assertEqual("warning", finding.severity)
        self.assertIn("2/3", finding.message)

    def test_custom_section_is_accepted_in_permitted_position(self):
        text = las_text().replace(
            "~CURVE INFORMATION",
            "~X VENDOR\r\n arbitrary vendor text\r\n~CURVE INFORMATION",
        )
        doc = validate_text(text)
        self.assertNotIn("malformed-header-item", codes(doc))
        self.assertNotIn("section-order", codes(doc))


class ResourceAdversaryTests(unittest.TestCase):
    def test_input_above_byte_limit_is_clean_input_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "large.las"
            path.write_bytes(las_text().encode("ascii"))
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "depthproof",
                    "validate",
                    str(path),
                    "--max-bytes",
                    "100",
                ],
                cwd=Path(__file__).resolve().parents[1],
                capture_output=True,
                check=False,
                timeout=10,
            )
        self.assertEqual(2, result.returncode)
        self.assertIn(b"safety limit", result.stdout)
        self.assertNotIn(b"Traceback", result.stderr)

    def test_extremely_long_numeric_token_is_capped(self):
        token = "1" * 200
        text = las_text().replace(" 100.5 11", f" 100.5 {token}")
        doc = validate_text(text)
        self.assertIn("long-token", codes(doc))

    def test_nul_byte_does_not_confuse_line_parser(self):
        data = las_text().encode("ascii").replace(b" 100.5 11", b" 100.5 \x0011")
        doc = validate_document(parse_las_bytes(data, source="nul"))
        self.assertIn("invalid-character", codes(doc))
        self.assertTrue(
            any(
                f.rule in {"invalid-number", "data-row-width"}
                for f in doc.findings.findings
            )
        )


class TruncationSemanticsTests(unittest.TestCase):
    def test_row_limit_does_not_create_false_completion_findings(self):
        rows = tuple((100 + index * 0.5, 1.0) for index in range(6))
        text = las_text(rows=rows)
        text = text.replace(
            " STOP.FT                       101.0",
            " STOP.FT                       102.5",
        )
        doc = validate_text(text, max_rows=3)
        self.assertIn("resource-limit", codes(doc))
        self.assertNotIn("index-stop-mismatch", codes(doc))
        self.assertNotIn("row-count-mismatch", codes(doc))

    def test_missing_final_crlf_is_allowed_by_las_20(self):
        text = las_text()
        self.assertTrue(text.endswith("\r\n"))
        doc = validate_text(text[:-2])
        self.assertNotIn("nonstandard-line-ending", codes(doc))
        self.assertNotIn("missing-section", codes(doc))


class NonuniformGridTests(unittest.TestCase):
    def test_irregular_increasing_grid_with_step_zero_is_valid(self):
        rows = ((100.0, 10.0), (100.25, 11.0), (100.75, 12.0))
        text = las_text(rows=rows)
        text = text.replace(
            " STOP.FT                       101.0",
            " STOP.FT                       100.75",
        )
        text = text.replace(
            " STEP.FT                         0.5",
            " STEP.FT                         0.0",
        )
        doc = validate_text(text)
        self.assertEqual(
            [],
            [
                (f.rule, f.message)
                for f in doc.findings.findings
                if f.severity in {"fatal", "error"}
            ],
        )
        self.assertIn("metadata-step-zero", codes(doc))

    def test_irregular_decreasing_grid_with_step_zero_is_valid(self):
        rows = ((101.0, 10.0), (100.75, 11.0), (100.0, 12.0))
        text = las_text(rows=rows)
        text = text.replace(
            " STRT.FT                       100.0",
            " STRT.FT                       101.0",
        )
        text = text.replace(
            " STOP.FT                       101.0",
            " STOP.FT                       100.0",
        )
        text = text.replace(
            " STEP.FT                         0.5",
            " STEP.FT                         0.0",
        )
        doc = validate_text(text)
        self.assertNotIn("index-not-monotonic", codes(doc))
        self.assertNotIn("metadata-direction-mismatch", codes(doc))

    def test_step_zero_still_enforces_start_stop_direction(self):
        rows = ((100.0, 10.0), (101.0, 11.0), (100.5, 12.0))
        text = las_text(rows=rows)
        text = text.replace(
            " STOP.FT                       101.0",
            " STOP.FT                       100.5",
        )
        text = text.replace(
            " STEP.FT                         0.5",
            " STEP.FT                         0.0",
        )
        doc = validate_text(text)
        self.assertIn("index-not-monotonic", codes(doc))


class MetadataNumericFormTests(unittest.TestCase):
    def test_numeric_metadata_resource_bounds_are_specific(self):
        long_digit = "9" * 129
        text = las_text().replace("100.0 : START DEPTH", long_digit + " : START DEPTH")
        doc = validate_text(text)
        self.assertIn("long-token", codes(doc))
        self.assertNotIn("invalid-metadata-number", codes(doc))

        text = las_text().replace("100.0 : START DEPTH", "1e1000 : START DEPTH")
        doc = validate_text(text)
        self.assertIn("numeric-exponent-limit", codes(doc))
        self.assertNotIn("invalid-metadata-number", codes(doc))

    def test_exponential_metadata_is_accepted_within_safety_bound(self):
        text = las_text().replace("100.0 : START DEPTH", "1e2 : START DEPTH")
        doc = validate_text(text)
        self.assertNotIn("nonstandard-exponent", codes(doc))
        self.assertNotIn("invalid-metadata-number", codes(doc))
        self.assertEqual([], [f.rule for f in doc.findings.findings])


if __name__ == "__main__":
    unittest.main()


class ValueCapTests(unittest.TestCase):
    def test_value_cap_retains_only_complete_rows_within_budget(self):
        doc = validate_text(las_text(), max_values=4)
        self.assertEqual(2, len(doc.rows))
        self.assertIn("resource-limit", codes(doc))

    def test_value_cap_at_actual_value_count_is_not_exceeded(self):
        doc = validate_text(las_text(), max_values=6)
        self.assertNotIn("resource-limit", codes(doc))

    def test_missing_row_values_are_not_materialized_as_padding(self):
        text = las_text().replace(" 100.5 11", " 100.5")
        doc = validate_text(text)
        self.assertIn("data-row-width", codes(doc))
        self.assertEqual(1, len(doc.rows[1].values))

    def test_single_long_row_hits_value_cap_before_row_completion(self):
        values = " ".join(["1"] * 20)
        text = las_text().replace(" 100.5 11", f" 100.5 {values}")
        doc = validate_text(text, max_values=5)
        self.assertIn("resource-limit", codes(doc))
        self.assertEqual(1, len(doc.rows))


class PhysicalLineCapTests(unittest.TestCase):
    def test_physical_line_cap_is_exact_and_preserves_total_line_count(self):
        text = las_text()
        total_lines = len(text.splitlines())
        doc = validate_text(text, max_lines=5)
        self.assertEqual(total_lines, doc.line_count)
        self.assertIn("resource-limit", codes(doc))

    def test_physical_line_cap_at_actual_line_count_is_not_exceeded(self):
        text = las_text()
        doc = validate_text(text, max_lines=len(text.splitlines()))
        self.assertNotIn("resource-limit", codes(doc))


class RowCapExactnessTests(unittest.TestCase):
    def test_row_cap_retains_at_most_the_configured_rows(self):
        rows = tuple((100 + index * 0.5, 1.0) for index in range(6))
        text = las_text(rows=rows)
        doc = validate_text(text, max_rows=3)
        self.assertEqual(3, len(doc.rows))
        self.assertIn("resource-limit", codes(doc))

    def test_wrapped_incomplete_eof_row_does_not_exceed_row_cap(self):
        rows = tuple((100 + index * 0.5, 1.0) for index in range(4))
        text = las_text(rows=rows, wrap="YES")
        parts = text.split("\r\n")
        parts[-3] = ""
        doc = validate_text("\r\n".join(parts), max_rows=3)
        self.assertLessEqual(len(doc.rows), 3)
        self.assertIn("resource-limit", codes(doc))
