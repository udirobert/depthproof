from __future__ import annotations

import unittest

from depthproof.parser import parse_header_item, parse_las_bytes
from depthproof.validate import validate_document
from tests.helpers import PROJECT_ROOT, codes, encode_las, las_text


def validate_text(text, **kwargs):
    return validate_document(
        parse_las_bytes(encode_las(text), source="test.las", **kwargs)
    )


class HeaderDelimiterSpecTests(unittest.TestCase):
    def test_header_uses_first_space_after_dot_and_last_colon(self):
        item = parse_header_item(" GR  .GAPI     35 310 01 01:   Gamma Ray", 7)
        self.assertEqual("GR", item.mnemonic)
        self.assertEqual("GAPI", item.unit)
        self.assertEqual("35 310 01 01", item.value)
        self.assertEqual("Gamma Ray", item.description)

    def test_last_colon_preserves_colons_inside_values(self):
        item = parse_header_item(" TMEN.            12:30 : Time", 8)
        self.assertEqual("12:30", item.value)
        self.assertEqual("Time", item.description)

    def test_missing_space_after_dot_is_malformed_under_strict_delimiters(self):
        text = las_text().replace(" VERS.                          2.0 :", " VERS.2.0:")
        doc = validate_text(text)
        self.assertIn("malformed-header-item", codes(doc))


class IndexAndUnitSpecTests(unittest.TestCase):
    def test_only_dept_depth_time_index_are_valid_index_mnemonics(self):
        curve_lines = [
            " MD  .FT                              : MEASURED DEPTH",
            " GR  .GAPI                            : GAMMA RAY",
        ]
        doc = validate_text(las_text(curve_lines=curve_lines))
        self.assertIn("missing-index-curve", codes(doc))

    def test_strt_stop_step_and_index_units_must_match(self):
        text = las_text().replace(" STEP.FT", " STEP.M")
        doc = validate_text(text)
        self.assertIn("index-unit-mismatch", codes(doc))

    def test_depth_index_units_are_restricted_to_m_f_ft(self):
        text = (
            las_text()
            .replace(" STRT.FT", " STRT.IN")
            .replace(" STOP.FT", " STOP.IN")
            .replace(" STEP.FT", " STEP.IN")
        )
        doc = validate_text(text)
        self.assertIn("invalid-index-unit", codes(doc))

    def test_index_divided_by_step_must_be_whole_even_on_consistent_relative_grid(self):
        rows = ((100.1, 10.0), (100.6, 11.0), (101.1, 12.0))
        text = las_text(rows=rows)
        text = text.replace(
            " STRT.FT                       100.0",
            " STRT.FT                       100.1",
        )
        text = text.replace(
            " STOP.FT                       101.0",
            " STOP.FT                       101.1",
        )
        doc = validate_text(text)
        self.assertIn("index-step-mismatch", codes(doc))

    def test_exact_decimal_arithmetic_avoids_binary_float_grid_false_positives(self):
        rows = ((100.0, 1.0), (100.1, 2.0), (100.2, 3.0))
        text = las_text(rows=rows)
        text = text.replace(
            " STOP.FT                       101.0",
            " STOP.FT                       100.2",
        )
        text = text.replace(
            " STEP.FT                         0.5",
            " STEP.FT                         0.1",
        )
        doc = validate_text(text)
        self.assertNotIn("index-step-mismatch", codes(doc))
        self.assertNotIn("row-count-mismatch", codes(doc))

    def test_index_mnemonic_with_nondepth_unit_is_valid(self):
        curve_lines = [
            " INDEX.na                             : LINE INDEX",
            " TIME.SEC                             : ELAPSED TIME",
        ]
        rows = ((1, 0.0), (2, 0.6), (3, 1.2))
        text = las_text(rows=rows, curve_lines=curve_lines)
        for mnemonic in ("STRT", "STOP", "STEP"):
            text = text.replace(f" {mnemonic}.FT", f" {mnemonic}.na")
        text = text.replace(
            " STRT.na                       100.0", " STRT.na                         1"
        )
        text = text.replace(
            " STOP.na                       101.0", " STOP.na                         3"
        )
        text = text.replace(
            " STEP.na                         0.5", " STEP.na                         1"
        )
        doc = validate_text(text)
        self.assertFalse(
            [
                (finding.rule, finding.message)
                for finding in doc.findings.findings
                if finding.severity in {"fatal", "error"}
            ]
        )


class WrappedModeSpecTests(unittest.TestCase):
    def test_wrapped_lines_over_80_characters_including_crlf_are_errors(self):
        long_value = "1" * 78  # leading space + token + CRLF = 81 characters
        rows = ((100.0, long_value), (100.5, 11.0), (101.0, 12.0))
        text = las_text(rows=rows, wrap="YES")
        doc = validate_text(text)
        self.assertIn("wrapped-line-too-long", codes(doc))

    def test_wrapped_line_at_spec_limit_is_accepted(self):
        value = "1" * 76  # leading space + token + CRLF = 79 characters
        rows = ((100.0, value), (100.5, 11.0), (101.0, 12.0))
        text = las_text(rows=rows, wrap="YES")
        doc = validate_text(text)
        self.assertNotIn("wrapped-line-too-long", codes(doc))

    def test_unterminated_final_wrapped_line_has_no_terminator_bytes(self):
        rows = ((100.0, 10.0), (100.5, 11.0), (101.0, "1" * 79))
        text = las_text(rows=rows, wrap="YES")[:-2]
        doc = validate_text(text)
        self.assertNotIn("wrapped-line-too-long", codes(doc))
        self.assertNotIn("incomplete-wrapped-row", codes(doc))

    def test_lf_only_wrapped_line_length_counts_one_terminator_byte(self):
        rows = ((100.0, 10.0), (100.5, 11.0), (101.0, "1" * 78))
        text = las_text(rows=rows, wrap="YES", newline="\n")
        doc = validate_text(text)
        self.assertIn("nonstandard-line-ending", codes(doc))
        self.assertNotIn("wrapped-line-too-long", codes(doc))

    def test_blank_index_unit_is_not_exempt_from_unit_consistency(self):
        text = las_text().replace(" DEPT.FT", " DEPT.  ")
        doc = validate_text(text)
        self.assertIn("index-unit-mismatch", codes(doc))
        self.assertIn("invalid-index-unit", codes(doc))

    def test_lowercase_index_mnemonic_is_not_one_of_the_valid_index_mnemonics(self):
        text = las_text().replace(" DEPT.FT", " dept.FT")
        doc = validate_text(text)
        self.assertIn("missing-index-curve", codes(doc))


class ProvenanceSpecTests(unittest.TestCase):
    def test_missing_core_provenance_line_is_warning_not_numeric_failure(self):
        text = las_text().replace(
            " SRVC.                         TESTSERVICE : SERVICE COMPANY\r\n", ""
        )
        doc = validate_text(text)
        finding = next(
            f for f in doc.findings.findings if f.rule == "missing-provenance-field"
        )
        self.assertEqual("warning", finding.severity)

    def test_regional_alternative_must_be_complete(self):
        text = las_text().replace(
            " CTRY.                         TESTCOUNTRY : COUNTRY\r\n", ""
        )
        doc = validate_text(text)
        messages = [
            f.message
            for f in doc.findings.findings
            if f.rule == "missing-provenance-field"
        ]
        self.assertTrue(any("regional alternative" in message for message in messages))


class WrappedContinuationTests(unittest.TestCase):
    def test_multiline_wrapped_record_preserves_column_order(self):
        curve_lines = [
            " DEPT.FT                              : DEPTH",
            " GR  .GAPI                            : GAMMA RAY",
            " RHOB.G/C3                            : DENSITY",
            " NPHI.V/V                             : NEUTRON",
        ]
        text = las_text(curve_lines=curve_lines, wrap="YES")
        head = text.split("~A  DEPTH GR")[0] + "~A  DEPTH GR RHOB NPHI\r\n"
        data = (
            " 100.0\r\n 10 2.1\r\n 0.2\r\n"
            " 100.5\r\n 11 2.2\r\n 0.3\r\n"
            " 101.0\r\n 12 2.3\r\n 0.4\r\n"
        )
        doc = validate_text(head + data)
        self.assertEqual(
            [],
            [
                (f.rule, f.message)
                for f in doc.findings.findings
                if f.severity in {"fatal", "error"}
            ],
        )
        self.assertEqual(
            ["100.0", "10", "2.1", "0.2"], [str(value) for value in doc.rows[0].values]
        )
        self.assertEqual(
            ["101.0", "12", "2.3", "0.4"], [str(value) for value in doc.rows[2].values]
        )

    def test_public_malformed_wrapped_sample_is_diagnosed_without_crash(self):
        with open(
            PROJECT_ROOT / "fixtures/public/sample_v20_wrapped.las", "rb"
        ) as handle:
            doc = validate_document(
                parse_las_bytes(handle.read(), source="wrapped-public")
            )
        self.assertIn("incomplete-wrapped-row", codes(doc))
        self.assertIn("data-row-width", codes(doc))
        self.assertIn("index-step-mismatch", codes(doc))


class HeaderComponentCharacterTests(unittest.TestCase):
    def test_mnemonic_with_internal_space_is_error(self):
        text = las_text().replace(
            " WELL.                         TEST-1 : WELL",
            " WE LL.                        TEST-1 : WELL",
        )
        doc = validate_text(text)
        self.assertIn("invalid-header-mnemonic", codes(doc))

    def test_padding_between_mnemonic_and_dot_is_valid(self):
        text = las_text().replace(
            " WELL.                         TEST-1 : WELL",
            " WELL .                        TEST-1 : WELL",
        )
        doc = validate_text(text)
        self.assertNotIn("invalid-header-mnemonic", codes(doc))

    def test_wrap_value_is_case_sensitive_uppercase(self):
        text = las_text().replace("NO : ONE LINE", "no : ONE LINE")
        doc = validate_text(text)
        self.assertIn("invalid-wrap", codes(doc))

    def test_comment_in_data_is_a_compliance_error(self):
        text = las_text().replace(" 100.5 11", "# acquired before casing\r\n 100.5 11")
        doc = validate_text(text)
        finding = next(f for f in doc.findings.findings if f.rule == "comment-in-data")
        self.assertEqual("error", finding.severity)


if __name__ == "__main__":
    unittest.main()
