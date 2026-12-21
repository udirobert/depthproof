# Measured evidence: the Volve LAS corpus

*Measured 2026-12-20 with DepthProof v0.2.5. Every number below regenerates from the
committed artifacts in this directory — no claim here is asserted without a machine-readable
evidence file behind it.*

## What was measured

The **complete well-log LAS inventory of the Equinor Volve field dataset** — 301 LAS files,
898 MB, as distributed in the upstream release (via the `oskrgab/petrodb-raw-volve` mirror of
Equinor's 2018 open data release). Not a sample: every LAS file in the dataset's by-wellbore
tree.

Volve is not an obscure corpus. It is the most-used open subsurface dataset in the world —
the standard training and teaching data for petroleum data science, cited in hundreds of
papers, downloaded by thousands of students, researchers and ML practitioners every year.
If lenient-parsing corruption matters anywhere, it matters here.

Corpus facts, measured at intake:

- 301 files, 898 MB, frozen as a SHA-256 manifest ([volve-manifest.json](volve-manifest.json))
- 297 unique files — **4 exact byte-duplicate pairs ship inside the upstream dataset itself**
- File types span the real oilfield range: MWD time-indexed raw logs, 171-curve petrophysical
  interpretation products, pressure-test enclosures, composite well-log suites

## Headline: over half the corpus violates the format

| Outcome | Files | Share |
|---|---|---|
| fully conforming | 44 | 14.6% |
| conforming with warnings | 99 | 32.9% |
| hard conformance errors | 155 | 51.5% |
| fatal conformance failure | 2 | 0.7% |
| input-capped (88 MB file above the configurable 64 MiB safety limit) | 1 | 0.3% |

**157 of 301 files — 52.2% — carry hard conformance errors or worse.**
Contrast with regulatory submissions (West Virginia WVGES corpus, 153 files): 2.0% hard
errors. The data the industry *trains on* is an order of magnitude less conforming than the
data regulators *receive*.

Full machine-readable scan evidence: [volve-scan.json](volve-scan.json) — 3,922 error-severity
findings, 770 warnings, every one line-precise.

## The violation anatomy

Stratified manual review of the top rules against the authoritative LAS 2.0 text
(including the February 2017 CWLS clarification). **Zero false positives found in the audit
sample.** Each class verified genuine:

| Rule | Count | What the audit found |
|---|---|---|
| DP005 malformed-header-item | 961 | Header lines not in the required `MNEM.UNIT VALUE : DESCRIPTION` form |
| DP015 invalid-number | 895 | Clock times (`22:00:09`) and dates (`10-Apr-09`) sitting in numeric measurement columns — the spec is explicit that text in data rows is unsupported |
| DP021 index-step-mismatch | 661 | Depths uniformly spaced but **off-grid by exactly 0.0001 m** — truncation artifacts from feet→meter conversion (0.1524 m = 0.5 ft exactly). The 2017 spec clarification requires depth/step to be a whole number and forbids rounding depth values |
| DP028 high-null-ratio | 374 | Curves mostly or entirely the NULL sentinel |
| DP010 invalid-character | 372 | Byte `0xB0` — Latin-1 degree-sign artifacts outside the LAS printable ASCII set (the same class seen in WVGES regulatory submissions) |
| DP006 duplicate-header-item | 231 | Duplicated header mnemonics — ambiguous measurement identity |

DP021 deserves emphasis because it is invisible to every lenient reader: the depths *look*
uniformly spaced, and they are — but they do not land on the mandated grid because a unit
conversion rounded them. Grid conformance is how depth registration errors propagate into
every downstream interpretation. This is exactly the corruption class that only exists
*because* lenient pipelines never surface it.

## The lenient toolchain, measured: crash, fabricate, or stay silent

The committed differential harness (`scripts/differential_lasio.py`; lasio 0.34 is a
development-only comparison reference, never imported by the tool) ran both parsers across
all 301 files. lasio's behavior on the corpus decomposes into exactly three failure modes:

| lasio behavior | Files | Share | What it means in practice |
|---|---|---|---|
| **Opaque crash** | 49 | 16.3% | `IndexError: too many indices for array` — no file, no line, no reason. The 11pm notebook failure every petroleum data scientist knows |
| **Silent fabrication** | 44 | 14.6% | lasio returns a normal-looking dataframe — **432,004 measurement rows in total, up to 54,361 rows in a single file** — manufactured from files strict parsing proves invalid wholesale. Nothing warns. The numbers look plausible. They are not measurements |
| **Silent acceptance** | 108 | — | Of the files DepthProof rejects with hard evidence, lasio reads **108 with zero warnings emitted** — 108/108 silent |

The fabrication mode is the finding that matters most. A time-indexed MWD raw log with clock
times sitting in numeric columns does not parse as a depth-indexed measurement array — but
lasio hands you one anyway, shaped exactly like real data. Any statistic, any plot, any
trained model downstream of that dataframe inherits a corruption nobody can see, because the
toolchain that produced it never said a word.

## Strictness costs nothing

The control measurement, unchanged from the WVGES corpus and replicated here at scale on
operator-vintage data: on files both parsers accept, **5,752,629 measurement values compared
— zero numeric mismatches, zero null mismatches.** DepthProof's strict interpretation never
diverges from lasio on actual measurements. The only behavioral differences anywhere in the
corpus are the files lasio crashes on, fabricates from, or silently accepts. Lenience buys
no additional measurement fidelity whatsoever; it only hides the evidence.

Full machine-readable differential evidence: [volve-diff.json](volve-diff.json).

## Reproduce

```bash
# 1. Acquire the corpus (upstream Volve release LAS inventory, mirrored):
#    the by-wellbore LAS tree of the Equinor Volve field dataset
# 2. Verify against the frozen manifest — every file's SHA-256 must match:
python3 - <<'EOF'
import hashlib, json
manifest = json.load(open("docs/evidence/volve-manifest.json"))
# hash each acquired file and compare against manifest["entries"]
EOF
# 3. Scan — writes the same conformance JSON structure as volve-scan.json:
python3 -m depthproof scan /path/to/volve-las --recursive --json
# 4. Differential (requires lasio, a dev-only dependency):
python3 scripts/differential_lasio.py /path/to/volve-las
```

## Scope and honesty notes

- Files are counted as shipped, including the 4 upstream byte-duplicates — that is what an
  intake pipeline receives. Deduplicating first moves the headline fraction by less than
  one percentage point.
- One file (88 MB) exceeded the default 64 MiB input cap; the cap is configurable, and the
  failure is structured and explicit — which is the intended behavior for a gate pointed at
  files of unknown provenance. It is reported separately from conformance failures above.
- The audit sample was stratified across the top rules and read against the spec text by hand.
  DepthProof's own false-positive rate is a quantity this study measures rather than assumes —
  measured at zero in the sample, which is evidence about the sample, not proof of perfection.
- lasio is excellent at what it is designed for: reading as many LAS files as possible. The
  problem measured here is not lasio's existence — it is the industry's reliance on lenient
  reading *as the unexamined default* at every intake, training and archival boundary.
