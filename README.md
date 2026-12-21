# DepthProof

**DepthProof is a zero-dependency LAS 2.0 well-log validator and semantic diff tool.**
It parses hostile input without silent repair, reports line-precise findings with stable rule identifiers, checks exact decimal depth grids, derives canonical semantic fingerprints, and compares two logs by measurement meaning rather than text layout.

Built for the **Precision** discipline of the Code Olympics Winter Championship 2026. Sprint is not applicable; the implementation is intentionally a complete Precision tool rather than a compressed sub-300-line program.

![DepthProof HTML report for a real WVGES well: curves plotted as log tracks, evidence hashes, zero findings](docs/img/html-report.png)

*`validate --report` output for a real 18,497-row regulatory well log — self-contained HTML, no JavaScript, generated in under a second. The report above is reproduced exactly by `python3 -m depthproof validate examples/wvges-4700101200.las --report out.html`.*

> **In 30 seconds:** Precision lane · zero dependencies · one test command:
> `python3 test_all.py` (160 tests). Validate: `python3 -m depthproof validate fixtures/wrapped/valid_wrapped.las` → clean. Batch: `python3 -m depthproof scan fixtures --recursive --reports /tmp/reports` → intake dashboard with per-curve plots. Diff: `python3 -m depthproof diff fixtures/pair/reference.las fixtures/pair/candidate.las` → semantic differences by channel. **Your LAS files never leave your machine** — everything runs locally on your bytes, offline included.

[![tests](https://github.com/udirobert/depthproof/actions/workflows/tests.yml/badge.svg)](https://github.com/udirobert/depthproof/actions/workflows/tests.yml) [![release](https://img.shields.io/github/v/release/udirobert/depthproof)](https://github.com/udirobert/depthproof/releases) [![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

**◉ [Project site & live evidence](https://udirobert.github.io/depthproof/)** · **▶ [Watch the 40-second demo](docs/demo-video.mp4)** · **Live sample reports:** <https://udirobert.github.io/depthproof/demo/> (generated from the bundled fixtures above — sample data only)

## Why this exists

LAS files look simple, but small conformance failures can silently corrupt well-log measurements: a missing wrapped-mode value shifts later columns, a rounded depth grid no longer lands on `STEP`, duplicate curve names make column identity ambiguous, and binary floating-point arithmetic can hide or invent grid errors.

DepthProof's design rule is:

> **Never guess. Parse what is present, preserve evidence, and report exactly what violates the format or the measurement grid.**

## Position in the landscape

LAS is the dominant exchange format for subsurface well data — a 1992 public-domain standard maintained by the Canadian Well Logging Society through which nearly all borehole measurements pass between service companies, operators, regulators and archives. The existing tooling falls into three groups, each with a gap DepthProof addresses:

| Tooling | What it does | Where it stops |
|---|---|---|
| **lasio** (the de-facto Python library) | Reads and writes LAS; explicitly *lenient by design* — its own documentation states it is "designed to read as many LAS files as possible, including those containing common errors" | Lenience is the product: malformed input is silently normalized before the user ever sees it. It is I/O infrastructure, not a validator |
| **lascheck** and lasio-derived checkers | Spec-conformity rule checks (required sections, index mnemonics, STRT/STOP divisibility) | Derived *from* lasio, so the lenient parse has already repaired or discarded evidence before checks run; library-only APIs; no diff capability; no resource hardening or hostile-input posture |
| **Commercial petrophysics suites** (Techlog, Interactive Petrophysics, etc.) | QC embedded in full interpretation platforms | Proprietary, licensed per seat, interactive rather than automatable; not usable as an independent evidence-producing gate at data intake |

### What is novel here

1. **An independent strict parser.** DepthProof shares no code with lasio. Where a lenient parser and a strict parser diverge is exactly where silent data corruption lives — a second, independent reading of the same bytes is itself the contribution.
2. **Semantic diffing.** The mainstream open LAS tooling offers no widely adopted semantic comparison capability: DepthProof compares two files by canonical measurement interpretation — insensitive to whitespace and column order, aware of each file's own NULL sentinel, with explicit numeric tolerance and a stable fingerprint. This answers the operational question nobody else does — "did this file *change*?" across versions, vendors and deliveries.
3. **Evidence-grade output.** Every report carries the input's SHA-256, a canonical semantic fingerprint and stable rule identifiers — designed for audit trails, intake receipts and dispute resolution, not just a human reading a terminal.
4. **Hostile-input posture with measured limits.** Byte/line/row/value caps enforced as structured fatal findings, verified against floods up to 64 MiB with zero tracebacks — the difference between a tool you can point at one file and a gate you can point at ten thousand files of unknown provenance.

### Who benefits, and why it matters commercially

- **Regulatory and archival intake** (state geological surveys, national data repositories): LAS is the mandated or de-facto submission format; automated conformance evidence at intake replaces manual review and gives submitters precise, reproducible rejection reasons.
- **Operators' data-management teams**: well logs underpin drilling, completion and investment decisions worth orders of magnitude more than any software cost; corrupted depth registration or null handling propagates silently into every downstream interpretation and model.
- **Service companies and digitization vendors**: pre-delivery conformance checking with evidence hashes turns "the file you sent was broken" disputes into a shared factual record.
- **Subsurface data science**: ML pipelines trained on LAS corpora inherit every silent corruption; a strict validation gate with semantic fingerprinting makes dataset versioning and deduplication measurable.

**Companion layer — digitization fidelity.** DepthProof validates the LAS file itself; it does not measure whether a digitized curve faithfully reproduces the paper or raster scan it came from. That adjacent problem is addressed by [Inkwell](https://github.com/sneldao/inkwell) ([hosted tour](https://inkwell.persidian.com/)), an independent audit bench for scanned well-log digitization. The two failure modes are orthogonal: a file can be fully LAS-conforming yet wrongly traced, or faithfully traced yet malformed on delivery. A defensible intake pipeline needs both layers — format evidence from DepthProof, scan-linked fidelity evidence from Inkwell.

The single-file, zero-dependency artifact matters commercially too: it runs in air-gapped data rooms, on regulatory portals, in CI pipelines and on any machine with Python 3.10+, with nothing to license (MIT — see `LICENSE`), install or audit beyond the 24 KB artifact itself.

## Quick start

Requirements: Python **3.10 or newer**. There are no package dependencies and no installation step.

```bash
git clone https://github.com/udirobert/depthproof.git
cd depthproof
python3 test_all.py
```

Build the prebuilt single-file artifact yourself (the build is byte-reproducible: staging timestamps are normalized, so rebuilds of the same sources produce identical hashes), or download it from the [v0.2.5 release](https://github.com/udirobert/depthproof/releases/tag/v0.2.5):

```bash
python3 scripts/build_zipapp.py
python3 dist/depthproof-0.2.5.pyz --version
python3 dist/depthproof-0.2.5.pyz validate fixtures/pair/reference.las
```

The `.pyz` uses only the Python standard library and is the build artifact supplied as the submission's required way to see the project. Artifact SHA-256: `f8206b972a241c5059ce3522e982c6055e0b74613581c34786f0bf1580d88648`.

Validate a file with a visual, self-contained HTML report (curve plots, findings pinned at depth, evidence hashes):

```bash
python3 -m depthproof validate well.las --report report.html
```

Audit an entire directory of LAS files — the batch intake posture — with per-file reports and an aggregate dashboard:

```bash
python3 -m depthproof scan /path/to/las-corpus --reports scan-out
# open scan-out/index.html
```

Validate a file:

```bash
python3 -m depthproof validate fixtures/pair/reference.las
```

Machine-readable output:

```bash
python3 -m depthproof validate fixtures/wvges/4700101200-excerpt.las --json
```

Compare two files semantically:

```bash
python3 -m depthproof diff fixtures/pair/reference.las fixtures/pair/candidate.las
```

Allow small numeric differences while still using exact decimal arithmetic:

```bash
python3 -m depthproof diff fixtures/pair/reference.las fixtures/pair/candidate.las --tolerance 0.5
```

Read from standard input:

```bash
cat fixtures/pair/reference.las | python3 -m depthproof validate -
```

Print the public diagnostic-rule catalog:

```bash
python3 -m depthproof rules
python3 -m depthproof rules --json
```

## Test command

```bash
python3 test_all.py
```

At the time of submission preparation this runs **160 tests** in a few seconds on the development machine. The suite includes:

- strict LAS delimiter and section-structure tests
- increasing and decreasing exact depth-grid tests
- wrapped-mode continuation, overflow, truncation, and malformed-record tests
- duplicate curves, duplicate indexes, malformed metadata, null-ratio and unit-mismatch tests
- exact decimal arithmetic tests that would fail under ordinary binary floating-point comparison
- semantic diff and canonical fingerprint tests for values, units, inventory, grids, column order, decimal scale, tolerances and per-file NULL sentinels
- deterministic mutation fuzzing over malformed bytes
- pathological exponent/resource tests
- a 10,000-row throughput regression test
- CLI exit-code, stdin, JSON-contract, zipapp-artifact and no-traceback tests
- independent test-only oracle comparisons for parsing and diff counts
- HTML-report well-formedness, determinism, NULL-gap segment and finding-marker tests
- batch-scan aggregation, dashboard and JSON-contract tests
- a cwd-independent one-command runner and fixture paths

No test framework has to be installed; the suite uses Python's standard `unittest`.

## What `validate` checks

DepthProof targets **LAS 2.0**. It validates, among other things:

- required `~V`, `~W`, `~C` and `~A` sections
- section order, duplicate standard sections and malformed section characters
- the strict header delimiters defined by LAS 2.0: first dot, first space after that dot, and last colon
- mnemonic and unit character constraints
- `VERS` and exact uppercase `WRAP` declarations
- required numeric metadata: `STRT`, `STOP`, `STEP`, `NULL`
- provenance-field presence, with regional alternatives handled as warnings
- valid index mnemonics: exactly `DEPT`, `DEPTH`, `TIME` or `INDEX`
- consistency of `STRT`/`STOP`/`STEP`/index units
- depth-index unit restrictions (`M`, `F` or `FT`) when the index is depth
- unwrapped row width and wrapped record reconstruction, with ASCII space as the only column separator
- the 80-character wrapped-mode line limit, including CR/LF
- numeric grammar: optional sign, digits with an optional fraction (or a leading-dot fraction such as `.5`; `5.` is also accepted), and an optional FORTRAN-style exponent (`1.1E1`, `1e2`) interpreted exactly within the ±999 bound below. Text, comma decimals, `(null)`, `NaN`/`Inf` and run-on fixed-width values are not repaired
- exact divisibility of index values by `STEP` using coefficient/exponent integer arithmetic, not binary floats or context-rounded `Decimal` division
- monotonic increasing or decreasing index order
- duplicate index values
- first/last index agreement with `STRT`/`STOP`
- row-count agreement with `STRT`/`STOP`/`STEP`
- `STEP 0` as the LAS 2.0 nonuniform-grid declaration, with index direction still checked from `STRT` to `STOP`
- NULL sentinel accounting and high-null-ratio warnings
- ASCII printable-character and line-ending conformance, including the LAS 2.0 allowance for an unterminated final line
- blank lines and comments in the data section

Custom/vendor sections after `~V` and before `~A` are retained as opaque text rather than misparsed as standard headers.

### Severity policy

- **fatal** — input cannot be meaningfully processed, or a hard resource limit is exceeded
- **error** — format, structural or numeric-grid violation
- **warning** — compatibility/provenance concern that does not prevent semantic interpretation
- **info** — explicit evidence about valid but noteworthy input, such as STEP 0 declaring a nonuniform grid

Every diagnostic has a stable rule id such as `DP015` and, where applicable, a 1-based line and column.

## Semantic diff

`diff` does not compare bytes or whitespace. It compares:

1. curve inventory by mnemonic
2. units for common curves
3. the unique index grid
4. numeric values at common indexes
5. NULL/missing semantics after applying **each file's own NULL sentinel**

The first curve is treated as the index and is not also compared as a measurement channel. Whitespace layout, measurement-column order, row ordering and decimal scale (`11` versus `11.000`) are not semantic differences. Duplicate curves or duplicate indexes are validation errors; diff still returns partial evidence where possible.

### Canonical semantic fingerprints

Every validation summary contains `semanticSha256`: a SHA-256 fingerprint of DepthProof's canonical measurement interpretation. The canonical form sorts indexes and curve keys, normalizes decimal scale, ignores whitespace/column-order layout, and applies each file's own NULL sentinel. It is evidence for comparing normalized interpretations, **not a validity proof**; validation findings remain authoritative. When an input is empty or carries fatal/error findings it has no trustworthy semantic interpretation, so `semanticSha256` is `null` rather than a hash shared by all broken inputs. `diff --json` exposes `semanticFingerprintsEqual` (`true`/`false`, or `null` when either side has no fingerprint), and human diff output labels the comparison as exact because a nonzero tolerance can make files equal for diff purposes even when their exact fingerprints differ.

Example against the bundled pair:

```text
DepthProof 0.2.5 diff: DIFFERENT
...
channels:
  GR: different; 3/5 equal, 1 numeric and 1 null mismatches, max difference 0.4
    index 100.5: 11 vs 11.4 (Δ 0.4)
    index 101.5: 13 vs NULL
```

## Visual reports and batch intake

Terminal and JSON output are the evidence core; two visual surfaces present the same findings for people:

- `validate <file> --report out.html` writes a self-contained (zero-JavaScript, zero-dependency) HTML report: evidence header (input SHA-256, semantic fingerprint, counts), each curve plotted as a well-log track with depth increasing downward, NULL gaps breaking curve segments exactly where measurements are absent, and findings pinned to the depths where they occur. Error findings mark the plot at their depth, so a rejected file never looks valid.
- `scan <directory> [--recursive] [--reports DIR]` validates every `.las` file in a directory and summarizes conformance: headline conforming/failing counts, a per-file status table, and a most-frequent-failures leaderboard. With `--reports DIR` it also writes per-file HTML reports plus an `index.html` intake dashboard — the batch gate posture for regulatory/archival intake.
- `diff <reference> <candidate> --report out.html` writes the visual semantic diff: reference and candidate overlaid as log tracks, with a red marker at every depth where the two interpretations diverge beyond tolerance. The committed example pair makes the point precisely — `examples/wvges-4700101200-reprocessed.las` reorders columns and reformats whitespace on **every one of its 37,002 data lines** relative to the original, so a text diff is noise end to end, while the semantic diff isolates exactly the two planted measurement changes (GR at index 2000.000, RHOB null at index 4500.250):

![DepthProof semantic diff: overlays with differences pinned at depth](docs/img/diff-report.png)

![DepthProof intake-scan dashboard](docs/scan-dashboard.png)

![DepthProof per-file HTML report with log tracks](docs/img/excerpt-report.png)

The first screenshot is the dashboard from `scan fixtures --recursive --reports …` (4 of 5 bundled files conform; the intentionally malformed public wrapped sample fails with its rule counts itemized in the leaderboard). The second is the per-file report for the bundled WVGES excerpt (`validate fixtures/wvges/4700101200-excerpt.las --report …`): evidence header up top, log tracks below, findings table underneath.

**Publish your conformance.** Intake teams that gate deliveries with DepthProof can say so with a badge — copy-paste into your README or delivery notes (every generated HTML report also carries a linked "Generated by DepthProof" credit):

```markdown
[![LAS 2.0 validated](https://img.shields.io/badge/LAS_2.0-validated_by_DepthProof-30a46c)](https://github.com/udirobert/depthproof)
```

## JSON contract

`validate --json` emits one object with these major keys:

- `tool` — name and version
- `status` — `valid`, `valid-with-warnings`, `error` or `fatal`
- `counts` — finding counts by severity
- `input` — source, byte count, line count and SHA-256 evidence hash
- `summary` — structure, row/curve counts, index range, per-curve nulls/ranges and `semanticSha256`
- `findings` — ordered findings with rule ids, severity and line/column evidence
- `suppressedFindingCounts` — repeat counts after per-rule flood caps
- `ruleCatalog` — the stable public diagnostic catalog

`diff --json` additionally embeds validation evidence for both inputs, exact semantic-fingerprint equality, parsed versus unique-index row counts, and structured inventory/grid/channel differences.

## Exit codes

### `validate`

- `0` — no fatal/error findings; warnings are allowed
- `1` — validation fatal/error findings, or warnings while `--strict` is active (strict mode also reports warning-only input with status `error`)
- `2` — input could not be read, or command-line/input safety contract failed

### `diff`

- `0` — inputs are semantically the same within tolerance
- `1` — inputs differ, or either input has validation fatal/error findings
- `2` — input could not be read, or the tolerance/safety contract failed

### `scan`

- `0` — every scanned file conforms (warnings allowed)
- `1` — at least one scanned file has fatal/error findings or could not be read
- `2` — scan target is not a directory, contains no `.las` files (hint: `--recursive` searches subdirectories), or the dashboard could not be written

## Evidence from the wild

DepthProof was run against **153 real LAS files** (339 MB total; median 2.3 MB, largest 5.2 MB) downloaded fresh during the competition window from the West Virginia Geological and Economic Survey public digital-log tree, across 15 counties — the kind of corpus a regulatory intake actually receives. One command produced the measurement below (`scan --recursive --reports`, no file repaired, skipped or excluded). Measured throughput: the full corpus scan — 153 files, 339 MB — completes in **28.4 s (~12 MB/s) sequential on a single core**, reports included.

| Outcome | Files | Share |
|---|---|---|
| fully conforming | 117 | 76.5% |
| conforming with warnings | 33 | 21.6% |
| hard conformance errors | 3 | 2.0% |

The failures are real and silent for lenient readers: byte `0xBA`/`0xB0` Latin-1 artifacts outside the LAS printable ASCII set, depth metadata in lowercase `ft` units the spec does not permit for index curves, and one file whose first curve `Depth` is not a valid LAS 2.0 index mnemonic at all. This divergence is measured, not asserted: lasio 0.34 reads all three error files successfully with **zero warnings** — silently uppercasing the invalid index mnemonic to `DEPTH` in the process — while DepthProof rejects them with line-precise evidence. The committed differential harness `scripts/differential_lasio.py` (lasio is a development-only comparison reference, never imported by the tool) compared both parsers across all 153 files: **7,932,004 measurement values compared, zero value disagreements on the 150 files both parsers accept** — DepthProof's strict interpretation never diverges from lasio on actual measurements. The only divergences anywhere in the corpus are the three non-conforming files lasio silently accepts. Strictness costs nothing in interpretation fidelity; lenience costs the evidence. The warning tail is dominated by duplicated header mnemonics (165 occurrences) and curves that are mostly or entirely the NULL sentinel (152 occurrences) — exactly the measurement-identity and coverage problems that propagate silently into downstream interpretation. Every one of the 153 evidence reports is reproducible with the commands in this README.

### The Volve measurement: the data the industry trains on

The same measurement was run against the **complete well-log LAS inventory of the Equinor Volve field dataset** — 301 files, 898 MB, the most-used open subsurface dataset in the world — frozen as a SHA-256 manifest with every artifact committed in [docs/evidence/](docs/evidence/volve-las-measurement.md). The result is an order of magnitude worse than regulatory submissions: **157 of 301 files (52.2%) carry hard conformance errors or worse**, including depth grids silently broken by feet→meter conversion rounding (661 occurrences, invisible to lenient readers) and clock times sitting in numeric measurement columns (895 occurrences).

The differential harness then ran lasio 0.34 across the same corpus. lasio's behavior decomposes into three failure modes: **49 files (16.3%) crash opaquely** (`IndexError` with no file, line or reason); **44 files (14.6%) yield silent fabrication** — normal-looking dataframes totaling 432,004 measurement rows manufactured from files strict parsing proves invalid, with zero warnings; and of the files DepthProof rejects with hard evidence, **lasio reads 108/108 silently**. On files both parsers accept: **5,752,629 measurement values compared, zero numeric and zero null mismatches** — strictness costs nothing in measurement fidelity. Full writeup, violation anatomy, audit notes and reproduction commands: [docs/evidence/volve-las-measurement.md](docs/evidence/volve-las-measurement.md).

### The Kansas archive measurement: a datable mass-corruption event

The largest corpus: **8,463 regulatory LAS files from the Kansas Geological Survey public archive** (submission years 2021–2026), every file scanned, condensed per-file evidence committed in [docs/evidence/](docs/evidence/kgs-las-measurement.md). Headline: **30.8% carry hard conformance errors independent of any strictness judgment call** — Latin-1 artifacts (the same `0xBA`/`0xB0` byte class now verified in three independent corpora), row counts contradicting declared depth grids, duplicate curve identities. But the forensic finding is the one no measurement existed for before: **56% of the archive carries a doubled-carriage-return corruption** (`\r\r\n` line endings interleaving phantom blank lines through the data section), and it is an era, not noise — absent in 2022 and again in 2025–2026, but at **96–98% saturation across 2023–2024 submissions** (61% in 2021) — the fingerprint of broken conversion pipelines entering and leaving the intake chain. Because every lenient reader silently absorbs the corruption, no tool in the chain ever reported it.

The differential harness replicated the silence at scale: **5,832 files DepthProof rejects, lasio reads — all 5,832 with zero warnings** — plus the first measured instances of actual measurement disagreement in any corpus, including a 2025 file whose echoed header line silently retypes every array so that 1,100 real measurements coerce to null. Across all three corpora: **28,672,636 measurement values compared on conforming input, zero interpretation disagreements**. Full forensic writeup, year breakdown, case study and audit notes: [docs/evidence/kgs-las-measurement.md](docs/evidence/kgs-las-measurement.md).

## Hostile-input and resource posture

DepthProof is deliberately explicit about resource boundaries:

- default input cap: 64 MiB per file
- default physical-line cap: 1,000,000 lines per file
- default row cap: 100,000 rows per file
- default data-value cap: 2,000,000 values per file
- numeric token cap: 128 characters
- exact-arithmetic exponent bound: ±999
- repeated findings are capped per rule and counted in `suppressedFindingCounts`

These caps are configurable with `--max-bytes`, `--max-lines`, `--max-rows` and `--max-values`. Exceeding a limit produces a structured fatal/input failure, not a traceback or silent truncation. These are safety boundaries, not claims of unlimited streaming behavior.

## Scope and limitations

- LAS **2.0 only**. LAS 1.2 and LAS 3.0 are rejected rather than partially misparsed.
- ASCII data only; binary log formats such as DLIS/LIS are out of scope.
- DepthProof validates and compares; it is not a visual log viewer, editor, unit converter or machine-learning system.
- Validation is strict about malformed input, but LF-only line endings and missing provenance metadata are reported as compatibility warnings because they are common in real-world files.
- Wrapped-mode files with missing values are inherently ambiguous because records are count-based. DepthProof does not invent missing values; it reports the resulting boundary/grid evidence.
- Duplicate curve mnemonics are treated as errors even though some permissive readers rename them, because silent renaming changes column identity.
- The exact-arithmetic exponent bound is documented above; physically implausible exponent attacks are rejected as resource risks.
- The parser holds parsed rows in memory so validation and diff can provide complete evidence. The explicit caps above bound that behavior.

## Architecture

```text
depthproof/
  cli.py          command-line contract and exit codes
  service.py      input loading and byte/row safety boundaries
  parser.py       physical input, sections, strict headers, wrapped/unwrapped data
  validate.py     LAS 2.0 conformance and exact grid validation
  decimalmath.py  exact coefficient/exponent arithmetic for finite decimals
  diff.py         semantic comparison and exact tolerance logic
  fingerprint.py  canonical semantic measurement fingerprints
  model.py        row/header/finding/document model
  report.py       text and JSON evidence reports
  htmlreport.py   self-contained visual HTML reports (per-curve log tracks)
  scan.py         batch directory intake scan + HTML dashboard
  rules.py        stable public rule catalog
scripts/
  build_zipapp.py      self-contained single-file artifact build
  differential_lasio.py  lenient-vs-strict comparison harness (dev-only lasio dependency)
tests/
  specification, adversarial, property, mutation, oracle, throughput and CLI tests
fixtures/
  real/public-derived and synthetic demonstration inputs
```

The implementation uses only the Python standard library.

## Fixtures and provenance

- `fixtures/wvges/4700101200-excerpt.las` — 80-row excerpt derived during the competition window from public West Virginia Geological and Economic Survey sample data; see `fixtures/wvges/README.md`. Data courtesy of the West Virginia Geological and Economic Survey.
- `fixtures/public/sample_v20_wrapped.las` — small MIT-licensed public wrapped-mode sample used as a **negative** fixture because its rows do not supply one value per declared curve; provenance and license notice are in `fixtures/public/README.md` and `fixtures/public/LICENSE-las_rs.MIT`.
- `fixtures/pair/` — original synthetic files created for the semantic-diff demo.
- `fixtures/wrapped/valid_wrapped.las` — original synthetic wrapped-mode (`WRAP YES`) file that validates cleanly; see `fixtures/wrapped/README.md`.

## Notes for judges

A fast evaluation path is:

```bash
python3 test_all.py
python3 -m depthproof validate fixtures/pair/reference.las
python3 -m depthproof validate fixtures/wrapped/valid_wrapped.las
python3 -m depthproof validate fixtures/wvges/4700101200-excerpt.las
python3 -m depthproof scan fixtures --recursive --reports /tmp/depthproof-reports  # then open /tmp/depthproof-reports/index.html
python3 -m depthproof validate fixtures/public/sample_v20_wrapped.las
python3 -m depthproof diff fixtures/pair/reference.las fixtures/pair/candidate.las
python3 -m depthproof diff fixtures/pair/reference.las fixtures/pair/candidate.las --tolerance 0.5
```

Expected outcomes: the tests pass; the synthetic reference and the valid wrapped file validate cleanly (exit 0); the real WVGES excerpt validates with only the LF-line-ending warning (exit 0); the scan reports 4/5 files conforming and exits 1 because the intentionally malformed public wrapped sample fails, and writes the intake dashboard plus per-file reports (including the WVGES excerpt's curve tracks) to `/tmp/depthproof-reports`; the public wrapped sample exits nonzero with wrapped-record/grid evidence; the zero-tolerance diff exits nonzero with one numeric and one NULL mismatch; and the `--tolerance 0.5` diff still exits nonzero because tolerance does not erase NULL-versus-value mismatches. `examples/demo.sh` follows the same path.

## Development verification performed

- `python3 test_all.py` — 160 tests passed (including a golden-snapshot test pinning the reference file's JSON contract)
- `ruff check depthproof tests test_all.py` — passed
- the bundled WVGES excerpt validates with only the documented LF-line-ending warning
- the bundled valid wrapped fixture validates cleanly (exit 0, zero findings)
- the bundled reference/candidate pair produces the expected two-difference semantic diff
- the built `.pyz` artifact reports `depthproof 0.2.5`, validates the clean reference with exit 0, and returns the expected differing-pair exit 1; rebuilds are byte-identical (see *Quick start*)

Resource-cap behavior (row/line/value/byte limits, exponent bound, mutation fuzzing) is covered by automated tests in `tests/test_adversarial.py` and `tests/test_properties_and_fuzz.py`, which any judge can re-run — no timing or scale claims beyond the suite are made.

## AI-use disclosure

This project was designed and implemented with assistance from Devin/Cognition AI during the competition window. Pre-kickoff work was planning only (topic and lane selection, LAS 2.0 spec reading); all code was written after kickoff, as the commit history shows. The implementation, tests and documentation were iteratively reviewed and executed locally. No pre-kickoff project implementation code was copied. Public LAS documentation was used as the format reference; `lasio` documentation informed known real-world pathologies but no lasio code is included or required.
