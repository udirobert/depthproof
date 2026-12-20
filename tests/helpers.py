from __future__ import annotations


def format_value(value):
    if isinstance(value, (int, float)):
        return f"{value:g}"
    return str(value)


def las_text(
    rows=((100.0, 10.0), (100.5, 11.0), (101.0, 12.0)),
    wrap="NO",
    null="-999.25",
    extra_well="",
    curve_lines=None,
    newline="\r\n",
):
    if curve_lines is None:
        curve_lines = [
            " DEPT.FT                              : DEPTH",
            " GR  .GAPI                            : GAMMA RAY",
        ]
    curve_block = newline.join(curve_lines)
    data_lines = []
    if wrap == "YES":
        for depth, value in rows:
            data_lines.append(format_value(depth))
            data_lines.append(" " + format_value(value))
    else:
        for depth, value in rows:
            data_lines.append(f" {format_value(depth)} {format_value(value)}")
    lines = [
        "~VERSION INFORMATION",
        " VERS.                          2.0 : CWLS LOG ASCII STANDARD - VERSION 2.0",
        f" WRAP.                          {wrap} : ONE LINE PER DEPTH STEP"
        if wrap == "NO"
        else f" WRAP.                         {wrap} : MULTIPLE LINES PER DEPTH STEP",
        "~WELL INFORMATION",
        " STRT.FT                       100.0 : START DEPTH",
        " STOP.FT                       101.0 : STOP DEPTH",
        " STEP.FT                         0.5 : STEP",
        f" NULL.                         {null} : NULL VALUE",
        " COMP.                         EXAMPLE : COMPANY",
        " WELL.                         TEST-1 : WELL",
        " FLD .                         TESTFIELD : FIELD",
        " LOC .                         TESTLOC : LOCATION",
        " CNTY.                         TESTCOUNTY : COUNTY",
        " STAT.                         TESTSTATE : STATE",
        " CTRY.                         TESTCOUNTRY : COUNTRY",
        " SRVC.                         TESTSERVICE : SERVICE COMPANY",
        " DATE.                         20-DEC-2026 : DATE",
        " UWI .                         TESTUWI : UNIQUE WELL ID",
    ]
    if extra_well:
        lines.append(extra_well)
    lines.extend(
        [
            "~CURVE INFORMATION",
            curve_block,
            "~A  DEPTH GR",
        ]
    )
    lines.extend(data_lines)
    return newline.join(lines) + newline


def encode_las(text):
    return text.encode("ascii")


def codes(doc):
    return {finding.rule for finding in doc.findings.findings}
