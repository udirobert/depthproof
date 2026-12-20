"""Exact finite-decimal arithmetic helpers.

Python's Decimal arithmetic is context-rounded. Correctness checks such as
"is this index exactly divisible by STEP?" must not depend on the active
precision, so these helpers operate on the integer coefficient/exponent pair
of finite Decimal values instead.
"""

from __future__ import annotations

from decimal import Decimal


def parts(value: Decimal):
    """Return (signed_integer_coefficient, base10_exponent)."""
    tup = value.as_tuple()
    coeff = 0
    for digit in tup.digits:
        coeff = coeff * 10 + digit
    if tup.sign:
        coeff = -coeff
    return coeff, tup.exponent


def pow10(count):
    return 10**count


def subtract_parts(left: Decimal, right: Decimal):
    """Exact left-right as a coefficient/exponent pair."""
    lc, le = parts(left)
    rc, re = parts(right)
    exponent = min(le, re)
    lc *= pow10(le - exponent)
    rc *= pow10(re - exponent)
    return lc - rc, exponent


def sign_of_pair(pair):
    coeff, _exp = pair
    return (coeff > 0) - (coeff < 0)


def integral_quotient_parts(dividend, divisor):
    """Return exact integer quotient or None for coefficient/exponent pairs."""
    dc, de = dividend
    sc, se = divisor
    if sc == 0:
        raise ZeroDivisionError("division by zero")
    if dc == 0:
        return 0
    shift = de - se
    if shift >= 0:
        numerator = dc * pow10(shift)
        denominator = sc
    else:
        numerator = dc
        denominator = sc * pow10(-shift)
    quotient, remainder = divmod(numerator, denominator)
    if remainder:
        return None
    return quotient


def integral_quotient(dividend: Decimal, divisor: Decimal):
    """Return dividend/divisor if exactly integral, otherwise None."""
    return integral_quotient_parts(parts(dividend), parts(divisor))


def abs_parts(pair):
    coeff, exponent = pair
    return abs(coeff), exponent


def compare_magnitude_parts(left, right):
    """Compare abs(left pair) with abs(right pair), returning -1/0/1."""
    lc, le = left
    rc, re = right
    lc = abs(lc)
    rc = abs(rc)
    exponent = min(le, re)
    lc *= pow10(le - exponent)
    rc *= pow10(re - exponent)
    return (lc > rc) - (lc < rc)


def pair_text(pair):
    """Render an exact coefficient/exponent pair in plain decimal notation."""
    coeff, exponent = pair
    if coeff == 0:
        return "0"
    sign = "-" if coeff < 0 else ""
    digits = str(abs(coeff))
    if exponent >= 0:
        return sign + digits + ("0" * exponent)
    point = len(digits) + exponent
    if point > 0:
        whole = digits[:point]
        fraction = digits[point:].rstrip("0")
    else:
        whole = "0"
        fraction = ("0" * (-point) + digits).rstrip("0")
    if not fraction:
        return sign + whole
    return sign + whole + "." + fraction


def decimal_text_exact(value: Decimal):
    return pair_text(parts(value))
