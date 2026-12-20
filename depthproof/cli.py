"""Command line interface."""

from __future__ import annotations

import argparse
import sys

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

    validate = sub.add_parser("validate", help="validate one LAS file")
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
    validate.add_argument("--max-bytes", type=positive_int, default=64 * 1024 * 1024)
    validate.add_argument("--max-rows", type=positive_int, default=100000)
    validate.add_argument("--max-lines", type=positive_int, default=1000000)
    validate.add_argument("--max-values", type=positive_int, default=2000000)

    diff = sub.add_parser("diff", help="compare two LAS files semantically")
    diff.add_argument("reference")
    diff.add_argument("candidate")
    diff.add_argument("--json", action="store_true")
    diff.add_argument(
        "--tolerance",
        default="0",
        help="decimal absolute tolerance for numeric equality",
    )
    diff.add_argument("--max-bytes", type=positive_int, default=64 * 1024 * 1024)
    diff.add_argument("--max-rows", type=positive_int, default=100000)
    diff.add_argument("--max-lines", type=positive_int, default=1000000)
    diff.add_argument("--max-values", type=positive_int, default=2000000)

    rules = sub.add_parser("rules", help="print the stable validation-rule catalog")
    rules.add_argument("--json", action="store_true")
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
            sys.stdout.write(render_input_failure_human(args.file, str(exc)))
        return 2

    if args.json:
        sys.stdout.write(dumps_report(validation_report(doc, strict=args.strict)))
    else:
        sys.stdout.write(
            render_validation_human(doc, strict=args.strict, show_all=args.all_findings)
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
                    f"{args.reference} vs {args.candidate}", str(exc)
                )
            )
        return 2
    if args.json:
        sys.stdout.write(dumps_report(result))
    else:
        sys.stdout.write(render_diff_human(result))
    return 1 if result["status"] in {"fatal", "error", "different"} else 0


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
    if args.command == "rules":
        return rules_command(args)
    parser.print_help()
    return 2
