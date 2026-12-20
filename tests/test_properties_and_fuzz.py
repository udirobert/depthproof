from __future__ import annotations

import random
import time
import unittest
from decimal import Decimal

from depthproof.parser import parse_las_bytes
from depthproof.validate import validate_document
from tests.helpers import las_text


def validate_bytes(data, source="fuzz"):
    return validate_document(parse_las_bytes(data, source=source))


class GeneratedGridPropertyTests(unittest.TestCase):
    def test_generated_exact_decimal_grids_are_valid(self):
        rng = random.Random(20261220)
        steps = [
            Decimal("0.1"),
            Decimal("0.25"),
            Decimal("0.5"),
            Decimal(1),
            Decimal(2),
        ]
        for case in range(100):
            step = rng.choice(steps)
            multiplier = rng.randint(100, 1000)
            start = step * multiplier
            count = rng.randint(2, 30)
            rows = []
            for row_index in range(count):
                depth = start + step * row_index
                value = Decimal(row_index) / Decimal(10)
                rows.append((str(depth), str(value)))
            stop = start + step * (count - 1)
            text = las_text(rows=rows)
            text = text.replace(
                " STRT.FT                       100.0",
                f" STRT.FT                       {start}",
            )
            text = text.replace(
                " STOP.FT                       101.0",
                f" STOP.FT                       {stop}",
            )
            text = text.replace(
                " STEP.FT                         0.5",
                f" STEP.FT                         {step}",
            )
            doc = validate_bytes(text.encode("ascii"), source=f"grid-{case}")
            errors = [
                f for f in doc.findings.findings if f.severity in {"fatal", "error"}
            ]
            self.assertEqual([], [(f.rule, f.message) for f in errors])

    def test_off_grid_by_one_final_decimal_place_is_always_detected(self):
        for case in range(30):
            depth = Decimal("100.1") + Decimal(case) * Decimal("0.5")
            rows = (
                (str(depth), "1"),
                (str(depth + Decimal("0.5")), "2"),
                ("101.0", "3"),
            )
            text = las_text(rows=rows)
            text = text.replace(
                " STRT.FT                       100.0",
                f" STRT.FT                       {depth}",
            )
            doc = validate_bytes(text.encode("ascii"), source=f"offgrid-{case}")
            self.assertTrue(
                any(f.rule == "index-step-mismatch" for f in doc.findings.findings),
                f"case {case} did not detect off-grid index",
            )


class DeterministicFuzzTests(unittest.TestCase):
    def test_mutations_never_raise_or_produce_unstructured_failure(self):
        base = bytearray(las_text().encode("ascii"))
        rng = random.Random(90210)
        alphabet = list(range(256))
        for case in range(250):
            data = bytearray(base)
            for _ in range(rng.randint(1, 4)):
                operation = rng.choice(("replace", "delete", "insert"))
                position = rng.randrange(len(data) + (operation == "insert"))
                if operation == "replace":
                    data[position] = rng.choice(alphabet)
                elif operation == "delete" and len(data) > 1:
                    del data[position]
                else:
                    data.insert(position, rng.choice(alphabet))
            doc = validate_bytes(bytes(data), source=f"mutation-{case}")
            self.assertIsNotNone(doc.findings)
            self.assertIsInstance(doc.findings.aslist(), list)

    def test_pathological_numeric_exponents_fail_cleanly_and_quickly(self):
        text = las_text().replace(" 100.5 11", " 100.5 1e99999999")
        started = time.monotonic()
        doc = validate_bytes(text.encode("ascii"), source="huge-exponent")
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 1.0)
        self.assertTrue(
            any(f.rule == "numeric-exponent-limit" for f in doc.findings.findings)
        )

    def test_tiny_step_metadata_does_not_overflow_or_hang(self):
        text = las_text().replace(
            " STEP.FT                         0.5",
            " STEP.FT                         1e-999",
        )
        started = time.monotonic()
        doc = validate_bytes(text.encode("ascii"), source="tiny-step")
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 1.0)
        self.assertIsNotNone(doc.findings.aslist())


class ThroughputRegressionTests(unittest.TestCase):
    def test_ten_thousand_rows_validate_interactively(self):
        count = 10000
        rows = []
        for index in range(count):
            depth = Decimal(500) + Decimal("0.5") * index
            rows.append((str(depth), "1.0"))
        stop = Decimal(500) + Decimal("0.5") * (count - 1)
        text = las_text(rows=rows)
        text = text.replace(
            " STRT.FT                       100.0",
            " STRT.FT                       500.0",
        )
        text = text.replace(
            " STOP.FT                       101.0",
            f" STOP.FT                       {stop}",
        )
        started = time.monotonic()
        doc = validate_bytes(text.encode("ascii"), source="large-grid")
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 5.0)
        self.assertFalse(
            [f for f in doc.findings.findings if f.severity in {"fatal", "error"}]
        )


if __name__ == "__main__":
    unittest.main()
