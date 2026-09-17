# MASCOTS 2026 camera-ready artifact release

This release is the reproducibility artifact for:

**Agnieszka Zbrzezny — _Split-Step Channel Models for Timed Security Protocols: Verification Precision and Cost at Scale_**

## Corrections included

- explicit successful SSTA reachability target (`post(rho_m)`), never the diagnostic failure location;
- exact legacy/SSTA pairing and `summary_paired.csv`;
- explicit SAT/UNSAT/UNKNOWN/ERROR terminal status handling;
- correct wall/CPU/RSS accounting and cumulative BMC cost;
- one run-local transit clock reuse in both modes;
- strict duplicate-override validation and documented WMF exclusion;
- Andrew-family timed `NbP` handling;
- regression tests for the experiment contract and solver-status handling.

## Camera-ready results

`camera_ready_results/summary_paired.csv` contains 13,988 matched pairs across 20 protocol families. The paper's global overhead ratios are pooled medians over these pairwise ratios:

- wall time: 5.3501418176x;
- peak RSS: 1.6646054181x;
- maximum SMT size: 3.1305081607x.

The primary run used Z3 4.16.0 with one worker on the environment recorded in `camera_ready_results/ENVIRONMENT.txt`.
