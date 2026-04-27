"""
Parse .nta networks produced by protoc_to_nta.py / protoc_to_nta_real_delay.py,
including label metadata from comment blocks.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

DASH = r"(?:-|–|—)"
EXEC_COMMENT_RE = re.compile(
    rf"^#\s*Automaton #(\d+)\s*{DASH}\s*(?:automat wykonaniowy dla|execution automaton for)\s*(r\d+)\b",
    re.IGNORECASE,
)
KNOW_COMMENT_RE = re.compile(
    rf"^#\s*Automaton #(\d+)\s*{DASH}\s*(?:automat wiedzowy|knowledge automaton)\s*K\(([^,]+),(.+)\)\s*$",
    re.IGNORECASE,
)
AUT_HDR_RE = re.compile(r"^\s*automaton #(\d+)\s*$", re.IGNORECASE)
END_AUT_RE = re.compile(r"^\s*end\s*#automaton\s+\d+\s*$", re.IGNORECASE)
END_RE = re.compile(r"^\s*end\s*$", re.IGNORECASE)
LOC_RE = re.compile(r"^\s*location\s+(\d+)\s*$", re.IGNORECASE)
TRANS_RE = re.compile(r"^\s*transition\s+(\d+)\s+(\d+)\s+(\d+)\s*$", re.IGNORECASE)
VAL_OPEN_RE = re.compile(r"^\s*valuation\s*$", re.IGNORECASE)
VAL_LINE_RE = re.compile(r"^\s*(\d+)\s+(\d+)\s*$")
RESET_RE = re.compile(r"^\s*reset\s+(.+?)\s*$", re.IGNORECASE)
CLOCK_COMMENT_RE = re.compile(r"^#\s*c\[(.+?)\]\s*->\s*(x\d+)\s*$", re.IGNORECASE)
DELAY_CLOCK_COMMENT_RE = re.compile(r"^#\s*delay\(run#\d+:(r\d+)\)\s*->\s*(x\d+)\s*$", re.IGNORECASE)
LABEL_MAP_COMMENT_RE = re.compile(r"^#\s*(\d+)\s*->\s*(.+?)\s*$")


def _extract_preceding_comment_block(lines: List[str], start_idx: int) -> str:
    block: List[str] = []
    seen = False
    i = start_idx - 1
    while i >= 0:
        ln = lines[i]
        s = ln.strip()
        if s == '':
            if seen:
                block.append(ln)
            i -= 1
            continue
        if ln.lstrip().startswith('#'):
            seen = True
            block.append(ln)
            i -= 1
            continue
        break
    if not seen:
        return ''
    return '\n'.join(reversed([x.rstrip('\n') for x in block])).rstrip() + '\n'


@dataclass
class LabelMeta:
    label: int
    run_id: Optional[str] = None
    sid: Optional[int] = None
    step: Optional[int] = None
    sender: Optional[str] = None
    receiver: Optional[str] = None
    kind: Optional[str] = None
    D: Optional[float] = None
    message: Optional[str] = None
    phase: Optional[str] = None
    extra: Optional[str] = None
    raw: str = ''


@dataclass
class Transition:
    src: int
    dst: int
    act: int
    conds: List[str] = field(default_factory=list)
    resets: List[str] = field(default_factory=list)


@dataclass
class Component:
    index: int
    num: int
    comment_block: str = ''
    kind: str = 'unknown'   # exec | K | unknown
    run_id: Optional[str] = None
    agent: Optional[str] = None
    term: Optional[str] = None
    locations: List[int] = field(default_factory=list)
    transitions: List[Transition] = field(default_factory=list)
    loc_to_val: Dict[int, int] = field(default_factory=dict)

    def label(self) -> str:
        if self.kind == 'exec' and self.run_id:
            return f'exec:{self.run_id} (idx={self.index}, num={self.num})'
        if self.kind == 'K' and self.agent and self.term:
            return f'K({self.agent},{self.term}) (idx={self.index}, num={self.num})'
        return f'component idx={self.index} num={self.num}'

    @property
    def max_loc(self) -> Optional[int]:
        return max(self.locations) if self.locations else None


@dataclass
class Network:
    components: List[Component]
    num_to_index: Dict[int, int]
    label_meta: Dict[int, LabelMeta]
    clock_name_to_x: Dict[str, str]
    delay_clock_of_run: Dict[str, str]

    def component(self, index: int) -> Optional[Component]:
        if 0 <= index < len(self.components):
            return self.components[index]
        return None

    def val_to_origin(self) -> Dict[int, Tuple[int, int, int]]:
        out: Dict[int, Tuple[int, int, int]] = {}
        for comp in self.components:
            for loc, val in comp.loc_to_val.items():
                out[val] = (comp.index, comp.num, loc)
        return out


def _parse_label_meta(raw: str, label: int) -> LabelMeta:
    s = raw.strip()
    phase = None
    extra = None
    marker = ', PHASE='
    if marker in s:
        left, right = s.rsplit(marker, 1)
        s = left
        if ',' in right:
            phase_part, extra = right.split(',', 1)
            phase = phase_part.strip().lower()
            extra = extra.strip() or None
        else:
            phase = right.strip().lower()
    m = re.match(
        r'^(r\d+):sid=(\d+),step=(\d+),([^,]+)->([^,]+),kind=([^,]+),D=([^,]+),L=(.*)$',
        s,
    )
    if not m:
        return LabelMeta(label=label, phase=phase, extra=extra, raw=raw)
    run_id, sid_s, step_s, sender, receiver, kind, D_s, message = m.groups()
    try:
        D = float(D_s)
    except Exception:
        D = None
    return LabelMeta(
        label=label,
        run_id=run_id,
        sid=int(sid_s),
        step=int(step_s),
        sender=sender.strip(),
        receiver=receiver.strip(),
        kind=kind.strip(),
        D=D,
        message=message.strip(),
        phase=phase,
        extra=extra,
        raw=raw,
    )


def _find_taken_transition(comp: Component, src: int, dst: int, act: int) -> Optional[Transition]:
    for t in comp.transitions:
        if t.src == src and t.dst == dst and t.act == act:
            return t
    return None


def parse_nta(path: Path) -> Network:
    lines = path.read_text(encoding='utf-8', errors='replace').splitlines()

    comment_kind: Dict[int, Tuple[str, dict]] = {}
    label_meta: Dict[int, LabelMeta] = {}
    clock_name_to_x: Dict[str, str] = {}
    delay_clock_of_run: Dict[str, str] = {}

    for ln in lines:
        s = ln.strip()
        m = EXEC_COMMENT_RE.match(s)
        if m:
            comment_kind[int(m.group(1))] = ('exec', {'run_id': m.group(2)})
            continue
        m = KNOW_COMMENT_RE.match(s)
        if m:
            comment_kind[int(m.group(1))] = ('K', {'agent': m.group(2).strip(), 'term': m.group(3).strip()})
            continue
        m = CLOCK_COMMENT_RE.match(s)
        if m:
            clock_name_to_x[m.group(1).strip()] = m.group(2).strip()
            continue
        m = DELAY_CLOCK_COMMENT_RE.match(s)
        if m:
            delay_clock_of_run[m.group(1).strip()] = m.group(2).strip()
            continue
        m = LABEL_MAP_COMMENT_RE.match(s)
        if m:
            lab = int(m.group(1))
            label_meta[lab] = _parse_label_meta(m.group(2).strip(), lab)
            continue

    components: List[Component] = []
    num_to_index: Dict[int, int] = {}
    i = 0
    while i < len(lines):
        m = AUT_HDR_RE.match(lines[i].strip())
        if not m:
            i += 1
            continue
        num = int(m.group(1))
        comment_block = _extract_preceding_comment_block(lines, i)
        kind, meta = comment_kind.get(num, ('unknown', {}))
        comp = Component(
            index=len(components),
            num=num,
            comment_block=comment_block,
            kind=kind,
            run_id=meta.get('run_id'),
            agent=meta.get('agent'),
            term=meta.get('term'),
        )
        i += 1
        while i < len(lines):
            s = lines[i].strip()
            lm = LOC_RE.match(s)
            if lm:
                comp.locations.append(int(lm.group(1)))
                i += 1
                while i < len(lines) and not END_RE.match(lines[i].strip()):
                    i += 1
                i += 1
                continue
            tm = TRANS_RE.match(s)
            if tm:
                src, dst, act = map(int, tm.groups())
                conds: List[str] = []
                resets: List[str] = []
                i += 1
                while i < len(lines) and not END_RE.match(lines[i].strip()):
                    ln = lines[i].strip()
                    if ln:
                        rm = RESET_RE.match(ln)
                        if rm:
                            resets = [x.strip() for x in rm.group(1).split() if x.strip()]
                        else:
                            conds.append(ln)
                    i += 1
                comp.transitions.append(Transition(src=src, dst=dst, act=act, conds=conds, resets=resets))
                i += 1
                continue
            if VAL_OPEN_RE.match(s):
                i += 1
                while i < len(lines) and not END_RE.match(lines[i].strip()):
                    vm = VAL_LINE_RE.match(lines[i].strip())
                    if vm:
                        comp.loc_to_val[int(vm.group(1))] = int(vm.group(2))
                    i += 1
                i += 1
                continue
            if END_AUT_RE.match(s):
                i += 1
                break
            i += 1
        num_to_index[num] = comp.index
        components.append(comp)

    return Network(
        components=components,
        num_to_index=num_to_index,
        label_meta=label_meta,
        clock_name_to_x=clock_name_to_x,
        delay_clock_of_run=delay_clock_of_run,
    )


__all__ = [
    'LabelMeta',
    'Transition',
    'Component',
    'Network',
    'parse_nta',
    '_find_taken_transition',
]
