# MASCOTS 2026 paired-results analysis

## Completeness
- Protocol families: 20
- Paired protocol/variant/query cases: 13,988
- BMC executions: 27,976 (legacy + SSTA)
- Protocol/parameter variants: 779
- UNKNOWN: 0
- Tool errors: 0
- Duplicate paired keys: 0
- Reverse disagreement (legacy UNSAT, SSTA SAT): 0
- One ambiguous WMF scenario was excluded before generation and is reported by validation.

## Verdicts
All matched queries:
- preserved SAT: 8,053
- legacy SAT -> SSTA UNSAT: 3,449 (24.7% of all paired queries; 30.0% of all legacy-SAT queries)
- preserved UNSAT: 2,486
- SSTA-only SAT: 0

Attack queries only (honest controls excluded):
- total: 12,389
- legacy-SAT attack queries: 9,903
- preserved SAT: 6,476
- bounded synchrony-spurious candidates: 3,427
- preserved UNSAT: 2,486
- bounded synchrony-spurious candidates as fraction of all attack queries: 27.7%
- bounded synchrony-spurious candidates as fraction of legacy-SAT attack queries: 34.6%

Honest controls:
- total: 1,599
- preserved SAT: 1,577
- legacy-only: 22 (all Andrew-BAN)
- the 22 cases are two honest sessions in each of 11 parameter profiles with L = sum(D_i), i.e. no lifetime slack beyond mandatory transit; they are reported as parameter-feasibility controls and excluded from attack percentages

WMF:
- all paired queries: 336
- attack queries: 294
- preserved SAT attacks: 224
- bounded synchrony-spurious candidates: 70 (23.8% of WMF attack queries; all 294 attacks are legacy-SAT)

## Performance
Across all paired cases:
- legacy median wall time: 0.478 s; P95: 2.922 s
- SSTA median wall time: 1.883 s; P95: 4.311 s; maximum: 5.072 s
- pooled median over all 13,988 pairwise SSTA/legacy wall-time ratios: 5.35x
- median paired ratio by class: preserved-SAT 5.90x; synchrony-spurious 1.93x; preserved-UNSAT 1.52x
- legacy median peak RSS: 41,568 KiB
- SSTA median peak RSS: 85,744 KiB; P95: 150,832 KiB; maximum: 156,160 KiB
- pooled median over all 13,988 pairwise RSS ratios: 1.66x
- legacy median maximum SMT size: 747,812 bytes
- SSTA median maximum SMT size: 1,991,745 bytes
- pooled median over all 13,988 pairwise SMT-size ratios: 3.13x

Structural metrics across 779 paired NTA variants:
- clocks: identical in all 779 pairs (median delta 0)
- median NTA byte-size ratio: 1.47x
- median location ratio: 1.58x (median +160 locations)
- median transition ratio: 1.02x (median +22 transitions; range includes decreases)

## Environment used for the measured experiment
- MacBook Pro Mac16,1
- Apple M4, 10 CPU cores (4 performance + 6 efficiency)
- 16 GB RAM
- macOS 26.0.1
- Python 3.12.6
- Z3 4.16.0
- One execution per case; no external per-case timeout
- BMC bounds: k = 0,2,...,4K, stop at first SAT or the family-specific maximum

## Important interpretation
The aggregate `legacy-SAT -> SSTA-UNSAT` count contains 22 honest control queries. Therefore the paper should use 3,427/12,389 (27.7%) for the fraction of all attack queries that are bounded synchrony-spurious candidates, or 3,427/9,903 (34.6%) when conditioning on legacy-SAT attack queries. The 3,449/13,988 (24.7%) number is still valid for all matched queries but should not be called an attack-only rate.

The timing ratio is not a pure per-transition encoding overhead because SAT cases terminate at their first witness, while verdict-changing SSTA-UNSAT cases run to the full bound. Report absolute medians/P95 together with paired ratios.
