from __future__ import annotations

import unittest
from decimal import Decimal

from depthproof.decimalmath import (
    compare_magnitude_parts,
    decimal_text_exact,
    integral_quotient,
    pair_text,
    parts,
    subtract_parts,
)


class ExactDecimalMathTests(unittest.TestCase):
    def test_integral_division_is_not_context_rounded(self):
        self.assertEqual(1001, integral_quotient(Decimal("100.1"), Decimal("0.1")))
        self.assertIsNone(
            integral_quotient(Decimal("100.10000000000000000000000001"), Decimal("0.1"))
        )

    def test_integral_division_handles_scale_mismatch(self):
        self.assertEqual(100, integral_quotient(Decimal("200.0000"), Decimal(2)))
        self.assertIsNone(integral_quotient(Decimal("200.0001"), Decimal(2)))

    def test_exact_subtraction_across_large_scale_difference(self):
        pair = subtract_parts(Decimal("1e900"), Decimal("1e-900"))
        self.assertEqual(0, compare_magnitude_parts(pair, pair))
        self.assertEqual("9" * 900 + "." + "9" * 900, pair_text(pair))

    def test_pair_text_preserves_exact_decimal_value(self):
        self.assertEqual("100.1", decimal_text_exact(Decimal("100.10")))
        self.assertEqual("0.001", decimal_text_exact(Decimal("0.0010")))
        self.assertEqual("-12", decimal_text_exact(Decimal("-12.00")))

    def test_parts_handles_zero(self):
        self.assertEqual((0, 0), parts(Decimal(0)))


if __name__ == "__main__":
    unittest.main()
