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


expctl = load_module("expctl_ta_qest_audit_test", PIPE / "expctl_ta_qest.py")
runner = load_module("run_smtreach_audit_test", TOOLS / "run_smtreach_and_witness_fixed.py")


class AuditRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        protos = expctl.discover_protocols(ROOT)
        cls.wmf = next(p for p in protos if p.proto_id == "wmf")
        cls.wmf_dir = ROOT / "benchmarks" / "wmf"

    def test_wmf_ambiguous_run_is_explicitly_excluded(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rep = expctl.validate_interpretations(Path(d), self.wmf, expctl.default_config())
            self.assertEqual(rep["counts"]["duplicate_override"], 0)
            self.assertEqual(rep["counts"]["excluded_run"], 1)
            self.assertTrue(any(i["kind"] == "excluded_run" for i in rep["issues"]))

    def test_ab_to_protoc_rejects_duplicate_override(self) -> None:
        import json
        src = json.loads((self.wmf_dir / "wmf_attacks.json").read_text(encoding="utf-8"))
        # Re-enable the intentionally excluded ambiguous run in a temporary copy;
        # the generator must reject it rather than silently choosing an override.
        for r in src["runs"]:
            if r.get("name") == "mismatch_S_to_I_then_reply":
                r.pop("enabled", None)
                r.pop("exclude_reason", None)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            interp = d / "wmf_attacks.json"
            interp.write_text(json.dumps(src), encoding="utf-8")
            out = d / "wmf.protoc"
            p = subprocess.run(
                [
                    sys.executable,
                    str(TOOLS / "ab_to_protoc_fixed.py"),
                    str(self.wmf_dir / "wmf.ab"),
                    "--interpretations",
                    str(interp),
                    "--k",
                    "1",
                    "--delays",
                    "1:1;2:1",
                    "--ticket-lifetimes",
                    "Ta:8;Ts:8",
                    "--output",
                    str(out),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("Conflicting overrides", p.stdout)

    def test_delay_profiles_stay_in_documented_range(self) -> None:
        for k in range(1, 8):
            for profile in expctl.delay_profiles(k):
                self.assertEqual(len(profile), k)
                self.assertTrue(all(1 <= x <= 5 for x in profile))

    def test_delay_profiles_are_unique(self) -> None:
        for k in range(1, 8):
            ps = expctl.delay_profiles(k)
            self.assertEqual(len(ps), len({tuple(p) for p in ps}))

    def test_z3_status_sat(self) -> None:
        self.assertEqual(runner._status_from_z3("sat\n(model ...)\n"), "sat")

    def test_z3_status_unsat(self) -> None:
        self.assertEqual(runner._status_from_z3("unsat\n"), "unsat")

    def test_z3_status_unknown_is_not_unsat(self) -> None:
        self.assertEqual(runner._status_from_z3("unknown\n"), "unknown")

    def test_unrecognized_solver_output_is_unknown(self) -> None:
        self.assertEqual(runner._status_from_z3("solver warning only\n"), "unknown")

    def test_nonzero_solver_rc_with_explicit_unsat_is_not_error(self) -> None:
        self.assertFalse(runner._solver_process_failed(1, "unsat\n"))
        self.assertTrue(runner._solver_process_failed(1, "solver crashed\n"))

    def test_gnu_time_parser_reports_cpu_and_rss(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "time.log"
            p.write_text("12345 1.25 0.75\n", encoding="utf-8")
            rss, cpu = runner._parse_gnu_time_log(str(p))
            self.assertEqual(rss, 12345.0)
            self.assertAlmostEqual(cpu, 2.0)

    def test_macos_time_parser_converts_rss_bytes_to_kb(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "time.log"
            p.write_text(
                "1.50 real 1.00 user 0.25 sys\n1048576 maximum resident set size\n",
                encoding="utf-8",
            )
            rss, cpu = runner._parse_bsd_time_log(str(p))
            self.assertAlmostEqual(rss, 1024.0)
            self.assertAlmostEqual(cpu, 1.25)


if __name__ == "__main__":
    unittest.main()
