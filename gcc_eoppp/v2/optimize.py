"""Conservative IR liveness, dead assignment removal and register sharing.

Array accesses remain in order: even an unused read advances an A-bank.
Constants, branch targets and array banks are allocated separately by the backend.
"""

import copy
from itertools import combinations

from .ir import instr_reads, successors, term_reads


PURE = {"copy", "add", "sub", "mul", "shl", "shr"}


def liveness(fn):
    blocks = {b["name"]: b for b in fn["blocks"]}
    uses, defs = {}, {}
    for name, b in blocks.items():
        used, defined = set(), set()
        for ins in b["instrs"]:
            used.update(set(instr_reads(ins)) - defined)
            if ins.get("dst"):
                defined.add(ins["dst"])
        used.update(set(term_reads(b["term"])) - defined)
        uses[name], defs[name] = used, defined
    incoming = {n: set() for n in blocks}
    outgoing = {n: set() for n in blocks}
    changed = True
    while changed:
        changed = False
        for name, b in reversed(list(blocks.items())):
            out = set().union(*(incoming[s] for s in successors(b["term"])))
            inn = uses[name] | (out - defs[name])
            if inn != incoming[name] or out != outgoing[name]:
                incoming[name], outgoing[name] = inn, out
                changed = True
    return incoming, outgoing


def reuse_registers(fn):
    fn = copy.deepcopy(fn)
    removed = 0
    while True:
        _, outgoing = liveness(fn)
        changed = False
        for b in fn["blocks"]:
            live = outgoing[b["name"]] | set(term_reads(b["term"]))
            kept = []
            for ins in reversed(b["instrs"]):
                dst = ins.get("dst")
                if ins["op"] in PURE and dst not in live:
                    removed += 1
                    changed = True
                    continue
                kept.append(ins)
                live = (live - {dst}) | set(instr_reads(ins))
            b["instrs"] = kept[::-1]
        if not changed:
            break

    incoming, outgoing = liveness(fn)
    graph = {}

    def clique(names):
        for n in names:
            graph.setdefault(n, set())
        for a, b in combinations(sorted(names), 2):
            graph[a].add(b)
            graph[b].add(a)

    for b in fn["blocks"]:
        live = outgoing[b["name"]] | set(term_reads(b["term"]))
        clique(live)
        for ins in reversed(b["instrs"]):
            dst = ins.get("dst")
            if dst:
                # Include dead load results: their writes must not clobber
                # another variable that survives this instruction.
                graph.setdefault(dst, set())
                for other in live - {dst}:
                    graph.setdefault(other, set()).add(dst)
                    graph[dst].add(other)
            reads = set(instr_reads(ins))
            clique(reads)
            live = (live - {dst}) | reads
        clique(incoming[b["name"]])
    colors = {}
    for name in sorted(graph, key=lambda n: (-len(graph[n]), n)):
        busy = {colors[n] for n in graph[name] if n in colors}
        color = 0
        while color in busy:
            color += 1
        colors[name] = color
    aliases = {n: f"~reg{c}" for n, c in colors.items()}

    def operand(o):
        return ("var", aliases[o[1]]) if o and o[0] == "var" else o

    for b in fn["blocks"]:
        for ins in b["instrs"]:
            if ins.get("dst"):
                ins["dst"] = aliases[ins["dst"]]
            for key in ("a", "b", "index"):
                if key in ins:
                    ins[key] = operand(ins[key])
        for key in ("a", "b", "val"):
            if key in b["term"]:
                b["term"][key] = operand(b["term"][key])
        b["instrs"] = [i for i in b["instrs"] if not
                       (i["op"] == "copy" and i["a"] == ("var", i["dst"]))]
    fn["params"] = [aliases.get(p, p) for p in fn.get("params", [])]
    return fn, aliases, {"variables_before": len(aliases),
                         "registers_after": len(set(aliases.values())), "dead_assignments": removed}
