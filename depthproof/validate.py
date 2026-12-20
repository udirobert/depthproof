"""LAS 2.0 structural, metadata and data-grid validation."""

from __future__ import annotations

from decimal import Decimal

from .decimalmath import (
    integral_quotient,
    integral_quotient_parts,
    parts,
    sign_of_pair,
    subtract_parts,
)
from .fingerprint import semantic_fingerprint
from .parser import EXP_NUMBER, metadata_decimal

INDEX_MNEMONICS = {"DEPT", "DEPTH", "TIME", "INDEX"}


def decimal_text(value):
    if value is None:
        return None
    return str(value)


def validate_document(doc):
    """Validate a parsed document in place and return it."""
    findings = doc.findings
    if doc.byte_count == 0:
        # Empty input already carries the fatal DP029 finding; every other
        # finding would be cascade noise derived from the same absence.
        return doc
    keys = [section.key for section in doc.sections]
    has_v = "V" in keys
    has_w = "W" in keys
    has_c = "C" in keys
    has_a = "A" in keys

    for required in ("V", "W", "C", "A"):
        if required not in keys:
            findings.add("missing-section", f"required section ~{required} is absent")

    if keys and keys[0] != "V":
        findings.add(
            "section-order", "~V must be the first section", line=doc.sections[0].line
        )
    positions = {key: keys.index(key) for key in set(keys)}
    if all(key in positions for key in ("V", "W")) and positions["W"] < positions["V"]:
        findings.add("section-order", "~W occurs before ~V")
    if "A" in positions:
        for key in ("W", "C", "P", "O"):
            if key in positions and positions[key] > positions["A"]:
                findings.add("section-order", f"~{key} occurs after ~A")
    if "V" in positions:
        for index, key in enumerate(keys):
            if key not in {"V", "W", "C", "P", "O", "A"} and index < positions["V"]:
                findings.add("section-order", f"custom section ~{key} occurs before ~V")

    for reserved in ("V", "W", "C", "P", "O", "A"):
        count = keys.count(reserved)
        if count > 1:
            findings.add(
                "duplicate-section",
                f"standard section ~{reserved} occurs {count} times",
            )

    version_item = doc.header_value("V", "VERS")
    wrap_item = doc.header_value("V", "WRAP")
    if version_item is None:
        if has_v:
            findings.add("missing-required-field", "VERS is missing from ~V")
    else:
        version_value = metadata_decimal(version_item.value)
        if version_value != Decimal("2.0"):
            findings.add(
                "invalid-version",
                f"VERS is {version_item.value!r}; DepthProof validates LAS 2.0 files",
                line=version_item.line,
            )
    if wrap_item is None:
        if has_v:
            findings.add("missing-required-field", "WRAP is missing from ~V")
    elif wrap_item.value.strip(" ") not in {"YES", "NO"}:
        findings.add(
            "invalid-wrap",
            f"WRAP is {wrap_item.value!r}, expected YES or NO",
            line=wrap_item.line,
        )

    metadata = {}
    for mnemonic in ("STRT", "STOP", "STEP", "NULL"):
        item = doc.header_value("W", mnemonic)
        if item is None:
            if has_w:
                findings.add(
                    "missing-required-field", f"{mnemonic} is missing from ~W"
                )
            metadata[mnemonic] = None
            continue
        raw_value = item.value.strip(" ")
        value = metadata_decimal(raw_value)
        if len(raw_value) > 128:
            findings.add(
                "long-token",
                f"{mnemonic} numeric metadata is {len(raw_value)} characters, above the 128-character safety limit",
                line=item.line,
            )
        elif "e" in raw_value.lower() and EXP_NUMBER.match(raw_value):
            exponent_text = raw_value.lower().rsplit("e", 1)[1]
            if abs(int(exponent_text)) > 999:
                findings.add(
                    "numeric-exponent-limit",
                    f"{mnemonic} exponent {exponent_text} exceeds the ±999 exact-arithmetic safety bound",
                    line=item.line,
                )
            elif value is None:
                findings.add(
                    "invalid-metadata-number",
                    f"{mnemonic} value {item.value!r} is not an integer or decimal floating-point number",
                    line=item.line,
                )
        elif value is None:
            findings.add(
                "invalid-metadata-number",
                f"{mnemonic} value {item.value!r} is not an integer or decimal floating-point number",
                line=item.line,
            )
        metadata[mnemonic] = value

    # LAS 2.0 also names provenance lines in ~W. Regional practice varies:
    # PROV is the Canadian form, while CNTY/STAT/CTRY are the non-Canadian
    # alternative. These are compatibility warnings rather than numeric-core
    # errors, but they are explicit rather than silently ignored. When ~W
    # itself is absent, DP001 already reports that; per-field warnings would
    # be cascade noise.
    if has_w:
        for mnemonic in ("COMP", "WELL", "FLD", "LOC", "SRVC", "DATE"):
            if doc.header_value("W", mnemonic) is None:
                findings.add(
                    "missing-provenance-field", f"{mnemonic} is absent from ~W"
                )
        if doc.header_value("W", "PROV") is None:
            missing_region = [
                key
                for key in ("CNTY", "STAT", "CTRY")
                if doc.header_value("W", key) is None
            ]
            if missing_region:
                findings.add(
                    "missing-provenance-field",
                    "neither PROV nor the complete CNTY/STAT/CTRY regional alternative is present; missing "
                    + ", ".join(missing_region),
                )
        if doc.header_value("W", "UWI") is None and doc.header_value("W", "API") is None:
            findings.add(
                "missing-provenance-field", "neither UWI nor API identifies the well"
            )

    well = doc.header_value("W", "WELL")
    uwi = doc.header_value("W", "UWI")
    api = doc.header_value("W", "API")
    if has_w and not any(item and item.value.strip(" ") for item in (well, uwi, api)):
        findings.add(
            "missing-well-identity",
            "none of WELL, UWI or API contains a non-empty identifier",
        )

    curves = doc.curves
    if not curves:
        if has_c:
            findings.add(
                "missing-curve-definition",
                "~C contains no parseable curve definitions",
            )
    else:
        seen = {}
        for curve in curves:
            key = curve.mnemonic.upper()
            if key in seen:
                findings.add(
                    "duplicate-curve",
                    f"curve mnemonic {curve.mnemonic!r} is defined at lines {seen[key]} and {curve.line}",
                    line=curve.line,
                )
            else:
                seen[key] = curve.line
        first = curves[0].mnemonic
        if first not in INDEX_MNEMONICS:
            findings.add(
                "missing-index-curve",
                f"first curve {curves[0].mnemonic!r} is not one of the LAS 2.0 index mnemonics DEPT, DEPTH, TIME or INDEX",
                line=curves[0].line,
            )

    # Depth-index unit consistency is explicit in LAS 2.0: STRT, STOP,
    # STEP and the first curve must use the same unit, and depth units are
    # restricted to M, F or FT. Compare case-sensitively because units are
    # symbols, not free text.
    if curves:
        index_unit = curves[0].unit
        index_is_depth = curves[0].mnemonic.upper() in {"DEPT", "DEPTH"}
        units = []
        for mnemonic in ("STRT", "STOP", "STEP"):
            item = doc.header_value("W", mnemonic)
            if item is not None:
                units.append((mnemonic, item.unit, item.line))
        if index_is_depth:
            for mnemonic, unit, line in units + [
                ("index curve", index_unit, curves[0].line)
            ]:
                if unit not in {"M", "F", "FT"}:
                    findings.add(
                        "invalid-index-unit",
                        f"{mnemonic} uses unit {unit!r}; depth indexes must use M, F or FT",
                        line=line,
                    )
        if units:
            expected = units[0][1]
            for mnemonic, unit, line in units[1:] + [
                ("index curve", index_unit, curves[0].line)
            ]:
                if unit != expected:
                    findings.add(
                        "index-unit-mismatch",
                        f"{mnemonic} unit {unit!r} differs from STRT unit {expected!r}",
                        line=line,
                    )

    rows = doc.rows
    input_truncated = any(
        finding.rule == "resource-limit" for finding in findings.findings
    )
    if not rows:
        if has_a:
            findings.add(
                "no-data-rows", "the ~A section contains no complete data rows"
            )
        return doc

    strt = metadata.get("STRT")
    stop = metadata.get("STOP")
    step = metadata.get("STEP")
    null = metadata.get("NULL")
    if step == Decimal(0):
        findings.add(
            "metadata-step-zero",
            "STEP is zero; LAS 2.0 uses this when successive index increments are not exactly consistent",
        )

    if (
        strt is not None
        and stop is not None
        and step not in (None, Decimal(0))
        and strt != stop
        and sign_of_pair(subtract_parts(stop, strt)) != (1 if step > 0 else -1)
    ):
        findings.add(
            "metadata-direction-mismatch",
            f"STEP sign does not move from STRT {strt} toward STOP {stop}",
        )

    # The standard's divisibility rule is absolute, not merely relative to
    # STRT: each of STRT, STOP and every index value divided by STEP must be
    # a whole number. This is the guard against rounded depth grids.
    if step not in (None, Decimal(0)):
        for mnemonic in ("STRT", "STOP"):
            value = metadata.get(mnemonic)
            item = doc.header_value("W", mnemonic)
            if value is not None and integral_quotient(value, step) is None:
                findings.add(
                    "index-step-mismatch",
                    f"{mnemonic} {value} divided by STEP {step} is not a whole number",
                    line=item.line if item else None,
                )

    indexes = []
    index_seen = set()
    previous = None
    increasing_possible = True
    decreasing_possible = True
    monotonic_reported = False
    duplicates = set()
    divisibility_cache = {}
    for row in rows:
        if not row.values:
            continue
        index = row.values[0]
        if index is None:
            continue
        if index in index_seen and index not in duplicates:
            findings.add(
                "duplicate-index",
                f"index value {index} occurs more than once",
                line=row.line,
            )
            duplicates.add(index)
        indexes.append(index)
        index_seen.add(index)
        if previous is not None:
            if index <= previous:
                increasing_possible = False
            if index >= previous:
                decreasing_possible = False
            if (
                not increasing_possible
                and not decreasing_possible
                and not monotonic_reported
            ):
                findings.add(
                    "index-not-monotonic",
                    f"index sequence is neither consistently increasing nor consistently decreasing at {index} after {previous}",
                    line=row.line,
                )
                monotonic_reported = True
        if step not in (None, Decimal(0)):
            if index not in divisibility_cache:
                divisibility_cache[index] = integral_quotient(index, step) is not None
            if not divisibility_cache[index]:
                grid_hint = (
                    f"index values must lie on the STRT + n*STEP grid (STRT {strt}, STEP {step})"
                    if strt is not None
                    else "index values must lie on a whole-multiple-of-STEP grid"
                )
                findings.add(
                    "index-step-mismatch",
                    f"index {index} divided by STEP {step} is not a whole number; {grid_hint}",
                    line=row.line,
                )
        previous = index

    if indexes:
        if strt is not None and indexes[0] != strt:
            findings.add(
                "index-start-mismatch",
                f"first index {indexes[0]} differs from STRT {strt}",
                line=rows[0].line,
            )
        if not input_truncated and stop is not None and indexes[-1] != stop:
            findings.add(
                "index-stop-mismatch",
                f"last index {indexes[-1]} differs from STOP {stop}",
                line=rows[-1].line,
            )

    if (
        not input_truncated
        and strt is not None
        and stop is not None
        and step not in (None, Decimal(0))
    ):
        interval = subtract_parts(stop, strt)
        quotient = integral_quotient_parts(interval, parts(step))
        if quotient is not None and quotient >= 0:
            if quotient > len(rows):
                findings.add(
                    "row-count-mismatch",
                    f"file has {len(rows)} rows but STRT/STOP/STEP declare at least {quotient + 1}",
                )
            else:
                expected = quotient + 1
                if len(rows) != expected:
                    findings.add(
                        "row-count-mismatch",
                        f"file has {len(rows)} rows but STRT/STOP/STEP declare {expected}",
                    )
        else:
            findings.add(
                "row-count-mismatch",
                "STRT/STOP/STEP do not describe a non-negative whole number of row intervals",
            )

    if null is not None and curves:
        for column, curve in enumerate(curves[1:], 1):
            total = 0
            null_count = 0
            for row in rows:
                if column >= len(row.values):
                    continue
                value = row.values[column]
                if value is None:
                    continue
                total += 1
                if value == null:
                    null_count += 1
            if total and null_count * 2 > total:
                findings.add(
                    "high-null-ratio",
                    f"curve {curve.mnemonic} is the NULL sentinel in {null_count}/{total} parsed values ({null_count / total:.1%})",
                )
    return doc


def summarize_document(doc):
    curves = []
    null_item = doc.header_value("W", "NULL")
    null_value = metadata_decimal(null_item.value) if null_item else None
    for column, curve in enumerate(doc.curves):
        values = []
        null_count = 0
        parsed_count = 0
        for row in doc.rows:
            if column >= len(row.values):
                continue
            value = row.values[column]
            if value is None:
                continue
            parsed_count += 1
            if null_value is not None and value == null_value:
                null_count += 1
            else:
                values.append(value)
        entry = {
            "mnemonic": curve.mnemonic,
            "unit": curve.unit,
            "description": curve.description,
            "parsedValues": parsed_count,
            "nullCount": null_count,
        }
        if parsed_count:
            entry["nullPercent"] = round(null_count * 100 / parsed_count, 3)
        if values:
            entry["minimum"] = str(min(values))
            entry["maximum"] = str(max(values))
        curves.append(entry)

    indexes = [
        row.values[0] for row in doc.rows if row.values and row.values[0] is not None
    ]
    return {
        "source": doc.source,
        "sha256": doc.sha256,
        "bytes": doc.byte_count,
        "lines": doc.line_count,
        "lineEndings": doc.line_endings,
        "version": doc.version,
        "wrap": doc.wrap,
        "sections": [section.key for section in doc.sections],
        "semanticSha256": semantic_fingerprint(doc),
        "curveCount": len(doc.curves),
        "rowCount": len(doc.rows),
        "index": {
            "first": str(indexes[0]) if indexes else None,
            "last": str(indexes[-1]) if indexes else None,
        },
        "curves": curves,
    }
