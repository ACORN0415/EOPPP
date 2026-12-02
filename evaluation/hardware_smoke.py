#!/usr/bin/env python3
"""Generate small MIF probes with manually specified hardware expectations.

These validate the assumed simulator model, not an attached FPGA. A board/RTL
runner should load both MIF banks plus initial_abanks, run to halt_gpc (or the
specified cycle limit), and compare the selected registers, addresses and banks.
"""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gcc_eoppp"))
from v2.program import write_mif
from v2.sim import Machine


ADD, GTZ, EQZ, NEQZ, SMT, SRSH, LXY = 0, 2, 1, 4, 8, 10, 31
HOLD, RD, WR, INC, MEM = 1 << 11, 1 << 12, 1 << 13, 1 << 14, 1 << 6


def mask(dst, *sources):
    return sum(1 << (16 + s - dst) for s in sources)


def probes():
    return [
        {"name": "signed_shift", "assumptions": ["M6: arithmetic SRSH"],
         "init": {0: -3, 1: -(1 << 31), 2: (1 << 31) - 1},
         "rows": [{0: (SRSH, 1), 1: (SRSH, 31), 2: (SRSH, 31)}],
         "registers": {0: -2, 1: -1, 2: 0}},
        {"name": "multiply_low32", "assumptions": ["M6: low 32 bits of signed SMT"],
         "init": {0: (1 << 31) - 1, 1: -(1 << 31)},
         "rows": [{0: (SMT, 2), 1: (SMT, 2)}], "registers": {0: -2, 1: 0}},
        {"name": "old_values_and_retention", "assumptions": ["M1", "M5"],
         "init": {0: 17, 1: -4},
         "rows": [{2: (ADD, mask(2, 0, 1))},
                  {0: (LXY, 99), 3: (ADD, mask(3, 2)), 4: (ADD, mask(4, 0))}],
         "registers": {0: 99, 1: -4, 2: 13, 3: 13, 4: 17}},
        {"name": "complementary_forward_branches", "assumptions": ["M2", "M3", "M4", "M8"],
         "init": {0: 0, 10: 4, 11: 2, 12: 6, 13: 8},
         "rows": [{10: (EQZ | HOLD, mask(10, 0)), 11: (NEQZ | HOLD, mask(11, 0))},
                  {2: (LXY, -777)}, {2: (LXY, -777)}, {2: (LXY, 42), 0: (LXY, 1)},
                  {12: (EQZ | HOLD, mask(12, 0)), 13: (NEQZ | HOLD, mask(13, 0))},
                  {2: (LXY, -888)}, {2: (LXY, -888)}, {3: (LXY, 99)}],
         "registers": {2: 42, 3: 99, 10: 4, 11: 2, 12: 6, 13: 8}},
        {"name": "backward_branch", "assumptions": ["M2", "M3", "M4"],
         "init": {0: 3, 1: -1, 10: 1, 11: 3},
         "rows": [{0: (ADD, mask(0, 0, 1))},
                  {10: (GTZ | HOLD, mask(10, 0)), 11: (EQZ | HOLD, mask(11, 0))}],
         "registers": {0: 0, 10: 1, 11: 3}},
        {"name": "no_branch_fires_hold", "assumptions": ["M2: no true branch repeats the row"],
         "init": {0: 0, 10: 2}, "rows": [{10: (GTZ | HOLD, mask(10, 0))}],
         "registers": {0: 0, 10: 2}, "status": "timeout", "gpc": 1, "max_cycles": 5},
        {"name": "stream_read_and_lxy_reset", "assumptions": ["M7", "M7a"],
         "init": {}, "initial_abanks": {0: [11, 22]},
         "rows": [{0: (ADD | MEM | RD | INC, 1 << 16)},
                  {1: (ADD, mask(1, 0)), 2: (ADD, mask(2, 0))},
                  {0: (ADD | MEM | RD | INC, 1 << 16)}, {0: (LXY, 0)},
                  {0: (ADD | MEM | RD | INC, 1 << 16)}],
         "registers": {0: 11, 1: 11, 2: 11}, "addresses": {0: 1}},
        {"name": "stream_write", "assumptions": ["M7"], "init": {0: 7},
         "initial_abanks": {1: [0, 0, 0]},
         "rows": [{1: (ADD | RD | WR | INC, mask(1, 0))}, {0: (LXY, 9)},
                  {1: (ADD | RD | WR | INC, mask(1, 0))}],
         "registers": {0: 9, 1: 9}, "addresses": {1: 2}, "abanks": {1: [7, 9, 0]}},
    ]


def generate(out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    for probe in probes():
        rows = probe["rows"]
        halt = len(rows) + 1
        initial = dict(probe["init"])
        initial[125] = halt
        words = {c: (LXY, initial.get(c, 0), "initialize") for c in range(128)}
        for g, row in enumerate(rows + [{125: (GTZ | HOLD, 1 << 16)}], 1):
            for c in range(128):
                z, y = row.get(c, (ADD, 1 << 16))
                words[g * 128 + c] = (z, y, probe["name"])
        machine = Machine({a: z for a, (z, y, _) in words.items()},
                          {a: y & 0xffffffff for a, (z, y, _) in words.items()},
                          probe.get("initial_abanks"))
        limit = probe.get("max_cycles", 100)
        status = machine.run(max_cycles=limit, halt_gpc=halt)
        assert status == probe.get("status", "halt"), (probe["name"], status)
        assert machine.gpc == probe.get("gpc", halt), probe["name"]
        assert not machine.warnings, machine.warnings
        for key, source in (("registers", machine.X), ("addresses", machine.addr), ("abanks", machine.A)):
            for core, expected in probe.get(key, {}).items():
                assert source[core] == expected, (probe["name"], key, core, source[core], expected)
        target = out_dir / probe["name"]
        target.mkdir(parents=True, exist_ok=True)
        for bank in ("Z", "Y"):
            write_mif(target / f"total_program_{bank.lower()}.mif", words, halt + 1, bank)
        expected = {k: v for k, v in probe.items() if k not in ("rows", "init")}
        expected.update(halt_gpc=halt, expected_cycles=machine.cycles,
                        expected_gpc=machine.gpc, expected_status=status,
                        max_cycles=limit, initial_abanks=probe.get("initial_abanks", {}))
        (target / "expected.json").write_text(json.dumps(expected, indent=2) + "\n")
        manifest.append({"name": probe["name"], "expected": str(target / "expected.json")})
    (out_dir / "manifest.json").write_text(json.dumps({
        "validation": "simulator only; FPGA/RTL execution required",
        "instructions": "Load Z/Y and initial_abanks, start GPC=0, stop before halt_gpc or at max_cycles. Compare signed X, A addresses and A contents.",
        "cases": manifest}, indent=2) + "\n")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()
    print(f"generated and checked {len(generate(args.out_dir))} probes in {args.out_dir}")
