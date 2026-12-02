"""Recursive call/return regressions independent of the native C fixtures."""

import copy
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gcc_eoppp"))
from v2.backend import V2Error
from v2.inline import inline_all
from v2.ir import Interpreter
from v2.program import compile_program
from v2.recursion import lower_recursive
from v2.sim import run_dir
from v2_difftest import check_file

V = lambda name: ("var", name)
C = lambda value: ("const", value)


def wrapper(callee, n):
    return {"name": "kernel", "params": [], "arrays": {}, "entry": "E", "blocks": [
        {"name": "E", "instrs": [{"op": "call", "dst": "answer", "func": callee, "args": [C(n)]}],
         "term": {"kind": "ret", "val": V("answer")}}]}


def sum_function(name="sum", callee="sum"):
    return {"name": name, "params": ["n"], "arrays": {}, "entry": "E", "blocks": [
        {"name": "E", "instrs": [], "term": {"kind": "br", "cmp": "<=", "a": V("n"),
         "b": C(0), "t": "BASE", "f": "BODY"}},
        {"name": "BASE", "instrs": [], "term": {"kind": "ret", "val": C(0)}},
        {"name": "BODY", "instrs": [
            {"op": "sub", "dst": "next", "a": V("n"), "b": C(1)},
            {"op": "call", "dst": "child", "func": callee, "args": [V("next")]},
            {"op": "add", "dst": "answer", "a": V("n"), "b": V("child")}],
         "term": {"kind": "ret", "val": V("answer")}}]}


class RecursionRegressions(unittest.TestCase):
    def execute(self, entry, library, depth=8):
        original = copy.deepcopy((entry, library))
        with patch.dict(os.environ, EOPPP_RECURSION_DEPTH=str(depth)):
            flat = inline_all(entry, library)
        self.assertEqual((entry, library), original)
        with tempfile.TemporaryDirectory() as out:
            symbols = compile_program([flat], out)
            machine, _, status, results = run_dir(out)
        self.assertEqual(machine.warnings, [])
        return flat, symbols, status, results

    def test_non_tail_sum_preserves_every_caller_local(self):
        for n in (0, 1, 3, 7):
            with self.subTest(n=n):
                entry, library = wrapper("sum", n), {"sum": sum_function()}
                flat, _, status, results = self.execute(entry, library)
                expected = Interpreter([entry, *library.values()]).run("kernel")
                self.assertEqual(Interpreter([flat]).run("kernel"), expected)
                self.assertEqual(status, "halt")
                self.assertEqual(results["kernel"]["return"], n * (n + 1) // 2)

    def test_stack_boundary_and_overflow_are_distinct_from_success(self):
        for depth in (2, 4, 8):
            with self.subTest(depth=depth):
                entry = wrapper("sum", depth - 1)
                _, _, status, results = self.execute(entry, {"sum": sum_function()}, depth)
                self.assertEqual(status, "halt")
                self.assertEqual(results["kernel"]["return"], depth * (depth - 1) // 2)
                entry = wrapper("sum", depth)
                flat, symbols, status, results = self.execute(entry, {"sum": sum_function()}, depth)
                self.assertEqual(status, "stack_overflow")
                self.assertNotIn("kernel", results)
                self.assertIn("stack_overflow", symbols["functions"][0]["traps"].values())
                with self.assertRaisesRegex(RuntimeError, "stack_overflow"):
                    Interpreter([flat]).run("kernel")

    def test_mutual_non_tail_recursion(self):
        entry = wrapper("first", 6)
        library = {"first": sum_function("first", "second"), "second": sum_function("second", "first")}
        _, _, status, results = self.execute(entry, library)
        self.assertEqual(status, "halt")
        self.assertEqual(results["kernel"]["return"], 21)

    def test_configurable_depth_allows_deeper_non_tail_calls(self):
        _, _, status, results = self.execute(wrapper("sum", 11), {"sum": sum_function()}, depth=12)
        self.assertEqual(status, "halt")
        self.assertEqual(results["kernel"]["return"], 66)

    def test_invalid_return_selector_traps_instead_of_using_wrong_continuation(self):
        flat = lower_recursive(wrapper("sum", 0), {"sum": sum_function()}, max_depth=2)
        for b in flat["blocks"]:
            for ins in b["instrs"]:
                if ins["op"] == "copy" and ins["dst"].endswith(":return1"):
                    ins["a"] = C(-999)
        with self.assertRaisesRegex(RuntimeError, "invalid_return"):
            Interpreter([flat]).run("kernel")
        with tempfile.TemporaryDirectory() as out:
            compile_program([flat], out)
            _, _, status, results = run_dir(out)
        self.assertEqual(status, "invalid_return")
        self.assertNotIn("kernel", results)

    def test_tail_recursion_reuses_frame_beyond_depth_limit(self):
        recursive = sum_function("tail", "tail")
        recursive["params"] = ["n", "acc"]
        recursive["blocks"][1]["term"]["val"] = V("acc")
        recursive["blocks"][2]["instrs"] = [
            {"op": "sub", "dst": "next", "a": V("n"), "b": C(1)},
            {"op": "add", "dst": "new_acc", "a": V("acc"), "b": V("n")},
            {"op": "call", "dst": "answer", "func": "tail", "args": [V("next"), V("new_acc")]}]
        entry = wrapper("tail", 1000)
        entry["blocks"][0]["instrs"][0]["args"].append(C(0))
        flat, _, status, results = self.execute(entry, {"tail": recursive}, depth=1)
        self.assertEqual(status, "halt")
        self.assertEqual(results["kernel"]["return"], 500500)
        self.assertEqual(flat["recursion"]["frames"], 2)
        self.assertEqual(flat["recursion"]["tail_calls"], 1)

    def test_void_tail_recursion(self):
        recursive = sum_function("void_loop", "void_loop")
        recursive["blocks"][1]["term"]["val"] = None
        recursive["blocks"][2]["instrs"] = [
            {"op": "sub", "dst": "next", "a": V("n"), "b": C(1)},
            {"op": "call", "dst": None, "func": "void_loop", "args": [V("next")]}]
        recursive["blocks"][2]["term"]["val"] = None
        entry = wrapper("void_loop", 1000)
        entry["blocks"][0]["instrs"][0]["dst"] = None
        entry["blocks"][0]["term"]["val"] = C(42)
        _, _, status, results = self.execute(entry, {"void_loop": recursive}, depth=1)
        self.assertEqual(status, "halt")
        self.assertEqual(results["kernel"]["return"], 42)

    def test_nonrecursive_helper_and_recursive_return_sites_share_depth_safely(self):
        recursive = sum_function()
        recursive["blocks"][2]["instrs"].insert(0,
            {"op": "call", "dst": "saved", "func": "helper", "args": [V("n")]})
        recursive["blocks"][2]["instrs"][-1]["a"] = V("saved")
        helper = {"name": "helper", "params": ["n"], "arrays": {}, "entry": "E", "blocks": [
            {"name": "E", "instrs": [{"op": "mul", "dst": "v", "a": V("n"), "b": C(3)},
                                      {"op": "add", "dst": "v", "a": V("v"), "b": C(1)}],
             "term": {"kind": "ret", "val": V("v")}}]}
        _, _, status, results = self.execute(wrapper("sum", 4), {"sum": recursive, "helper": helper})
        self.assertEqual(status, "halt")
        self.assertEqual(results["kernel"]["return"], 34)

    def test_invalid_depth_configuration_is_rejected(self):
        for value in ("0", "-1", "65", "bad"):
            with self.subTest(value=value), patch.dict(os.environ, EOPPP_RECURSION_DEPTH=value):
                with self.assertRaisesRegex(V2Error, "EOPPP_RECURSION_DEPTH"):
                    inline_all(wrapper("sum", 1), {"sum": sum_function()})

    def test_runtime_limit_is_reported_and_cli_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            src = Path(temp) / "limited.c"
            src.write_text("int f(int n) { if(n<=0) return 0; return n+f(n-1); }\n"
                           "int kernel(void) { return f(2); } int main(void) { kernel(); return 0; }\n")
            with patch.dict(os.environ, EOPPP_RECURSION_DEPTH="2"):
                with patch("v2_difftest.native", side_effect=AssertionError("must not execute native on overflow")):
                    result = check_file(str(src))
                self.assertEqual(result["status"], "resource_limit", result)
                runner = Path(__file__).with_name("v2_difftest.py")
                proc = subprocess.run([sys.executable, str(runner), str(src), "--jobs", "1", "--quiet"],
                                      capture_output=True, text=True, timeout=30)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("[resource_limit]", proc.stdout)

    def test_native_c_recursion_fixture(self):
        source = Path(__file__).resolve().parents[1] / "gcc_eoppp/eoppp_v2_recursion.c"
        with patch.dict(os.environ, EOPPP_RECURSION_DEPTH="8"):
            result = check_file(str(source))
        self.assertEqual(result["status"], "match", result)
        self.assertEqual(result["functions"], 5)


if __name__ == "__main__":
    unittest.main()
