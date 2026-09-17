# Corpus and harness validation for the MASCOTS rerun

This report records checks performed on the corrected artifact before the final empirical rerun. It is **not** a substitute for the final paired experiment.

## Release checks

- Python regression/contract tests: **14/14 PASS**.
- Fresh benchmark discovery: **20 protocol families detected**.
- `validate --strict`: **PASS for all 20 protocol families** (exit code 0).
- Generated parameter variants after strict validation: **779 variants across 20 families**.
- Smoke builds of both `legacy` and `intransit` models/formulas: **PASS** for one representative variant of `andrew`, `andrew_BAN`, `andrew_lowe`, and `wmf`.
- Solver status handling keeps `sat`, `unsat`, `unknown`, and tool errors distinct.
- Timing records wall and CPU time separately; case peak RSS is `max(encoder_RSS, solver_RSS)` because the processes execute sequentially.

## Andrew-family decision

The benchmark specifications for `andrew`, `andrew_BAN`, and `andrew_lowe` contain an explicit staleness/lifetime scenario for `NbP`. The corrected experiment configuration therefore treats `NbP` as a timed value for those three protocol families. This preserves `stale(NbP#1)` instead of silently removing it in Mirek-mode sanitisation.

Fresh strict validation reports zero `nonce_stale`, `nonce_clock`, `unknown_stale`, and `duplicate_override` issues for all three Andrew variants.

## WMF decision

The source corpus contains one ambiguous WMF scenario, `mismatch_S_to_I_then_reply`, with two overrides for the same `(sid=1, step=2)`. Choosing either override silently would change the model. The scenario is therefore retained for provenance but marked disabled with an explicit exclusion reason.

Fresh strict validation reports:

- `duplicate_override = 0` among enabled runs;
- `excluded_run = 1` for WMF;
- no timed/untimed-variable violations.

A regression test also re-enables a synthetic duplicate-override case and verifies that the generator rejects it rather than using last-write-wins semantics.

## Commands used

```bash
python -m unittest discover -s tests -v
python pipeline/expctl_ta_qest.py discover --exp _audit_release
python pipeline/expctl_ta_qest.py validate --exp _audit_release --strict
python pipeline/expctl_ta_qest.py gen-variants --exp _audit_release
```

Representative paired build checks were then run with `--mode both` for the three Andrew variants and WMF.

## What remains empirical

Before freezing the paper's numerical results:

1. run a **new** paired experiment directory with `legacy` and `intransit` modes;
2. record the exact machine, RAM, macOS, Python, Z3, timeout, and repetition policy;
3. populate verdict, wall-time, RSS, structural-size, SMT-size, and bound tables from the corrected CSV outputs;
4. optionally cross-check generated SMT-LIB with cvc5 and MathSAT using `tools/crosscheck_smt_solvers.py`;
5. record an immutable repository commit/tag corresponding to the camera-ready artifact.

The bundled `smtreach4smta` is a macOS arm64 binary. Its C++ sources are not present in this archive, so these checks do not constitute a source-level audit of that backend.
