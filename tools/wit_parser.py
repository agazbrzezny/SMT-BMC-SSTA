"""
wit_parser.py

Parse .wit files produced by gen_wit_z3.py / gen_wit_z3_tiis.py.

Expected header:
  nrComp = N , nrOfClocks = M , LL = 1 , k = K

Steps:
  d: (delta, (a0,...,aN-1), (w0,...,wN-1), (x0,...,xM-1), globaltime)
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List

_HDR_RE = re.compile(r"^\s*nrComp\s*=\s*(\d+)\s*,\s*nrOfClocks\s*=\s*(\d+)\s*,\s*LL\s*=\s*(\d+)\s*,\s*k\s*=\s*(\d+)\s*$")
_STEP_RE = re.compile(r"^\s*(\d+)\s*:\s*\((.*)\)\s*$")


def _split_top_level_commas(s: str) -> List[str]:
    parts: List[str] = []
    depth = 0
    cur: List[str] = []
    for ch in s:
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == ',' and depth == 0:
            parts.append(''.join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if cur:
        parts.append(''.join(cur).strip())
    return parts


def _parse_vec(tok: str) -> List[str]:
    tok = tok.strip()
    if not (tok.startswith("(") and tok.endswith(")")):
        return [tok] if tok else []
    inner = tok[1:-1].strip()
    if not inner:
        return []
    return [x.strip() for x in inner.split(",")]


@dataclass
class WitStep:
    idx: int
    delta: float
    globaltime: float
    actions: List[int]
    locations: List[int]
    clocks: List[float]


@dataclass
class Witness:
    nrComp: int
    nrOfClocks: int
    LL: int
    k: int
    steps: List[WitStep]

    def state_count(self) -> int:
        return len(self.steps)


def parse_wit(path: Path) -> Witness:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    nr_comp = nr_clk = ll = kmax = None
    steps: List[WitStep] = []

    for ln in lines:
        ln = ln.strip()
        if not ln:
            continue
        m = _HDR_RE.match(ln)
        if m:
            nr_comp, nr_clk, ll, kmax = map(int, m.groups())
            continue
        m = _STEP_RE.match(ln)
        if m:
            idx = int(m.group(1))
            inside = m.group(2).strip()
            fields = _split_top_level_commas(inside)
            if len(fields) != 5:
                raise ValueError(f"Unexpected .wit step format at {idx}: expected 5 fields, got {len(fields)}")
            delta = float(fields[0])
            a_vec = _parse_vec(fields[1])
            w_vec = _parse_vec(fields[2])
            x_vec = _parse_vec(fields[3])
            gtime = float(fields[4])
            steps.append(WitStep(
                idx=idx,
                delta=delta,
                globaltime=gtime,
                actions=[int(x) for x in a_vec],
                locations=[int(x) for x in w_vec],
                clocks=[float(x) for x in x_vec],
            ))

    if nr_comp is None or nr_clk is None or kmax is None:
        raise ValueError("Missing witness header")

    steps.sort(key=lambda s: s.idx)
    return Witness(nrComp=nr_comp, nrOfClocks=nr_clk, LL=ll or 1, k=kmax, steps=steps)
