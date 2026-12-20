"""Stable validation rule catalog.

The rule identifiers are part of DepthProof's public report contract. Keep them
stable; add new rules rather than renaming existing ones.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    code: str
    title: str
    severity: str
    description: str


def _r(code, title, severity, description):
    return Rule(code, title, severity, description)


RULES = {
    "input-error": _r(
        "DP000",
        "Input error",
        "fatal",
        "The input could not be read or decoded as a text LAS file.",
    ),
    "missing-section": _r(
        "DP001",
        "Required section missing",
        "error",
        "A section required by LAS 2.0 is absent.",
    ),
    "section-order": _r(
        "DP002",
        "Section order invalid",
        "error",
        "Required and custom sections appear in an invalid order.",
    ),
    "duplicate-section": _r(
        "DP003",
        "Duplicate standard section",
        "error",
        "A standard section occurs more than once.",
    ),
    "stray-content": _r(
        "DP004",
        "Content outside a section",
        "error",
        "Non-comment content appears before the first section header.",
    ),
    "malformed-header-item": _r(
        "DP005",
        "Malformed header item",
        "error",
        "A header line cannot be interpreted as MNEM.UNIT VALUE : DESCRIPTION.",
    ),
    "duplicate-header-item": _r(
        "DP006",
        "Duplicate header mnemonic",
        "warning",
        "A mnemonic occurs more than once in one header section.",
    ),
    "missing-required-field": _r(
        "DP007",
        "Required header field missing",
        "error",
        "A required LAS 2.0 header mnemonic is absent.",
    ),
    "invalid-version": _r(
        "DP008",
        "Unsupported LAS version",
        "error",
        "The file does not declare LAS version 2.0.",
    ),
    "invalid-wrap": _r(
        "DP009", "Invalid WRAP declaration", "error", "WRAP must be YES or NO."
    ),
    "invalid-character": _r(
        "DP010",
        "Character outside LAS ASCII set",
        "error",
        "LAS 2.0 permits CR, LF and printable ASCII 32-126 only.",
    ),
    "nonstandard-line-ending": _r(
        "DP011",
        "Non-CRLF line endings",
        "warning",
        "LAS 2.0 specifies CRLF line termination; LF or CR was used.",
    ),
    "missing-curve-definition": _r(
        "DP012",
        "Curve definition missing",
        "error",
        "The curve section is empty or malformed.",
    ),
    "duplicate-curve": _r(
        "DP013",
        "Duplicate curve mnemonic",
        "error",
        "Two curves use the same mnemonic, making column identity ambiguous.",
    ),
    "data-row-width": _r(
        "DP014",
        "Data row width mismatch",
        "error",
        "A data row does not contain exactly one value per defined curve.",
    ),
    "invalid-number": _r(
        "DP015",
        "Invalid numeric value",
        "error",
        "LAS 2.0 data and numeric header fields must be integer or decimal floating-point values.",
    ),
    "nonstandard-exponent": _r(
        "DP016",
        "Exponential notation",
        "info",
        "Reserved for catalog stability. Exponential (FORTRAN-style) numeric notation is accepted and interpreted exactly within the documented exponent bound, so this rule is no longer emitted.",
    ),
    "incomplete-wrapped-row": _r(
        "DP017",
        "Incomplete wrapped row",
        "error",
        "A wrapped-mode record ended before all curve values were supplied.",
    ),
    "no-data-rows": _r(
        "DP018",
        "No data rows",
        "error",
        "The ASCII data section contains no complete records.",
    ),
    "index-start-mismatch": _r(
        "DP019",
        "First index differs from STRT",
        "error",
        "The first index value does not equal the STRT header value.",
    ),
    "index-stop-mismatch": _r(
        "DP020",
        "Last index differs from STOP",
        "error",
        "The last index value does not equal the STOP header value.",
    ),
    "index-step-mismatch": _r(
        "DP021",
        "Index not on STEP grid",
        "error",
        "An index value is not a whole number of STEP increments from STRT.",
    ),
    "index-not-monotonic": _r(
        "DP022",
        "Index not monotonic",
        "error",
        "Index values do not move consistently in the direction implied by STRT/STOP/STEP.",
    ),
    "duplicate-index": _r(
        "DP023", "Duplicate index value", "error", "Two rows use the same index value."
    ),
    "metadata-step-zero": _r(
        "DP024",
        "STEP zero declares a nonuniform grid",
        "info",
        "LAS 2.0 uses STEP 0 when successive index increments are not exactly consistent.",
    ),
    "metadata-direction-mismatch": _r(
        "DP025",
        "STEP direction mismatch",
        "error",
        "The sign of STEP does not move from STRT toward STOP.",
    ),
    "row-count-mismatch": _r(
        "DP026",
        "Row count mismatch",
        "error",
        "The number of rows does not match the interval declared by STRT/STOP/STEP.",
    ),
    "missing-well-identity": _r(
        "DP027",
        "Well identity missing",
        "warning",
        "Neither WELL nor UWI/API identifies the well.",
    ),
    "high-null-ratio": _r(
        "DP028",
        "High null ratio",
        "warning",
        "More than half of a curve's values are the declared NULL sentinel.",
    ),
    "empty-file": _r("DP029", "Empty input", "fatal", "The input contains no bytes."),
    "resource-limit": _r(
        "DP030",
        "Resource limit exceeded",
        "fatal",
        "The input exceeds a configured byte, line, value-count, token or row safety limit.",
    ),
    "comment-in-data": _r(
        "DP031",
        "Comment inside data section",
        "error",
        "LAS 2.0 defines comment lines above ~A; a comment inside the ASCII data section is not a numeric measurement row.",
    ),
    "blank-data-line": _r(
        "DP032",
        "Blank line inside data section",
        "error",
        "A blank line inside the ASCII data section was ignored.",
    ),
    "section-after-data": _r(
        "DP033",
        "Section header inside data",
        "error",
        "LAS 2.0 requires ~A to be the final section.",
    ),
    "missing-index-curve": _r(
        "DP034",
        "Index curve missing",
        "error",
        "The first curve is missing or cannot serve as the index channel.",
    ),
    "invalid-metadata-number": _r(
        "DP035",
        "Invalid numeric header metadata",
        "error",
        "STRT, STOP, STEP or NULL is not a valid decimal number.",
    ),
    "unparsable-header-section": _r(
        "DP036",
        "Header section not parsed",
        "info",
        "A custom or vendor section is retained as opaque text rather than interpreted.",
    ),
    "long-token": _r(
        "DP037",
        "Numeric token too long",
        "error",
        "A numeric token exceeds the configured token-length safety limit.",
    ),
    "index-unit-mismatch": _r(
        "DP038",
        "Index units inconsistent",
        "error",
        "STRT, STOP, STEP and the index curve must use identical units.",
    ),
    "invalid-index-unit": _r(
        "DP039",
        "Invalid depth unit",
        "error",
        "A depth index must use M, F or FT for STRT/STOP/STEP and the index curve.",
    ),
    "wrapped-line-too-long": _r(
        "DP040",
        "Wrapped data line too long",
        "error",
        "In wrapped mode data lines must not exceed 80 characters including CR/LF.",
    ),
    "missing-provenance-field": _r(
        "DP041",
        "Well provenance field missing",
        "warning",
        "A LAS 2.0 well-information provenance mnemonic or regional alternative is absent.",
    ),
    "malformed-section-header": _r(
        "DP042",
        "Malformed section header",
        "error",
        "A section header must contain an alphabetic section character immediately after the tilde.",
    ),
    "nonstandard-section-case": _r(
        "DP043",
        "Lowercase section character",
        "warning",
        "LAS 2.0 reserved section characters are uppercase.",
    ),
    "invalid-header-mnemonic": _r(
        "DP044",
        "Invalid header mnemonic",
        "error",
        "A header mnemonic must not contain internal spaces, dots or colons.",
    ),
    "invalid-header-unit": _r(
        "DP045",
        "Invalid header unit",
        "error",
        "A header unit must directly follow the dot and must not contain spaces or colons.",
    ),
    "numeric-exponent-limit": _r(
        "DP046",
        "Numeric exponent outside exact-arithmetic bound",
        "error",
        "An exponential numeric token exceeds the documented exact-arithmetic safety bound.",
    ),
    "byte-order-mark": _r(
        "DP047",
        "UTF-8 byte order mark",
        "error",
        "The input begins with a UTF-8 byte order mark, which is outside the LAS 2.0 ASCII format. The mark is reported and skipped so the remaining bytes can still be parsed, but the file does not conform.",
    ),
}


def as_catalog():
    return [
        {
            "code": rule.code,
            "id": key,
            "title": rule.title,
            "severity": rule.severity,
            "description": rule.description,
        }
        for key, rule in sorted(RULES.items(), key=lambda item: item[1].code)
    ]
