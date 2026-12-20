"""Semantic LAS comparison.

Diff intentionally compares interpretation-relevant content rather than text:
curve inventory, units, index grid, NULL handling and numeric channel values.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from . import __version__
from .decimalmath import (
    abs_parts,
    compare_magnitude_parts,
    pair_text,
    parts,
    subtract_parts,
)
from .fingerprint import curve_map, value_map
from .parser import EXP_NUMBER, PLAIN_NUMBER
from .report import validation_status
from .service import InputFailure, load_document
from .validate import summarize_document


def parse_tolerance(text):
    text = str(text).strip()
    if len(text) > 128 or not (PLAIN_NUMBER.match(text) or EXP_NUMBER.match(text)):
        raise InputFailure(
            f"tolerance {text!r} is not an integer or decimal floating-point number"
        )
    if "e" in text.lower():
        try:
            if abs(int(text.lower().rsplit("e", 1)[1])) > 999:
                raise InputFailure(
                    "tolerance exponent exceeds the ±999 exact-arithmetic safety bound"
                )
        except ValueError as exc:
            raise InputFailure(f"tolerance {text!r} is not a decimal number") from exc
    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise InputFailure(f"tolerance {text!r} is not a decimal number") from exc
    if value < 0:
        raise InputFailure("tolerance must be non-negative")
    return value


def decimal_text(value):
    return None if value is None else str(value)


def compare_curve_values(
    reference, candidate, common_indexes, key, tolerance, examples=5
):
    compared = 0
    equal = 0
    both_null = 0
    null_mismatches = 0
    numeric_mismatches = 0
    max_difference = None
    example_rows = []
    for index in common_indexes:
        left = reference[index].get(key)
        right = candidate[index].get(key)
        compared += 1
        if left is None and right is None:
            both_null += 1
            equal += 1
            continue
        if left is None or right is None:
            null_mismatches += 1
            if len(example_rows) < examples:
                example_rows.append(
                    {
                        "index": str(index),
                        "reference": decimal_text(left),
                        "candidate": decimal_text(right),
                        "kind": "null-mismatch",
                    }
                )
            continue
        difference_parts = abs_parts(subtract_parts(left, right))
        if compare_magnitude_parts(difference_parts, parts(tolerance)) <= 0:
            equal += 1
            continue
        numeric_mismatches += 1
        if (
            max_difference is None
            or compare_magnitude_parts(difference_parts, max_difference) > 0
        ):
            max_difference = difference_parts
        if len(example_rows) < examples:
            example_rows.append(
                {
                    "index": str(index),
                    "reference": decimal_text(left),
                    "candidate": decimal_text(right),
                    "difference": pair_text(difference_parts),
                    "kind": "numeric",
                }
            )
    return {
        "curve": key,
        "compared": compared,
        "equal": equal,
        "bothNull": both_null,
        "nullMismatches": null_mismatches,
        "numericMismatches": numeric_mismatches,
        "maxDifference": pair_text(max_difference)
        if max_difference is not None
        else None,
        "examples": example_rows,
    }


def diff_documents(reference, candidate, tolerance=Decimal(0)):
    ref_curves, ref_dupes = curve_map(reference)
    cand_curves, cand_dupes = curve_map(candidate)
    ref_keys = set(ref_curves)
    cand_keys = set(cand_curves)

    ref_rows = value_map(reference)
    cand_rows = value_map(candidate)
    ref_indexes = set(ref_rows)
    cand_indexes = set(cand_rows)
    common_indexes = sorted(ref_indexes & cand_indexes)

    unit_mismatches = []
    for key in sorted(ref_keys & cand_keys):
        left = ref_curves[key][1].unit
        right = cand_curves[key][1].unit
        if left != right:
            unit_mismatches.append(
                {"curve": key, "reference": left, "candidate": right}
            )

    first_ref = next(iter(reference.curves), None)
    first_cand = next(iter(candidate.curves), None)
    skip_keys = set()
    if first_ref:
        skip_keys.add(first_ref.mnemonic.upper())
    if first_cand:
        skip_keys.add(first_cand.mnemonic.upper())

    channel_results = []
    common_channels = sorted((ref_keys & cand_keys) - skip_keys)
    for key in common_channels:
        channel_results.append(
            compare_curve_values(
                reference=ref_rows,
                candidate=cand_rows,
                common_indexes=common_indexes,
                key=key,
                tolerance=tolerance,
            )
        )

    differences = {
        "curvesOnlyInReference": sorted(ref_keys - cand_keys),
        "curvesOnlyInCandidate": sorted(cand_keys - ref_keys),
        "unitMismatches": unit_mismatches,
        "rowCount": {
            "reference": len(reference.rows),
            "candidate": len(candidate.rows),
        },
        "uniqueIndexCount": {"reference": len(ref_rows), "candidate": len(cand_rows)},
        "indexesOnlyInReference": {
            "count": len(ref_indexes - cand_indexes),
            "examples": [
                str(value) for value in sorted(ref_indexes - cand_indexes)[:10]
            ],
        },
        "indexesOnlyInCandidate": {
            "count": len(cand_indexes - ref_indexes),
            "examples": [
                str(value) for value in sorted(cand_indexes - ref_indexes)[:10]
            ],
        },
        "channels": channel_results,
    }

    has_difference = bool(
        differences["curvesOnlyInReference"]
        or differences["curvesOnlyInCandidate"]
        or unit_mismatches
        or differences["indexesOnlyInReference"]["count"]
        or differences["indexesOnlyInCandidate"]["count"]
        or any(
            item["nullMismatches"] or item["numericMismatches"]
            for item in channel_results
        )
    )
    ref_invalid = validation_status(reference) in {"fatal", "error"}
    cand_invalid = validation_status(candidate) in {"fatal", "error"}
    if ref_invalid or cand_invalid:
        status = "error"
    elif has_difference:
        status = "different"
    else:
        status = "same"

    reference_summary = summarize_document(reference)
    candidate_summary = summarize_document(candidate)
    if (
        reference_summary["semanticSha256"] is None
        or candidate_summary["semanticSha256"] is None
    ):
        fingerprints_equal = None
    else:
        fingerprints_equal = (
            reference_summary["semanticSha256"] == candidate_summary["semanticSha256"]
        )

    return {
        "tool": {"name": "depthproof", "version": __version__, "mode": "diff"},
        "status": status,
        "tolerance": str(tolerance),
        "semanticFingerprintsEqual": fingerprints_equal,
        "inputs": {
            "reference": reference_summary,
            "candidate": candidate_summary,
        },
        "validation": {
            "reference": {
                "status": validation_status(reference),
                "counts": reference.findings.counts(),
                "findings": reference.findings.aslist(),
            },
            "candidate": {
                "status": validation_status(candidate),
                "counts": candidate.findings.counts(),
                "findings": candidate.findings.aslist(),
            },
        },
        "differences": differences,
        "notes": {
            "duplicateCurvesIgnored": {"reference": ref_dupes, "candidate": cand_dupes},
            "comparison": "Values equal to each file's own NULL sentinel compare as missing; the first curve is treated as the index and not compared as a channel.",
        },
    }


def diff_files(
    reference_path,
    candidate_path,
    tolerance_text="0",
    max_bytes=64 * 1024 * 1024,
    max_rows=100000,
    max_lines=1000000,
    max_values=2000000,
    stdin_buffer=None,
):
    tolerance = parse_tolerance(tolerance_text)
    if reference_path == "-" and candidate_path == "-":
        raise InputFailure(
            "diff cannot read both reference and candidate from one stdin stream"
        )
    reference = load_document(
        reference_path,
        max_bytes=max_bytes,
        max_rows=max_rows,
        max_lines=max_lines,
        max_values=max_values,
        stdin_buffer=stdin_buffer,
    )
    candidate = load_document(
        candidate_path,
        max_bytes=max_bytes,
        max_rows=max_rows,
        max_lines=max_lines,
        max_values=max_values,
        stdin_buffer=stdin_buffer,
    )
    return diff_documents(reference, candidate, tolerance)


def render_diff_human(result, color=False):
    from .report import paint

    status_text = result["status"].upper()
    status_code = "32;1" if status_text == "SAME" else "31;1"
    lines = [
        f"DepthProof {__version__} diff: {paint(color, status_code, status_text)}"
    ]
    inputs = result["inputs"]
    lines.append(
        f"reference: {inputs['reference']['source']} ({inputs['reference']['rowCount']} rows, sha256 {inputs['reference']['sha256'][:16]}…)"
    )
    lines.append(
        f"candidate: {inputs['candidate']['source']} ({inputs['candidate']['rowCount']} rows, sha256 {inputs['candidate']['sha256'][:16]}…)"
    )
    validation = result["validation"]
    lines.append(
        "validation: "
        f"reference {validation['reference']['status']}, candidate {validation['candidate']['status']}"
    )
    if result["semanticFingerprintsEqual"] is None:
        fingerprint_text = "not comparable (invalid or empty input has no fingerprint)"
    elif result["semanticFingerprintsEqual"]:
        fingerprint_text = "equal"
    else:
        fingerprint_text = "different"
    lines.append("exact semantic fingerprints (pre-tolerance): " + fingerprint_text)
    diff = result["differences"]
    lines.append("")
    lines.append("inventory:")
    lines.append(
        f"  only in reference: {', '.join(diff['curvesOnlyInReference']) or '-'}"
    )
    lines.append(
        f"  only in candidate: {', '.join(diff['curvesOnlyInCandidate']) or '-'}"
    )
    if diff["unitMismatches"]:
        lines.append("  unit mismatches:")
        for item in diff["unitMismatches"][:10]:
            lines.append(
                f"    {item['curve']}: {item['reference'] or '-'} vs {item['candidate'] or '-'}"
            )
    lines.append("index grid:")
    lines.append(
        f"  rows: {diff['rowCount']['reference']} vs {diff['rowCount']['candidate']}; "
        f"unique indexes: {diff['uniqueIndexCount']['reference']} vs {diff['uniqueIndexCount']['candidate']}"
    )
    lines.append(
        f"  indexes only in reference: {diff['indexesOnlyInReference']['count']}"
        + (
            f" ({', '.join(diff['indexesOnlyInReference']['examples'])})"
            if diff["indexesOnlyInReference"]["examples"]
            else ""
        )
    )
    lines.append(
        f"  indexes only in candidate: {diff['indexesOnlyInCandidate']['count']}"
        + (
            f" ({', '.join(diff['indexesOnlyInCandidate']['examples'])})"
            if diff["indexesOnlyInCandidate"]["examples"]
            else ""
        )
    )
    lines.append("channels:")
    if not diff["channels"]:
        lines.append("  no common non-index channels")
    for channel in diff["channels"][:20]:
        bad = channel["numericMismatches"] + channel["nullMismatches"]
        state = "equal" if bad == 0 else "different"
        extra = (
            f", max difference {channel['maxDifference']}"
            if channel["maxDifference"]
            else ""
        )
        lines.append(
            f"  {channel['curve']}: {state}; {channel['equal']}/{channel['compared']} equal, "
            f"{channel['numericMismatches']} numeric and {channel['nullMismatches']} null mismatches{extra}"
        )
        for example in channel["examples"][:3]:
            if example["kind"] == "numeric":
                lines.append(
                    f"    index {example['index']}: {example['reference']} vs {example['candidate']} (Δ {example['difference']})"
                )
            else:
                lines.append(
                    f"    index {example['index']}: {example['reference'] or 'NULL'} vs {example['candidate'] or 'NULL'}"
                )
    if len(diff["channels"]) > 20:
        lines.append(
            f"  … {len(diff['channels']) - 20} further channels omitted; use --json for the full report"
        )
    lines.append("(hashes truncated; full SHA-256 values are in --json output)")
    return "\n".join(lines) + "\n"
