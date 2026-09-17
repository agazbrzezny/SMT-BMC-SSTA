# SMT-BMC-SSTA — MASCOTS 2026 camera-ready artifact

**Paper:** *Split-Step Channel Models for Timed Security Protocols: Verification Precision and Cost at Scale*  
**Venue:** MASCOTS 2026  
**Author:** Agnieszka Zbrzezny

This release contains the corrected paired legacy/SSTA experiment pipeline,
benchmark corpus, regression tests, validation reports, and the exact paired CSV
summaries used in the camera-ready paper.

## What this release fixes

Compared with the earlier public prototype, this release includes:

- explicit successful SSTA target selection (`post(rho_m)`), never a diagnostic
  `Fail(rho_i)` location;
- exact legacy/SSTA pairing through stable attack identifiers;
- separate `sat`, `unsat`, `unknown`, and `error` outcomes;
- correct cumulative wall/CPU accounting and peak-RSS handling;
- run-local transit-clock reuse in both modes;
- strict detection of duplicate scenario overrides;
- explicit handling of the timed `NbP` field in the Andrew-family benchmarks;
- paired structural metrics and `summary_paired.csv`;
- regression tests for the experiment contract and solver-status handling.

## Repository layout

```text
benchmarks/              20 protocol-family benchmark inputs and attack scenarios
pipeline/                 experiment discovery, validation, build, run, summarize
  expctl_ta_qest.py       main paired-experiment controller
tools/                    translators, formula generation, runner, witness utilities
  ab_to_protoc_fixed.py
  protoc_to_nta_real_delay.py
  gen_ef_formulas.py
  run_smtreach_and_witness_fixed.py
  smtreach4smta           bundled macOS arm64 backend binary
tests/                    regression tests
camera_ready_results/     exact summary CSVs and environment for the paper
CORPUS_VALIDATION.md      benchmark-validation notes
IMPLEMENTATION_AUDIT.md   implementation audit and corrected defects
RELEASE_NOTES_MASCOTS2026.md
```

## Requirements

The camera-ready run used:

- macOS 26.0.1 on Apple M4 (10 cores), 16 GB RAM;
- Python 3.12.6;
- Z3 4.16.0;
- bundled `tools/smtreach4smta` Mach-O arm64 binary.

Python packages used by the harness include `pyyaml`, `numpy`, and `pandas`.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install pyyaml numpy pandas
chmod +x tools/smtreach4smta
```

On macOS, Gatekeeper may quarantine the unsigned research binary after download.
If you trust the downloaded release, remove the quarantine attribute from this
binary only:

```bash
xattr -d com.apple.quarantine tools/smtreach4smta
```

## Regression tests

```bash
python -m unittest discover -s tests -v
```

The release used for the paper passes 15 regression tests.

## Reproducing the paired experiment

Use a fresh experiment name so that no stale generated artifacts are reused.
For publication-quality timing, the paper used a single worker.

```bash
python pipeline/expctl_ta_qest.py discover --exp mascots_rerun
python pipeline/expctl_ta_qest.py validate --exp mascots_rerun --strict
python pipeline/expctl_ta_qest.py gen-variants --exp mascots_rerun
python pipeline/expctl_ta_qest.py build --exp mascots_rerun --mode both
python pipeline/expctl_ta_qest.py run --exp mascots_rerun --mode both --jobs 1
python pipeline/expctl_ta_qest.py summarize --exp mascots_rerun
```

The main outputs are:

```text
experiments/mascots_rerun/results/raw.jsonl
experiments/mascots_rerun/results/summary_security.csv
experiments/mascots_rerun/results/summary_perf.csv
experiments/mascots_rerun/results/summary_paired.csv
```

`validate --strict` is intentional: validation violations return a non-zero exit
status instead of merely appearing in logs.

## Camera-ready result tables

The directory `camera_ready_results/` contains the exact aggregate files used in
the paper:

- `summary_paired.csv`: 13,988 exact legacy/SSTA pairs;
- `summary_security.csv`: per-mode SAT/UNSAT/UNKNOWN/ERROR counts;
- `summary_perf.csv`: timing, RSS, SMT-size, and NTA structural metrics;
- `ENVIRONMENT.txt`: measured platform and software versions.

The paper's global overhead ratios are pooled medians computed directly over all
13,988 rows of `summary_paired.csv`:

- SSTA/legacy wall-time ratio: **5.3501418176x**;
- SSTA/legacy peak-RSS ratio: **1.6646054181x**;
- SSTA/legacy maximum-SMT-size ratio: **3.1305081607x**.

These are not weighted medians of per-family medians.

## Corpus notes

The strict validator accepts all 20 protocol families in this release. One
ambiguous WMF scenario (`mismatch_S_to_I_then_reply`) is retained for provenance
but marked disabled rather than silently resolving two overrides that target the
same `(sid, step)`. Andrew, Andrew-BAN, and Andrew-Lowe explicitly treat `NbP`
as timed so their `stale(NbP#1)` scenarios are preserved.

## Solver status and measurements

The runner treats an explicit SMT response (`sat`, `unsat`, or `unknown`) as the
semantic solver status even when a solver process uses a non-zero return code.
A non-zero exit code is reported as an error only if no valid SMT status was
returned.

Encoder and solver execute sequentially. Case peak RSS is therefore the maximum
of their measured peaks, not their sum. Case wall/CPU time accumulates all BMC
bounds attempted before the terminal status.

## Releasing / archiving

For the paper, create an immutable GitHub tag such as
`mascots2026-camera-ready`. Attaching the release ZIP and archiving the tagged
release in Zenodo is recommended if an immutable DOI is desired.

See `GITHUB_RELEASE_CHECKLIST.md` and `RELEASE_NOTES_MASCOTS2026.md`.
