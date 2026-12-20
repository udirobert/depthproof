# DepthProof — agent guide

## Direction

DepthProof is a zero-dependency Python LAS 2.0 well-log validator and semantic diff tool for the Precision lane of Code Olympics Winter Championship 2026. Do not broaden it into a general log viewer, GUI, or permissive parser; strict evidence-backed correctness is the product.

## Commands

```bash
python3 test_all.py
ruff check depthproof tests test_all.py
python3 -m depthproof validate fixtures/pair/reference.las
python3 -m depthproof diff fixtures/pair/reference.las fixtures/pair/candidate.las
python3 -m depthproof rules
```

The project uses only the Python standard library at runtime and requires Python 3.10+.

## Machine constraints

This Mac is space- and CPU-constrained. Local work should stay limited to orchestration, small file edits, and the fast unit/lint commands above. Run fresh-clone verification, large stress probes, package/build steps, browser automation, and demo recording in a remote Daytona sandbox or another user-approved remote environment. Do not download large datasets or archives locally.

## Integrity rules

- Do not replace exact coefficient/exponent decimal arithmetic with ordinary floats or casual context-dependent Decimal division.
- Keep stable DP rule IDs and the JSON report contract unless deliberately versioning a change.
- The public wrapped fixture is intentionally inconsistent; its errors demonstrate refusal to silently repair ambiguous records.
- Do not copy pre-kickoff implementation code from Inkwell or any other project. Public data provenance must remain documented.
