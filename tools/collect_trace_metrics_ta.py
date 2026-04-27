#!/usr/bin/env python3
"""
Collect TA-specific witness metrics for the explicit-delay NTA model.

Walks:
  experiments/<EXP>/runs/ta/<protocol>/<variant>/<attack>/

Outputs:
  - experiments/<EXP>/results/summary_trace_ta.csv
  - experiments/<EXP>/results/summary_trace_ta_agg.csv
"""
from __future__ import annotations

import argparse
import csv
import statistics
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.wit_parser import parse_wit
from tools.nta_parser import parse_nta, _find_taken_transition


@dataclass
class TraceMetricsTA:
    protocol: str
    variant: str
    attack: str
    sat_k: int
    steps_total: int
    total_time: float
    action_steps: int
    wait_steps: int
    stutter_ratio: float
    send_steps: int
    deliver_steps: int
    fail_deliver_steps: int
    knowledge_steps: int
    other_action_steps: int
    steps_with_time: int
    mean_delta_pos: float
    max_delta: float


def _best_wit_file(dirpath: Path) -> Optional[Path]:
    wits = sorted(dirpath.glob('*.wit'))
    if not wits:
        return None
    return sorted(wits, key=lambda p: p.name, reverse=True)[0]


def walk_runs(exp_root: Path) -> Iterable[Tuple[str, str, str, Path]]:
    runs_root = exp_root / 'runs' / 'ta'
    if not runs_root.exists():
        return
    for proto_dir in sorted(runs_root.iterdir()):
        if not proto_dir.is_dir():
            continue
        protocol = proto_dir.name
        for var_dir in sorted(proto_dir.iterdir()):
            if not var_dir.is_dir():
                continue
            variant = var_dir.name
            for att_dir in sorted(var_dir.iterdir()):
                if not att_dir.is_dir():
                    continue
                attack = att_dir.name
                wit = _best_wit_file(att_dir)
                if wit:
                    yield protocol, variant, attack, wit


def compute_metrics(exp_root: Path, protocol: str, variant: str, attack: str, wit_path: Path) -> TraceMetricsTA:
    nta_path = exp_root / 'build' / 'nta' / protocol / f'{variant}.nta'
    w = parse_wit(wit_path)
    net = parse_nta(nta_path)

    action_steps = wait_steps = 0
    send_steps = deliver_steps = fail_deliver_steps = knowledge_steps = other_action_steps = 0
    deltas_pos: List[float] = []

    for k in range(0, len(w.steps) - 1):
        st = w.steps[k]
        nxt = w.steps[k + 1]
        if st.delta > 1e-12:
            deltas_pos.append(st.delta)
        active_here = False
        for j in range(min(len(st.actions), len(st.locations), len(nxt.locations))):
            act = st.actions[j]
            if act == 0 and st.locations[j] == nxt.locations[j]:
                continue
            active_here = True
            comp = net.component(j)
            if not comp:
                continue
            tr = _find_taken_transition(comp, st.locations[j], nxt.locations[j], act)
            meta = net.label_meta.get(act)
            if comp.kind == 'K':
                knowledge_steps += 1
            elif meta and meta.phase == 'send':
                send_steps += 1
            elif meta and meta.phase == 'faildeliver':
                # Dedicated failure location reached: this step index goes into K
                # (the critical set of Definition 5 / Theorem 4 in the paper).
                fail_deliver_steps += 1
            elif meta and meta.phase == 'deliver':
                deliver_steps += 1
            else:
                other_action_steps += 1
        if active_here:
            action_steps += 1
        else:
            wait_steps += 1

    steps_total = max(0, len(w.steps) - 1)
    return TraceMetricsTA(
        protocol=protocol,
        variant=variant,
        attack=attack,
        sat_k=w.k,
        steps_total=steps_total,
        total_time=w.steps[-1].globaltime if w.steps else 0.0,
        action_steps=action_steps,
        wait_steps=wait_steps,
        stutter_ratio=(float(wait_steps) / float(steps_total)) if steps_total else 0.0,
        send_steps=send_steps,
        deliver_steps=deliver_steps,
        fail_deliver_steps=fail_deliver_steps,
        knowledge_steps=knowledge_steps,
        other_action_steps=other_action_steps,
        steps_with_time=len(deltas_pos),
        mean_delta_pos=float(statistics.mean(deltas_pos)) if deltas_pos else 0.0,
        max_delta=float(max(deltas_pos)) if deltas_pos else 0.0,
    )


def write_csv(path: Path, rows: List[TraceMetricsTA]) -> None:
    fields = [f.name for f in TraceMetricsTA.__dataclass_fields__.values()]  # type: ignore
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: getattr(r, k) for k in fields})


def write_agg(path: Path, rows: List[TraceMetricsTA]) -> None:
    key_rows: Dict[str, List[TraceMetricsTA]] = {}
    for r in rows:
        key_rows.setdefault(r.protocol, []).append(r)
    fields = [
        'protocol', 'attacks_total', 'median_steps_total', 'median_total_time', 'median_stutter_ratio',
        'median_send_steps', 'median_deliver_steps', 'median_fail_deliver_steps', 'median_mean_delta_pos', 'median_max_delta'
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for protocol, rs in sorted(key_rows.items()):
            med = lambda xs: float(statistics.median(xs)) if xs else 0.0
            w.writerow({
                'protocol': protocol,
                'attacks_total': len(rs),
                'median_steps_total': med([r.steps_total for r in rs]),
                'median_total_time': med([r.total_time for r in rs]),
                'median_stutter_ratio': med([r.stutter_ratio for r in rs]),
                'median_send_steps': med([r.send_steps for r in rs]),
                'median_deliver_steps': med([r.deliver_steps for r in rs]),
                'median_fail_deliver_steps': med([r.fail_deliver_steps for r in rs]),
                'median_mean_delta_pos': med([r.mean_delta_pos for r in rs]),
                'median_max_delta': med([r.max_delta for r in rs]),
            })


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', required=True)
    ap.add_argument('--repo-root', default=None)
    args = ap.parse_args()

    repo_root = Path(args.repo_root).expanduser().resolve() if args.repo_root else Path(__file__).resolve().parents[1]
    exp_root = repo_root / 'experiments' / args.exp
    if not exp_root.exists():
        raise SystemExit(f'Experiment folder not found: {exp_root}')

    rows: List[TraceMetricsTA] = []
    for protocol, variant, attack, wit in walk_runs(exp_root):
        try:
            rows.append(compute_metrics(exp_root, protocol, variant, attack, wit))
        except Exception as e:
            print(f'[WARN] failed to parse {wit}: {e}')

    out_dir = exp_root / 'results'
    write_csv(out_dir / 'summary_trace_ta.csv', rows)
    write_agg(out_dir / 'summary_trace_ta_agg.csv', rows)
    print(f'Wrote {out_dir / "summary_trace_ta.csv"}')
    print(f'Wrote {out_dir / "summary_trace_ta_agg.csv"}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
