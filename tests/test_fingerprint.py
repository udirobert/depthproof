from __future__ import annotations

import re
import unittest

from depthproof.diff import diff_documents
from depthproof.fingerprint import semantic_fingerprint
from depthproof.parser import parse_las_bytes
from depthproof.validate import summarize_document, validate_document
from tests.helpers import las_text, three_curve_text


def doc(text, source="test.las"):
    return validate_document(parse_las_bytes(text.encode("ascii"), source=source))


class SemanticFingerprintTests(unittest.TestCase):
    def test_validation_summary_contains_hex_fingerprint(self):
        fingerprint = summarize_document(doc(las_text()))["semanticSha256"]
        self.assertRegex(fingerprint, re.compile(r"^[0-9a-f]{64}$"))

    def test_formatting_and_decimal_spelling_do_not_change_fingerprint(self):
        left = doc(las_text())
        right_text = las_text().replace(" 100.5 11", "   100.5   11.0   ")
        right = doc(right_text)
        self.assertEqual(semantic_fingerprint(left), semantic_fingerprint(right))

    def test_channel_column_order_does_not_change_fingerprint_or_diff_status(self):
        left = doc(three_curve_text(("GR", "RHOB")))
        right = doc(three_curve_text(("RHOB", "GR")))
        self.assertEqual([], [f.rule for f in left.findings.findings])
        self.assertEqual([], [f.rule for f in right.findings.findings])
        self.assertEqual(semantic_fingerprint(left), semantic_fingerprint(right))
        self.assertEqual("same", diff_documents(left, right)["status"])

    def test_per_file_null_sentinel_representation_normalizes_to_missing(self):
        reference = las_text().replace(" 100.5 11", " 100.5 -999.25")
        candidate = las_text(null="-1").replace(" 100.5 11", " 100.5 -1")
        self.assertEqual(
            semantic_fingerprint(doc(reference)), semantic_fingerprint(doc(candidate))
        )

    def test_invalid_document_has_no_fingerprint(self):
        broken = doc(las_text().replace(" 100.5 11", " 100.5 BAD"))
        self.assertIsNone(semantic_fingerprint(broken))
        self.assertIsNone(summarize_document(broken)["semanticSha256"])

    def test_empty_and_garbage_do_not_share_a_fingerprint(self):
        empty = validate_document(parse_las_bytes(b"", source="empty"))
        garbage = validate_document(
            parse_las_bytes(b"hello\r\n", source="garbage")
        )
        self.assertIsNone(semantic_fingerprint(empty))
        self.assertIsNone(semantic_fingerprint(garbage))
        result = diff_documents(empty, garbage)
        self.assertIsNone(result["semanticFingerprintsEqual"])
        self.assertEqual("error", result["status"])

    def test_exponential_spelling_does_not_change_fingerprint(self):
        left = doc(las_text())
        right = doc(las_text().replace(" 100.5 11", " 100.5 1.1E1"))
        self.assertEqual(semantic_fingerprint(left), semantic_fingerprint(right))

    def test_value_and_unit_changes_change_fingerprint(self):
        base = semantic_fingerprint(doc(las_text()))
        changed_value = semantic_fingerprint(
            doc(las_text().replace(" 100.5 11", " 100.5 11.5"))
        )
        changed_unit = semantic_fingerprint(
            doc(las_text().replace("GR  .GAPI", "GR  .CPS "))
        )
        self.assertNotEqual(base, changed_value)
        self.assertNotEqual(base, changed_unit)


if __name__ == "__main__":
    unittest.main()
