#!/usr/bin/env python3
"""Differential harness: DepthProof strict parsing versus lasio lenient parsing.

lasio is a DEVELOPMENT-ONLY dependency of this harness. The DepthProof tool,
tests and release artifact never import it; the zero-dependency posture is
unchanged. Install lasio into any environment and point this script at a
directory of LAS files:

    pip install lasio
    python3 scripts/differential_lasio.py path/to/corpus --recursive

For every file the harness reports how the two parsers' interpretations
diverge:

- strictness divergence — lasio reads the file (possibly with warnings)
  while DepthProof rejects it with fatal/error findings
- shape divergence — both read it, but the curve inventory, row count or
  index values disagree
- value divergence — both read it and shapes agree, but measurement values
  differ at the same index (numeric beyond tolerance, or null-versus-value)

The point is not that lenient parsing is useless: it is that wherever the
two interpretations disagree, someone downstream is betting on one without
knowing it. Strict validation makes the disagreement visible.
"""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal, InvalidOperation
from math import isnan
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import lasio
except ImportError:
    sys.stderr.write(
        "differential_lasio requires lasio (development-only): pip install lasio\n"
    )
    raise SystemExit(2)

import warnings

from depthproof.service import InputFailure, load_document


def depthproof_interpretation(path, args):
    try:
        doc = load_document(
            str(path),
            max_bytes=args.max_bytes,
            max_rows=args.max_rows,
            max_lines=args.max_lines,
            max_values=args.max_values,
        )
    except InputFailure as exc:
        return {"inputFailure": str(exc)}
    counts = doc.findings.counts()
    curves = [c.mnemonic for c in doc.curves]
    rows = {}
    null_item = doc.header_value("W", "NULL")
    null_value = None
    if null_item is not None:
        try:
            null_value = Decimal(null_item.value.strip())
        except (InvalidOperation, ValueError):
            null_value = None
    for row in doc.rows:
        if not row.values or row.values[0] is None:
            continue
        index = row.values[0]
        values = {}
        for column, curve in enumerate(doc.curves):
            if column >= len(row.values):
                continue
            value = row.values[column]
            if value is not None and null_value is not None and value == null_value:
                value = None
            values[curve.mnemonic.upper()] = value
        rows[str(index)] = values
    return {
        "counts": counts,
        "rejected": bool(counts.get("fatal") or counts.get("error")),
        "curves": curves,
        "rows": rows,
        "index": [str(r.values[0]) for r in doc.rows if r.values and r.values[0] is not None],
    }


def lasio_interpretation(path):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            las = lasio.read(str(path), ignore_header_errors=True)
        except Exception as exc:  # noqa: BLE001 - lasio failure is itself evidence
            return {"error": f"{type(exc).__name__}: {exc}", "warnings": []}
    curves = [c.mnemonic for c in las.curves]
    rows = {}
    index_mnemonic = las.curves[0].mnemonic if las.curves else None
    try:
        depth_values = las[index_mnemonic] if index_mnemonic else []
    except Exception:  # noqa: BLE001 - probing third-party behavior, not control flow
        depth_values = []
    data = {}
    for curve in las.curves:
        try:
            data[curve.mnemonic.upper()] = list(curve.data)
        except Exception:  # noqa: BLE001 - probing third-party behavior, not control flow
            data[curve.mnemonic.upper()] = []
    for position in range(len(depth_values)):
        values = {}
        for curve in las.curves:
            series = data.get(curve.mnemonic.upper(), [])
            if position < len(series):
                raw = series[position]
                value = None
                try:
                    # lasio substitutes NULL with NaN; normalize NaN back to a
                    # null marker so null-versus-null is agreement, not noise.
                    if not isnan(raw):
                        value = Decimal(str(raw))
                except (TypeError, InvalidOperation, ValueError):
                    value = None
                values[curve.mnemonic.upper()] = value
        # Depths can themselves be non-numeric in hostile files (clock times,
        # dates); use the raw printed form as the row key in that case rather
        # than dying inside Decimal().
        try:
            key = str(Decimal(str(depth_values[position])))
        except (InvalidOperation, ValueError):
            key = str(depth_values[position])
        rows[key] = values
    return {
        "curves": curves,
        "rows": rows,
        "warningCount": len(caught),
        "warnings": [str(w.message)[:160] for w in caught[:5]],
    }


def compare_file(path, args):
    dp = depthproof_interpretation(path, args)
    lv = lasio_interpretation(path)
    entry = {"file": str(path)}
    if "inputFailure" in dp:
        entry["kind"] = "depthproof-input-failure"
        entry["detail"] = dp["inputFailure"]
        return entry
    if "error" in lv:
        entry["kind"] = "lasio-read-failure"
        entry["detail"] = lv["error"]
        entry["depthproofRejected"] = dp["rejected"]
        return entry

    dp_rows = dp["rows"]
    lv_rows = lv["rows"]
    divergences = []
    if dp["rejected"]:
        divergences.append("strictness")
    dp_curves = {c.upper() for c in dp["curves"]}
    lv_curves = {c.upper() for c in lv["curves"]}
    if dp_curves != lv_curves:
        divergences.append("curve-inventory")
    if len(dp_rows) != len(lv_rows):
        divergences.append("row-count")
    shared_indexes = sorted(set(dp_rows) & set(lv_rows), key=lambda x: Decimal(x))
    value_mismatches = 0
    null_mismatches = 0
    compared = 0
    examples = []
    shared_curves = dp_curves & lv_curves
    for index in shared_indexes:
        dp_row = dp_rows[index]
        lv_row = lv_rows[index]
        for curve in shared_curves:
            if curve not in dp_row or curve not in lv_row:
                continue
            compared += 1
            left = dp_row[curve]
            right = lv_row[curve]
            if left is None and right is None:
                continue
            if left is None or right is None:
                null_mismatches += 1
                if len(examples) < 5:
                    examples.append(
                        {"index": index, "curve": curve, "depthproof": str(left), "lasio": str(right), "kind": "null"}
                    )
                continue
            # fast path: float equality clears the overwhelming majority of
            # values without Decimal construction; anything suspect is
            # confirmed exactly before being counted as a divergence.
            if left == right:
                continue
            try:
                if float(left) == float(right) and repr(float(left)) == repr(float(right)):
                    continue
            except (ValueError, OverflowError):
                pass
            if left != right:
                value_mismatches += 1
                if len(examples) < 5:
                    examples.append(
                        {"index": index, "curve": curve, "depthproof": str(left), "lasio": str(right), "kind": "numeric"}
                    )
    if value_mismatches or null_mismatches:
        divergences.append("values")
    entry.update(
        kind="compared",
        divergences=divergences,
        depthproofRejected=dp["rejected"],
        depthproofCounts=dp["counts"],
        lasioWarnings=lv.get("warningCount", 0),
        lasioWarningExamples=lv.get("warnings", []),
        rowCounts={"depthproof": len(dp_rows), "lasio": len(lv_rows)},
        sharedIndexes=len(shared_indexes),
        valuesCompared=compared,
        numericMismatches=value_mismatches,
        nullMismatches=null_mismatches,
        examples=examples,
    )
    return entry


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("target", help="LAS file or directory of LAS files")
    parser.add_argument("--recursive", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--max-files", type=int, default=500)
    parser.add_argument("--max-bytes", type=int, default=64 * 1024 * 1024)
    parser.add_argument("--max-rows", type=int, default=100000)
    parser.add_argument("--max-lines", type=int, default=1000000)
    parser.add_argument("--max-values", type=int, default=2000000)
    args = parser.parse_args(argv)

    target = Path(args.target)
    if target.is_dir():
        pattern = "**/*" if args.recursive else "*"
        files = sorted(
            p for p in target.glob(pattern) if p.is_file() and p.suffix.lower() == ".las"
        )[: args.max_files]
    else:
        files = [target]
    if not files:
        sys.stderr.write("no .las files found\n")
        return 2

    entries = [compare_file(path, args) for path in files]
    summary = {
        "files": len(entries),
        "strictnessDivergences": sum(
            1 for e in entries if e.get("kind") == "compared" and "strictness" in e["divergences"]
        ),
        "valueDivergences": sum(1 for e in entries if "values" in e.get("divergences", [])),
        "shapeDivergences": sum(
            1
            for e in entries
            if {"curve-inventory", "row-count"} & set(e.get("divergences", []))
        ),
        "lasioReadFailures": sum(1 for e in entries if e["kind"] == "lasio-read-failure"),
        "depthproofInputFailures": sum(1 for e in entries if e["kind"] == "depthproof-input-failure"),
        "cleanAgreement": sum(
            1 for e in entries if e.get("kind") == "compared" and not e["divergences"]
        ),
    }
    report = {"summary": summary, "entries": entries}
    if args.json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        print(f"differential comparison: {summary['files']} files")
        print(
            f"  clean agreement: {summary['cleanAgreement']} · strictness divergences: {summary['strictnessDivergences']}"
        )
        print(
            f"  value divergences: {summary['valueDivergences']} · shape divergences: {summary['shapeDivergences']}"
        )
        print(
            f"  lasio read failures: {summary['lasioReadFailures']} · depthproof input failures: {summary['depthproofInputFailures']}"
        )
        for entry in entries:
            if entry.get("kind") == "compared" and entry["divergences"]:
                print(f"\n{entry['file']}")
                print(f"  divergences: {', '.join(entry['divergences'])}")
                print(
                    f"  depthproof rejected: {entry['depthproofRejected']} · lasio warnings: {entry['lasioWarnings']}"
                )
                print(
                    f"  rows: depthproof={entry['rowCounts']['depthproof']} lasio={entry['rowCounts']['lasio']} · compared {entry['valuesCompared']} values: {entry['numericMismatches']} numeric and {entry['nullMismatches']} null mismatches"
                )
                for example in entry["examples"][:3]:
                    print(
                        f"    {example['kind']} at index {example['index']} curve {example['curve']}: depthproof={example['depthproof']} lasio={example['lasio']}"
                    )
            elif entry["kind"] != "compared":
                print(f"\n{entry['file']}\n  {entry['kind']}: {entry.get('detail', '')[:140]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
