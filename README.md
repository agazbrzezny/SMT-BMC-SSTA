# Artifact: Split-Step Channel Models for Timed Security Protocols: Verification Precision and Cost at Scale

**Paper:** *Split-Step Channel Models for Timed Security Protocols: Verification Precision and Cost at Scale*
**Venue:** MASCOTS 2026
**Author:** Agnieszka M. Zbrzezny

---

## Overview

This artifact accompanies the paper and provides a complete, runnable pipeline
for verifying timed security protocols under an explicit message-delivery-delay
model. The pipeline takes an Alice–Bob protocol specification, compiles it to a
network of timed automata (NTA) in either *legacy* (single-step) or *split*
(send/transit/deliver) mode, checks bounded reachability via SMT, and produces a
protocol-level witness narrative that identifies which steps failed at delivery
time and why.

The artifact is sufficient to reproduce the Wide Mouth Frog (WMF) case study
from the paper, including the comparison between the legacy and explicit-delay
encodings reported in Tables 1–4.

---

## Repository layout

```
.
├── wmf.ab                          # Alice–Bob specification for WMF
├── wmf_scenarios.json              # Selected attack scenarios for WMF
│
├── ab_to_protoc.py                 # Stage 1 – Alice–Bob → .protoc
├── protoc_to_nta_real_delay.py     # Stage 2 – .protoc → .nta  (core translator)
├── smtreach4smta                   # Stage 3 – bounded SMC binary
├── gen_ef_formulas.py              # Stage 3 helper – generate .efo target formulas
├── gen_wit_z3.py                   # Stage 4 – solver .out → .wit witness trace
├── wit_explain_full_nta.py         # Stage 5 – .wit + .nta → natural-language explanation
├── run_smtreach_and_witness.py     # One-command driver for stages 2–5
│
├── tools/
│   ├── nta_parser.py               # Parse .nta files including label metadata
│   ├── wit_parser.py               # Parse .wit witness traces
│   ├── efo_parser.py               # Parse .efo target formula files
│   ├── constraint_eval.py          # Evaluate clock constraint atoms on witness states
│   ├── check_witness_semantics.py  # Audit witness files against TA action semantics
│   ├── collect_trace_metrics_ta.py # Compute per-trace statistics for experimental tables
│   └── make_tables_qest_ta.py      # Emit LaTeX table fragments from aggregated CSVs
│
└── experiments/
    └── wmf/                        # Pre-built experiment directory for WMF
```

---

## Requirements

| Dependency | Version tested | Notes |
|---|---|---|
| Python | 3.9 or later | Standard library only for most scripts |
| numpy, pandas | any recent | Required by `make_tables_qest_ta.py` only |
| `smtreach4smta` | bundled binary | Linux x86-64; calls Z3 internally |
| Z3 | 4.12 or later | Must be on `PATH` if `smtreach4smta` invokes it as a subprocess |

Install Python dependencies with:

```bash
pip install numpy pandas
```

---

## Quick start: WMF case study

The following three commands reproduce the core results for the WMF protocol.
Each command runs the full pipeline once in legacy mode and once in split
(in-transit) mode, enabling direct comparison.

### Step 1 — Generate execution instances

```bash
python ab_to_protoc.py wmf.ab wmf_scenarios.json --out wmf.protoc
```

This produces `wmf.protoc` containing one record per selected scenario step.

### Step 2 — Run in legacy mode (baseline)

```bash
python run_smtreach_and_witness.py wmf.protoc \
    --delay-model legacy \
    --out-dir results/legacy \
    --bound 12
```

### Step 3 — Run in split (explicit-delay) mode

```bash
python run_smtreach_and_witness.py wmf.protoc \
    --delay-model intransit \
    --delay-attack-branches \
    --out-dir results/split \
    --bound 14
```

Each invocation produces the following files in the output directory:

| File | Contents |
|---|---|
| `<scenario>.nta` | Generated timed automata network |
| `<scenario>.efo` | Reachability target formula |
| `<scenario>.out` | Raw SMT solver output |
| `<scenario>.wit` | Parsed witness trace |
| `<scenario>.explain.txt` | Protocol-level explanation narrative |

---

## Pipeline stages in detail

### Stage 1 — `ab_to_protoc.py`

Reads the Alice–Bob schema and scenario JSON and emits a `.protoc` file.
Each step record carries: `sid`, `step`, `sender`, `receiver`, `kind`
(`honest`/`intruder`/`replace`), minimum transport delay `D`, freshly
generated value set `G`, delivery-time guard `tc`, and message term `L`.
This corresponds to the tuple $\rho_i$ from Definition 1 of the paper.

### Stage 2 — `protoc_to_nta_real_delay.py`

The core translator. Implements Definition 3 of the paper.

**Location layout** for a run with $m$ steps:

```
pre(ρ_i)     = 2(i-1)      for i = 1..m
transit(ρ_i) = 2(i-1) + 1
post(ρ_i)    = 2i
Fail(ρ_i)    = 2m + i       dedicated per-step failure location
```

Total locations: $3m + 1$.

**Label scheme** per step (three distinct label numbers):

| Phase | Metadata tag | Transition |
|---|---|---|
| Send | `PHASE=send` | `pre → transit`, resets $d_i$ and G-clocks |
| Good delivery | `PHASE=deliver` | `transit → post`, guard $d_i \ge D_i \wedge \hat{tc}_i$ |
| Failed delivery | `PHASE=failDeliver` | `transit → Fail(ρ_i)`, guard $d_i \ge D_i \wedge \neg\hat{tc\text{-atom}}$ |

Having three distinct labels is the implementation guarantee that
Theorem 2 (Completeness) and Definition 5 (Expl) can reconstruct the phase
of every transition from label metadata alone.

**Key flags:**

```
--delay-model legacy|intransit   Select encoding mode (default: intransit)
--delay-attack-branches          Enable failure-delivery edges (default: on)
--no-delay-attack-branches       Disable failure-delivery edges
--knowledge-agents I|all         Scope of knowledge automata
```

### Stage 3 — `smtreach4smta` + `gen_ef_formulas.py`

`gen_ef_formulas.py` reads the `.nta` file and constructs an `.efo` formula
requiring that one or more final or failure locations are reached.
`smtreach4smta` unrolls the network transition relation up to bound $k$ into
a QF\_LRA/QF\_LIA formula and queries the bundled SMT solver.
Output is `sat`/`unsat` together with a model encoded as `define-fun` blocks.

The bound $k$ must accommodate all send, delay, and delivery steps. For a
protocol with $m$ steps, a bound of $k = 2m + d$ is sufficient to witness
runs with at most $d$ intermediate delay unrollings.

### Stage 4 — `gen_wit_z3.py`

Parses the `.out` file and converts the solver model to a `.wit` trace.
Variable naming convention:

| Variable | Meaning |
|---|---|
| `w_0_k_j` | Location of component $j$ at depth $k$ |
| `x_0_k_c` | Value of clock $c$ at depth $k$ |
| `a_0_k_j` | Action label of component $j$ at depth $k$ |
| `t_0_k`   | Non-negative delay $\delta_k$ at depth $k$ |

The `.wit` header records `nrComp`, `nrOfClocks`, `LL`, and `k`; each
subsequent line has the form:

```
d: (delta, (a0,...,aN-1), (w0,...,wN-1), (x0,...,xM-1), globaltime)
```

### Stage 5 — `wit_explain_full_nta.py`

Implements Definitions 4 and 5 of the paper. Reads the `.wit` trace and
the `.nta` network in parallel. For each non-zero action label, looks up
the label metadata (`run`, `sid`, `step`, `phase`, `sender`, `receiver`,
`D`, `tc`) embedded as comment lines in the `.nta` file.

Steps whose terminal label carries `PHASE=failDeliver` contribute their
step index to the critical set $K$. For each such step the tool emits a
sentence of the form:

> Step $i$ of run $r$ (sid $s$, $P \to Q$): delivery failed after
> $\Delta_i$ time units; constraint `c[TA] <= LF` violated
> (`c[TA]` = 13.0, `LF` = 10).

The union of these sentences, together with the projected send/deliver
sequence $\Proj(\pi)$, constitutes the explanation object $\Expl(\pi)$.

---

## Reproducing the experimental tables

After running both modes across all WMF scenarios, collect trace metrics
and generate LaTeX fragments with:

```bash
python tools/collect_trace_metrics_ta.py --exp wmf
python tools/make_tables_qest_ta.py \
    --summary-perf experiments/wmf/results/summary_perf.csv \
    --summary-trace experiments/wmf/results/summary_trace_ta.csv \
    --out-overview-tex table_overview.tex \
    --out-cases-tex table_cases.tex
```

The output `.tex` files can be included directly into the paper source.

To audit witness consistency:

```bash
python tools/check_witness_semantics.py --exp-root experiments/wmf
```

This verifies that every discrete step in every witness has at most one
globally active action label, as required by the NTA synchronisation semantics.

---

## Data formats

### `.protoc`

Plain text, one execution instance block per `// run rN` header. Each step
line has the form:

```
sid=1;step=2;S->B;kind=honest;D=1;G=TS;tc=c-c[TA]<=10,c-c[TS]<=10;L:enc(TS|KAB,KBS)
```

### `.nta`

Plain text. Begins with `network`, declares `clocks N`, then lists
`automaton #K` blocks. Each automaton block contains `location`, `transition`,
and `valuation` sub-blocks. Label metadata is encoded as `# N -> <descriptor>`
comment lines before each automaton, where `<descriptor>` follows the pattern:

```
r1:sid=1,step=2,S->B,kind=honest,D=1,L=enc(TS|KAB,KBS), PHASE=deliver
```

### `.efo`

One EF formula per line pair, terminated by `end`:

```
EF(p42 & p61)
end
```

Predicates `pN` refer to valuation identifiers from the `.nta` file.

### `.wit`

```
nrComp = 8 , nrOfClocks = 5 , LL = 1 , k = 10

m: (delta, (actions), (locations), (clocks), globaltime)

0: (0.0, (0), (0,0,0,0,0,0,0,0), (0.0,0.0,0.0,0.0,0.0), 0.0)
1: (0.0, (3), (1,1,1,1,0,0,0,0), (0.0,0.0,0.0,0.0,0.0), 0.0)
...
```

---

## Correspondence between code and paper

| Paper concept | Implementation |
|---|---|
| $\rho_i$ (Definition 1) | One step record in `.protoc` |
| $\mathsf{pre}(\rho_i)$, $\mathsf{transit}(\rho_i)$, $\mathsf{post}(\rho_i)$ | Locations $2(i{-}1)$, $2(i{-}1){+}1$, $2i$ in `.nta` |
| $\Fail(\rho_i)$ (Definition 3) | Location $2m+i$ in `.nta`; one per step |
| $\Send_i$, $\Deliver_i$, $\mathsf{failDeliver}_i$ | Three distinct label numbers; `PHASE=send/deliver/failDeliver` in metadata |
| $\Proj(\pi)$ (Definition 4) | Reconstructed by `wit_explain_full_nta.py` from label metadata |
| $\Expl(\pi) = (\Proj(\pi), K)$ (Definition 5) | Output of `wit_explain_full_nta.py`; $K$ = steps with `PHASE=failDeliver` |
| $\mathit{Sat}(\hat{tc}_i, j)$ | Clock constraint atoms in `GoodDeliver`/`FailDeliver` SMT blocks |
| $\Phi_{r,\psi,k}$ (Definition 6) | Formula emitted by `smtreach4smta` internally |
| Theorem 2 (Completeness) | Guaranteed by three distinct labels per step |
| Theorem 4 (Explanation soundness) | Guaranteed by per-step `Fail(ρ_i)` locations |

---

## Known limitations

The current prototype uses integer-valued minimum delays $D_i$ specified
manually in the scenario file. Automatic derivation of $D_i$ from a
probabilistic network model is listed as future work in the paper.

The `smtreach4smta` binary is provided for Linux x86-64 only.
Rebuilding from source requires the SMT4TimeSec library; contact the
author for details.

---

## License

The Python source files in this artifact are released under the MIT License.
The `smtreach4smta` binary is distributed as a research prototype for
evaluation purposes only.
