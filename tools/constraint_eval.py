"""
Best-effort evaluation of simple clock constraints on witness states.
"""
from __future__ import annotations

import re
from typing import Dict, Optional, Tuple

_NUM = r"-?\d+(?:\.\d+)?"
_VAR = r"x\d+"
_OP = r"(<=|<|>=|>|=)"
_ATOM_RE = re.compile(rf"^\s*({_VAR}|{_NUM})\s*(\+|-)?\s*({_VAR}|{_NUM})?\s*{_OP}\s*({_VAR}|{_NUM})\s*(\+|-)?\s*({_VAR}|{_NUM})?\s*$")


def _val(tok: str, clocks: Dict[str, float]) -> Optional[float]:
    tok = tok.strip()
    if re.fullmatch(_VAR, tok):
        return clocks.get(tok)
    if re.fullmatch(_NUM, tok):
        return float(tok)
    return None


def _eval_side(a: str, op2: Optional[str], b: Optional[str], clocks: Dict[str, float]) -> Optional[float]:
    va = _val(a, clocks)
    if va is None:
        return None
    if op2 and b:
        vb = _val(b, clocks)
        if vb is None:
            return None
        if op2 == '+':
            return va + vb
        if op2 == '-':
            return va - vb
        return None
    return va


def eval_atom(expr: str, clocks: Dict[str, float], eps: float = 1e-9) -> Tuple[Optional[bool], str]:
    m = _ATOM_RE.match(expr.strip())
    if not m:
        return None, 'unsupported'
    a1, op2, b1, op, a2, op3, b2 = m.groups()
    left = _eval_side(a1, op2, b1, clocks)
    right = _eval_side(a2, op3, b2, clocks)
    if left is None or right is None:
        return None, 'unknown var'
    if op == '<=':
        return left <= right + eps, ''
    if op == '<':
        return left < right - eps, ''
    if op == '>=':
        return left + eps >= right, ''
    if op == '>':
        return left - eps > right, ''
    if op == '=':
        return abs(left - right) <= eps, ''
    return None, 'unsupported op'


def is_tight(expr: str, clocks: Dict[str, float], eps: float = 1e-6) -> Optional[bool]:
    m = _ATOM_RE.match(expr.strip())
    if not m:
        return None
    a1, op2, b1, op, a2, op3, b2 = m.groups()
    left = _eval_side(a1, op2, b1, clocks)
    right = _eval_side(a2, op3, b2, clocks)
    if left is None or right is None:
        return None
    if op in {'<=', '>=', '='}:
        return abs(left - right) <= eps
    return False
