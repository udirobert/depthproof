from __future__ import annotations

import unittest
from decimal import Decimal

from depthproof.diff import diff_documents
from depthproof.parser import parse_las_bytes
from depthproof.validate import validate_document
from tests.helpers import PROJECT_ROOT, las_text


def doc(text, source):
    return validate_document(parse_las_bytes(text.encode("ascii"), source=source))


class SemanticDiffTests(unittest.TestCase):
    def test_identical_files_compare_same(self):
        left = doc(las_text(), "left")
        right = doc(las_text(), "right")
        result = diff_documents(left, right)
        self.assertEqual("same", result["status"])

    def test_numeric_difference_reports_index_values_and_max_delta(self):
        right_text = las_text().replace(" 100.5 11", " 100.5 11.5")
        result = diff_documents(doc(las_text(), "left"), doc(right_text, "right"))
        self.assertEqual("different", result["status"])
        channel = next(
            item for item in result["differences"]["channels"] if item["curve"] == "GR"
        )
        self.assertEqual(1, channel["numericMismatches"])
        self.assertEqual("0.5", channel["maxDifference"])
        self.assertEqual("100.5", channel["examples"][0]["index"])

    def test_tolerance_suppresses_small_numeric_difference(self):
        right_text = las_text().replace(" 100.5 11", " 100.5 11.5")
        result = diff_documents(
            doc(las_text(), "left"), doc(right_text, "right"), tolerance=Decimal("0.5")
        )
        self.assertEqual("same", result["status"])

    def test_unit_mismatch_is_structural_difference(self):
        right_text = las_text().replace("GR  .GAPI", "GR  .CPS ")
        result = diff_documents(doc(las_text(), "left"), doc(right_text, "right"))
        self.assertEqual("different", result["status"])
        self.assertEqual(
            [{"curve": "GR", "reference": "GAPI", "candidate": "CPS"}],
            result["differences"]["unitMismatches"],
        )

    def test_each_files_own_null_sentinel_normalizes_to_missing(self):
        reference = las_text().replace(" 100.5 11", " 100.5 -999.25")
        candidate = las_text(null="-1").replace(" 100.5 11", " 100.5 -1")
        result = diff_documents(doc(reference, "left"), doc(candidate, "right"))
        self.assertEqual("same", result["status"])

    def test_null_mismatch_is_reported(self):
        candidate = las_text().replace(" 100.5 11", " 100.5 -999.25")
        result = diff_documents(doc(las_text(), "left"), doc(candidate, "right"))
        channel = next(
            item for item in result["differences"]["channels"] if item["curve"] == "GR"
        )
        self.assertEqual(1, channel["nullMismatches"])
        self.assertEqual("different", result["status"])

    def test_curve_inventory_difference_is_reported(self):
        curve_lines = [
            " DEPT.FT                              : DEPTH",
            " NPHI.%                               : NEUTRON POROSITY",
        ]
        result = diff_documents(
            doc(las_text(), "left"), doc(las_text(curve_lines=curve_lines), "right")
        )
        self.assertEqual(["GR"], result["differences"]["curvesOnlyInReference"])
        self.assertEqual(["NPHI"], result["differences"]["curvesOnlyInCandidate"])
        self.assertEqual("different", result["status"])

    def test_index_grid_difference_is_reported_without_value_flood(self):
        rows = ((100.0, 10.0), (100.25, 11.0), (101.0, 12.0))
        candidate = las_text(rows=rows)
        candidate = candidate.replace(
            " STEP.FT                         0.5",
            " STEP.FT                         0.25",
        )
        result = diff_documents(doc(las_text(), "left"), doc(candidate, "right"))
        self.assertEqual(1, result["differences"]["indexesOnlyInCandidate"]["count"])
        self.assertEqual(
            ["100.25"], result["differences"]["indexesOnlyInCandidate"]["examples"]
        )

    def test_invalid_input_status_is_error_but_partial_diff_is_still_returned(self):
        bad = las_text().replace(" 100.5 11", " 100.5 BAD")
        result = diff_documents(doc(las_text(), "left"), doc(bad, "right"))
        self.assertEqual("error", result["status"])
        self.assertIn("channels", result["differences"])


class ExactDifferenceTests(unittest.TestCase):
    def test_difference_is_not_lost_by_decimal_context_precision(self):
        reference = las_text().replace(
            " 100.5 11", " 100.5 1.000000000000000000000000000000001"
        )
        candidate = las_text().replace(
            " 100.5 11", " 100.5 1.000000000000000000000000000000002"
        )
        result = diff_documents(doc(reference, "left"), doc(candidate, "right"))
        channel = next(
            item for item in result["differences"]["channels"] if item["curve"] == "GR"
        )
        self.assertEqual(1, channel["numericMismatches"])
        self.assertEqual("0." + "0" * 32 + "1", channel["maxDifference"])

    def test_nan_and_infinity_tolerances_are_rejected(self):
        from depthproof.diff import parse_tolerance
        from depthproof.service import InputFailure

        for text in ("NaN", "Infinity", "-Infinity"):
            with self.assertRaises(InputFailure):
                parse_tolerance(text)


class BundledDemoPairTests(unittest.TestCase):
    def test_reference_candidate_pair_has_expected_semantic_evidence(self):
        from depthproof.diff import diff_files

        result = diff_files(
            str(PROJECT_ROOT / "fixtures/pair/reference.las"),
            str(PROJECT_ROOT / "fixtures/pair/candidate.las"),
        )
        self.assertEqual("different", result["status"])
        channel = next(
            item for item in result["differences"]["channels"] if item["curve"] == "GR"
        )
        self.assertEqual(1, channel["numericMismatches"])
        self.assertEqual(1, channel["nullMismatches"])
        self.assertEqual("0.4", channel["maxDifference"])


if __name__ == "__main__":
    unittest.main()
