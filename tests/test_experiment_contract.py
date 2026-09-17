from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
PIPE = ROOT / "pipeline"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


gen = load_module("gen_ef_formulas_test", TOOLS / "gen_ef_formulas.py")
expctl = load_module("expctl_ta_qest_test", PIPE / "expctl_ta_qest.py")


class ExperimentContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.protoc = ROOT / "benchmarks" / "andrew" / "andrew.protoc"
        if not cls.protoc.exists():
            raise unittest.SkipTest("reference .protoc not present")

    def _translate(self, td: Path, mode: str) -> Path:
        out = td / f"andrew_{mode}.nta"
        cmd = [
            sys.executable,
            str(TOOLS / "protoc_to_nta_real_delay.py"),
            str(self.protoc),
            "--out",
            str(out),
            "--delay-model",
            mode,
        ]
        if mode == "intransit":
            cmd.append("--delay-attack-branches")
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        return out

    def _formulas(self, nta: Path, out: Path) -> None:
        subprocess.run(
            [
                sys.executable,
                str(TOOLS / "gen_ef_formulas.py"),
                str(nta),
                "-p",
                str(self.protoc),
                "-o",
                str(out),
                "--include-run-comments",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

    def test_ssta_formula_targets_success_not_fail_location(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            td = Path(d)
            nta = self._translate(td, "intransit")
            autos, run_to_exec = gen.parse_nta(nta)
            self.assertTrue(run_to_exec)
            for nums in run_to_exec.values():
                for anum in nums:
                    a = autos[anum]
                    self.assertIsNotNone(a.success_loc)
                    self.assertLess(a.success_loc, max(a.loc_to_val))
                    self.assertEqual(a.success_val, a.loc_to_val[a.success_loc])
                    self.assertTrue(a.failure_locs)
                    self.assertNotIn(a.success_loc, a.failure_locs)

    def test_clock_reuse_is_same_in_legacy_and_ssta(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            td = Path(d)
            legacy = self._translate(td, "legacy")
            ssta = self._translate(td, "intransit")

            def nclocks(path: Path) -> int:
                for ln in path.read_text(encoding="utf-8").splitlines():
                    if ln.startswith("clocks "):
                        return int(ln.split()[1])
                raise AssertionError("missing clocks declaration")

            self.assertEqual(nclocks(legacy), nclocks(ssta))

    def test_split_formula_filenames_are_mode_stable(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            td = Path(d)
            names = {}
            for mode in ("legacy", "intransit"):
                nta = self._translate(td, mode)
                efo = td / f"{mode}.efo"
                self._formulas(nta, efo)
                per = td / f"per_{mode}"
                expctl.split_efo(efo, per)
                names[mode] = sorted(p.name for p in per.glob("*.efo"))
            self.assertEqual(names["legacy"], names["intransit"])

    def test_ssta_target_metadata_present(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            nta = self._translate(Path(d), "intransit")
            text = nta.read_text(encoding="utf-8")
            self.assertIn("# meta exec_target automaton=", text)
            self.assertIn("success_loc=", text)
            self.assertIn("failure_locs=", text)


if __name__ == "__main__":
    unittest.main()
