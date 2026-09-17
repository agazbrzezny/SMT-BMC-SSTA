#!/usr/bin/env python3
"""Cross-check SMT-LIB instances with multiple installed solvers.

This utility is intentionally separate from the primary Z3/witness pipeline.
It compares SAT/UNSAT/UNKNOWN status and wall-clock time on the *same* .smt/.smt2
files without attempting solver-specific witness reconstruction.
"""
from __future__ import annotations
import argparse, csv, shutil, subprocess, time
from pathlib import Path


def status_from_output(text: str) -> str:
    for line in text.splitlines():
        x=line.strip().lower()
        if x in {"sat","unsat","unknown"}:
            return x
    return "error"


def command(solver: str, exe: str, path: Path) -> list[str]:
    if solver == "z3":
        return [exe, "-smt2", str(path)]
    if solver == "cvc5":
        return [exe, "--lang=smt2", str(path)]
    if solver == "mathsat":
        return [exe, str(path)]
    raise ValueError(solver)


def main() -> int:
    ap=argparse.ArgumentParser()
    ap.add_argument("path", help="SMT file or directory containing .smt/.smt2 files")
    ap.add_argument("--solvers", default="z3,cvc5,mathsat")
    ap.add_argument("--timeout", type=float, default=300.0)
    ap.add_argument("--output", default="solver_crosscheck.csv")
    args=ap.parse_args()
    root=Path(args.path)
    files=[root] if root.is_file() else sorted(set(root.rglob("*.smt")) | set(root.rglob("*.smt2")))
    if not files:
        raise SystemExit("No .smt/.smt2 files found")
    requested=[x.strip() for x in args.solvers.split(',') if x.strip()]
    executables={s: shutil.which(s) for s in requested}
    rows=[]
    for f in files:
        for solver in requested:
            exe=executables.get(solver)
            if not exe:
                rows.append({"file":str(f),"solver":solver,"status":"not-installed","wall_s":"","returncode":""})
                continue
            t0=time.perf_counter()
            try:
                p=subprocess.run(command(solver,exe,f),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=args.timeout)
                wall=time.perf_counter()-t0
                st=status_from_output(p.stdout)
                if p.returncode != 0 and st == "error":
                    st="error"
                rows.append({"file":str(f),"solver":solver,"status":st,"wall_s":f"{wall:.6f}","returncode":p.returncode})
            except subprocess.TimeoutExpired:
                wall=time.perf_counter()-t0
                rows.append({"file":str(f),"solver":solver,"status":"timeout","wall_s":f"{wall:.6f}","returncode":""})
    out=Path(args.output)
    with out.open('w',newline='',encoding='utf-8') as h:
        w=csv.DictWriter(h,fieldnames=["file","solver","status","wall_s","returncode"])
        w.writeheader(); w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {out}")
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
