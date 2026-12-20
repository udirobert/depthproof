"""Human and machine report construction."""

from __future__ import annotations

import json

from . import __version__
from .rules import as_catalog
from .validate import summarize_document

SEVERITY_ORDER = {"fatal": 0, "error": 1, "warning": 2, "info": 3}


def validation_status(doc, strict=False):
    counts = doc.findings.counts()
    if counts.get("fatal"):
        return "fatal"
    if counts.get("error"):
        return "error"
    if counts.get("warning"):
        return "error" if strict else "valid-with-warnings"
    return "valid"


def validation_report(doc, strict=False):
    counts = doc.findings.counts()
    return {
        "tool": {"name": "depthproof", "version": __version__},
        "status": validation_status(doc, strict=strict),
        "counts": counts,
        "input": {
            "source": doc.source,
            "bytes": doc.byte_count,
            "sha256": doc.sha256,
            "lines": doc.line_count,
        },
        "summary": summarize_document(doc),
        "findings": doc.findings.aslist(),
        "suppressedFindingCounts": doc.findings.suppressed,
        "ruleCatalog": as_catalog(),
    }


def input_failure_report(source, message):
    return {
        "tool": {"name": "depthproof", "version": __version__},
        "status": "fatal",
        "counts": {"fatal": 1, "error": 0, "warning": 0, "info": 0},
        "input": {"source": source},
        "findings": [
            {
                "rule": "input-error",
                "severity": "fatal",
                "code": "DP000",
                "title": "Input error",
                "message": message,
            }
        ],
        "ruleCatalog": as_catalog(),
    }


def dumps_report(report):
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


def format_location(finding):
    if finding.get("line") is None:
        return ""
    if finding.get("column") is not None:
        return f" at line {finding['line']}, column {finding['column']}"
    return f" at line {finding['line']}"


def render_validation_human(doc, strict=False, show_all=False):
    counts = doc.findings.counts()
    status = validation_status(doc, strict=strict).upper().replace("-", " ")
    lines = [
        f"DepthProof {__version__} validation: {status}",
        f"source: {doc.source}",
        f"input: {doc.byte_count} bytes, {doc.line_count} lines, sha256 {doc.sha256[:16]}…",
        f"findings: {counts.get('fatal', 0)} fatal, {counts.get('error', 0)} errors, {counts.get('warning', 0)} warnings, {counts.get('info', 0)} info",
    ]
    summary = summarize_document(doc)
    lines.append(
        "structure: "
        f"{summary['curveCount']} curves, {summary['rowCount']} rows, "
        f"index {summary['index']['first']} → {summary['index']['last']}, wrap {summary['wrap'] or 'unknown'}"
    )
    fingerprint = summary["semanticSha256"]
    if fingerprint:
        lines.append(f"semantic sha256: {fingerprint[:16]}…")
    else:
        lines.append(
            "semantic sha256: unavailable (no valid curves/rows in this input)"
        )
    findings = sorted(
        doc.findings.findings,
        key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), f.line or 0, f.code),
    )
    shown = findings if show_all else findings[:30]
    if shown:
        lines.append("")
        for finding in shown:
            lines.append(
                f"{finding.code} {finding.severity.upper()}{format_location(finding.asdict())}: {finding.message}"
            )
    hidden = len(findings) - len(shown)
    if hidden > 0:
        lines.append(f"… {hidden} further findings hidden; use --all-findings")
    suppressed = sum(doc.findings.suppressed.values())
    if suppressed:
        detail = ", ".join(
            f"{key} ×{count}" for key, count in sorted(doc.findings.suppressed.items())
        )
        lines.append(f"… {suppressed} repeated findings suppressed ({detail})")
    if doc.curves:
        lines.append("")
        lines.append("curves:")
        for curve in summary["curves"][:12]:
            null_text = f", nulls {curve.get('nullCount', 0)}"
            range_text = ""
            if "minimum" in curve:
                range_text = f", range {curve['minimum']}…{curve['maximum']}"
            lines.append(
                f"  {curve['mnemonic']} [{curve['unit'] or '-'}]{null_text}{range_text}"
            )
        if len(summary["curves"]) > 12:
            lines.append(f"  … {len(summary['curves']) - 12} more")
    return "\n".join(lines) + "\n"


def render_input_failure_human(source, message):
    return (
        f"DepthProof {__version__} validation: FATAL\n"
        f"source: {source}\n"
        f"DP000 FATAL: {message}\n"
    )
