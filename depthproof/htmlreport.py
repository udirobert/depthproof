"""Self-contained, zero-dependency HTML validation report with SVG log plots."""

from __future__ import annotations

from html import escape

from . import __version__
from .fingerprint import semantic_fingerprint
from .parser import metadata_decimal
from .report import validation_status

MAX_POINTS = 4000
MAX_TRACKS = 8
TRACK_W = 180
TRACK_H = 520
PAD_TOP = 8
PAD_BOTTOM = 8

SEVERITY_COLOR = {
    "fatal": "#e5484d",
    "error": "#f76b15",
    "warning": "#f5d90a",
    "info": "#46a6ff",
}


def esc(text):
    return escape(str(text), quote=True)


def null_sentinel_value(doc):
    item = doc.header_value("W", "NULL")
    return metadata_decimal(item.value) if item else None


def curve_series(doc, column):
    """Yield (index_float, value_float_or_None, line) for one curve column."""
    null_value = null_sentinel_value(doc)
    series = []
    for row in doc.rows:
        if not row.values or column >= len(row.values):
            continue
        index = row.values[0]
        if index is None:
            continue
        value = row.values[column]
        point = None
        if value is not None and not (null_value is not None and value == null_value):
            point = float(value)
        series.append((float(index), point, row.line))
    return series


def downsample(series, limit=MAX_POINTS):
    """Stride-sample measured points, but always keep NULL gaps.

    Dropping a NULL point would silently weld the polyline across an interval
    where no measurement exists — the exact corruption this report must not hide.
    """
    if len(series) <= limit:
        return series
    null_positions = [i for i, item in enumerate(series) if item[1] is None]
    budget = limit - len(null_positions)
    budget = max(budget, 1)
    stride = len(series) / budget
    taken = {int(i * stride) for i in range(budget)} | set(null_positions)
    return [item for i, item in enumerate(series) if i in taken]


def polyline_segments(series, x_scale, y_scale):
    """Build SVG path data, breaking segments at NULL gaps."""
    paths = []
    current = []
    for index, value, _line in series:
        if value is None:
            if current:
                paths.append(current)
                current = []
            continue
        current.append(f"{x_scale(value):.1f},{y_scale(index):.1f}")
    if current:
        paths.append(current)
    return ["M" + " L".join(points) for points in paths]


def render_track(doc, column, depth_min, depth_max, findings_at_line):
    curve = doc.curves[column]
    series = downsample(curve_series(doc, column))
    values = [v for _i, v, _l in series if v is not None]
    span_depth = depth_max - depth_min
    inner_h = TRACK_H - PAD_TOP - PAD_BOTTOM

    def y_scale(depth):
        if span_depth == 0:
            return PAD_TOP + inner_h / 2
        return PAD_TOP + (depth - depth_min) / span_depth * inner_h

    parts = []
    width = TRACK_W
    header = (
        f'<text x="4" y="12" class="track-name">{esc(curve.mnemonic)}</text>'
        f'<text x="4" y="26" class="track-unit">{esc(curve.unit or "")}</text>'
    )
    plot_top = 34
    plot_h = TRACK_H - plot_top - PAD_BOTTOM

    def y_plot(depth):
        if span_depth == 0:
            return plot_top + plot_h / 2
        return plot_top + (depth - depth_min) / span_depth * plot_h

    parts.append(f'<svg width="{width}" height="{TRACK_H}" class="track" role="img" aria-label="curve {esc(curve.mnemonic)}">')
    parts.append(f'<rect x="0.5" y="0.5" width="{width - 1}" height="{TRACK_H - 1}" class="track-frame"/>')
    parts.append(header)
    if not values:
        parts.append(f'<text x="10" y="{plot_top + 30}" class="track-empty">no measured values</text>')
    else:
        v_min, v_max = min(values), max(values)
        if v_min == v_max:
            v_min -= 1
            v_max += 1
        pad = (v_max - v_min) * 0.05
        v_min -= pad
        v_max += pad

        def x_scale(value):
            return 8 + (value - v_min) / (v_max - v_min) * (width - 16)

        for frac in (0.25, 0.5, 0.75):
            x = 8 + frac * (width - 16)
            parts.append(f'<line x1="{x:.1f}" y1="{plot_top}" x2="{x:.1f}" y2="{plot_top + plot_h}" class="gridline"/>')
        # finding depth bands behind the curve
        rows_by_line = {}
        for index, value, line in series:
            rows_by_line.setdefault(line, index)
        for line, depth in rows_by_line.items():
            for severity in findings_at_line.get(line, ()):
                y = y_plot(depth)
                color = SEVERITY_COLOR.get(severity, "#888")
                parts.append(
                    f'<line x1="8" y1="{y:.1f}" x2="{width - 8}" y2="{y:.1f}" stroke="{color}" stroke-width="1.4" opacity="0.85">'
                    f"<title>finding at line {line}</title></line>"
                )
        for path in polyline_segments(series, x_scale, y_plot):
            parts.append(f'<path d="{path}" class="curve-line" fill="none"/>')
        parts.append(f'<text x="{width - 4}" y="12" class="track-scale" text-anchor="end">{v_min + pad:.3g}–{v_max - pad:.3g}</text>')
    parts.append("</svg>")
    return "".join(parts)


def finding_rows(doc):
    rows = []
    for finding in sorted(doc.findings.findings, key=lambda f: (f.line is None, f.line or 0)):
        color = SEVERITY_COLOR.get(finding.severity, "#888")
        line_text = str(finding.line) if finding.line is not None else "—"
        rows.append(
            '<tr>'
            f'<td><span class="sev" style="background:{color}"></span>{esc(finding.severity)}</td>'
            f'<td class="mono">{esc(finding.code)}</td>'
            f'<td class="mono">{esc(line_text)}</td>'
            f'<td>{esc(finding.title)}</td>'
            f'<td>{esc(finding.message)}</td>'
            "</tr>"
        )
    return "".join(rows)


def render_html_report(doc, strict=False):
    status = validation_status(doc, strict=strict)
    counts = doc.findings.counts()
    indexes = [
        float(row.values[0]) for row in doc.rows if row.values and row.values[0] is not None
    ]
    depth_min = min(indexes) if indexes else 0.0
    depth_max = max(indexes) if indexes else 1.0
    fingerprint = semantic_fingerprint(doc) or "not meaningful for invalid input"
    findings_at_line = {}
    for finding in doc.findings.findings:
        if finding.line is not None and finding.severity in {"fatal", "error"}:
            findings_at_line.setdefault(finding.line, []).append(finding.severity)
    row_lines = {row.line for row in doc.rows}
    findings_at_line = {
        line: sev for line, sev in findings_at_line.items() if line in row_lines
    }

    track_count = min(len(doc.curves), MAX_TRACKS)
    tracks = "".join(
        render_track(doc, column, depth_min, depth_max, findings_at_line)
        for column in range(1, track_count)  # column 0 is the index/depth axis
    ) or '<p class="muted">No curve data could be plotted from this file.</p>'
    overflow = ""
    if len(doc.curves) - 1 > MAX_TRACKS:
        overflow = f'<p class="muted">Showing {MAX_TRACKS} of {len(doc.curves) - 1} non-index curves.</p>'

    status_color = {
        "valid": "#30a46c",
        "valid-with-warnings": "#f5d90a",
        "error": "#f76b15",
        "fatal": "#e5484d",
    }.get(status, "#888")
    depth_axis = ""
    if indexes:
        depth_axis = (
            f'<div class="depth-axis"><span>{depth_min:g}</span>'
            f'<span class="axis-label">index ↓</span><span>{depth_max:g}</span></div>'
        )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DepthProof report — {esc(doc.source)}</title>
<style>
:root {{ color-scheme: dark; }}
body {{ margin: 0; background: #111113; color: #e8e8ec; font: 14px/1.5 -apple-system, "Segoe UI", system-ui, sans-serif; }}
main {{ max-width: 1180px; margin: 0 auto; padding: 28px 22px 60px; }}
h1 {{ font-size: 20px; margin: 0 0 4px; }}
h2 {{ font-size: 15px; margin: 34px 0 10px; color: #b8b8c2; text-transform: uppercase; letter-spacing: 0.06em; }}
.mono, code {{ font-family: ui-monospace, "SF Mono", Menlo, monospace; font-size: 12.5px; }}
.muted {{ color: #8b8b96; }}
.badge {{ display: inline-block; padding: 3px 12px; border-radius: 999px; color: #111; font-weight: 700; font-size: 12px; text-transform: uppercase; letter-spacing: 0.05em; background: {status_color}; vertical-align: middle; margin-left: 10px; }}
.evidence {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px 26px; background: #1a1a1f; border: 1px solid #2c2c33; border-radius: 10px; padding: 14px 18px; margin-top: 16px; }}
.evidence div {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.evidence .k {{ color: #8b8b96; font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.05em; display: block; }}
.counts {{ display: flex; gap: 14px; margin-top: 12px; flex-wrap: wrap; }}
.counts span {{ padding: 2px 10px; border-radius: 6px; background: #1f1f25; border: 1px solid #2c2c33; font-size: 12.5px; }}
.tracks {{ display: flex; gap: 6px; overflow-x: auto; padding: 6px 2px 12px; align-items: flex-start; }}
.track-frame {{ fill: #17171b; stroke: #2c2c33; }}
.track-name {{ fill: #e8e8ec; font: 600 12px ui-monospace, monospace; }}
.track-unit {{ fill: #8b8b96; font: 10.5px ui-monospace, monospace; }}
.track-scale {{ fill: #8b8b96; font: 9.5px ui-monospace, monospace; }}
.track-empty {{ fill: #8b8b96; font: 11px sans-serif; }}
.gridline {{ stroke: #26262d; stroke-width: 1; }}
.curve-line {{ stroke: #4cc2ff; stroke-width: 1.3; }}
.depth-axis {{ display: flex; justify-content: space-between; width: 120px; color: #8b8b96; font: 10.5px ui-monospace, monospace; margin: -6px 0 0 2px; }}
.axis-label {{ letter-spacing: 0.08em; }}
table {{ border-collapse: collapse; width: 100%; margin-top: 8px; }}
th {{ text-align: left; color: #8b8b96; font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.05em; padding: 6px 10px; border-bottom: 1px solid #2c2c33; }}
td {{ padding: 7px 10px; border-bottom: 1px solid #222228; vertical-align: top; }}
tr:hover td {{ background: #1a1a20; }}
.sev {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 7px; }}
footer {{ margin-top: 40px; color: #6c6c78; font-size: 12px; }}
</style></head><body><main>
<h1>DepthProof validation report <span class="badge">{esc(status)}</span></h1>
<div class="muted mono">{esc(doc.source)}</div>
<div class="counts">
<span>{counts.get("fatal", 0)} fatal</span><span>{counts.get("error", 0)} errors</span>
<span>{counts.get("warning", 0)} warnings</span><span>{counts.get("info", 0)} info</span>
<span>{len(doc.rows)} data rows</span><span>{len(doc.curves)} curves</span>
</div>
<section class="evidence">
<div><span class="k">input sha-256</span><code>{esc(doc.sha256)}</code></div>
<div><span class="k">semantic fingerprint</span><code>{esc(fingerprint)}</code></div>
<div><span class="k">input size</span><code>{doc.byte_count} bytes · {doc.line_count} lines</code></div>
<div><span class="k">index range</span><code>{depth_min:g} → {depth_max:g}</code></div>
<div><span class="k">generated by</span><code>depthproof {__version__}</code></div>
</section>
<h2>Log plot — measurements and findings</h2>
{overflow}
<div class="tracks">{tracks}</div>
{depth_axis}
<h2>Findings</h2>
<table><thead><tr><th>severity</th><th>rule</th><th>line</th><th>check</th><th>detail</th></tr></thead>
<tbody>{finding_rows(doc) or '<tr><td colspan="5" class="muted">No findings — the file conforms to every implemented LAS 2.0 rule.</td></tr>'}</tbody></table>
<footer>Generated by <a href="https://github.com/udirobert/depthproof">DepthProof {__version__}</a> — strict LAS 2.0 validation and semantic diff · validate your LAS at github.com/udirobert/depthproof ·
evidence-grade, zero-dependency output · plot downsamples to at most {MAX_POINTS} points per curve; NULL gaps break the curve exactly where measurements are absent.</footer>
</main></body></html>
"""
