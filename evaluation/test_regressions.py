"""Focused regressions. Run: python3 -m unittest discover -s evaluation -p test_regressions.py -v"""

import copy
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "gcc_eoppp"))
from v2.ir import CMP, Interpreter
from v2.program import compile_program
from v2.sim import Machine, read_mif, run_dir
from v2_difftest import check_file, compile_v2


def comparison_program(cmp, left, right):
    v = lambda name: ("var", name)
    c = lambda value: ("const", value)
    return {"name": "compare", "params": [], "entry": "E", "arrays": {
        "left": {"size": len(left), "init": left},
        "right": {"size": len(right), "init": right},
        "out": {"size": len(left), "init": [0] * len(left)}}, "blocks": [
        {"name": "E", "instrs": [{"op": "copy", "dst": "i", "a": c(0)}],
         "term": {"kind": "jump", "target": "H"}},
        {"name": "H", "instrs": [], "term": {"kind": "br", "cmp": "<",
         "a": v("i"), "b": c(len(left)), "t": "B", "f": "R"}},
        {"name": "B", "instrs": [
            {"op": "load", "dst": "a", "array": "left", "index": v("i")},
            {"op": "load", "dst": "b", "array": "right", "index": v("i")}],
         "term": {"kind": "br", "cmp": cmp, "a": v("a"), "b": v("b"), "t": "T", "f": "F"}},
        {"name": "T", "instrs": [{"op": "copy", "dst": "result", "a": c(1)}],
         "term": {"kind": "jump", "target": "S"}},
        {"name": "F", "instrs": [{"op": "copy", "dst": "result", "a": c(0)}],
         "term": {"kind": "jump", "target": "S"}},
        {"name": "S", "instrs": [
            {"op": "store", "array": "out", "index": v("i"), "a": v("result")},
            {"op": "add", "dst": "i", "a": v("i"), "b": c(1)}],
         "term": {"kind": "jump", "target": "H"}},
        {"name": "R", "instrs": [], "term": {"kind": "ret", "val": None}},
    ]}


class BackendRegressions(unittest.TestCase):
    def test_signed_comparisons_boundaries_and_random(self):
        edge = [-2**31, -2**31 + 1, -2, -1, 0, 1, 2, 2**31 - 2, 2**31 - 1]
        pairs = [(a, b) for a in edge for b in edge]
        rng = random.Random(20261029)
        pairs += [(rng.randrange(-2**31, 2**31), rng.randrange(-2**31, 2**31)) for _ in range(128)]
        left, right = map(list, zip(*pairs))
        with tempfile.TemporaryDirectory() as out:
            for cmp, predicate in CMP.items():
                with self.subTest(cmp=cmp):
                    fn = comparison_program(cmp, left, right)
                    original = copy.deepcopy(fn)
                    compile_program([fn], out)
                    self.assertEqual(fn, original, "compilation changed the input IR")
                    machine, _, status, results = run_dir(out)
                    self.assertEqual(status, "halt")
                    self.assertEqual(machine.warnings, [])
                    self.assertEqual(results["compare"]["arrays"]["out"],
                                     [int(predicate(a, b)) for a, b in pairs])

    def test_empty_and_constant_functions_do_not_stop_program(self):
        functions = [{"name": name, "params": [], "arrays": {}, "entry": "E", "blocks": [
            {"name": "E", "instrs": [], "term": {"kind": "ret", "val": val}}]}
            for name, val in (("empty", None), ("constant", ("const", 42)), ("last", ("const", -7)))]
        with tempfile.TemporaryDirectory() as out:
            compile_program(functions, out)
            _, _, status, results = run_dir(out)
            self.assertEqual(status, "halt")
            self.assertEqual({n: r["return"] for n, r in results.items()},
                             {"empty": None, "constant": 42, "last": -7})

    def test_empty_infinite_loop_has_interpreter_step_limit(self):
        fn = {"name": "spin", "params": [], "entry": "E", "blocks": [
            {"name": "E", "instrs": [], "term": {"kind": "jump", "target": "E"}}]}
        with self.assertRaisesRegex(RuntimeError, "step limit"):
            Interpreter([fn], max_steps=10).run("spin")

    def test_machine_self_branch_with_work_is_not_halt(self):
        # r0 increments each time GPC 1 executes, r2 branches to GPC 1.
        z = {0: 0x1f, 1: 0x1f, 2: 0x1f, 128: 0, 129: 0, 130: 0x02 | (1 << 11)}
        y = {0: 0, 1: 1, 2: 1, 128: (1 << 16) | (1 << 17),
             129: 1 << 16, 130: 1 << 15}
        machine = Machine(z, y)
        self.assertEqual(machine.run(max_cycles=10), "timeout")
        self.assertEqual(machine.X[0], 9)

    def test_machine_invalid_jump_is_not_success(self):
        machine = Machine({0: 0x02 | (1 << 11)}, {0: 1 << 16})
        machine.X[0] = -1
        # Use a positive sum to fire a branch to a negative target.
        machine.Z[0] = 0x06 | (1 << 11)
        machine.Y[0] = 0
        self.assertEqual(machine.run(), "invalid_gpc")


class CompilerRegressions(unittest.TestCase):
    def run_script(self, src, out, mode="off"):
        return subprocess.run([str(ROOT / "run.sh"), str(src)], cwd="/tmp",
                              env=dict(os.environ, EOPPP_OUT_DIR=str(out), EOPPP_V2=mode),
                              capture_output=True, text=True, timeout=60)

    def test_v1_more_than_eight_functions_and_capacity(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            for count, success in ((10, True), (65, False)):
                with self.subTest(functions=count):
                    src = work / "many.c"
                    src.write_text("\n".join(f"int f{i}(void) {{ return {i + 1}; }}" for i in range(count))
                                   + "\nint main(void) {" + "".join(f"f{i}();" for i in range(count)) + "return 0;}\n")
                    out = work / "output with spaces"
                    proc = self.run_script(src, out)
                    self.assertEqual(proc.returncode == 0, success, proc.stdout + proc.stderr)
                    if success:
                        z = read_mif(out / "total_program_z.mif")
                        self.assertGreaterEqual(max(z), count * 128 * 2 - 1)
                        self.assertTrue(any(z[a] for a in range(18 * 128, 19 * 128)))
                    else:
                        self.assertFalse((out / "total_program_z.mif").exists())
                        self.assertIn("MIF capacity", (out / "checker.log").read_text())

    def test_rejection_clears_previous_artifacts_for_direct_plugin_use(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            out = str(work / "out")
            src = work / "input.c"
            src.write_text("int f(void) { return 42; } int main(void) { f(); return 0; }")
            irs, failures = compile_v2(str(src), out)
            self.assertIsNotNone(irs, failures)
            self.assertTrue((Path(out) / "symbols.json").exists())
            src.write_text("float f(void) { return 1.5f; } int main(void) { f(); return 0; }")
            irs, failures = compile_v2(str(src), out)
            self.assertIsNone(irs)
            self.assertTrue(failures)
            for name in ("total_program_z.mif", "total_program_y.mif", "symbols.json"):
                self.assertFalse((Path(out) / name).exists(), name)

    def test_invalid_source_is_error_and_cli_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            src = work / "invalid.c"
            src.write_text("this is not C;")
            self.assertEqual(check_file(str(src))["status"], "error")
            proc = subprocess.run([sys.executable, str(ROOT / "evaluation/v2_difftest.py"),
                                   str(src), "--jobs", "1", "--quiet"], capture_output=True, text=True, timeout=60)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("[error]", proc.stdout)
            self.assertNotEqual(self.run_script(src, work / "out").returncode, 0)
            src.write_text("int f(void) { return 42; } int main(void) { f(); return 0; }")
            env = dict(os.environ, EOPPP_OUT_DIR=str(work / "out"), EOPPP_V2="force")
            proc = subprocess.run([str(ROOT / "run.sh"), src.name], cwd=work, env=env,
                                  capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            proc = self.run_script(work / "missing.c", work / "out")
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse((work / "out/total_program_z.mif").exists())

    def test_missing_entry_inputs_and_external_call_values_are_rejected(self):
        cases = [
            "int main(void) { return 42; }",
            "int f(int p) { return p; } int main(void) { f(42); return 0; }",
            '#include <stdio.h>\nint f(void) { return printf("abc"); } int main(void) { f(); return 0; }',
        ]
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            for i, source in enumerate(cases):
                with self.subTest(case=i):
                    src = work / "input.c"
                    src.write_text(source)
                    proc = self.run_script(src, work / "out", "auto")
                    self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    self.assertFalse((work / "out/total_program_z.mif").exists())


if __name__ == "__main__":
    unittest.main()
