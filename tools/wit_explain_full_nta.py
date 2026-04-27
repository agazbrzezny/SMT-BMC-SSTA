#!/usr/bin/env python3
from __future__ import annotations

"""
Generate explanation artifacts for NTA witnesses produced by the TA backend.

Outputs:
  - timeline.csv + timeline.json
  - local_views/component_<idx>.csv + .json
  - role_views/<role>.csv + .json
  - violation_core.json
  - delay_core.json
  - narrative.txt
  - slice/witness_slice.wit + slice_indices.json
"""

import argparse
import csv
import json
import re
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.wit_parser import parse_wit, Witness
from tools.nta_parser import parse_nta, Network, Component, Transition, _find_taken_transition
from tools.efo_parser import parse_efo, EFFormula, Lit
from tools.constraint_eval import eval_atom, is_tight


def _mkdir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _write_csv(path: Path, header: List[str], rows: List[List[Any]]) -> None:
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            w.writerow(r)


def _clock_map(w: Witness, state_idx: int) -> Dict[str, float]:
    st = w.steps[state_idx]
    return {f'x{i}': st.clocks[i] for i in range(len(st.clocks))}


def _split_conds(line: str) -> List[str]:
    s = line.strip()
    if '&&' in s:
        return [x.strip() for x in s.split('&&') if x.strip()]
    if ' and ' in s.lower():
        parts = re.split(r'\band\b', s, flags=re.IGNORECASE)
        return [x.strip() for x in parts if x.strip()]
    if '&' in s:
        return [x.strip() for x in s.split('&') if x.strip()]
    return [s]


def _active_components(w: Witness, k: int) -> List[int]:
    a = w.steps[k].actions
    loc0 = w.steps[k].locations
    loc1 = w.steps[k + 1].locations
    active = []
    for j in range(min(len(loc0), len(loc1), len(a))):
        if loc0[j] != loc1[j] or a[j] != 0:
            active.append(j)
    return active


def _event_kind(comp: Component, tr: Optional[Transition], act: int, net: Network) -> str:
    """Classify a transition by its protocol-level phase.

    Uses label metadata (PHASE=send/deliver/failDeliver) as the primary
    source, which is guaranteed to be correct after the protoc_to_nta
    three-label fix.  The old topology-based fallback is kept only for
    legacy .nta files that pre-date the fix.
    """
    meta = net.label_meta.get(act)
    if meta and meta.phase:
        phase = meta.phase.lower()
        if phase == 'faildeliver':
            return 'fail-deliver'
        return phase          # 'send' | 'deliver'
    if comp.kind == 'K':
        return 'knowledge'
    # Legacy fallback: infer fail-deliver from topology
    if comp.kind == 'exec' and tr is not None and comp.max_loc is not None and tr.dst == comp.max_loc:
        return 'fail-deliver'
    return 'transition'


def _explanation_highlight(entry: Dict[str, Any]) -> str:
    """Produce a one-sentence explanation highlight for a timeline step.

    Mirrors the 'explanation highlight' column of Table~5 in the paper.
    """
    parts = []
    for t in entry.get('taken', []):
        meta = t.get('label_meta') or {}
        if not meta or not meta.get('run_id'):
            # knowledge automaton or unlabelled transition
            kind = t.get('component_kind', '')
            if kind == 'K':
                comp_label = t.get('component_label', '')
                parts.append(f"Knowledge automaton {comp_label} advances to state~1.")
            continue
        kind = t.get('event_kind', '')
        run_id = meta.get('run_id', '')
        sid = meta.get('sid', '')
        step = meta.get('step', '')
        sender = meta.get('sender', '')
        receiver = meta.get('receiver', '')
        msg = meta.get('message', '')
        D = meta.get('D')
        delta = entry.get('delta', 0.0)
        t_after = entry.get('time_after', 0.0)
        conds = t.get('conds', [])
        violated = [c['expr'] for c in conds if c.get('ok') is False]
        tight = [c['expr'] for c in conds if c.get('tight')]

        if kind == 'send':
            s = (f"Run~{run_id} (sid~{sid}): {sender} sends step~{step} "
                 f"to~{receiver}, resetting delay clock.")
            if msg:
                s += f" Message: $\\langle {msg}\\rangle$."
            parts.append(s)
        elif kind == 'deliver':
            s = (f"Step~{step} of run~{run_id} delivered to~{receiver} "
                 f"after $\\Delta={delta:.3g}\\ge D={D}$.")
            if tight:
                s += f" Guard tight: ${tight[0]}$."
            parts.append(s)
        elif kind == 'fail-deliver':
            s = (f"\\textbf{{Delay failure:}} step~{step} of run~{run_id} "
                 f"reaches $\\Fail(\\rho_{{{step}}})$ at $t={t_after:.3g}$ "
                 f"after $\\Delta={delta:.3g}$.")
            if violated:
                s += f" Violated: ${violated[0]}$."
            parts.append(s)
        else:
            parts.append(f"Run~{run_id} step~{step}: {sender}$\\to${receiver} ({kind}).")

    return ' '.join(parts) if parts else '---'


def _timeline_rows(w: Witness, net: Network, eps_tight: float) -> Tuple[List[List[Any]], List[Dict[str, Any]]]:
    rows_csv: List[List[Any]] = []
    rows_json: List[Dict[str, Any]] = []

    for k in range(0, len(w.steps) - 1):
        st = w.steps[k]
        nxt = w.steps[k + 1]
        active = _active_components(w, k)
        time_after = st.globaltime
        time_before = st.globaltime - st.delta

        entry: Dict[str, Any] = {
            'step': k,
            'delta': st.delta,
            'time_before': time_before,
            'time_after': time_after,
            'actions': st.actions,
            'active_components': active,
            'locs_before': st.locations,
            'locs_after': nxt.locations,
            'clocks_before': st.clocks,
            'clocks_after': nxt.clocks,
            'taken': [],
        }
        taken_summ: List[str] = []

        for j in active:
            comp = net.component(j)
            if not comp:
                continue
            src = st.locations[j] if j < len(st.locations) else None
            dst = nxt.locations[j] if j < len(nxt.locations) else None
            act = st.actions[j] if j < len(st.actions) else 0
            tr = _find_taken_transition(comp, int(src), int(dst), int(act)) if src is not None and dst is not None else None
            clocks = _clock_map(w, k)

            cond_eval = []
            if tr:
                for c in tr.conds:
                    for atom in _split_conds(c):
                        ok, reason = eval_atom(atom, clocks)
                        tight = is_tight(atom, clocks, eps=eps_tight)
                        cond_eval.append({'expr': atom, 'ok': ok, 'tight': tight, 'reason': reason})

            meta = net.label_meta.get(act)
            info = {
                'component_index': j,
                'component_num': comp.num,
                'component_label': comp.label(),
                'component_kind': comp.kind,
                'src': src,
                'dst': dst,
                'act': act,
                'resets': [] if tr is None else list(tr.resets),
                'conds': cond_eval,
                'event_kind': _event_kind(comp, tr, act, net),
                'label_meta': None if meta is None else {
                    'run_id': meta.run_id,
                    'sid': meta.sid,
                    'step': meta.step,
                    'sender': meta.sender,
                    'receiver': meta.receiver,
                    'kind': meta.kind,
                    'D': meta.D,
                    'message': meta.message,
                    'phase': meta.phase,
                    'extra': meta.extra,
                    'raw': meta.raw,
                },
            }
            entry['taken'].append(info)

            if meta and meta.run_id:
                short = f"{meta.run_id}/sid={meta.sid}/step={meta.step}/{info['event_kind']} {meta.sender}->{meta.receiver}"
                if meta.message:
                    short += f" msg={meta.message}"
                if meta.D is not None:
                    short += f" D={meta.D}"
                if st.delta > 0:
                    short += f" delta={st.delta}"
            else:
                short = f"{comp.label()}: {src}->{dst} act={act}"
            if tr and tr.resets:
                short += f" reset={','.join(tr.resets)}"
            tight_atoms = [x['expr'] for x in cond_eval if x.get('tight')]
            false_atoms = [x['expr'] for x in cond_eval if x.get('ok') is False]
            if tight_atoms:
                short += f" tight={';'.join(tight_atoms)}"
            if false_atoms:
                short += f" violated={';'.join(false_atoms)}"
            taken_summ.append(short)

        entry['taken_summary'] = taken_summ
        rows_json.append(entry)
        rows_csv.append([
            k,
            st.delta,
            time_before,
            time_after,
            ' '.join(map(str, active)),
            ' '.join(map(str, st.actions)),
            ' '.join(map(str, st.locations)),
            ' '.join(map(str, nxt.locations)),
            ' | '.join(taken_summ),
        ])

    return rows_csv, rows_json


def _local_views(w: Witness, net: Network, out_dir: Path, eps_tight: float, only: Optional[List[int]]) -> None:
    lv_dir = out_dir / 'local_views'
    _mkdir(lv_dir)
    for j, comp in enumerate(net.components):
        if only is not None and j not in only:
            continue
        used = set()
        for t in comp.transitions:
            for c in t.conds:
                for v in re.findall(r'\bx(\d+)\b', c):
                    used.add(int(v))
        used_list = sorted(used)
        rows = []
        js = []
        for k in range(0, len(w.steps) - 1):
            st = w.steps[k]
            nxt = w.steps[k + 1]
            src = st.locations[j] if j < len(st.locations) else None
            dst = nxt.locations[j] if j < len(nxt.locations) else None
            act = st.actions[j] if j < len(st.actions) else 0
            tr = _find_taken_transition(comp, int(src), int(dst), int(act)) if src is not None and dst is not None else None
            clocks = _clock_map(w, k)
            conds = []
            if tr:
                for c in tr.conds:
                    for atom in _split_conds(c):
                        ok, reason = eval_atom(atom, clocks)
                        tight = is_tight(atom, clocks, eps=eps_tight)
                        conds.append({'expr': atom, 'ok': ok, 'tight': tight, 'reason': reason})
            used_vals = {f'x{i}': st.clocks[i] for i in used_list if i < len(st.clocks)}
            meta = net.label_meta.get(act)
            js.append({
                'step': k,
                'delta': st.delta,
                'time_before': st.globaltime - st.delta,
                'time_after': st.globaltime,
                'src': src,
                'dst': dst,
                'act': act,
                'resets': [] if tr is None else list(tr.resets),
                'used_clocks': used_vals,
                'conds': conds,
                'event_kind': _event_kind(comp, tr, act, net),
                'label_meta': None if meta is None else meta.__dict__,
            })
            rows.append([
                k,
                st.delta,
                st.globaltime - st.delta,
                st.globaltime,
                src,
                dst,
                act,
                ' '.join([] if tr is None else tr.resets),
                ' '.join(f'x{i}={st.clocks[i]:.6g}' for i in used_list if i < len(st.clocks)),
                ' ; '.join(f"{c['expr']}={c['ok']}" + ('(tight)' if c.get('tight') else '') for c in conds) if conds else '',
            ])
        _write_csv(lv_dir / f'component_{j}.csv', ['step','delta','time_before','time_after','src','dst','act','resets','used_clocks','conds_eval'], rows)
        (lv_dir / f'component_{j}.json').write_text(json.dumps({
            'component_index': j,
            'component_num': comp.num,
            'label': comp.label(),
            'kind': comp.kind,
            'run_id': comp.run_id,
            'agent': comp.agent,
            'term': comp.term,
            'steps': js,
        }, indent=2), encoding='utf-8')


def _role_views(timeline: List[Dict[str, Any]], out_dir: Path) -> None:
    role_dir = out_dir / 'role_views'
    _mkdir(role_dir)
    rows_by_role: Dict[str, List[List[Any]]] = {}
    js_by_role: Dict[str, List[Dict[str, Any]]] = {}

    def add(role: str, record: Dict[str, Any]) -> None:
        rows_by_role.setdefault(role, []).append([
            record['step'],
            record['time_after'],
            record.get('run_id'),
            record.get('sid'),
            record.get('protocol_step'),
            record.get('phase'),
            record.get('sender'),
            record.get('receiver'),
            record.get('message'),
            record.get('delta'),
        ])
        js_by_role.setdefault(role, []).append(record)

    for entry in timeline:
        for t in entry.get('taken', []):
            meta = t.get('label_meta') or {}
            if not meta or not meta.get('run_id'):
                continue
            phase = t.get('event_kind')
            rec = {
                'step': entry['step'],
                'time_before': entry['time_before'],
                'time_after': entry['time_after'],
                'delta': entry['delta'],
                'run_id': meta.get('run_id'),
                'sid': meta.get('sid'),
                'protocol_step': meta.get('step'),
                'phase': phase,
                'sender': meta.get('sender'),
                'receiver': meta.get('receiver'),
                'message': meta.get('message'),
                'kind': meta.get('kind'),
                'component_index': t.get('component_index'),
            }
            sender = meta.get('sender')
            receiver = meta.get('receiver')
            if sender:
                add(sender, rec)
            if receiver and receiver != sender:
                add(receiver, rec)
            if meta.get('kind') == 'intruder' or sender == 'I' or receiver == 'I':
                add('I', rec)

    for role, rows in sorted(rows_by_role.items()):
        safe = re.sub(r'[^A-Za-z0-9_.-]+', '_', role).strip('_') or 'role'
        _write_csv(role_dir / f'{safe}.csv', ['step','time_after','run_id','sid','protocol_step','phase','sender','receiver','message','delta'], rows)
        (role_dir / f'{safe}.json').write_text(json.dumps({'role': role, 'events': js_by_role[role]}, indent=2), encoding='utf-8')


def _state_predicates(net: Network, auto_locs: List[int]) -> Dict[int, bool]:
    holds: Dict[int, bool] = {}
    for idx, loc in enumerate(auto_locs):
        comp = net.component(idx)
        if not comp:
            continue
        val = comp.loc_to_val.get(int(loc))
        if val is not None:
            holds[val] = True
    return holds


def _eval_disjunct(disj: List[Lit], holds: Dict[int, bool]) -> bool:
    for lit in disj:
        h = holds.get(lit.pid, False)
        if lit.neg:
            if h:
                return False
        else:
            if not h:
                return False
    return True


def _explain_literal(net: Network, lit: Lit, state_locs: List[int]) -> Dict[str, Any]:
    origin = net.val_to_origin().get(lit.pid)
    if not origin:
        return {'pid': lit.pid, 'neg': lit.neg, 'origin': None, 'explanation': 'unknown predicate id'}
    comp_idx, comp_num, loc_id = origin
    comp = net.component(comp_idx)
    cur_loc = state_locs[comp_idx] if comp_idx < len(state_locs) else None
    holds = (cur_loc == loc_id)
    meta = {'component_index': comp_idx, 'component_num': comp_num, 'loc': loc_id, 'label': comp.label() if comp else f'component {comp_idx}'}
    return {
        'pid': lit.pid,
        'neg': lit.neg,
        'origin': meta,
        'holds_in_state': holds,
        'state_loc': cur_loc,
        'comment': (comp.comment_block.strip() if comp and comp.comment_block else ''),
    }


def _violation_core(w: Witness, net: Network, ef: EFFormula, out_dir: Path) -> Dict[str, Any]:
    earliest = None
    which = None
    for sidx in range(0, len(w.steps)):
        holds = _state_predicates(net, w.steps[sidx].locations)
        for didx, disj in enumerate(ef.disjuncts):
            if _eval_disjunct(disj, holds):
                earliest = sidx
                which = didx
                break
        if earliest is not None:
            break

    payload: Dict[str, Any] = {
        'earliest_state': earliest,
        'earliest_time': None if earliest is None else w.steps[earliest].globaltime,
        'disjunct_index': which,
        'disjuncts': [],
        'note': 'Violation core = literals of the EF disjunct satisfied at the earliest state.',
    }
    for disj in ef.disjuncts:
        payload['disjuncts'].append([{'pid': lit.pid, 'neg': lit.neg} for lit in disj])
    if earliest is not None and which is not None:
        disj = ef.disjuncts[which]
        payload['core_literals_explained'] = [_explain_literal(net, lit, w.steps[earliest].locations) for lit in disj]
    (out_dir / 'violation_core.json').write_text(json.dumps(payload, indent=2), encoding='utf-8')
    return payload


def _delay_core(timeline: List[Dict[str, Any]], core: Dict[str, Any], out_dir: Path) -> Dict[str, Any]:
    earliest_state = core.get('earliest_state')
    if earliest_state is None:
        payload = {'earliest_state': None, 'decisive_event': None}
        (out_dir / 'delay_core.json').write_text(json.dumps(payload, indent=2), encoding='utf-8')
        return payload

    candidate = None
    for entry in timeline:
        if entry['step'] > earliest_state:
            break
        for t in entry.get('taken', []):
            if t.get('event_kind') not in {'deliver', 'fail-deliver'}:
                continue
            conds = t.get('conds', [])
            violated = [c for c in conds if c.get('ok') is False]
            tight = [c for c in conds if c.get('tight')]
            if violated or tight or t.get('event_kind') == 'fail-deliver':
                candidate = {
                    'witness_step': entry['step'],
                    'time_before': entry['time_before'],
                    'time_after': entry['time_after'],
                    'delta': entry['delta'],
                    'component_index': t.get('component_index'),
                    'component_num': t.get('component_num'),
                    'event_kind': t.get('event_kind'),
                    'label_meta': t.get('label_meta'),
                    'violated_constraints': violated,
                    'tight_constraints': tight,
                    'all_constraints': conds,
                }
    payload = {
        'earliest_state': earliest_state,
        'earliest_time': core.get('earliest_time'),
        'decisive_event': candidate,
        'note': 'Heuristic delay core: latest delivery/fail-delivery step before the earliest satisfying state that has tight or violated timing guards.',
    }
    (out_dir / 'delay_core.json').write_text(json.dumps(payload, indent=2), encoding='utf-8')
    return payload


def _write_slice(w: Witness, net: Network, ef: EFFormula, out_dir: Path, core: Dict[str, Any]) -> None:
    earliest = core.get('earliest_state')
    which = core.get('disjunct_index')
    if earliest is None or which is None:
        return
    core_lits = ef.disjuncts[which]
    core_components = set()
    val_to_origin = net.val_to_origin()
    for lit in core_lits:
        org = val_to_origin.get(lit.pid)
        if org:
            core_components.add(org[0])
    keep = [0]
    prev_sat = None
    for sidx in range(0, earliest + 1):
        holds = _state_predicates(net, w.steps[sidx].locations)
        sat = _eval_disjunct(core_lits, holds)
        if prev_sat is None:
            prev_sat = sat
        changed = False
        if sidx > 0:
            if sat != prev_sat:
                changed = True
            else:
                for a in core_components:
                    if a < len(w.steps[sidx - 1].locations) and a < len(w.steps[sidx].locations):
                        if w.steps[sidx - 1].locations[a] != w.steps[sidx].locations[a]:
                            changed = True
                            break
        if changed:
            keep.append(sidx)
        prev_sat = sat
    keep = sorted(set(keep))
    if earliest not in keep:
        keep.append(earliest)
        keep.sort()
    slice_dir = out_dir / 'slice'
    _mkdir(slice_dir)
    header = f'nrComp = {w.nrComp} , nrOfClocks = {w.nrOfClocks} , LL = {w.LL} , k = {len(keep) - 1} \n'
    lines = [header, 'm: (delta, (actions), (locations), (clocks), globaltime)\n']
    for new_idx, old_idx in enumerate(keep):
        st = w.steps[old_idx]
        lines.append(
            f"{new_idx}: ({st.delta}, ({','.join(map(str, st.actions))}), ({','.join(map(str, st.locations))}), ({','.join(map(str, st.clocks))}), {st.globaltime})\n"
        )
    (slice_dir / 'witness_slice.wit').write_text(''.join(lines), encoding='utf-8')
    (slice_dir / 'slice_indices.json').write_text(json.dumps({
        'kept_state_indices': keep,
        'note': 'Heuristic witness-preserving slice (not solver-minimal).',
        'core_components': sorted(core_components),
        'earliest_state': earliest,
    }, indent=2), encoding='utf-8')


def _write_explain_table(timeline: List[Dict[str, Any]], delay_core: Dict[str, Any],
                          out_path: Path, max_rows: int = 12) -> None:
    """Write a LaTeX table of the sliced witness with explanation highlights.

    The table has columns: step index j, global time t, chosen action
    (label and phase), and an explanation highlight sentence.  This
    mirrors Table~5 / Table~tab:witness-excerpt in the paper.

    Only discrete action steps (delta == 0 with active components) and
    the immediately preceding time-elapse step are included.  Pure
    stutter steps are suppressed.  At most *max_rows* rows are emitted.
    """
    rows: List[Tuple[int, float, str, str]] = []

    decisive_step = None
    dec = delay_core.get('decisive_event')
    if dec:
        decisive_step = dec.get('witness_step')

    for entry in timeline:
        active = entry.get('active_components', [])
        delta = entry.get('delta', 0.0)
        k = entry['step']
        t = entry['time_after']

        # Include time-elapse steps only when they directly precede a delivery
        is_time_step = (delta > 1e-12 and not active)
        is_action_step = bool(active)

        if not is_action_step and not is_time_step:
            continue

        # Build action label string
        if is_time_step:
            action_str = f"$\\delta = {delta:.3g}$ (time elapses)"
            highlight = f"All clocks advance by ${delta:.3g}$ time units."
        else:
            action_parts = []
            for t_info in entry.get('taken', []):
                meta = t_info.get('label_meta') or {}
                kind = t_info.get('event_kind', '')
                act = t_info.get('act', '')
                sender = meta.get('sender', '')
                receiver = meta.get('receiver', '')
                phase_str = {'send': 'snd', 'deliver': 'dlv', 'fail-deliver': '\\textbf{FAIL}',
                             'knowledge': 'K'}.get(kind, kind)
                if meta.get('run_id'):
                    action_parts.append(
                        f"${act}$: {sender}$\\to${receiver} [{phase_str}]"
                    )
                else:
                    label = t_info.get('component_label', f'#{t_info.get("component_num","")}')
                    action_parts.append(f"${act}$ ({label})")
            action_str = '; '.join(action_parts) if action_parts else f"act={entry['actions']}"
            highlight = _explanation_highlight(entry)

        marker = r'$\leftarrow$' if k == decisive_step else ''
        rows.append((k, t, action_str, highlight + ' ' + marker))

        if len(rows) >= max_rows:
            rows.append((-1, -1, r'\multicolumn{4}{l}{\emph{(further steps omitted)}}', ''))
            break

    lines: List[str] = [
        r'\begin{table}[t]',
        r'\scriptsize',
        r'\centering',
        r'\caption{Sliced witness for the \texttt{stale\_Ts\_replay\_sid1} attack '
        r'(time in abstract units) and the corresponding explanation highlights. '
        r'The arrow~$\leftarrow$ marks the decisive delay event identified by '
        r'\textsc{DelayCore}.}',
        r'\label{tab:witness-excerpt}',
        r'\begin{tabular}{@{}r r p{3.8cm} p{6.0cm}@{}}',
        r'\toprule',
        r'$j$ & $t$ & chosen action (label) & explanation highlight \\',
        r'\midrule',
    ]
    for k, t, act, hl in rows:
        if k == -1:
            lines.append(act + r'\\')
        else:
            t_str = f'{t:.3g}' if t >= 0 else ''
            lines.append(f'{k} & {t_str} & {act} & {hl} \\\\')
    lines += [
        r'\bottomrule',
        r'\end{tabular}',
        r'\end{table}',
    ]
    out_path.write_text('\n'.join(lines) + '\n', encoding='utf-8')



    lines: List[str] = []
    lines.append('Protocol-level narrative extracted from the TA witness.\n')
    for entry in timeline:
        time_after = entry['time_after']
        for t in entry.get('taken', []):
            meta = t.get('label_meta') or {}
            if not meta or not meta.get('run_id'):
                continue
            kind = t.get('event_kind')
            msg = meta.get('message') or ''
            phase = meta.get('phase') or kind
            line = (
                f"t={time_after:.6g}: {meta.get('run_id')} sid={meta.get('sid')} step={meta.get('step')} "
                f"{phase} {meta.get('sender')}->{meta.get('receiver')}"
            )
            if msg:
                line += f" : {msg}"
            if entry['delta'] > 0:
                line += f" [delta={entry['delta']:.6g}]"
            conds = t.get('conds', [])
            violated = [c['expr'] for c in conds if c.get('ok') is False]
            tight = [c['expr'] for c in conds if c.get('tight')]
            if violated:
                line += ' [violated: ' + '; '.join(violated) + ']'
            elif tight:
                line += ' [tight: ' + '; '.join(tight) + ']'
            lines.append(line)
    dec = delay_core.get('decisive_event')
    if dec:
        lines.append('\nDecisive delay event (heuristic):')
        meta = dec.get('label_meta') or {}
        lines.append(
            f"step {dec.get('witness_step')} at t={dec.get('time_after')}: "
            f"{meta.get('run_id')} sid={meta.get('sid')} step={meta.get('step')} "
            f"{dec.get('event_kind')} {meta.get('sender')}->{meta.get('receiver')}"
        )
    (out_dir / 'narrative.txt').write_text('\n'.join(lines).rstrip() + '\n', encoding='utf-8')


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--wit', required=True)
    ap.add_argument('--nta', required=True)
    ap.add_argument('--efo', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--eps-tight', type=float, default=1e-6)
    ap.add_argument('--only-components', default='', help='Comma-separated component indices for local views')
    ap.add_argument('--no-slice', action='store_true')
    args = ap.parse_args()

    out_dir = Path(args.out)
    _mkdir(out_dir)

    w = parse_wit(Path(args.wit))
    net = parse_nta(Path(args.nta))
    ef = parse_efo(Path(args.efo))

    only = None
    if args.only_components.strip():
        only = [int(x.strip()) for x in args.only_components.split(',') if x.strip()]

    tl_csv_rows, tl_json = _timeline_rows(w, net, eps_tight=args.eps_tight)
    _write_csv(out_dir / 'timeline.csv', ['step','delta','time_before','time_after','active_components','action_vec','locs_before','locs_after','taken_summary'], tl_csv_rows)
    (out_dir / 'timeline.json').write_text(json.dumps({'meta': {'nrComp': w.nrComp, 'nrOfClocks': w.nrOfClocks, 'k': w.k}, 'timeline': tl_json}, indent=2), encoding='utf-8')

    _local_views(w, net, out_dir, eps_tight=args.eps_tight, only=only)
    _role_views(tl_json, out_dir)
    core = _violation_core(w, net, ef, out_dir)
    delay_core = _delay_core(tl_json, core, out_dir)
    _write_narrative(tl_json, delay_core, out_dir)
    _write_explain_table(tl_json, delay_core, out_dir / 'explain_table.tex')
    if not args.no_slice:
        _write_slice(w, net, ef, out_dir, core)

    print('Wrote artifacts into:', out_dir)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
