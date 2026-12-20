"""Command line interface."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__
from .report import (
    dumps_report,
    input_failure_report,
    render_input_failure_human,
    render_validation_human,
    validation_report,
)
from .rules import as_catalog
from .service import InputFailure, load_document


def use_color(json_output=False):
    """Color only on a real TTY; --json, pipes, NO_COLOR and TERM=dumb stay plain."""
    return (
        not json_output
        and sys.stdout.isatty()
        and "NO_COLOR" not in os.environ
        and os.environ.get("TERM") != "dumb"
    )


def positive_int(text):
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if value <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return value


def build_parser():
    parser = argparse.ArgumentParser(
        prog="depthproof",
        description="Strict LAS 2.0 well-log validation and semantic comparison.",
        epilog="examples: depthproof validate well.las --json | depthproof diff reference.las candidate.las --tolerance 0.01",
    )
    parser.add_argument(
        "--version", action="version", version=f"depthproof {__version__}"
    )
    sub = parser.add_subparsers(dest="command")

    validate = sub.add_parser(
        "validate",
        help="validate one LAS file",
        description="Validate one LAS 2.0 file and print line-precise findings.",
        epilog="example: depthproof validate well.las --report well.html",
    )
    validate.add_argument("file", help="LAS file to validate, or '-' for stdin")
    validate.add_argument(
        "--json", action="store_true", help="emit machine-readable JSON"
    )
    validate.add_argument(
        "--strict", action="store_true", help="treat warnings as a non-zero result"
    )
    validate.add_argument(
        "--all-findings",
        action="store_true",
        help="show every collected finding in text output",
    )
    validate.add_argument(
        "--report",
        "--reports",
        metavar="HTML",
        help="write a self-contained visual HTML report with curve plots to this path (scan accepts the same flag for a directory)",
    )
    validate.add_argument("--max-bytes", type=positive_int, default=64 * 1024 * 1024)
    validate.add_argument("--max-rows", type=positive_int, default=100000)
    validate.add_argument("--max-lines", type=positive_int, default=1000000)
    validate.add_argument("--max-values", type=positive_int, default=2000000)

    diff = sub.add_parser(
        "diff",
        help="compare two LAS files semantically",
        description="Compare two LAS files by measurement meaning (curves, units, index grid, values, NULLs), not by text layout.",
        epilog="example: depthproof diff reference.las candidate.las --tolerance 0.01",
    )
    diff.add_argument("reference", help="reference (first) LAS file, or '-' for stdin")
    diff.add_argument("candidate", help="candidate (second) LAS file, or '-' for stdin")
    diff.add_argument(
        "--json", action="store_true", help="emit machine-readable JSON"
    )
    diff.add_argument(
        "--tolerance",
        default="0",
        help="decimal absolute tolerance for numeric equality",
    )
    diff.add_argument(
        "--report",
        "--reports",
        metavar="HTML",
        help="write a self-contained visual HTML diff report with overlay curve plots to this path (not available when reading stdin)",
    )
    diff.add_argument("--max-bytes", type=positive_int, default=64 * 1024 * 1024)
    diff.add_argument("--max-rows", type=positive_int, default=100000)
    diff.add_argument("--max-lines", type=positive_int, default=1000000)
    diff.add_argument("--max-values", type=positive_int, default=2000000)

    scan = sub.add_parser(
        "scan",
        help="validate every .las file in a directory and summarize",
        description="Batch intake validation: validate every .las file in a directory and summarize conformance. Exits 1 if any file fails.",
        epilog="example: depthproof scan ./logs --recursive --reports ./dashboard",
    )
    scan.add_argument("directory", help="directory containing .las files")
    scan.add_argument(
        "--json", action="store_true", help="emit machine-readable JSON"
    )
    scan.add_argument(
        "--recursive",
        action="store_true",
        help="search subdirectories as well",
    )
    scan.add_argument(
        "--reports",
        "--report",
        metavar="DIR",
        help="write per-file HTML reports plus an index.html intake dashboard here (validate's --report writes a single file)",
    )
    scan.add_argument("--max-files", type=positive_int, default=1000)
    scan.add_argument("--max-bytes", type=positive_int, default=64 * 1024 * 1024)
    scan.add_argument("--max-rows", type=positive_int, default=100000)
    scan.add_argument("--max-lines", type=positive_int, default=1000000)
    scan.add_argument("--max-values", type=positive_int, default=2000000)

    rules = sub.add_parser("rules", help="print the stable validation-rule catalog")
    rules.add_argument(
        "--json", action="store_true", help="emit machine-readable JSON"
    )
    return parser


def validate_command(args):
    try:
        doc = load_document(
            args.file,
            max_bytes=args.max_bytes,
            max_rows=args.max_rows,
            max_lines=args.max_lines,
            max_values=args.max_values,
            stdin_buffer=sys.stdin.buffer,
        )
    except InputFailure as exc:
        if args.json:
            sys.stdout.write(dumps_report(input_failure_report(args.file, str(exc))))
        else:
            sys.stdout.write(
                render_input_failure_human(
                    args.file, str(exc), color=use_color(args.json)
                )
            )
        return 2

    if args.report:
        from .htmlreport import render_html_report

        try:
            Path(args.report).write_text(render_html_report(doc, strict=args.strict))
        except OSError as exc:
            sys.stderr.write(f"depthproof: cannot write report: {exc}\n")
            return 2
    if args.json:
        sys.stdout.write(dumps_report(validation_report(doc, strict=args.strict)))
    else:
        sys.stdout.write(
            render_validation_human(
                doc,
                strict=args.strict,
                show_all=args.all_findings,
                color=use_color(args.json),
            )
        )
    counts = doc.findings.counts()
    if counts.get("fatal") or counts.get("error"):
        return 1
    if args.strict and counts.get("warning"):
        return 1
    return 0


def diff_command(args):
    from .diff import diff_files, render_diff_human

    try:
        result = diff_files(
            args.reference,
            args.candidate,
            tolerance_text=args.tolerance,
            max_bytes=args.max_bytes,
            max_rows=args.max_rows,
            max_lines=args.max_lines,
            max_values=args.max_values,
            stdin_buffer=sys.stdin.buffer,
        )
    except InputFailure as exc:
        if args.json:
            sys.stdout.write(
                dumps_report(
                    input_failure_report(
                        f"{args.reference} vs {args.candidate}", str(exc)
                    )
                )
            )
        else:
            sys.stdout.write(
                render_input_failure_human(
                    f"{args.reference} vs {args.candidate}",
                    str(exc),
                    color=use_color(args.json),
                )
            )
        return 2
    if args.report:
        from decimal import Decimal

        from .diffreport import render_diff_html

        if args.reference == "-" or args.candidate == "-":
            sys.stderr.write(
                "depthproof: --report is not available when reading stdin\n"
            )
            return 2
        try:
            reference_doc = load_document(
                args.reference,
                max_bytes=args.max_bytes,
                max_rows=args.max_rows,
                max_lines=args.max_lines,
                max_values=args.max_values,
            )
            candidate_doc = load_document(
                args.candidate,
                max_bytes=args.max_bytes,
                max_rows=args.max_rows,
                max_lines=args.max_lines,
                max_values=args.max_values,
            )
            Path(args.report).write_text(
                render_diff_html(
                    reference_doc, candidate_doc, result, Decimal(str(args.tolerance))
                )
            )
        except (InputFailure, OSError) as exc:
            sys.stderr.write(f"depthproof: cannot write report: {exc}\n")
            return 2
    if args.json:
        sys.stdout.write(dumps_report(result))
    else:
        sys.stdout.write(render_diff_human(result, color=use_color(args.json)))
    return 1 if result["status"] in {"fatal", "error", "different"} else 0


def scan_command(args):
    from .scan import (
        render_scan_html,
        render_scan_human,
        scan_directory,
        scan_report_json,
    )

    try:
        result = scan_directory(
            args.directory,
            recursive=args.recursive,
            max_files=args.max_files,
            max_bytes=args.max_bytes,
            max_rows=args.max_rows,
            max_lines=args.max_lines,
            max_values=args.max_values,
            reports_dir=args.reports,
        )
    except InputFailure as exc:
        sys.stderr.write(f"depthproof: {exc}\n")
        return 2
    if args.reports:
        from pathlib import Path as _Path

        try:
            (_Path(args.reports) / "index.html").write_text(render_scan_html(result))
        except OSError as exc:
            sys.stderr.write(f"depthproof: cannot write scan dashboard: {exc}\n")
            return 2
    if args.json:
        sys.stdout.write(scan_report_json(result))
    else:
        sys.stdout.write(render_scan_human(result, color=use_color(args.json)))
    failing_statuses = {"fatal", "error", "input-failure"}
    if failing_statuses & set(result["totals"]["status"]):
        return 1
    return 0


def rules_command(args):
    catalog = as_catalog()
    if args.json:
        import json

        sys.stdout.write(json.dumps(catalog, indent=2) + "\n")
    else:
        for rule in catalog:
            sys.stdout.write(
                f"{rule['code']} {rule['severity'].upper():7} {rule['id']}: {rule['description']}\n"
            )
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "validate":
        return validate_command(args)
    if args.command == "diff":
        return diff_command(args)
    if args.command == "scan":
        return scan_command(args)
    if args.command == "rules":
        return rules_command(args)
    parser.print_help()
    return 2
