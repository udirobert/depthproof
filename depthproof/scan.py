"""Batch validation across directories of LAS files, with an HTML intake dashboard."""

from __future__ import annotations

import json
from collections import Counter
from html import escape
from pathlib import Path

from . import __version__
from .htmlreport import SEVERITY_COLOR, render_html_report
from .report import validation_status
from .service import InputFailure, load_document

SCAN_EXTENSIONS = {".las"}


def scan_directory(
    directory,
    recursive=False,
    max_files=1000,
    max_bytes=64 * 1024 * 1024,
    max_rows=100000,
    max_lines=1000000,
    max_values=2000000,
    reports_dir=None,
):
    root = Path(directory)
    if not root.is_dir():
        raise InputFailure(f"scan target is not a directory: {directory}")
    pattern = "**/*" if recursive else "*"
    files = sorted(
        path
        for path in root.glob(pattern)
        if path.is_file() and path.suffix.lower() in SCAN_EXTENSIONS
    )
    if not files:
        hint = (
            ""
            if recursive
            else " (try --recursive to search subdirectories)"
        )
        raise InputFailure(f"no .las files found in {directory}{hint}")
    truncated = len(files) > max_files
    files = files[:max_files]

    entries = []
    for path in files:
        rel = str(path.relative_to(root))
        entry = {"file": rel, "source": str(path)}
        try:
            doc = load_document(
                str(path),
                max_bytes=max_bytes,
                max_rows=max_rows,
                max_lines=max_lines,
                max_values=max_values,
            )
        except InputFailure as exc:
            entry.update(
                status="input-failure",
                detail=str(exc),
                counts={"fatal": 1, "error": 0, "warning": 0, "info": 0},
            )
            entries.append(entry)
            continue
        counts = doc.findings.counts()
        entry.update(
            status=validation_status(doc),
            counts=counts,
            rows=len(doc.rows),
            curves=len(doc.curves),
            bytes=doc.byte_count,
            sha256=doc.sha256,
            findings=[
                {"code": f.code, "severity": f.severity, "rule": f.rule}
                for f in doc.findings.findings
            ],
        )
        if reports_dir is not None:
            out_dir = Path(reports_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            report_name = rel.replace("/", "_") + ".html"
            try:
                (out_dir / report_name).write_text(render_html_report(doc))
                entry["report"] = report_name
            except OSError as exc:
                entry["reportError"] = str(exc)
        entries.append(entry)

    rule_frequency = Counter()
    severity_totals = Counter()
    status_totals = Counter()
    for entry in entries:
        status_totals[entry["status"]] += 1
        for severity, count in entry["counts"].items():
            severity_totals[severity] += count
        for finding in entry.get("findings", []):
            rule_frequency[(finding["code"], finding["rule"], finding["severity"])] += 1

    return {
        "tool": {"name": "depthproof", "version": __version__},
        "scan": {
            "directory": str(root),
            "recursive": recursive,
            "files": len(entries),
            "truncated": truncated,
        },
        "totals": {
            "status": dict(status_totals),
            "severities": dict(severity_totals),
        },
        "ruleFrequency": [
            {"code": code, "rule": rule, "severity": severity, "count": count}
            for (code, rule, severity), count in rule_frequency.most_common()
        ],
        "entries": entries,
    }


def render_scan_human(result, color=False):
    from .report import paint

    status_ansi = {
        "valid": "32",
        "valid-with-warnings": "33",
        "error": "31",
        "fatal": "31;1",
        "input-failure": "35",
    }
    lines = []
    scan = result["scan"]
    lines.append(
        f"DepthProof {__version__} scan: {scan['files']} files in {scan['directory']}"
        + (" (truncated)" if scan["truncated"] else "")
    )
    totals = result["totals"]["status"]
    conforming = totals.get("valid", 0) + totals.get("valid-with-warnings", 0)
    failing = (
        totals.get("error", 0) + totals.get("fatal", 0) + totals.get("input-failure", 0)
    )
    total = scan["files"]
    lines.append(
        f"conforming: {conforming}/{total} · failing: {failing}/{total}"
    )
    lines.append("")
    width = max((len(e["file"]) for e in result["entries"]), default=4)
    for entry in result["entries"]:
        counts = entry["counts"]
        status_text = paint(
            color, status_ansi.get(entry["status"], ""), entry["status"].ljust(15)
        )
        lines.append(
            f"{entry['file']:{width}}  {status_text} "
            f"fatal={counts.get('fatal', 0)} error={counts.get('error', 0)} "
            f"warning={counts.get('warning', 0)} info={counts.get('info', 0)}"
        )
    if result["ruleFrequency"]:
        lines.append("")
        lines.append("most frequent rules:")
        for item in result["ruleFrequency"][:12]:
            lines.append(
                f"  {item['count']:>5}× {item['code']} {item['rule']} ({item['severity']})"
            )
    return "\n".join(lines) + "\n"


def render_scan_html(result):
    rows = []
    for entry in result["entries"]:
        status = entry["status"]
        color = {
            "valid": "#30a46c",
            "valid-with-warnings": "#f5d90a",
            "error": "#f76b15",
            "fatal": "#e5484d",
            "input-failure": "#b14490",
        }.get(status, "#888")
        counts = entry["counts"]
        file_cell = escape(entry["file"])
        if entry.get("report"):
            file_cell = f'<a href="{escape(entry["report"])}">{file_cell}</a>'
        rows.append(
            "<tr>"
            f"<td>{file_cell}</td>"
            f'<td><span class="sev" style="background:{color}"></span>{escape(status)}</td>'
            f'<td class="mono">{counts.get("fatal", 0)} / {counts.get("error", 0)} / {counts.get("warning", 0)} / {counts.get("info", 0)}</td>'
            f'<td class="mono">{entry.get("rows", "—")}</td>'
            f'<td class="mono">{entry.get("bytes", "—")}</td>'
            "</tr>"
        )
    freq_rows = "".join(
        f'<tr><td class="mono">{escape(item["code"])}</td><td>{escape(item["rule"])}</td>'
        f'<td><span class="sev" style="background:{SEVERITY_COLOR.get(item["severity"], "#888")}"></span>{escape(item["severity"])}</td>'
        f'<td class="mono">{item["count"]}</td></tr>'
        for item in result["ruleFrequency"]
    )
    scan = result["scan"]
    totals = result["totals"]["status"]
    conforming = totals.get("valid", 0) + totals.get("valid-with-warnings", 0)
    total = scan["files"]
    pct = round(conforming * 100 / total, 1) if total else 0
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DepthProof intake scan — {escape(scan["directory"])}</title>
<style>
:root {{ color-scheme: dark; }}
body {{ margin: 0; background: #111113; color: #e8e8ec; font: 14px/1.5 -apple-system, "Segoe UI", system-ui, sans-serif; }}
main {{ max-width: 1080px; margin: 0 auto; padding: 28px 22px 60px; }}
h1 {{ font-size: 20px; margin: 0 0 4px; }}
h2 {{ font-size: 15px; margin: 30px 0 8px; color: #b8b8c2; text-transform: uppercase; letter-spacing: 0.06em; }}
.mono, code {{ font-family: ui-monospace, "SF Mono", Menlo, monospace; font-size: 12.5px; }}
.muted {{ color: #8b8b96; }}
a {{ color: #4cc2ff; text-decoration: none; }}
a:hover {{ text-decoration: underline; }}
.headline {{ font-size: 30px; font-weight: 700; margin: 14px 0 2px; }}
table {{ border-collapse: collapse; width: 100%; margin-top: 8px; }}
th {{ text-align: left; color: #8b8b96; font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.05em; padding: 6px 10px; border-bottom: 1px solid #2c2c33; }}
td {{ padding: 6px 10px; border-bottom: 1px solid #222228; }}
tr:hover td {{ background: #1a1a20; }}
.sev {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 7px; }}
footer {{ margin-top: 36px; color: #6c6c78; font-size: 12px; }}
</style></head><body><main>
<h1>DepthProof intake scan</h1>
<div class="muted mono">{escape(scan["directory"])} · {scan["files"]} LAS files</div>
<div class="headline">{conforming}/{total} files conform ({pct}%) · {total - conforming} fail validation</div>
<div class="muted">every file parsed strictly; no input was repaired or skipped</div>
<h2>Most frequent conformance failures</h2>
<table><thead><tr><th>rule</th><th>check</th><th>severity</th><th>occurrences</th></tr></thead>
<tbody>{freq_rows or '<tr><td colspan="4" class="muted">No findings across the corpus.</td></tr>'}</tbody></table>
<h2>Files</h2>
<table><thead><tr><th>file</th><th>status</th><th>fatal/error/warn/info</th><th>rows</th><th>bytes</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table>
<footer>Generated by <a href="https://github.com/udirobert/depthproof">DepthProof {__version__}</a> — batch intake validation with per-file evidence reports · validate your LAS at github.com/udirobert/depthproof.</footer>
</main></body></html>
"""


def scan_report_json(result):
    return json.dumps(result, indent=2) + "\n"
