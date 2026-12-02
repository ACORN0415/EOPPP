"""Lower recursive call graphs to scalar frames and static GPC branches.

Tail calls within recursive SCCs reuse their frame. Other calls enter the next
depth; return selectors dispatch to the saved continuation at that depth.
No hardware stack, indirect branch or new ISA semantics are assumed.
"""

import copy
import os
from collections import deque

from .backend import V2Error
from .ir import instr_reads, term_reads


def call_graph(fn, library):
    functions = dict(library, **{fn["name"]: fn})
    graph = {n: {i["func"] for b in f["blocks"] for i in b["instrs"] if i["op"] == "call"}
             for n, f in functions.items()}
    reachable = {}
    for name in functions:
        seen, work = set(), list(graph[name])
        while work:
            n = work.pop()
            if n not in seen:
                seen.add(n)
                work.extend(graph.get(n, ()))
        reachable[name] = seen
    return functions, reachable


def has_recursion(fn, library):
    _, reachable = call_graph(fn, library)
    names = reachable[fn["name"]] | {fn["name"]}
    return any(n in reachable.get(n, ()) for n in names)


def tail_position(fn, block, index):
    """Trace only local copies and unconditional edges to a matching return."""
    blocks = {b["name"]: b for b in fn["blocks"]}
    call = block["instrs"][index]
    aliases, seen = {}, {block["name"]}

    def val(o):
        return aliases.get(o[1], tuple(o)) if o and o[0] == "var" else o

    instructions = block["instrs"][index + 1:]
    term = block["term"]
    while True:
        for ins in instructions:
            if ins["op"] != "copy":
                return False
            aliases[ins["dst"]] = val(ins["a"])
        if term["kind"] == "ret":
            result = val(term.get("val"))
            return result == (("var", call["dst"]) if call.get("dst") else None)
        if term["kind"] != "jump" or term["target"] in seen:
            return False
        seen.add(term["target"])
        b = blocks[term["target"]]
        instructions, term = b["instrs"], b["term"]


def lower_recursive(fn, library, max_depth=None):
    if max_depth is None:
        try:
            max_depth = int(os.environ.get("EOPPP_RECURSION_DEPTH", "8"))
        except ValueError:
            raise V2Error("EOPPP_RECURSION_DEPTH must be an integer") from None
    if not 1 <= max_depth <= 64:
        raise V2Error("EOPPP_RECURSION_DEPTH must be between 1 and 64")
    functions, reachable = call_graph(fn, library)
    prefix = "~call:"
    variables = {v for f in functions.values() for b in f["blocks"]
                 for i in b["instrs"] for v in instr_reads(i) + ([i["dst"]] if i.get("dst") else [])}
    variables.update(v for f in functions.values() for b in f["blocks"] for v in term_reads(b["term"]))
    while any(v.startswith(prefix) for v in variables):
        prefix += "_"
    result_var = prefix + "result"
    overflow, invalid = prefix + "stack_overflow", prefix + "invalid_return"
    pending, frames = deque(), set()
    blocks, arrays, continuations = [], {}, {}
    site_id = 0
    tail_calls = 0
    output = copy.deepcopy(fn)

    def frame_prefix(name, depth):
        return f"{prefix}{depth}:{name}:"

    def enqueue(name, depth):
        if name not in functions:
            raise V2Error(f"call to '{name}' which has no available body")
        if (name, depth) not in frames:
            frames.add((name, depth))
            pending.append((name, depth))
        return frame_prefix(name, depth) + functions[name]["entry"]

    entry = enqueue(fn["name"], 0)
    while pending:
        name, depth = pending.popleft()
        original = functions[name]
        pre = frame_prefix(name, depth)
        arrays.update(copy.deepcopy(original.get("arrays", {})))

        def operand(o):
            return ("var", pre + o[1]) if o and o[0] == "var" else o

        for b in original["blocks"]:
            current_name = pre + b["name"]
            instructions = []
            terminated = False
            for index, ins in enumerate(b["instrs"]):
                if ins["op"] != "call":
                    renamed = dict(ins)
                    if renamed.get("dst"):
                        renamed["dst"] = pre + renamed["dst"]
                    for key in ("a", "b", "index"):
                        if key in renamed:
                            renamed[key] = operand(renamed[key])
                    instructions.append(renamed)
                    continue
                callee_name = ins["func"]
                if callee_name not in functions:
                    raise V2Error(f"call to '{callee_name}' which has no available body")
                callee = functions[callee_name]
                if len(ins["args"]) != len(callee["params"]):
                    raise V2Error(f"call to '{callee_name}': argument count mismatch")
                recursive_edge = name in reachable.get(callee_name, ())
                same_return_type = (any(x["term"]["kind"] == "ret" and x["term"].get("val")
                                        for x in original["blocks"]) ==
                                    any(x["term"]["kind"] == "ret" and x["term"].get("val")
                                        for x in callee["blocks"]))
                tail = recursive_edge and same_return_type and tail_position(original, b, index)
                next_depth = depth if tail else depth + 1
                if next_depth > max_depth:
                    blocks.append({"name": current_name, "instrs": instructions,
                                   "term": {"kind": "jump", "target": overflow}})
                    terminated = True
                    break
                site_id += 1
                target = enqueue(callee_name, next_depth)
                callee_pre = frame_prefix(callee_name, next_depth)
                # Parallel parameter assignment matters for tail calls such as f(b,a,n-1).
                arguments = []
                for k, arg in enumerate(ins["args"]):
                    temp = f"{prefix}argument{site_id}.{k}"
                    instructions.append({"op": "copy", "dst": temp, "a": operand(arg)})
                    arguments.append(temp)
                for param, temp in zip(callee["params"], arguments):
                    instructions.append({"op": "copy", "dst": callee_pre + param, "a": ("var", temp)})
                if not tail:
                    cont = f"{prefix}continue{site_id}"
                    selector = f"{prefix}return{next_depth}"
                    instructions.append({"op": "copy", "dst": selector, "a": ("const", site_id)})
                    continuations.setdefault(next_depth, []).append((site_id, cont))
                else:
                    tail_calls += 1
                blocks.append({"name": current_name, "instrs": instructions,
                               "term": {"kind": "jump", "target": target}})
                if tail:
                    terminated = True
                    break
                current_name, instructions = cont, []
                if ins.get("dst"):
                    instructions.append({"op": "copy", "dst": pre + ins["dst"],
                                         "a": ("var", result_var)})
            if terminated:
                continue
            term = dict(b["term"])
            if term["kind"] == "jump":
                term["target"] = pre + term["target"]
            elif term["kind"] == "br":
                term.update(a=operand(term["a"]), b=operand(term["b"]),
                            t=pre + term["t"], f=pre + term["f"])
            elif depth == 0:
                term["val"] = operand(term.get("val"))
            else:
                if term.get("val"):
                    instructions.append({"op": "copy", "dst": result_var, "a": operand(term["val"])})
                term = {"kind": "jump", "target": f"{prefix}dispatch{depth}.0"}
            blocks.append({"name": current_name, "instrs": instructions, "term": term})

    for depth, sites in sorted(continuations.items()):
        for k, (token, cont) in enumerate(sites):
            blocks.append({"name": f"{prefix}dispatch{depth}.{k}", "instrs": [],
                           "term": {"kind": "br", "cmp": "==", "a": ("var", f"{prefix}return{depth}"),
                                    "b": ("const", token), "t": cont,
                                    "f": f"{prefix}dispatch{depth}.{k+1}" if k+1 < len(sites) else invalid}})
    for trap in (overflow, invalid):
        blocks.append({"name": trap, "instrs": [], "term": {"kind": "jump", "target": trap}})
    if len(blocks) > 10000:
        raise V2Error("recursive frame expansion exceeds 10000 blocks; reduce EOPPP_RECURSION_DEPTH")
    output.update(entry=entry, blocks=blocks, arrays=arrays, calls=[],
                  traps={overflow: "stack_overflow", invalid: "invalid_return"},
                  recursion={"max_call_depth": max_depth, "frames": len(frames), "tail_calls": tail_calls})
    return output
