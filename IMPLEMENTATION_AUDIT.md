# Implementation audit for the MASCOTS clean rerun

## Bottom line

The auditable Python-side experiment pipeline is aligned with the revised paper and ready for a **new paired rerun**. The core split-step construction is unchanged: SEND resets the reusable per-run transit clock and generated freshness clocks; time elapses in transit; successful DELIVER requires the minimum-delay threshold and the delivery guard; diagnostic FAIL branches encode violated delivery atoms.

The corrected harness must be used for the camera-ready measurements. Numerical tables are intentionally regenerated from a fresh experiment directory.

## Corrected defects

1. **SSTA reachability target**
   - Earlier target selection could use the highest-numbered location, which in SSTA may be `Fail(rho_i)`.
   - `protoc_to_nta_real_delay.py` now emits explicit `exec_target` metadata for successful `post(rho_m)`.
   - `gen_ef_formulas.py` uses that success target; diagnostic FAIL locations are never attack-success targets.

2. **Exact legacy/SSTA pairing**
   - Per-attack filenames use stable scenario/session/run identifiers rather than valuation atoms that differ between modes.
   - Experiment paths are mode-specific: `build/nta/<mode>/...`, `build/formulas/<mode>/...`, `runs/ta/<mode>/...`.
   - `--mode legacy|intransit|both` is supported and `summary_paired.csv` joins exact matched cases.

3. **Ambiguous interpretation overrides**
   - The generator rejects duplicate enabled overrides for the same `(sid, step)` instead of silently keeping the last one.
   - Validation reports `duplicate_override` separately and strict validation aborts on such ambiguity.
   - The source WMF corpus contains one ambiguous scenario, `mismatch_S_to_I_then_reply`. It is retained for provenance but explicitly disabled/excluded with a reason. Enabled WMF runs therefore validate without a duplicate override, while the exclusion count is reported.

4. **Andrew timed-value semantics**
   - `andrew`, `andrew_BAN`, and `andrew_lowe` explicitly treat `NbP` as timed.
   - This preserves their `stale(NbP#1)` lifetime scenarios instead of allowing Mirek-mode sanitisation to remove the guard.
   - Fresh strict validation reports zero timed/untimed-variable violations for these three families.

5. **Result status correctness**
   - Every run records explicit `sat`, `unsat`, `unknown`, or `error` status.
   - `UNKNOWN` and tool failures are never silently relabeled as `UNSAT`.
   - Resume/skip logic trusts only explicit completed status records.

6. **Performance measurement correctness**
   - Wall-clock and CPU times are recorded separately.
   - GNU `time` and macOS BSD `/usr/bin/time -l` are both parsed.
   - Encoder and solver are sequential processes, so case peak memory is `max(encoder_RSS, solver_RSS)`, not the sum of their peaks.
   - Per-case summaries accumulate time over all attempted BMC bounds.
   - Maximum generated SMT size is recorded.

7. **Structural metrics and clock reuse**
   - Summaries include NTA bytes, clocks, locations, transitions, and SMT size.
   - The implementation reuses one transit-delay clock per sequential execution run. The paper therefore does not claim a `+m` transit-clock overhead.

## C++ backend (`smtreach4smta`)

No SSTA-specific backend change is required by the Python-side corrections above: the backend consumes a generic NTA plus a reachability formula, while the send/transit/deliver/failure topology and successful target are encoded upstream.

The supplied backend is a **macOS arm64 Mach-O binary** and its emitted SMT-LIB uses `QF_LIRA`. The archive does not contain the C++ sources (`*.cc`, `*.cpp`, headers), so a source-level audit of that stage cannot be performed from the supplied artifact. Publishing the corresponding source and build instructions remains recommended for full artifact reproducibility.

## Validation status

Fresh release checks produced:

- **14/14** Python regression/contract tests passing;
- **20/20** benchmark families passing `validate --strict`;
- **779** generated parameter variants across the 20 families;
- one explicitly reported WMF exclusion and no enabled duplicate override;
- representative paired `legacy`/`intransit` smoke builds passing for `wmf`, `andrew`, `andrew_BAN`, and `andrew_lowe`.

See `CORPUS_VALIDATION.md` for the release-validation record.

## Optional solver cross-check

`tools/crosscheck_smt_solvers.py` can run generated SMT-LIB through Z3, cvc5, and MathSAT and record solver status/wall time in CSV. This is intended as a reviewer-facing robustness check; it does not replace the primary paired Z3 measurements or witness extraction.

## Recommended clean rerun

Use a new experiment name so no old artifacts are reused:

```bash
python pipeline/expctl_ta_qest.py discover --exp mascots_final
python pipeline/expctl_ta_qest.py validate --exp mascots_final --strict
python pipeline/expctl_ta_qest.py gen-variants --exp mascots_final
python pipeline/expctl_ta_qest.py build --exp mascots_final --mode both
python pipeline/expctl_ta_qest.py run --exp mascots_final --mode both --jobs 4
python pipeline/expctl_ta_qest.py summarize --exp mascots_final
```

Record the exact machine, RAM, macOS, Python, Z3, timeout, repetition policy, and repository commit/tag together with the final results. Use only the resulting paired/performance/structural summaries to populate the camera-ready tables.
