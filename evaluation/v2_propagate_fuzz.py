#!/usr/bin/env python3
"""
v2_propagate_fuzz.py — v2/propagate.py 무작위 검증.

v2_ir_fuzz.py 의 구조적 무작위 IR 프로그램마다
  IR 인터프리터(원본)  vs  IR 인터프리터(propagate 뒤)  [반환값·배열 전체]
  원본이 스트림 검사(check_streams)를 통과하면 propagate 뒤도 통과하는지
  (--sim) propagate 뒤 IR → 백엔드 → 시뮬레이터 결과도 원본 인터프리터와 같은지
를 비교한다.

Usage: python3 v2_propagate_fuzz.py [N] [--seed S] [--sim]
"""

import argparse
import os
import random
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "gcc_eoppp"))
sys.path.insert(0, HERE)
from v2.ir import Interpreter                 # noqa: E402
from v2.propagate import propagate            # noqa: E402
from v2.streams import check_streams          # noqa: E402
from v2.backend import V2Error                # noqa: E402
from v2.program import compile_program        # noqa: E402
from v2.sim import run_dir                    # noqa: E402
from v2_ir_fuzz import make_program           # noqa: E402


def mutate(fn, rng):
    """shr·상수 비교·죽은 대입을 섞어 패스가 건드릴 거리를 늘린다."""
    for b in fn["blocks"]:
        for ins in b["instrs"]:
            if ins["op"] == "shl" and rng.random() < 0.5:
                ins["op"] = "shr"
        t = b["term"]
        if t["kind"] == "br" and rng.random() < 0.2:
            t["a"] = ("const", rng.randint(-3, 3))
    return fn


def run(fn):
    arrays = {a: list(info["init"]) + [0] * (info["size"] - len(info["init"]))
              for a, info in fn["arrays"].items()}
    it = Interpreter([fn], arrays, max_steps=200_000)
    try:
        r = it.run(fn["name"])
    except (RuntimeError, IndexError) as e:
        return ("error", str(e))
    return (r, it.arrays)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--sim", action="store_true")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    bad = streams_lost = sim_ok = sim_bad = sim_rej = 0
    shrink = [0, 0]
    for i in range(a.n):
        fn = make_program(rng, i)
        if i % 2:
            fn = mutate(fn, rng)
        ref = run(fn)
        if ref[0] == "error":
            continue
        p = propagate(fn)
        got = run(p)
        if got != ref:
            bad += 1
            if bad <= 5:
                print(f"[MISMATCH] p{i}: ref {ref[0]} got {got[0]}")
        try:
            check_streams(fn)
            try:
                check_streams(p)
            except V2Error as e:
                streams_lost += 1
                print(f"[STREAM LOST] p{i}: {e}")
        except V2Error:
            pass
        shrink[0] += sum(len(b["instrs"]) + 1 for b in fn["blocks"])
        shrink[1] += sum(len(b["instrs"]) + 1 for b in p["blocks"])
        if a.sim:
            with tempfile.TemporaryDirectory() as d:
                try:
                    compile_program([p], d)
                except V2Error:
                    sim_rej += 1
                    continue
                m, sym, status, res = run_dir(d)
                r = res.get(p["name"], {})
                out = r.get("arrays", {}).get("out", [])
                good = (status == "halt" and r.get("return") == ref[0]
                        and out == ref[1]["out"][:len(out)])
                sim_ok += good
                sim_bad += not good
    print(f"programs {a.n}: interpreter mismatches {bad}, stream acceptance lost {streams_lost}, "
          f"IR size {shrink[0]} -> {shrink[1]}")
    if a.sim:
        print(f"sim: match {sim_ok}, mismatch {sim_bad}, backend rejected {sim_rej}")
    return int(bool(bad or streams_lost or sim_bad))


if __name__ == "__main__":
    sys.exit(main())
