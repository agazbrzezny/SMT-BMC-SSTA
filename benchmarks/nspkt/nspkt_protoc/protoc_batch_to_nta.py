#!/usr/bin/env python3
import argparse
import subprocess
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-dir", default=".", help="Katalog z *.protoc")
    ap.add_argument("--out-dir", default="../nspkt_nta", help="Katalog na *.nta")
    ap.add_argument("--script", default="../../../tools/protoc_to_nta.py", help="Ścieżka do protoc_to_nta.py")
    ap.add_argument("--python", default="python", help="Interpreter (python / python3)")
    ap.add_argument("--skip-existing", action="store_true", help="Pomiń jeśli .nta już istnieje")
    ap.add_argument("--dry-run", action="store_true", help="Nie uruchamiaj, tylko wypisz komendy")
    args = ap.parse_args()

    in_dir = Path(args.in_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    files = sorted(in_dir.glob("*.protoc"))
    if not files:
        print(f"Brak plików .protoc w: {in_dir}", file=sys.stderr)
        return 1

    n = 0
    skipped = 0

    for f in files:
        out_path = out_dir / (f.stem + ".nta")

        if args.skip_existing and out_path.exists():
            skipped += 1
            continue

        cmd = [args.python, args.script, str(f), "--out", str(out_path)]
        if args.dry_run:
            print("DRY:", " ".join(cmd))
        else:
            print(f">> {f} -> {out_path}")
            rc = subprocess.run(cmd).returncode
            if rc != 0:
                print(f"ERROR rc={rc} dla: {f}", file=sys.stderr)
                return rc

        n += 1

    print(f"DONE. Wygenerowano: {n}, pominięto: {skipped}, razem znaleziono: {len(files)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
