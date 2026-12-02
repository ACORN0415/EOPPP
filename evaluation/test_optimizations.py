"""Semantic and capacity regressions for the optional v2 optimizations."""

import copy
import json
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gcc_eoppp"))
from v2.backend import FunctionBackend, PlacementError, V2Error
from v2.ir import CMP, Interpreter, wrap32
from v2.optimize import reuse_registers
from v2.program import compile_program
from v2.ranges import MAX, MIN, TOP, bounds, refine, safe_comparisons, transfer
from v2.sim import Machine, read_mif, run_dir
from hardware_smoke import generate
from test_regressions import comparison_program


V = lambda n: ("var", n)
C = lambda n: ("const", n)


class OptimizationRegressions(unittest.TestCase):
    def execute(self, fn, enabled):
        with tempfile.TemporaryDirectory() as out, patch.dict(os.environ, EOPPP_V2_OPT=enabled):
            symbols = compile_program([fn], out)
            machine, _, status, results = run_dir(out)
            self.assertEqual(status, "halt")
            self.assertEqual(machine.warnings, [])
            return results[fn["name"]], symbols["functions"][0]

    def test_hardware_probes_roundtrip_mif(self):
        with tempfile.TemporaryDirectory() as out:
            manifest = generate(out)
            self.assertEqual(len(manifest), 8)
            for case in manifest:
                expected_path = Path(case["expected"])
                expected = json.loads(expected_path.read_text())
                initial = {int(c): v for c, v in expected["initial_abanks"].items()}
                machine = Machine(read_mif(expected_path.parent / "total_program_z.mif"),
                                  read_mif(expected_path.parent / "total_program_y.mif"), initial)
                self.assertEqual(machine.run(expected["max_cycles"], expected["halt_gpc"]),
                                 expected["expected_status"], case["name"])
                self.assertEqual(machine.gpc, expected["expected_gpc"])
                self.assertEqual(machine.warnings, [])
                for key, source in (("registers", machine.X), ("addresses", machine.addr), ("abanks", machine.A)):
                    for core, value in expected.get(key, {}).items():
                        self.assertEqual(source[int(core)], value, (case["name"], key, core))

    def test_disjoint_variables_fit_after_reuse(self):
        instructions = [{"op": "copy", "dst": "v0", "a": C(3)}]
        instructions += [{"op": "add", "dst": f"v{i}", "a": V(f"v{i-1}"), "b": C(1)}
                         for i in range(1, 301)]
        fn = {"name": "chain", "params": [], "arrays": {}, "entry": "E", "blocks": [
            {"name": "E", "instrs": instructions, "term": {"kind": "ret", "val": V("v300")}}]}
        original = copy.deepcopy(fn)
        result, symbols = self.execute(fn, "on")
        self.assertEqual(result["return"], 303)
        self.assertEqual(symbols["allocation"]["registers_after"], 1)
        self.assertLess(symbols["cores_used"], 10)
        self.assertEqual(fn, original)
        with self.assertRaisesRegex(V2Error, "cores"):
            self.execute(fn, "off")

    def test_original_allocation_is_used_if_reuse_cannot_be_placed(self):
        fn = {"name": "fallback", "params": [], "arrays": {}, "entry": "E", "blocks": [
            {"name": "E", "instrs": [{"op": "copy", "dst": "x", "a": C(42)}],
             "term": {"kind": "ret", "val": V("x")}}]}
        place = FunctionBackend.place

        def failing_optimized_place(backend, blocks):
            if backend.optimize:
                raise PlacementError("synthetic mesh failure")
            return place(backend, blocks)

        with patch.object(FunctionBackend, "place", failing_optimized_place):
            result, symbols = self.execute(fn, "on")
        self.assertEqual(result["return"], 42)
        self.assertEqual(symbols["optimization_fallback"], "synthetic mesh failure")

    def test_simultaneously_live_values_remain_distinct(self):
        instructions = [{"op": "copy", "dst": f"v{i}", "a": C(i + 1)} for i in range(140)]
        instructions.append({"op": "copy", "dst": "sum", "a": C(0)})
        instructions += [{"op": "add", "dst": "sum", "a": V("sum"), "b": V(f"v{i}")}
                         for i in range(140)]
        fn = {"name": "live", "params": [], "entry": "E", "blocks": [
            {"name": "E", "instrs": instructions, "term": {"kind": "ret", "val": V("sum")}}]}
        _, aliases, stats = reuse_registers(fn)
        self.assertEqual(len({aliases[f"v{i}"] for i in range(140)}), 140)
        self.assertGreaterEqual(stats["registers_after"], 140)

    def test_loop_carried_swap_and_shared_return_register(self):
        for count in (0, 1, 2, 7, 8):
            with self.subTest(iterations=count):
                fn = {"name": "swap", "params": [], "arrays": {}, "entry": "E", "blocks": [
                    {"name": "E", "instrs": [
                        {"op": "copy", "dst": "a", "a": C(1)},
                        {"op": "copy", "dst": "b", "a": C(2)},
                        {"op": "copy", "dst": "i", "a": C(0)}],
                     "term": {"kind": "jump", "target": "H"}},
                    {"name": "H", "instrs": [], "term": {"kind": "br", "cmp": "<",
                     "a": V("i"), "b": C(count), "t": "B", "f": "R"}},
                    {"name": "B", "instrs": [
                        {"op": "copy", "dst": "temp", "a": V("a")},
                        {"op": "copy", "dst": "a", "a": V("b")},
                        {"op": "copy", "dst": "b", "a": V("temp")},
                        {"op": "add", "dst": "i", "a": V("i"), "b": C(1)}],
                     "term": {"kind": "jump", "target": "H"}},
                    {"name": "R", "instrs": [
                        {"op": "mul", "dst": "r", "a": V("a"), "b": C(10)},
                        {"op": "add", "dst": "r", "a": V("r"), "b": V("b")}],
                     "term": {"kind": "ret", "val": V("r")}}]}
                expected = Interpreter([fn]).run("swap")
                for mode in ("on", "off"):
                    self.assertEqual(self.execute(fn, mode)[0]["return"], expected)

    def test_dead_load_still_advances_stream_without_clobbering_output(self):
        fn = comparison_program("<", [MIN, 0, MAX], [MAX, 0, MIN])
        fn["arrays"]["unused"] = {"size": 3, "init": [1, 2, 3]}
        store = next(b for b in fn["blocks"] if b["name"] == "S")
        store["instrs"].insert(0, {"op": "load", "dst": "dead", "array": "unused", "index": V("i")})
        allocated, _, _ = reuse_registers(fn)
        self.assertTrue(any(i["op"] == "load" and i["array"] == "unused"
                            for b in allocated["blocks"] for i in b["instrs"]))
        self.assertEqual(self.execute(fn, "on")[0]["arrays"]["out"], [1, 0, 0])

    def test_loop_bound_uses_fast_compare_but_arbitrary_inputs_do_not(self):
        fn = comparison_program("<", [MIN, MAX], [MAX, MIN])
        safe = safe_comparisons(fn)
        self.assertIn("H", safe)
        self.assertNotIn("B", safe)

    def test_wrapping_counter_does_not_get_an_unsafe_fast_compare(self):
        fn = {"name": "wrap", "params": [], "entry": "E", "blocks": [
            {"name": "E", "instrs": [{"op": "copy", "dst": "i", "a": C(MAX)}],
             "term": {"kind": "jump", "target": "H"}},
            {"name": "H", "instrs": [], "term": {"kind": "br", "cmp": ">", "a": V("i"),
             "b": C(0), "t": "B", "f": "R"}},
            {"name": "B", "instrs": [{"op": "add", "dst": "i", "a": V("i"), "b": C(1)}],
             "term": {"kind": "jump", "target": "H"}},
            {"name": "R", "instrs": [], "term": {"kind": "ret", "val": V("i")}}]}
        self.assertNotIn("H", safe_comparisons(fn))
        self.assertEqual(self.execute(fn, "on")[0]["return"], MIN)

    def test_interval_arithmetic_contains_wrapped_concrete_results(self):
        rng = random.Random(42)
        edge = [MIN, MIN + 1, -1, 0, 1, MAX - 1, MAX]
        for _ in range(100):
            lo, hi = sorted(rng.sample(edge, 2))
            blo, bhi = sorted(rng.sample(edge, 2))
            for op in ("add", "sub", "mul", "shl", "shr"):
                state = {"a": (lo, hi), "b": (blo, bhi)}
                if op in ("shl", "shr"):
                    k = rng.randrange(32)
                    state["b"] = (k, k)
                result = transfer(state, {"op": op, "dst": "r", "a": V("a"), "b": V("b")}).get("r", TOP)
                for a in (lo, hi, (lo + hi) // 2):
                    for b in state["b"]:
                        value = {"add": lambda: a + b, "sub": lambda: a - b, "mul": lambda: a * b,
                                 "shl": lambda: a << b, "shr": lambda: a >> b}[op]()
                        self.assertLessEqual(result[0], wrap32(value))
                        self.assertGreaterEqual(result[1], wrap32(value))

    def test_branch_refinement_preserves_all_satisfying_samples(self):
        for cmp, predicate in CMP.items():
            for truth in (True, False):
                state = {"a": (MIN, MAX), "b": (-1, 1)}
                refined = refine(state, {"cmp": cmp, "a": V("a"), "b": V("b")}, truth)
                for a in (MIN, -2, -1, 0, 1, 2, MAX):
                    for b in (-1, 0, 1):
                        if predicate(a, b) == truth:
                            self.assertIsNotNone(refined)
                            for name, value in (("a", a), ("b", b)):
                                interval = bounds(refined, V(name))
                                self.assertLessEqual(interval[0], value)
                                self.assertGreaterEqual(interval[1], value)


if __name__ == "__main__":
    unittest.main()
