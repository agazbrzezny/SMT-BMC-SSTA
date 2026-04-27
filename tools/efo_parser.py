"""
Parse EF formulas produced by gen_ef_formulas.py.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass(frozen=True)
class Lit:
    pid: int
    neg: bool


@dataclass
class EFFormula:
    disjuncts: List[List[Lit]]


_PRED_RE = re.compile(r"~?\s*p?\s*(\d+)\s*$", re.IGNORECASE)


def _strip_comments_keep_structure(text: str) -> str:
    out = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s:
            continue
        if s.startswith('#') or s.startswith('//') or s.startswith(';'):
            continue
        out.append(ln)
    return '\n'.join(out)


def _extract_ef_inside(text: str) -> str:
    m = re.search(r"\bEF\s*\(", text, re.IGNORECASE)
    if not m:
        raise ValueError("No 'EF(' found")
    i = m.end()
    depth = 1
    start = i
    while i < len(text):
        ch = text[i]
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
            if depth == 0:
                return text[start:i].strip()
        i += 1
    raise ValueError('Unbalanced parentheses in EF formula')


def _split_top_level(expr: str, sep: str) -> List[str]:
    parts = []
    depth = 0
    cur = []
    for ch in expr:
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == sep and depth == 0:
            parts.append(''.join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if cur:
        parts.append(''.join(cur).strip())
    return parts


def _parse_conj(expr: str) -> List[Lit]:
    expr = expr.strip()
    if expr.startswith('(') and expr.endswith(')'):
        expr = expr[1:-1].strip()
    if expr.lower() in {'true', ''}:
        return []
    lits = []
    for part in _split_top_level(expr, '&'):
        s = part.strip()
        if not s:
            continue
        neg = s.startswith('~')
        atom = s[1:].strip() if neg else s
        m = _PRED_RE.match(atom)
        if not m:
            raise ValueError(f'Unsupported literal: {part!r}')
        lits.append(Lit(pid=int(m.group(1)), neg=neg))
    return lits


def parse_efo(path: Path) -> EFFormula:
    txt = _strip_comments_keep_structure(path.read_text(encoding='utf-8', errors='replace'))
    inside = _extract_ef_inside(txt)
    disj = _split_top_level(inside, '+')
    return EFFormula(disjuncts=[_parse_conj(d) for d in disj])
