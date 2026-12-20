from __future__ import annotations

import random
import unittest
from decimal import Decimal

from depthproof.diff import diff_documents
from depthproof.parser import parse_las_bytes
from depthproof.validate import validate_document
from tests.helpers import las_text


def doc(text, source="oracle"):
    return validate_document(parse_las_bytes(text.encode("ascii"), source=source))


def independent_unwrapped_tokens(text):
    """Small test-only oracle written against the format definition, not the parser."""
    lines = text.splitlines()
    start = (
        next(
            index for index, line in enumerate(lines) if line.lstrip().startswith("~A")
        )
        + 1
    )
    rows = []
    for line in lines[start:]:
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            rows.append(stripped.split())
    return rows


class IndependentParserOracleTests(unittest.TestCase):
    def test_unwrapped_rows_match_independent_tokenization_oracle(self):
        rng = random.Random(1234)
        for case in range(30):
            count = rng.randint(2, 15)
            rows = []
            for index in range(count):
                depth = Decimal(200) + Decimal("0.5") * index
                value = Decimal(rng.randint(-1000, 1000)) / Decimal(100)
                rows.append((str(depth), str(value)))
            stop = Decimal(200) + Decimal("0.5") * (count - 1)
            text = las_text(rows=rows)
            text = text.replace(
                " STRT.FT                       100.0",
                " STRT.FT                       200.0",
            )
            text = text.replace(
                " STOP.FT                       101.0",
                f" STOP.FT                       {stop}",
            )
            parsed = doc(text)
            expected = [
                [Decimal(token) for token in row]
                for row in independent_unwrapped_tokens(text)
            ]
            self.assertEqual(expected, [list(row.values) for row in parsed.rows])

    def test_comment_lines_are_excluded_by_both_parser_and_oracle(self):
        text = las_text().replace(" 100.5 11", "# comment\r\n 100.5 11")
        parsed = doc(text)
        expected = [
            [Decimal(token) for token in row]
            for row in independent_unwrapped_tokens(text)
        ]
        self.assertEqual(expected, [list(row.values) for row in parsed.rows])


class IndependentDiffOracleTests(unittest.TestCase):
    def test_numeric_mismatch_count_matches_small_bruteforce_oracle(self):
        reference_rows = [(100.0, 10.0), (100.5, 11.0), (101.0, 12.0)]
        candidate_rows = [(100.0, 10.0), (100.5, 11.25), (101.0, 12.5)]
        reference = doc(las_text(rows=reference_rows), "reference")
        candidate = doc(las_text(rows=candidate_rows), "candidate")
        result = diff_documents(reference, candidate)
        channel = next(
            item for item in result["differences"]["channels"] if item["curve"] == "GR"
        )
        left = {
            Decimal(str(depth)): Decimal(str(value)) for depth, value in reference_rows
        }
        right = {
            Decimal(str(depth)): Decimal(str(value)) for depth, value in candidate_rows
        }
        expected = sum(
            1 for index in left.keys() & right.keys() if left[index] != right[index]
        )
        self.assertEqual(expected, channel["numericMismatches"])

    def test_decimal_scale_is_semantically_equal(self):
        reference = las_text().replace(" 100.5 11", " 100.5 11.000")
        result = diff_documents(
            doc(las_text(), "reference"), doc(reference, "candidate")
        )
        self.assertEqual("same", result["status"])

    def test_whitespace_layout_is_not_part_of_semantic_diff(self):
        candidate = las_text().replace(" 100.5 11", "      100.5      11")
        result = diff_documents(
            doc(las_text(), "reference"), doc(candidate, "candidate")
        )
        self.assertEqual("same", result["status"])


if __name__ == "__main__":
    unittest.main()
