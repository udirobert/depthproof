"""Canonical semantic fingerprints for parsed LAS content.

The fingerprint is evidence for the parser's normalized interpretation. It is
not a validity proof: validation findings remain authoritative.
"""

from __future__ import annotations

import hashlib
import json

from .decimalmath import decimal_text_exact
from .parser import metadata_decimal


def null_sentinel(doc):
    item = doc.header_value("W", "NULL")
    return metadata_decimal(item.value) if item else None


def curve_map(doc):
    result = {}
    duplicates = []
    for position, curve in enumerate(doc.curves):
        key = curve.mnemonic.upper()
        if key in result:
            duplicates.append(key)
            continue
        result[key] = (position, curve)
    return result, duplicates


def value_map(doc):
    """Return index -> curve-key -> normalized value (None means NULL/unparsed)."""
    curves, _duplicates = curve_map(doc)
    sentinel = null_sentinel(doc)
    rows = {}
    for row in doc.rows:
        if not row.values or row.values[0] is None:
            continue
        index = row.values[0]
        if index in rows:
            continue
        values = {}
        for key, (position, _curve) in curves.items():
            value = row.values[position] if position < len(row.values) else None
            if value is not None and sentinel is not None and value == sentinel:
                value = None
            values[key] = value
        rows[index] = values
    return rows


def semantic_fingerprint(doc):
    """Return the canonical fingerprint, or None when it would be meaningless.

    An invalid or empty document has no trustworthy semantic interpretation:
    every such document would otherwise collapse to the same empty-canonical
    hash, falsely implying semantic equality between unrelated broken inputs.
    """
    counts = doc.findings.counts()
    if not doc.curves or not doc.rows or counts.get("fatal") or counts.get("error"):
        return None
    curves, _duplicates = curve_map(doc)
    curve_entries = []
    for key in sorted(curves):
        _position, curve = curves[key]
        curve_entries.append([key, curve.unit])

    rows = value_map(doc)
    row_entries = []
    for index in sorted(rows):
        values = rows[index]
        row_entries.append(
            [
                decimal_text_exact(index),
                [
                    [
                        key,
                        None
                        if values[key] is None
                        else decimal_text_exact(values[key]),
                    ]
                    for key in sorted(values)
                ],
            ]
        )
    canonical = {
        "format": "depthproof-semantic-v1",
        "curves": curve_entries,
        "rows": row_entries,
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    return hashlib.sha256(encoded).hexdigest()
