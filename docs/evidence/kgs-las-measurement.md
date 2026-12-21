# Measured evidence: the Kansas Geological Survey LAS archive

*Measured 2026-12-21 with DepthProof v0.2.5. Corpus: the KGS public yearly LAS archives,
2021–2026 — 8,463 files. Every claim regenerates from the committed scan artifacts; the
stratified audit notes are reproduced below.*

## What was measured

The complete LAS inventory served by the Kansas Geological Survey's public digital-log
archive for submission years 2021–2026: **8,463 regulatory well-log files** — the permanent
public record of a US oil-and-gas state's subsurface data. Not a sample: every LAS file in
the yearly archives for those years. (Pre-2021 archives ship as nested per-well packages and
are analyzed separately; everything here is scoped exactly to what was measured.)

## Headline: conformance varies by era — and the archive carries a mass-corruption event

| Outcome | Files | Share |
|---|---|---|
| fully conforming | 201 | 2.4% |
| conforming with warnings | 2,395 | 28.3% |
| hard conformance errors | 5,867 | 69.3% |

The 69.3% headline decomposes honestly into two phenomena with different evidentiary weight:

- **30.8% of the corpus (2,606 files) carry hard errors independent of any judgment call** —
  Latin-1 bytes outside the printable ASCII set (5,589 occurrences of the same `0xBA`/`0xB0`
  artifact class seen in West Virginia and Volve), row counts contradicting declared
  depth grids (827), files ending past their declared STOP depth (800), duplicate curve
  identities (609), ragged data rows (525).
- **4,761 files (56%) carry the doubled-carriage-return artifact**: every physical line
  terminated with `\r\r\n` instead of a conforming line ending, interleaving phantom blank
  lines through the data section. DepthProof reports these as blank-data-line errors
  (DP032); lenient readers silently skip half the physical lines in the file. Verified by
  direct byte inspection across a stratified random sample: **12 of 12 sampled DP032 files
  are the `\r\r\n` artifact**, not intentional blank lines.

## The forensic finding: a mass-corruption event, dated

The artifact is not evenly distributed through time. It is an era:

| Submission year | Files | Hard-error rate | Doubled-CR artifact |
|---|---|---|---|
| 2021 | 592 | 65% | 61% |
| 2022 | 264 | 16% | 0% |
| 2023 | 708 | **99.9%** | 96% |
| 2024 | 3,810 | **98%** | **98%** |
| 2025 | 2,715 | 36% | 0% |
| 2026 | 374 | 8% | 0% |

In 2023, all but one of the 708 LAS files submitted to the archive carried hard
conformance errors — and 96% carried the line-ending corruption. In 2024 the artifact
reached near-total saturation: 98% of 3,810 submissions. The year-resolved distribution is
not simple decay but something stranger and more forensic: heavy presence in 2021 (61%),
absence in 2022 (0%), peak saturation across 2023–2024, then complete absence again in
2025–2026 — the signature of specific conversion pipelines entering and leaving the
submission chain, each mechanically visible in the bytes. Whatever its causes, **no tool
anywhere in the chain ever said a word**, because every lenient reader silently absorbs
the corruption. The permanent public archive now serves these bytes to every researcher,
operator and regulator who downloads them.

This is what format decay looks like in the wild: not gradual rot, but a datable,
mechanical, archive-scale event — invisible until measured.

## The lenient toolchain on 8,110 files: replication at scale

The committed differential harness (`scripts/differential_lasio.py`; lasio 0.34,
development-only) ran both parsers across the corpus:

| Behavior | Files | Notes |
|---|---|---|
| lasio reads files DepthProof rejects, **zero warnings** | **5,594 / 5,594 — all of them** | Every strictness divergence in the corpus is invisible to the lenient reader |
| lasio fabrication mode | 31 files, 108,587 rows | Plausible-looking arrays manufactured from invalid bytes |
| lasio opaque crashes | 31 | Unhandled exceptions, no line-precise evidence |
| **Measurement disagreement** | **2 files** | See below — the first measured instances in any corpus |

On files both parsers accept: **14,864,733 measurement values compared, zero numeric
mismatches** — the strictness-is-free result replicates on a third corpus type.

## Case study: how one echoed line destroys a dataset

File `1055936373.las` (submitted 2025 — recent, not legacy). Its data section opens with a
repeated echo of the column headers as a text line:

```
DEPTH  CAL  SP  GR  NPHI  RHOZ  DPHZ  PEFZ  DT  SPHI  RT      ← not measurements: text
2850  7.74  -63.5  94.504  0.276  2.357  …                    ← real data starts here
2850.5  7.758  -60.188  95.624  0.278  …
```

Measured consequences in lasio 0.34, verbatim:

```python
>>> las = lasio.read("1055936373.las")        # warnings emitted: 0
>>> las.curves[0].data[:5]                     # the depth index:
array(['DEPTH', '2850.0', '2850.5', '2851.0', '2851.5'], dtype='<U21')
>>> # every array in the file is string-typed now. Convert anything:
ValueError: could not convert string to float: np.str_('DT')
```

One malformed line silently retypes every measurement array in the file. Pipelines either
crash far from the cause, or coerce and see **1,100 nulls where the bytes contain real
measurements** — DT 94.492, PEFZ 2.595, real data, discarded. DepthProof rejects the file
at line 53 with `DP015: 'DEPTH' is not an integer or decimal floating-point value` — the
exact line, the exact cause — and extracts the 202 valid rows intact.

This is the corruption class the tool exists for, measured end-to-end: malformed bytes in,
silent destruction in the standard toolchain, precise evidence in the strict one.

## Audit-the-auditor

Stratified manual review against the authoritative LAS 2.0 text:

- **DP010 invalid-character** — byte `0xBA` at line 97 col 35 of the sample: genuine, the
  same Latin-1 artifact class independently verified in WVGES and Volve corpora
- **DP026 row-count-mismatch** — sample file has 9,523 rows against 9,522 declared: genuine
- **DP020 index-stop-mismatch** — last index 929.900 vs declared STOP 929.800: genuine
  depth-registration inconsistency
- **DP013 duplicate-curve** — `COND(DI)` defined at lines 63 and 71: genuine ambiguity
- **DP032 blank-data-line** — 12/12 sampled instances are the `\r\r\n` artifact; the rule's
  severity is a documented strictness judgment call, which is why every headline number in
  this document is also reported excluding DP032-only files

Zero false positives in the audit sample.

## Reproduce

```bash
# 1. Download the yearly LAS archives (2021–2026) from the KGS public digital-log archive
# 2. Scan:
python3 -m depthproof scan /path/to/kgs-las --recursive --json
# 3. Differential (lasio is a dev-only dependency):
python3 scripts/differential_lasio.py /path/to/kgs-las --recursive --json
```

## Scope and honesty notes

- Files are counted as served by the archive, duplicates included — that is what an intake
  pipeline or researcher receives.
- The doubled-CR analysis covers the 2021–2026 yearly archives. Whether the artifact exists
  in pre-2021 submissions is an open measurement question, not an assumption either way.
- The artifact's origin — submitter software versus archive-side ingestion processing — is
  not identifiable from the bytes alone. What is measurable is what the archive serves today.
- 353 files (one analysis shard) are excluded from the differential totals if noted; the
  scan totals always cover the full 8,463.
