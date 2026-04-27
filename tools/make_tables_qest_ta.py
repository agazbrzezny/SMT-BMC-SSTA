#!/usr/bin/env python3
"""
Create LNCS/QEST-style TA-only tables from summary_perf.csv and optional TA trace metrics.
"""
from __future__ import annotations

import argparse
import re
import sys
import numpy as np
import pandas as pd


def _fmt(val, fmt='.2f', missing='--'):
    """Format a value, returning missing string for NaN."""
    try:
        if pd.isna(val):
            return missing
    except (TypeError, ValueError):
        pass
    return format(float(val), fmt)


def _fmt_int(val, missing='--'):
    try:
        if pd.isna(val):
            return missing
    except (TypeError, ValueError):
        pass
    return str(int(round(float(val))))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--summary-perf', required=True)
    ap.add_argument('--summary-trace', default=None, help='Optional summary_trace_ta.csv')
    ap.add_argument('--out-overview-tex', default='table_qest_ta_overview.tex')
    ap.add_argument('--out-overview-csv', default='overview_qest_ta.csv')
    ap.add_argument('--out-cases-tex', default='table_qest_ta_cases.tex')
    ap.add_argument('--out-cases-csv', default='cases_qest_ta.csv')
    ap.add_argument('--n-cases', type=int, default=8)
    args = ap.parse_args()

    perf = pd.read_csv(args.summary_perf)
    req = ['engine', 'protocol', 'variant', 'attack', 'status', 'k_last', 'time_total_s']
    for col in req:
        if col not in perf.columns:
            print(f"[ERROR] Missing column '{col}' in {args.summary_perf}", file=sys.stderr)
            return 2
    perf['engine'] = perf['engine'].astype(str).str.strip().str.lower()
    perf = perf[perf['engine'] == 'ta'].copy()
    if perf.empty:
        print('[ERROR] No rows for engine=ta found in summary_perf.csv', file=sys.stderr)
        return 3
    perf['is_sat'] = perf['status'].astype(str).str.lower().eq('sat')

    trace = None
    have_trace = False
    if args.summary_trace:
        trace = pd.read_csv(args.summary_trace)
        required_trace = ['protocol', 'variant', 'attack', 'steps_total',
                          'stutter_ratio', 'max_delta', 'fail_deliver_steps']
        if all(c in trace.columns for c in required_trace):
            have_trace = True
        else:
            missing_cols = [c for c in required_trace if c not in trace.columns]
            print(f"[WARN] Trace CSV missing columns {missing_cols}; trace metrics omitted.",
                  file=sys.stderr)

    # --- Overview table ---
    agg = perf.groupby('protocol').agg(
        cases=('status', 'size'),
        sat_pct=('is_sat', lambda s: 100.0 * s.mean()),
        med_time_s=('time_total_s', 'median'),
        p95_time_s=('time_total_s', lambda s: np.percentile(s, 95)),
    ).reset_index()

    if have_trace:
        tr_agg = trace.groupby('protocol').agg(
            med_steps=('steps_total', 'median'),
            med_wait_pct=('stutter_ratio', lambda s: 100.0 * s.median()),
            med_max_delta=('max_delta', 'median'),
            med_fail_deliv=('fail_deliver_steps', 'median'),
        ).reset_index()
        agg = agg.merge(tr_agg, on='protocol', how='left')

        # Detect whether fail_deliver data is meaningful:
        # if all values are 0 or NaN the old NTA format was used (no PHASE=failDeliver).
        fail_meaningful = (
            tr_agg['med_fail_deliv'].fillna(0).sum() > 0
        )
        # MedWait% is structurally always 50% for split-step witnesses (one
        # action step + one delay step per protocol step), so it adds no
        # information.  Drop it from the table.
        show_wait = False
        trace_cols_present = True
    else:
        fail_meaningful = False
        show_wait = False
        trace_cols_present = False

    agg.to_csv(args.out_overview_csv, index=False)

    rows = []
    for _, r in agg.sort_values('protocol').iterrows():
        proto = str(r['protocol']).replace('_', '\\_')
        if trace_cols_present:
            row = (
                f"{proto} & {int(r['cases'])} & {r['sat_pct']:.1f}\\% & "
                f"{_fmt(r['med_time_s'])} & {_fmt(r['p95_time_s'])} & "
                f"{_fmt_int(r.get('med_steps'))} & "
                f"{_fmt(r.get('med_max_delta'))}"
            )
            if fail_meaningful:
                row += f" & {_fmt_int(r.get('med_fail_deliv'))}"
            row += " \\\\"
            rows.append(row)
        else:
            rows.append(
                f"{proto} & {int(r['cases'])} & {r['sat_pct']:.1f}\\% & "
                f"{_fmt(r['med_time_s'])} & {_fmt(r['p95_time_s'])} \\\\"
            )

    if trace_cols_present:
        if fail_meaningful:
            col_spec = "lrrrrrr"
            header = (
                "Protocol & Cases & SAT & Med\\,[s] & P95\\,[s] & "
                "Med\\,$k$ & Med\\,$\\Delta_{\\max}$ & MedFail \\\\"
            )
            caption = (
                "Overview of the explicit-delay NTA model across all protocols: "
                "number of scenarios, SAT rate, median and 95th-percentile runtime, "
                "median witness depth, median maximum transit delay, "
                "and median number of delay-failure steps per witness."
            )
        else:
            col_spec = "lrrrrr"
            header = (
                "Protocol & Cases & SAT & Med\\,[s] & P95\\,[s] & "
                "Med\\,$k$ & Med\\,$\\Delta_{\\max}$ \\\\"
            )
            caption = (
                "Overview of the explicit-delay NTA model across all protocols: "
                "number of scenarios, SAT rate, median and 95th-percentile runtime, "
                "median witness depth, and median maximum transit delay. "
                "Delay-failure step counts require rerunning with the "
                "updated \\texttt{protoc\\_to\\_nta\\_real\\_delay.py} "
                "(three-label scheme)."
            )
    else:
        col_spec = "lrrrr"
        header = "Protocol & Cases & SAT & Med\\,[s] & P95\\,[s] \\\\"
        caption = (
            "Overview of the explicit-delay NTA model across all protocols: "
            "number of scenarios, SAT rate, and median and 95th-percentile runtime."
        )

    latex_over = (
        "\\begin{table}[t]\n"
        "\\scriptsize\n"
        "\\centering\n"
        f"\\caption{{{caption}}}\n"
        "\\label{tab:qest_ta_overview}\n"
        f"\\begin{{tabular}}{{{col_spec}}}\n"
        "\\toprule\n"
        f"{header}\n"
        "\\midrule\n"
        + "\n".join(rows) + "\n"
        "\\bottomrule\n"
        "\\end{tabular}\n"
        "\\end{table}\n"
    )
    with open(args.out_overview_tex, 'w', encoding='utf-8') as f:
        f.write(latex_over)

    # --- Cases table ---
    cases = perf.copy()
    if have_trace:
        cases = cases.merge(
            trace[['protocol', 'variant', 'attack',
                   'steps_total', 'max_delta', 'fail_deliver_steps']],
            on=['protocol', 'variant', 'attack'], how='left'
        )
    else:
        cases['steps_total'] = np.nan
        cases['max_delta'] = np.nan
        cases['fail_deliver_steps'] = np.nan

    cases['rank_time'] = cases['time_total_s'].rank(method='first', ascending=False)
    cases['interesting'] = (cases['fail_deliver_steps'].fillna(0) > 0).astype(int)

    # -----------------------------------------------------------------------
    # Selection strategy: diverse protocols, at most 1 row per protocol,
    # WMF always present, prefer SAT > UNSAT, delay-critical > symbolic.
    # -----------------------------------------------------------------------
    def _best_row_for_protocol(df):
        """Pick the single most representative row for a protocol."""
        # 1. SAT + delay-critical (fail_deliver > 0)
        crit = df[df['is_sat'] & (df['fail_deliver_steps'].fillna(0) > 0)]
        if not crit.empty:
            return crit.sort_values('time_total_s', ascending=False).iloc[[0]]
        # 2. SAT (any)
        sat = df[df['is_sat']]
        if not sat.empty:
            return sat.sort_values('time_total_s', ascending=False).iloc[[0]]
        # 3. UNSAT (as control)
        return df.sort_values('time_total_s', ascending=False).iloc[[0]]

    # Build one-row-per-protocol pool
    per_proto = pd.concat(
        [_best_row_for_protocol(grp) for _, grp in cases.groupby('protocol')],
        ignore_index=True
    )

    # Always include WMF if present
    wmf_rows = per_proto[per_proto['protocol'] == 'wmf']
    other_rows = per_proto[per_proto['protocol'] != 'wmf']

    # Sort others: SAT+delay-critical first, then SAT, then by time desc
    other_rows = other_rows.copy()
    other_rows['_sort_key'] = (
        other_rows['is_sat'].astype(int) * 2
        + (other_rows['fail_deliver_steps'].fillna(0) > 0).astype(int)
    )
    other_rows = other_rows.sort_values(
        ['_sort_key', 'time_total_s'], ascending=[False, False]
    )

    n_other = args.n_cases - len(wmf_rows)
    chosen = pd.concat(
        [wmf_rows, other_rows.head(max(0, n_other))],
        ignore_index=True
    ).head(args.n_cases)
    chosen.to_csv(args.out_cases_csv, index=False)

    case_rows = []
    for _, r in chosen.iterrows():
        proto_raw = str(r['protocol'])

        # Variant: truncate at 16 chars
        var_raw = str(r['variant'])
        if len(var_raw) > 16:
            var_raw = var_raw[:14] + '..'

        # Attack: strip trailing _pNNN and _sidN suffixes, truncate at 30 chars
        att_raw = str(r['attack'])
        att_raw = re.sub(r'_p\d+$', '', att_raw)
        att_raw = re.sub(r'_sid\d+$', '', att_raw)
        if len(att_raw) > 30:
            att_raw = att_raw[:28] + '..'
        att = att_raw.replace('_', '\\_')

        st = str(r['status']).upper()
        fail_val = float(r.get('fail_deliver_steps', 0) or 0)

        base = (
            f"\\texttt{{{proto_raw.replace('_', '-')}}} & "
            f"\\texttt{{{var_raw}}} & "
            f"\\texttt{{{att}}} & "
            f"{st} & "
            f"{int(r['k_last'])} & "
            f"{_fmt(r['time_total_s'])} & "
            f"{_fmt_int(r.get('steps_total'))} & "
            f"{_fmt(r.get('max_delta'))}"
        )
        if fail_meaningful:
            base += f" & {'$\\bullet$' if fail_val > 0 else '--'}"
        case_rows.append(base + " \\\\")

    if fail_meaningful:
        tab_spec  = "lllp{0.8cm}rrrrr"
        tab_head  = ("Protocol & Variant & Attack & SAT? & $k$ & "
                     "Time\\,[s] & Steps & $\\Delta_{\\max}$ & $\\bullet$ \\\\")
        tab_cap   = (
            "Selected case studies (one per protocol). "
            "SAT~= attack found; UNSAT~= absence confirmed within bound~$k$. "
            "$\\bullet$~= witness reaches $\\Fail(\\rho_i)$ "
            "(delay-critical failure)."
        )
    else:
        tab_spec  = "lllp{0.8cm}rrrr"
        tab_head  = ("Protocol & Variant & Attack & SAT? & $k$ & "
                     "Time\\,[s] & Steps & $\\Delta_{\\max}$ \\\\")
        tab_cap   = (
            "Selected case studies (one per protocol). "
            "SAT~= attack found; UNSAT~= absence confirmed within bound~$k$. "
            "Delay-failure column omitted: rerun experiments with the "
            "updated \\texttt{protoc\\_to\\_nta} (three-label scheme) "
            "to populate it."
        )

    latex_cases = (
        "\\begin{table}[t]\n"
        "\\scriptsize\n"
        "\\centering\n"
        f"\\caption{{{tab_cap}}}\n"
        "\\label{tab:qest_ta_cases}\n"
        f"\\begin{{tabular}}{{{tab_spec}}}\n"
        "\\toprule\n"
        f"{tab_head}\n"
        "\\midrule\n"
        + "\n".join(case_rows) + "\n"
        "\\bottomrule\n"
        "\\end{tabular}\n"
        "\\end{table}\n"
    )
    with open(args.out_cases_tex, 'w', encoding='utf-8') as f:
        f.write(latex_cases)

    print(f"[OK] wrote: {args.out_overview_tex}, {args.out_overview_csv}, "
          f"{args.out_cases_tex}, {args.out_cases_csv}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())


import argparse
import sys
import numpy as np
import pandas as pd


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--summary-perf', required=True)
    ap.add_argument('--summary-trace', default=None, help='Optional summary_trace_ta.csv')
    ap.add_argument('--out-overview-tex', default='table_qest_ta_overview.tex')
    ap.add_argument('--out-overview-csv', default='overview_qest_ta.csv')
    ap.add_argument('--out-cases-tex', default='table_qest_ta_cases.tex')
    ap.add_argument('--out-cases-csv', default='cases_qest_ta.csv')
    ap.add_argument('--n-cases', type=int, default=6)
    args = ap.parse_args()

    perf = pd.read_csv(args.summary_perf)
    req = ['engine','protocol','variant','attack','status','k_last','time_total_s']
    for col in req:
        if col not in perf.columns:
            print(f"[ERROR] Missing column '{col}' in {args.summary_perf}", file=sys.stderr)
            return 2
    perf['engine'] = perf['engine'].astype(str).str.strip().str.lower()
    perf = perf[perf['engine'] == 'ta'].copy()
    if perf.empty:
        print('[ERROR] No rows for engine=ta found in summary_perf.csv', file=sys.stderr)
        return 3
    perf['is_sat'] = perf['status'].astype(str).str.lower().eq('sat')

    trace = None
    if args.summary_trace:
        trace = pd.read_csv(args.summary_trace)
        for col in ['protocol','variant','attack','steps_total','stutter_ratio','max_delta','fail_deliver_steps']:
            if col not in trace.columns:
                print(f"[ERROR] Missing column '{col}' in {args.summary_trace}", file=sys.stderr)
                return 4

    agg = perf.groupby('protocol').agg(
        cases=('status', 'size'),
        sat_pct=('is_sat', lambda s: 100.0 * s.mean()),
        med_time_s=('time_total_s', 'median'),
        p95_time_s=('time_total_s', lambda s: np.percentile(s, 95)),
    ).reset_index()

    if trace is not None:
        tr_agg = trace.groupby('protocol').agg(
            med_steps=('steps_total', 'median'),
            med_wait_pct=('stutter_ratio', lambda s: 100.0 * s.median()),
            med_max_delta=('max_delta', 'median'),
            med_fail_deliv=('fail_deliver_steps', 'median'),
        ).reset_index()
        agg = agg.merge(tr_agg, on='protocol', how='left')
    else:
        agg['med_steps'] = np.nan
        agg['med_wait_pct'] = np.nan
        agg['med_max_delta'] = np.nan
        agg['med_fail_deliv'] = np.nan

    agg.to_csv(args.out_overview_csv, index=False)
    rows = []
    for _, r in agg.sort_values('protocol').iterrows():
        proto = str(r['protocol']).replace('_', '\\_')
        rows.append(
            f"{proto} & {int(r['cases'])} & {r['sat_pct']:.1f} & {r['med_time_s']:.2f} & {r['p95_time_s']:.2f} & {r['med_steps']:.1f} & {r['med_wait_pct']:.1f} & {r['med_max_delta']:.2f} \\\\" 
        )
    latex_over = (
        """\\begin{table}
\\scriptsize
\\centering
\\caption{TA-only overview for the explicit-delay NTA model: number of cases, SAT rate, median/P95 runtime, median witness length, median wait-step ratio, and median maximum positive delay.}
\\label{tab:qest_ta_overview}
\\begin{tabular}{lrrrrrrr}
\\toprule
Protocol & Cases & SAT\\% & Med[s] & P95[s] & MedSteps & MedWait\\% & MedMaxDelay \\
\\midrule
""" + "\n".join(rows) + """\\bottomrule
\\end{tabular}
\\end{table}
"""
    )
    with open(args.out_overview_tex, 'w', encoding='utf-8') as f:
        f.write(latex_over)

    cases = perf.copy()
    if trace is not None:
        cases = cases.merge(trace[['protocol','variant','attack','steps_total','max_delta','fail_deliver_steps']], on=['protocol','variant','attack'], how='left')
    else:
        cases['steps_total'] = np.nan
        cases['max_delta'] = np.nan
        cases['fail_deliver_steps'] = np.nan
    cases['rank_time'] = cases['time_total_s'].rank(method='first', ascending=False)
    cases['rank_steps'] = cases['steps_total'].rank(method='first', ascending=False)
    cases['rank_delay'] = cases['max_delta'].rank(method='first', ascending=False)
    cases['interesting'] = (cases['fail_deliver_steps'].fillna(0) > 0).astype(int)
    chosen = pd.concat([
        cases.sort_values('interesting', ascending=False).head(args.n_cases),
        cases.sort_values('time_total_s', ascending=False).head(args.n_cases),
        cases.sort_values('steps_total', ascending=False).head(args.n_cases),
        cases.sort_values('max_delta', ascending=False).head(args.n_cases),
    ], ignore_index=True).drop_duplicates(subset=['protocol','variant','attack']).head(args.n_cases)
    chosen.to_csv(args.out_cases_csv, index=False)

    case_rows = []
    for _, r in chosen.iterrows():
        proto = str(r['protocol']).replace('_', '\\_')
        var = str(r['variant']).replace('_', '\\_')
        att = str(r['attack']).replace('_', '\\_')
        st = str(r['status']).upper()
        case_rows.append(
            f"{proto} & \\texttt{{{var}}} & \\texttt{{{att}}} & {st} & {int(r['k_last'])} & {float(r['time_total_s']):.2f} & {float(r['steps_total']):.0f} & {float(r['max_delta']):.2f} \\\\" 
        )
    latex_cases = (
        """\\begin{table}
\\scriptsize
\\centering
\\caption{Selected TA case studies. Each row reports status, last explored bound $k$, runtime, witness length, and maximum positive delay.}
\\label{tab:qest_ta_cases}
\\begin{tabular}{lllp{4.6cm}rrrr}
\\toprule
Protocol & Variant & Attack & Status & $k_{\\mathrm{last}}$ & Time[s] & Steps & MaxDelay \\
\\midrule
""" + "\n".join(case_rows) + """\\bottomrule
\\end{tabular}
\\end{table}
"""
    )
    with open(args.out_cases_tex, 'w', encoding='utf-8') as f:
        f.write(latex_cases)

    print(f"[OK] wrote: {args.out_overview_tex}, {args.out_overview_csv}, {args.out_cases_tex}, {args.out_cases_csv}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())