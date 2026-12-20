"""Strict, loss-aware LAS 2.0 parser.

The parser deliberately separates physical input handling, section parsing and
numeric data parsing. It records enough raw evidence for line-precise reports
without attempting silent repair.
"""

from __future__ import annotations

import hashlib
import re
from decimal import Decimal, InvalidOperation

from .model import DataRow, FindingCollector, HeaderItem, LasDocument, Section

PLAIN_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")
EXP_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)[eE][+-]?\d+$")
LINE_ENDING = re.compile(rb"\r\n|\r|\n")
SPACE_RUN = re.compile(r" +")
HEADER_SECTION_KEYS = {"V", "W", "C", "P"}
OPAQUE_STANDARD_KEYS = {"O"}
RESERVED_KEYS = HEADER_SECTION_KEYS | OPAQUE_STANDARD_KEYS | {"A"}


def las_strip(text):
    return text.strip(" ")


def las_split(text, max_parts=None):
    text = las_strip(text)
    if not text:
        return [], False
    if max_parts is None:
        return SPACE_RUN.split(text), False
    parts = SPACE_RUN.split(text, max_parts)
    return parts[:max_parts], len(parts) > max_parts


def metadata_decimal(text):
    text = (text or "").strip(" ")
    if len(text) > 128:
        return None
    if not (PLAIN_NUMBER.match(text) or EXP_NUMBER.match(text)):
        return None
    if "e" in text.lower():
        exponent_text = text.lower().rsplit("e", 1)[1]
        try:
            if abs(int(exponent_text)) > 999:
                return None
        except ValueError:
            return None
    try:
        return Decimal(text)
    except (InvalidOperation, ValueError):
        return None


def physical_lines(data: bytes):
    """Yield (line_number, content_bytes, ending_name) without a full line list."""
    position = 0
    line_number = 1
    for match in LINE_ENDING.finditer(data):
        terminator = match.group()
        ending = (
            "crlf" if terminator == b"\r\n" else "cr" if terminator == b"\r" else "lf"
        )
        yield line_number, data[position : match.start()], ending
        position = match.end()
        line_number += 1
    if position < len(data):
        yield line_number, data[position:], "none"


def scan_characters(raw: bytes, line_no: int, findings: FindingCollector):
    examples = []
    bad_count = 0
    for column, byte in enumerate(raw, 1):
        if not (32 <= byte <= 126):
            bad_count += 1
            if len(examples) < 5:
                examples.append((column, byte))
    for column, byte in examples:
        findings.add(
            "invalid-character",
            f"byte 0x{byte:02x} is outside the LAS printable ASCII set",
            line=line_no,
            column=column,
        )
    if bad_count > len(examples):
        findings.add(
            "invalid-character",
            f"{bad_count - len(examples)} further non-LAS bytes occur on this line",
            line=line_no,
        )


def parse_header_item(raw: str, line_no: int):
    """Parse MNEM.UNIT VALUE : DESCRIPTION without guessing.

    The LAS 2.0 delimiters are the first dot, the first space after that
    dot, and the last colon. DATA may itself contain colons, which is why the
    final colon is the description delimiter.
    """
    colon = raw.rfind(":")
    if colon < 0:
        return None
    left = raw[:colon]
    description = raw[colon + 1 :]
    dot = left.find(".")
    if dot < 0:
        return None
    mnemonic = las_strip(left[:dot])
    if not mnemonic:
        return None
    after = left[dot + 1 :]
    space = after.find(" ")
    if space < 0:
        return None
    unit = las_strip(after[:space])
    value = las_strip(after[space + 1 :])
    return HeaderItem(
        mnemonic=mnemonic,
        unit=unit,
        value=value,
        description=las_strip(description),
        line=line_no,
        raw=raw,
    )


def parse_number(token: str, line_no: int, findings: FindingCollector, max_token=128):
    if len(token) > max_token:
        findings.add(
            "long-token",
            f"numeric token is {len(token)} characters, above the {max_token}-character safety limit",
            line=line_no,
        )
        return None
    exponent = False
    if PLAIN_NUMBER.match(token):
        pass
    elif EXP_NUMBER.match(token):
        exponent = True
    else:
        findings.add(
            "invalid-number",
            f"{token!r} is not an integer or decimal floating-point value",
            line=line_no,
        )
        return None
    if exponent:
        exponent_text = re.search(r"[eE]([+-]?\d+)$", token).group(1)
        if abs(int(exponent_text)) > 999:
            findings.add(
                "numeric-exponent-limit",
                f"numeric exponent {exponent_text} exceeds the ±999 exact-arithmetic safety bound",
                line=line_no,
            )
            return None
    try:
        value = Decimal(token)
    except (InvalidOperation, ValueError):
        findings.add(
            "invalid-number",
            f"{token!r} cannot be converted to a decimal number",
            line=line_no,
        )
        return None
    # Exponential notation is accepted: Decimal parses it exactly into a
    # coefficient/exponent pair, so grid arithmetic stays exact (the ±999
    # bound above is the safety limit, not the notation).
    return value


def normalize_row(tokens, count, line_no, findings, max_token=128):
    if len(tokens) != count:
        findings.add(
            "data-row-width",
            f"row has {len(tokens)} values but {count} curves are defined",
            line=line_no,
        )
    padded = list(tokens[:count])
    values = []
    for token in padded:
        if token is None:
            values.append(None)
        else:
            values.append(parse_number(token, line_no, findings, max_token=max_token))
    return DataRow(values=tuple(values), line=line_no)


def terminator_bytes(ending):
    if ending == "crlf":
        return b"\r\n"
    if ending in {"lf", "cr"}:
        return b"\n" if ending == "lf" else b"\r"
    return b""


def parse_data_lines(
    data_lines,
    curve_count,
    wrap,
    findings,
    max_rows,
    max_token=128,
    max_values=2000000,
):
    rows = []
    total_values = 0
    if curve_count <= 0:
        for line_no, _text, _physical_length in data_lines:
            if curve_count == 0:
                findings.add(
                    "missing-curve-definition",
                    "data cannot be mapped because no curves are defined",
                    line=line_no,
                )
        return rows

    if wrap != "YES":
        for line_no, text, _physical_length in data_lines:
            stripped = las_strip(text)
            if not stripped or stripped.startswith("#"):
                continue
            remaining = max_values - total_values
            tokens, truncated = las_split(stripped, remaining + 1)
            if truncated or len(tokens) > remaining:
                findings.add(
                    "resource-limit",
                    f"more than {max_values} data values",
                    line=line_no,
                )
                break
            row = normalize_row(
                tokens, curve_count, line_no, findings, max_token=max_token
            )
            rows.append(row)
            total_values += len(tokens)
            if len(rows) > max_rows:
                rows.pop()
                findings.add(
                    "resource-limit", f"more than {max_rows} data rows", line=line_no
                )
                break
        return rows

    current_tokens = []
    current_line = None

    def finish():
        nonlocal current_tokens, current_line, total_values
        if current_tokens:
            token_count = len(current_tokens)
            rows.append(
                normalize_row(
                    current_tokens,
                    curve_count,
                    current_line,
                    findings,
                    max_token=max_token,
                )
            )
            total_values += token_count
            current_tokens = []
            current_line = None

    for line_no, text, physical_length in data_lines:
        # LAS wrapped-mode lines are at most 80 characters including the
        # line terminator actually present. The final line may legitimately
        # have no terminator, and LF-only input has a one-byte terminator.
        if physical_length > 80:
            findings.add(
                "wrapped-line-too-long",
                f"wrapped data line is {physical_length} characters including its line terminator; maximum is 80",
                line=line_no,
            )
        stripped = las_strip(text)
        if not stripped or stripped.startswith("#"):
            continue
        remaining = max_values - total_values - len(current_tokens)
        tokens, truncated = las_split(stripped, remaining + 1)
        if truncated or len(tokens) > remaining:
            findings.add(
                "resource-limit",
                f"more than {max_values} data values",
                line=line_no,
            )
            break
        if not current_tokens:
            if len(tokens) != 1:
                findings.add(
                    "data-row-width",
                    "wrapped record does not begin with a single index value; interpreting the line as one record",
                    line=line_no,
                )
            current_tokens = list(tokens)
            current_line = line_no
        else:
            current_tokens.extend(tokens)
        if len(current_tokens) > curve_count:
            findings.add(
                "incomplete-wrapped-row",
                f"wrapped record supplies more than {curve_count} values, so record boundaries are inconsistent",
                line=line_no,
            )
            finish()
        elif len(current_tokens) == curve_count:
            finish()
        if len(rows) > max_rows:
            rows.pop()
            findings.add(
                "resource-limit", f"more than {max_rows} data rows", line=line_no
            )
            break

    if current_tokens:
        findings.add(
            "incomplete-wrapped-row",
            f"wrapped record starting here has {len(current_tokens)} of {curve_count} values at end of file",
            line=current_line,
        )
        if len(rows) >= max_rows:
            findings.add(
                "resource-limit", f"more than {max_rows} data rows", line=current_line
            )
        else:
            rows.append(
                normalize_row(
                    current_tokens,
                    curve_count,
                    current_line,
                    findings,
                    max_token=max_token,
                )
            )
    return rows


def parse_las_bytes(
    data: bytes,
    source="<stdin>",
    max_rows=100000,
    max_token=128,
    max_lines=1000000,
    max_values=2000000,
):
    findings = FindingCollector()
    digest = hashlib.sha256(data).hexdigest()
    byte_count = len(data)
    if byte_count == 0:
        findings.add("empty-file", "input contains no bytes")
        return LasDocument(source, digest, byte_count, [], [], findings, 0, {})

    # A leading UTF-8 BOM is reported once and skipped for parsing; the
    # evidence digest and byte count above still cover the original bytes.
    if data.startswith(b"\xef\xbb\xbf"):
        findings.add(
            "byte-order-mark",
            "input starts with a UTF-8 byte order mark, which is outside the LAS 2.0 ASCII format; the mark was skipped for parsing",
            line=1,
            column=1,
        )
        data = data[3:]

    crlf_count = data.count(b"\r\n")
    endings = {
        "crlf": crlf_count,
        "lf": data.count(b"\n") - crlf_count,
        "cr": data.count(b"\r") - crlf_count,
        "none": 1 if data[-1:] not in {b"\r", b"\n"} else 0,
    }
    line_count = sum(endings.values())
    sections = []
    current = None
    data_lines = []
    in_data = False
    stray_reported = False

    for line_no, raw, ending in physical_lines(data):
        if line_no > max_lines:
            findings.add(
                "resource-limit",
                f"more than {max_lines} physical input lines",
                line=line_no,
            )
            break
        scan_characters(raw, line_no, findings)
        text = raw.decode("ascii", errors="replace")
        stripped = text.lstrip(" ")
        if not in_data and stripped.startswith("~"):
            raw_key = stripped[1:2]
            if not raw_key or not raw_key.isalpha():
                findings.add(
                    "malformed-section-header",
                    "section header must have an alphabetic section character immediately after the tilde",
                    line=line_no,
                )
            key = raw_key if raw_key else "?"
            if raw_key.isalpha() and raw_key != raw_key.upper():
                findings.add(
                    "nonstandard-section-case",
                    f"section character {raw_key!r} is lowercase; LAS reserved section characters are uppercase",
                    line=line_no,
                )
            title = stripped[2:].strip() if len(stripped) > 2 else ""
            current = Section(key=key, title=title, line=line_no)
            sections.append(current)
            if key == "A":
                in_data = True
            continue

        if in_data:
            if stripped.startswith("~"):
                findings.add(
                    "section-after-data",
                    "section header occurs inside or after the ASCII data section",
                    line=line_no,
                )
            else:
                physical_length = len(raw) + len(terminator_bytes(ending))
                if not stripped:
                    findings.add(
                        "blank-data-line",
                        "blank line inside the data section was ignored",
                        line=line_no,
                    )
                    if physical_length > 80:
                        data_lines.append((line_no, text, physical_length))
                elif stripped.startswith("#"):
                    findings.add(
                        "comment-in-data",
                        "comment line inside the data section was ignored",
                        line=line_no,
                    )
                    if physical_length > 80:
                        data_lines.append((line_no, text, physical_length))
                else:
                    data_lines.append((line_no, text, physical_length))
            continue

        if current is None:
            if stripped and not stripped.startswith("#") and not stray_reported:
                findings.add(
                    "stray-content",
                    "content appears before the first LAS section header",
                    line=line_no,
                )
                stray_reported = True
            continue
        current.opaque_lines.append((line_no, text))

    if endings["lf"] or endings["cr"]:
        findings.add(
            "nonstandard-line-ending",
            f"input uses LF-only or CR-only termination ({endings['lf']} LF, {endings['cr']} CR lines); LAS 2.0 specifies CRLF except optionally on the last line",
        )

    # Parse only the formatted header sections. ~O and custom sections are
    # deliberately opaque because free text there must not be misparsed.
    for section in sections:
        if section.key in HEADER_SECTION_KEYS:
            seen = set()
            for line_no, raw in section.opaque_lines:
                stripped = las_strip(raw)
                if not stripped or stripped.startswith("#"):
                    continue
                item = parse_header_item(raw, line_no)
                if item is None:
                    findings.add(
                        "malformed-header-item",
                        "expected MNEM.UNIT VALUE : DESCRIPTION",
                        line=line_no,
                    )
                    continue
                prefix = raw[: raw.find(".")]
                core_mnemonic = las_strip(prefix)
                if (
                    any(char.isspace() for char in core_mnemonic)
                    or ":" in core_mnemonic
                    or "." in core_mnemonic
                ):
                    findings.add(
                        "invalid-header-mnemonic",
                        f"mnemonic {core_mnemonic!r} contains an internal space, dot or colon",
                        line=line_no,
                    )
                if ":" in item.unit or any(char.isspace() for char in item.unit):
                    findings.add(
                        "invalid-header-unit",
                        f"unit {item.unit!r} contains a space or colon",
                        line=line_no,
                    )
                key = item.mnemonic.upper()
                if key in seen:
                    findings.add(
                        "duplicate-header-item",
                        f"mnemonic {item.mnemonic!r} occurs more than once in section ~{section.key}",
                        line=line_no,
                    )
                seen.add(key)
                section.items.append(item)
        elif section.key not in OPAQUE_STANDARD_KEYS and section.key != "A":
            if any(
                las_strip(line) and not las_strip(line).startswith("#")
                for _ln, line in section.opaque_lines
            ):
                findings.add(
                    "unparsable-header-section",
                    f"custom section ~{section.key} is retained as opaque text",
                    line=section.line,
                )
        section.opaque_lines = [line for _line_no, line in section.opaque_lines]

    temp = LasDocument(
        source, digest, byte_count, sections, [], findings, line_count, endings
    )
    rows = parse_data_lines(
        data_lines,
        len(temp.curves),
        temp.wrap,
        findings,
        max_rows,
        max_token=max_token,
        max_values=max_values,
    )
    return LasDocument(
        source, digest, byte_count, sections, rows, findings, line_count, endings
    )
