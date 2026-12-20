from __future__ import annotations

import unittest
from decimal import Decimal

from depthproof.parser import parse_las_bytes
from depthproof.validate import validate_document
from tests.helpers import PROJECT_ROOT, codes, encode_las, las_text


def validate_text(text, **kwargs):
    return validate_document(
        parse_las_bytes(encode_las(text), source="test.las", **kwargs)
    )


class ValidParsingTests(unittest.TestCase):
    def test_minimal_unwrapped_file_is_valid(self):
        doc = validate_text(las_text())
        self.assertEqual([], [(f.rule, f.message) for f in doc.findings.findings])
        self.assertEqual(3, len(doc.rows))
        self.assertEqual("100", str(doc.rows[0].values[0]))
        self.assertEqual("NO", doc.wrap)

    def test_real_wvges_excerpt_is_structurally_valid(self):
        with open(
            PROJECT_ROOT / "fixtures/wvges/4700101200-excerpt.las", "rb"
        ) as handle:
            doc = validate_document(parse_las_bytes(handle.read(), source="wvges"))
        self.assertEqual({"nonstandard-line-ending"}, codes(doc))
        self.assertEqual(80, len(doc.rows))
        self.assertEqual(5, len(doc.curves))

    def test_wrapped_file_parses_values_in_record_order(self):
        rows = ((100.0, 10.0), (100.5, 11.0), (101.0, 12.0))
        doc = validate_text(las_text(rows=rows, wrap="YES"))
        self.assertEqual([], [(f.rule, f.message) for f in doc.findings.findings])
        self.assertEqual(3, len(doc.rows))
        self.assertEqual("11", str(doc.rows[1].values[1]))

    def test_custom_sections_are_opaque_not_misparsed(self):
        text = las_text().replace(
            "~CURVE INFORMATION",
            "~X VENDOR BLOCK\n this is free text: not a header item\n~CURVE INFORMATION",
        )
        doc = validate_text(text)
        self.assertNotIn("malformed-header-item", codes(doc))
        self.assertIn("unparsable-header-section", codes(doc))


class HeaderValidationTests(unittest.TestCase):
    def test_empty_input_is_fatal_not_a_crash(self):
        doc = validate_document(parse_las_bytes(b"", source="empty"))
        self.assertIn("empty-file", codes(doc))
        self.assertEqual("fatal", doc.findings.worst())

    def test_empty_input_has_no_cascade_findings(self):
        doc = validate_document(parse_las_bytes(b"", source="empty"))
        self.assertEqual({"empty-file"}, codes(doc))

    def test_missing_sections_do_not_cascade_into_member_checks(self):
        doc = validate_document(
            parse_las_bytes(b"hello world\r\n", source="garbage")
        )
        self.assertTrue(
            codes(doc) <= {"missing-section", "stray-content"}, codes(doc)
        )
        self.assertNotIn("missing-required-field", codes(doc))
        self.assertNotIn("missing-provenance-field", codes(doc))
        self.assertNotIn("no-data-rows", codes(doc))

    def test_utf8_bom_is_reported_once_and_parsing_continues(self):
        data = b"\xef\xbb\xbf" + encode_las(las_text())
        doc = validate_document(parse_las_bytes(data, source="bom"))
        self.assertIn("byte-order-mark", codes(doc))
        self.assertNotIn("missing-section", codes(doc))
        self.assertNotIn("invalid-character", codes(doc))
        self.assertEqual(3, len(doc.rows))

    def test_malformed_header_item_and_missing_required_field(self):
        text = las_text().replace(
            " STRT.FT                       100.0 : START DEPTH",
            " STRT FT 100.0 START DEPTH",
        )
        doc = validate_text(text)
        self.assertIn("malformed-header-item", codes(doc))
        self.assertIn("missing-required-field", codes(doc))

    def test_missing_curve_section_is_error(self):
        text = las_text()
        start = text.index("~CURVE INFORMATION")
        end = text.index("~A  DEPTH GR")
        text = text[:start] + text[end:]
        doc = validate_text(text)
        self.assertIn("missing-section", codes(doc))
        self.assertIn("missing-curve-definition", codes(doc))

    def test_duplicate_curve_mnemonic_is_error(self):
        curve_lines = [
            " DEPT.FT                              : DEPTH",
            " GR  .GAPI                            : FIRST GAMMA",
            " GR  .GAPI                            : DUPLICATE GAMMA",
        ]
        doc = validate_text(las_text(curve_lines=curve_lines))
        self.assertIn("duplicate-curve", codes(doc))

    def test_invalid_version_and_wrap_are_reported(self):
        text = (
            las_text()
            .replace("2.0 : CWLS", "1.2 : CWLS")
            .replace("NO : ONE LINE", "MAYBE : ONE LINE")
        )
        doc = validate_text(text)
        self.assertIn("invalid-version", codes(doc))
        self.assertIn("invalid-wrap", codes(doc))

    def test_non_ascii_and_control_bytes_are_findings(self):
        data = encode_las(las_text()).replace(b"GAMMA", b"GAMMA\x00\xff")
        doc = validate_document(parse_las_bytes(data, source="binaryish"))
        self.assertIn("invalid-character", codes(doc))


class DataValidationTests(unittest.TestCase):
    def test_row_width_mismatch_has_precise_line(self):
        text = las_text().replace(" 100.5 11", " 100.5")
        doc = validate_text(text)
        matches = [f for f in doc.findings.findings if f.rule == "data-row-width"]
        self.assertTrue(matches)
        expected_line = next(
            i for i, line in enumerate(las_text().splitlines(), 1) if "100.5" in line
        )
        self.assertEqual(expected_line, matches[0].line)

    def test_non_numeric_token_is_error(self):
        text = las_text().replace(" 100.5 11", " 100.5 ABC")
        doc = validate_text(text)
        self.assertIn("invalid-number", codes(doc))

    def test_exponential_numeric_token_is_accepted_exactly(self):
        text = las_text().replace(" 100.5 11", " 100.5 1.1E1")
        doc = validate_text(text)
        self.assertNotIn("nonstandard-exponent", codes(doc))
        self.assertNotIn("invalid-number", codes(doc))
        self.assertEqual([], [f.rule for f in doc.findings.findings])
        self.assertEqual(Decimal(11), doc.rows[1].values[1])

    def test_index_grid_mismatch_is_detected(self):
        text = las_text().replace(" 100.5 11", " 100.6 11")
        doc = validate_text(text)
        self.assertIn("index-step-mismatch", codes(doc))

    def test_duplicate_index_is_detected(self):
        rows = ((100.0, 10.0), (100.0, 11.0), (101.0, 12.0))
        doc = validate_text(las_text(rows=rows))
        self.assertIn("duplicate-index", codes(doc))

    def test_wrong_direction_is_detected(self):
        rows = ((100.0, 10.0), (99.5, 11.0), (101.0, 12.0))
        doc = validate_text(las_text(rows=rows))
        self.assertIn("index-not-monotonic", codes(doc))

    def test_start_stop_and_row_count_mismatches_are_detected(self):
        rows = ((100.1, 10.0), (100.5, 11.0))
        doc = validate_text(las_text(rows=rows))
        self.assertIn("index-start-mismatch", codes(doc))
        self.assertIn("index-stop-mismatch", codes(doc))
        self.assertIn("row-count-mismatch", codes(doc))

    def test_step_zero_declares_nonuniform_grid_as_informational(self):
        text = las_text().replace(
            " STEP.FT                         0.5",
            " STEP.FT                         0.0",
        )
        doc = validate_text(text)
        finding = next(
            f for f in doc.findings.findings if f.rule == "metadata-step-zero"
        )
        self.assertEqual("info", finding.severity)
        self.assertNotIn("row-count-mismatch", codes(doc))

    def test_wrapped_eof_incomplete_record_is_detected(self):
        text = las_text(wrap="YES")
        parts = text.split("\r\n")
        # Remove the final data value of the last record, leaving depth plus no channel value.
        parts[-3] = ""
        doc = validate_text("\r\n".join(parts))
        self.assertIn("incomplete-wrapped-row", codes(doc))

    def test_section_after_data_is_error(self):
        text = las_text() + "~CURVE INFORMATION AGAIN\n"
        doc = validate_text(text)
        self.assertIn("section-after-data", codes(doc))

    def test_repeated_findings_are_capped_and_counted(self):
        rows = tuple((100 + i * 0.5, "BAD") for i in range(30))
        # Build manually because the helper formats values numerically.
        text = (
            las_text().split("~A  DEPTH GR")[0]
            + "~A  DEPTH GR\r\n"
            + "".join(f" {depth:g} {value}\r\n" for depth, value in rows)
        )
        # Header STOP/STEP no longer match, but this test is about suppression.
        text = text.replace(
            " STOP.FT                       101.0",
            " STOP.FT                       114.5",
        )
        doc = validate_text(text)
        invalid = [f for f in doc.findings.findings if f.rule == "invalid-number"]
        self.assertEqual(20, len(invalid))
        self.assertGreaterEqual(doc.findings.suppressed.get("invalid-number", 0), 10)

    def test_max_rows_limit_fails_cleanly(self):
        rows = tuple((100 + i * 0.5, 1.0) for i in range(6))
        text = las_text(rows=rows)
        text = text.replace(
            " STOP.FT                       101.0",
            " STOP.FT                       102.5",
        )
        doc = validate_text(text, max_rows=3)
        self.assertIn("resource-limit", codes(doc))


if __name__ == "__main__":
    unittest.main()
