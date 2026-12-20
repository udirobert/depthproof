#!/usr/bin/env python3
"""Regenerate the committed example reports against the current version.

The HTML reports embed the tool version as part of their evidence header,
so every version bump invalidates the committed copies. Run this after any
version change; the README claims byte-exact reproduction of these files.
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from depthproof.diff import diff_files
from depthproof.diffreport import render_diff_html
from depthproof.htmlreport import render_html_report
from depthproof.service import load_document

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "examples" / "wvges-4700101200.las"
REPROCESSED = ROOT / "examples" / "wvges-4700101200-reprocessed.las"


def main():
    # The reports embed the source path as evidence, so they must be
    # generated with exactly the relative invocation the README documents,
    # run from the repository root.
    import os

    os.chdir(ROOT)
    doc = load_document("examples/wvges-4700101200.las")
    out = ROOT / "examples" / "wvges-4700101200.report.html"
    out.write_text(render_html_report(doc))
    print(f"wrote {out.name}")

    result = diff_files(
        "examples/wvges-4700101200.las", "examples/wvges-4700101200-reprocessed.las"
    )
    cand = load_document("examples/wvges-4700101200-reprocessed.las")
    diff_out = ROOT / "examples" / "wvges-4700101200.diff.html"
    diff_out.write_text(render_diff_html(doc, cand, result, Decimal(0)))
    print(f"wrote {diff_out.name}")

    pages = ROOT / "docs" / "demo"
    if pages.is_dir():
        (pages / "wvges-real-validation.html").write_text(render_html_report(doc))
        (pages / "wvges-real-diff.html").write_text(
            render_diff_html(doc, cand, result, Decimal(0))
        )
        print("refreshed docs/demo copies")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
