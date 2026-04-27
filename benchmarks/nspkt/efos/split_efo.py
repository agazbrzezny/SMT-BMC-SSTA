#!/usr/bin/env python3
import argparse
import re
import sys
from pathlib import Path

NAME_RE = re.compile(r"\bname=([A-Za-z0-9_.-]+)")

def sanitize(name: str) -> str:
    # zostaw tylko bezpieczne znaki
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_")

def main() -> int:
    ap = argparse.ArgumentParser(description="Split multi-formula .efo into separate files per 'name=' entry.")
    ap.add_argument("input", help="Input .efo file, e.g. nspkt_all_form.efo")
    ap.add_argument("--out-dir", default=".", help="Output directory for per-formula .efo files")
    ap.add_argument("--skip-existing", action="store_true", help="Skip if output file already exists")
    ap.add_argument("--dry-run", action="store_true", help="Print actions, do not write files")
    args = ap.parse_args()

    inp = Path(args.input)
    if not inp.exists():
        print(f"ERROR: input file not found: {inp}", file=sys.stderr)
        return 1

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    lines = inp.read_text(encoding="utf-8").splitlines()

    if len(lines) % 2 != 0:
        print("WARNING: number of lines is odd; last line will be ignored.", file=sys.stderr)

    written = 0
    skipped = 0
    errors = 0

    for i in range(0, len(lines) - 1, 2):
        l1 = lines[i].rstrip("\n")
        l2 = lines[i + 1].rstrip("\n")

        m = NAME_RE.search(l2)
        if not m:
            print(f"ERROR: cannot find name=... in line {i+2}: {l2}", file=sys.stderr)
            errors += 1
            continue

        name = sanitize(m.group(1))
        out_path = out_dir / f"{name}.efo"

        content = l1 + "\n" + l2 + "\n"

        if args.skip_existing and out_path.exists():
            skipped += 1
            continue

        if args.dry_run:
            print(f"DRY: write {out_path}")
            print(content)
        else:
            out_path.write_text(content, encoding="utf-8")
        written += 1

    print(f"DONE. written={written}, skipped={skipped}, errors={errors}")
    return 0 if errors == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
