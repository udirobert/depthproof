"""Self-contained visual HTML report for semantic diff results."""

from __future__ import annotations

from . import __version__
from .decimalmath import (
    abs_parts,
    compare_magnitude_parts,
    parts,
    subtract_parts,
)
from .fingerprint import curve_map, semantic_fingerprint, value_map
from .htmlreport import (
    MAX_POINTS,
    PAD_BOTTOM,
    TRACK_H,
    TRACK_W,
    esc,
)

REF_COLOR = "#4cc2ff"
CAND_COLOR = "#f7a115"
DIFF_COLOR = "#e5484d"


def canonical_series(rows, key):
    """(index_float, value_float_or_None) sorted by index, None at NULL/absent."""
    series = []
    for index in sorted(rows):
        value = rows[index].get(key)
        series.append(
            (float(index), None if value is None else float(value))
        )
    return series


def downsample_xy(series, limit=MAX_POINTS):
    if len(series) <= limit:
        return series
    null_positions = [i for i, item in enumerate(series) if item[1] is None]
    budget = max(1, limit - len(null_positions))
    stride = len(series) / budget
    taken = {int(i * stride) for i in range(budget)} | set(null_positions)
    return [item for i, item in enumerate(series) if i in taken]


def overlay_paths(series, x_scale, y_scale):
    paths = []
    current = []
    for index, value in series:
        if value is None:
            if current:
                paths.append(current)
                current = []
            continue
        current.append(f"{x_scale(value):.1f},{y_scale(index):.1f}")
    if current:
        paths.append(current)
    return ["M" + " L".join(points) for points in paths]


def mismatch_indexes(ref_rows, cand_rows, key, common_indexes, tolerance):
    """All canonical indexes where the two files differ on this curve."""
    out = []
    tol_parts = parts(tolerance)
    for index in common_indexes:
        left = ref_rows[index].get(key)
        right = cand_rows[index].get(key)
        if left is None and right is None:
            continue
        if left is None or right is None:
            out.append((index, "null-mismatch"))
            continue
        diff = abs_parts(subtract_parts(left, right))
        if compare_magnitude_parts(diff, tol_parts) > 0:
            out.append((index, "numeric"))
    return out


def render_diff_track(key, unit, ref_series, cand_series, mismatches, depth_min, depth_max):
    width = TRACK_W + 60
    plot_top = 34
    plot_h = TRACK_H - plot_top - PAD_BOTTOM
    span = depth_max - depth_min

    def y_plot(depth):
        if span == 0:
            return plot_top + plot_h / 2
        return plot_top + (depth - depth_min) / span * plot_h

    parts_out = [f'<svg width="{width}" height="{TRACK_H}" class="track" role="img" aria-label="diff {esc(key)}">']
    parts_out.append(f'<rect x="0.5" y="0.5" width="{width - 1}" height="{TRACK_H - 1}" class="track-frame"/>')
    parts_out.append(f'<text x="4" y="12" class="track-name">{esc(key)}</text>')
    parts_out.append(f'<text x="4" y="26" class="track-unit">{esc(unit or "")}</text>')
    values = [v for _i, v in ref_series if v is not None] + [v for _i, v in cand_series if v is not None]
    if not values:
        parts_out.append(f'<text x="10" y="{plot_top + 30}" class="track-empty">no measured values</text>')
        parts_out.append("</svg>")
        return "".join(parts_out)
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
        parts_out.append(f'<line x1="{x:.1f}" y1="{plot_top}" x2="{x:.1f}" y2="{plot_top + plot_h}" class="gridline"/>')
    # mismatch depth markers behind the curves
    for index, kind in mismatches:
        y = y_plot(float(index))
        parts_out.append(
            f'<line x1="8" y1="{y:.1f}" x2="{width - 8}" y2="{y:.1f}" stroke="{DIFF_COLOR}" stroke-width="1.6" opacity="0.9">'
            f"<title>{kind} difference at index {index}</title></line>"
        )
    for path in overlay_paths(downsample_xy(ref_series), x_scale, y_plot):
        parts_out.append(f'<path d="{path}" stroke="{REF_COLOR}" stroke-width="1.3" fill="none"/>')
    for path in overlay_paths(downsample_xy(cand_series), x_scale, y_plot):
        parts_out.append(f'<path d="{path}" stroke="{CAND_COLOR}" stroke-width="1.1" fill="none" opacity="0.9"/>')
    count = len(mismatches)
    label = f"{count} difference" + ("s" if count != 1 else "")
    parts_out.append(
        f'<text x="{width - 4}" y="12" class="track-scale" text-anchor="end" fill="{DIFF_COLOR if count else "#30a46c"}">{esc(label)}</text>'
    )
    parts_out.append("</svg>")
    return "".join(parts_out)


def render_diff_html(ref_doc, cand_doc, result, tolerance):
    ref_rows = value_map(ref_doc)
    cand_rows = value_map(cand_doc)
    ref_curves, _ = curve_map(ref_doc)
    cand_curves, _ = curve_map(cand_doc)
    index_mnemonics = {"DEPT", "DEPTH", "TIME", "INDEX"}
    common_keys = sorted(
        key
        for key in set(ref_curves) & set(cand_curves)
        if key.upper() not in index_mnemonics
    )
    common_indexes = sorted(set(ref_rows) & set(cand_rows))
    all_indexes = sorted(set(ref_rows) | set(cand_rows))
    depth_min = float(all_indexes[0]) if all_indexes else 0.0
    depth_max = float(all_indexes[-1]) if all_indexes else 1.0

    tracks = []
    total_mismatches = 0
    for key in common_keys:
        mismatches = mismatch_indexes(ref_rows, cand_rows, key, common_indexes, tolerance)
        total_mismatches += len(mismatches)
        unit = ref_curves[key][1].unit or cand_curves[key][1].unit
        tracks.append(
            render_diff_track(
                key,
                unit,
                canonical_series(ref_rows, key),
                canonical_series(cand_rows, key),
                mismatches,
                depth_min,
                depth_max,
            )
        )
    only_ref = sorted(set(ref_curves) - set(cand_curves))
    only_cand = sorted(set(cand_curves) - set(ref_curves))
    inventory_notes = []
    if only_ref:
        inventory_notes.append(f"curves only in reference: {', '.join(only_ref)}")
    if only_cand:
        inventory_notes.append(f"curves only in candidate: {', '.join(only_cand)}")
    ref_only_indexes = sorted(set(ref_rows) - set(cand_rows))
    if ref_only_indexes:
        inventory_notes.append(f"{len(ref_only_indexes)} indexes only in reference")
    cand_only_indexes = sorted(set(cand_rows) - set(ref_rows))
    if cand_only_indexes:
        inventory_notes.append(f"{len(cand_only_indexes)} indexes only in candidate")

    diff = result.get("differences", {})
    channel_rows = []
    for channel in diff.get("channels", []):
        examples = "; ".join(
            f"index {ex['index']}: {ex.get('reference')} vs {ex.get('candidate')}"
            for ex in channel.get("examples", [])[:3]
        )
        channel_rows.append(
            "<tr>"
            f'<td class="mono">{esc(channel["curve"])}</td>'
            f'<td class="mono">{channel["compared"]}</td>'
            f'<td class="mono">{channel["equal"]}</td>'
            f'<td class="mono" style="color:{DIFF_COLOR}">{channel["numericMismatches"]}</td>'
            f'<td class="mono" style="color:{DIFF_COLOR}">{channel["nullMismatches"]}</td>'
            f'<td class="mono">{esc(str(channel.get("maxDifference") or "—"))}</td>'
            f"<td class=\"mono\">{esc(examples)}</td>"
            "</tr>"
        )
    status = result.get("status", "unknown")
    status_color = {
        "same": "#30a46c",
        "equal": "#30a46c",
        "different": "#f76b15",
        "error": "#f76b15",
        "fatal": "#e5484d",
    }.get(status, "#888")
    ref_fp = semantic_fingerprint(ref_doc) or "not meaningful for invalid input"
    cand_fp = semantic_fingerprint(cand_doc) or "not meaningful for invalid input"
    track_html = "".join(tracks) or '<p class="muted">No shared curves to plot.</p>'
    inventory_html = "".join(f"<li>{esc(note)}</li>" for note in inventory_notes)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DepthProof semantic diff — {esc(ref_doc.source)} vs {esc(cand_doc.source)}</title>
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
.legend {{ display: flex; gap: 22px; margin: 10px 0 0; font-size: 12.5px; }}
.legend span::before {{ content: ""; display: inline-block; width: 18px; height: 3px; border-radius: 2px; margin-right: 7px; vertical-align: middle; background: var(--c); }}
.tracks {{ display: flex; gap: 6px; overflow-x: auto; padding: 6px 2px 12px; align-items: flex-start; }}
.track-frame {{ fill: #17171b; stroke: #2c2c33; }}
.track-name {{ fill: #e8e8ec; font: 600 12px ui-monospace, monospace; }}
.track-unit {{ fill: #8b8b96; font: 10.5px ui-monospace, monospace; }}
.track-scale {{ fill: #8b8b96; font: 10px ui-monospace, monospace; }}
.track-empty {{ fill: #8b8b96; font: 11px sans-serif; }}
.gridline {{ stroke: #26262d; stroke-width: 1; }}
table {{ border-collapse: collapse; width: 100%; margin-top: 8px; }}
th {{ text-align: left; color: #8b8b96; font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.05em; padding: 6px 10px; border-bottom: 1px solid #2c2c33; }}
td {{ padding: 7px 10px; border-bottom: 1px solid #222228; vertical-align: top; }}
footer {{ margin-top: 40px; color: #6c6c78; font-size: 12px; }}
</style></head><body><main>
<h1>DepthProof semantic diff <span class="badge">{esc(status)}</span></h1>
<div class="muted mono">{esc(ref_doc.source)} <span style="color:{REF_COLOR}">■</span> reference &nbsp;vs&nbsp; {esc(cand_doc.source)} <span style="color:{CAND_COLOR}">■</span> candidate</div>
<div class="legend">
<span style="--c:{REF_COLOR}">reference</span>
<span style="--c:{CAND_COLOR}">candidate</span>
<span style="--c:{DIFF_COLOR}">difference beyond tolerance {esc(str(tolerance))}</span>
</div>
<section class="evidence">
<div><span class="k">reference sha-256</span><code>{esc(ref_doc.sha256)}</code></div>
<div><span class="k">candidate sha-256</span><code>{esc(cand_doc.sha256)}</code></div>
<div><span class="k">reference fingerprint</span><code>{esc(ref_fp)}</code></div>
<div><span class="k">candidate fingerprint</span><code>{esc(cand_fp)}</code></div>
<div><span class="k">comparison</span><code>{total_mismatches} value differences across {len(common_keys)} shared curves · tolerance {esc(str(tolerance))}</code></div>
<div><span class="k">generated by</span><code>depthproof {__version__}</code></div>
</section>
<h2>Overlay plot — where the measurements diverge</h2>
<ul class="muted">{inventory_html}</ul>
<div class="tracks">{track_html}</div>
<h2>Channel differences</h2>
<table><thead><tr><th>curve</th><th>compared</th><th>equal</th><th>numeric ≠</th><th>null ≠</th><th>max Δ</th><th>examples</th></tr></thead>
<tbody>{"".join(channel_rows) or '<tr><td colspan="7" class="muted">No channel differences.</td></tr>'}</tbody></table>
<footer>Generated by DepthProof {__version__} — semantic comparison ignores whitespace and column order, applies each file's own NULL sentinel,
and marks every depth where the two interpretations diverge beyond tolerance. Red lines are difference positions, not data.</footer>
</main></body></html>
"""
