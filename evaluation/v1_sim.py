#!/usr/bin/env python3
"""
v1_sim.py — EOPPP v1.0 MIF 시뮬레이터 (v1 MIF 정답 확인 장치)

출발점: 2.0 브랜치 gcc_eoppp/v2/sim.py (가정 M1–M8). v1 저장소 안에서 독립적으로 동작하며
2.0 코드를 import 하지 않는다. v1 생성기(generator.py)가 쓰는 Z 제어 비트·연산을 아래
가정 목록(V1-A*)대로 실행한다. 가정의 근거와 확신도는 docs/v1_mif_oracle.md 에 표로 정리했다.

확신도 표기:  [문서] 백서·정책 문서·코드 주석에 의미가 적혀 있음
              [의도] 문서에는 없고 v1 생성기의 코드 생성 의도(주석·구성)로 추정
              [미확인] 근거 없음. 시뮬레이션에 필요해서 생성기 의도를 따라 둔 가정 (옵션으로 대안 제공)

  V1-A1  [문서]  한 클럭에 GPC 값 g의 행 하나를 실행한다. 코어 c는 주소 g*128+c 의 Z/Y를 실행한다.
                 모든 코어는 이전 클럭 끝의 X를 읽고 결과를 클럭 끝에 쓴다 (예외: V1-A7).
                 (백서 §4.3 p.35-36, §4.7 p.41 "addition/multiplication 1 cycle"; generator.py 375행)
  V1-A2  [문서]  LXY(0x1F): X ← Y. (eoppp_zcode.py ZOp.LXY "Y → X 직접 로드 (Init GPC 전용)")
  V1-A3  [문서]  ADD(0x00): X ← Σ X[s], s = c + b − 16 (Y 비트 b, 0≤b≤31), 32비트 wrap.
                 Z=0,Y=0 코어는 X ← 0. (백서 §4.5 p.37-38 32-input Adder Network; eoppp_zcode.add_mask)
                 32비트 wrap 은 [미확인] (MIF WIDTH=32 에서 추정).
  V1-A4  [의도]  분기(EQZ/GTZ/NEQZ/GTEZ … + BRGPC_HOLD): Σ(V1-A3)를 시험한다. 참이면 다음 GPC는
                 그 분기 코어의 X(= 초기화 행에서 LXY로 넣은 outLoop GPC). 분기 코어의 X는 바뀌지 않는다.
                 행에 분기 코어가 있는데 아무것도 참이 아니면 같은 행을 반복, 분기 코어가 없으면 g+1.
                 (generator.py _add_exit_core/_pass_cond 주석, 정책 문서 B4; 2.0 M2/M3; 수작업 MIF
                  ydmem4096x32-1.mif 의 Fibonacci 조건 코어 초기값 = outLoop GPC)
  V1-A5  [문서/미확인] 같은 행에서 분기 코어 둘 이상이 참: 백서 §4.7 p.41 은 32-condition 분기를
                 Priority Encoder + MUX 로 처리한다고만 쓰고 우선순위는 적지 않았다. v1은 한 함수의
                 모든 분기 목표가 같은 outLoop 이므로 목표가 같으면 그 목표로, 다르면 UnsupportedSemantics.
  V1-A6  [의도]  SUM_NEG(비트 8) + 분기: 시험의 **여집합**. GTEZ+SUM_NEG ≡ Σ<0 (LTZ), GTZ+SUM_NEG ≡ Σ≤0 (LEZ).
                 (정책 문서 B3 "LTZ, LEZ 직접 사용 금지: GEZ, GTZ + SUM_NEG로 변환", generator.py
                  _pass_cond COND_OP_MAP). 대안 --sum-neg=negate: 시험을 −Σ 에 적용.  확신도: 미확인.
  V1-A7  [의도]  A-bank 읽기 코어(ADD + XD_MEM + A_BANK_RD, 주소 모드 01=증가): 그 행이 실행될 때마다
                 자기 A-bank 의 현재 주소 원소를 읽고 주소 +1. 읽은 값은 **같은 클럭**에 다른 코어가
                 소스로 볼 수 있다 (XD_MEM: 메모리 → XD 출력). 이후 X에도 남는다.
                 (generator.py 375-378행 "배열 로드 → A-bank 스트림 값"(이번 반복 값), _apply_generic_streams,
                  MAC pSt 주석: 입력 pSt1 → 곱 pSt2 → store pSt3 → 트리)
  V1-A8  [의도]  A-bank 쓰기 코어(ADD + A_BANK_RD + A_BANK_WR, 모드 01): X ← Σ, 그리고 같은 값을
                 자기 A-bank 현재 주소에 쓰고 주소 +1. (XD_MEM 없는 A_BANK_RD 는 X 에 영향 없음)
  V1-A9  [문서/의도] A-bank 주소 모드 Z[15:14]: 00=주소 0, 01=+1, 10=ALU 값(미사용→Unsupported), 11=유지.
                 모드는 행이 실행될 때 적용되므로 초기화 행의 LXY(Z=0x001F, 모드 00)는 주소를 0으로 만든다.
                 (eoppp_zcode.py ZCtrl.A_ADDR_*) 접근 뒤에 모드를 적용한다(사후 증가)는 것은 [의도].
  V1-A10 [하네스] 함수에 들어갈 때(gpc_start 진입) 외부 로더가 그 함수의 배열 A-bank 를 C 초기값
                 (또는 시험 입력)으로 채운다. 함수 사이 배열 전달은 모델링하지 않는다. (2.0 M7a 와 같음)
  V1-A11 [미확인/의도] SUM_NEG + ADD(뺄셈): MIF 의 Y-마스크는 소스 순서를 담지 못해 어느 소스를 빼는지
                 MIF 만으로는 정할 수 없다. 기본(--sum-neg=intent)은 symbols.json 의 sum_neg_intent
                 (생성기 의도: op1 − op2)를 따른다. 대안 --sum-neg=negate: X ← −Σ ("합산 부호 반전",
                 eoppp_zcode.py 주석 문자 그대로).
  V1-A12 [의도]  SMT(0x08, XX_LEFT_XD 없음): X ← low32(X × s32(Y)). (eoppp_zcode "부호 곱셈";
                 generator 일반 경로 'x = x * k'는 자기 코어 × 상수)
  V1-A13 [문서/의도] SRSH(0x0A): X ← X >> (Y&31) 산술, LSH(0x0B): X ← low32(X << (Y&31)).
                 (eoppp_zcode "부호 우시프트", "좌시프트")
  V1-A14 [의도/미확인] MAC 곱 코어 SMT + XX_LEFT_XD + Y_LEFT_XD: 피승수 = 왼쪽 코어(c−1)의 이전 X,
                 승수 = 자기 Y(계수). Y_LEFT_XD("왼쪽 코어 XD → Y")는 Y 가 계수인 것과 충돌하므로 무시한다.
                 곱의 크기: 기본 --mac=q31 은 (a×h)>>31 (Q31, 32비트 코어), 대안 --mac=wide 는 정확한 곱과
                 정확한 합, 루트가 A-bank 에 쓸 때 >>31. C 원본의 '>> 31'이 MIF 어디에도 없으므로 미확인.
  V1-A15 [의도]  MAC store 코어 ADD + XX_LEFT_XD: X ← 왼쪽 코어(c−1)의 이전 X (Y-마스크의 자기 비트는 무시).
                 (2.0 sim "1.0 MAC store 코어"; generator _pass_mac_pipeline)
  V1-A16 [하네스] 모든 Z/Y가 0인 행에 도달하거나 symbols.json 의 halt_gpc 에 도달하면 정지.
                 MIF 에 없는 행(주소 범위 밖)으로 가면 invalid_gpc.
  V1-A17 [의도]  반환값: 함수의 op 행을 벗어나는 순간 symbols.json return.core 코어의 X (또는 상수).
                 (generator._locate_return_value: "held in rN at loop exit")
  미사용  MESH_RIGHT(5), WRITE_EN(10), UMT, BAND/BXOR/BOR/BNOT, LTZ/LTEZ: v1 생성기가 내지 않는다.
          만나면 UnsupportedSemantics.

Usage:
  python3 v1_sim.py <eflow_out 폴더> [--sum-neg intent|negate] [--mac q31|wide] [--max-cycles N]
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

ADD, EQZ, GTZ, LTZ, NEQZ, LTEZ, GTEZ = 0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06
SMT, UMT, SRSH, LSH, LXY = 0x08, 0x09, 0x0A, 0x0B, 0x1F
MESH_RIGHT, XD_MEM, Y_LEFT_XD, SUM_NEG = 1 << 5, 1 << 6, 1 << 7, 1 << 8
XX_LEFT_XD, WRITE_EN, HOLD, A_RD, A_WR = 1 << 9, 1 << 10, 1 << 11, 1 << 12, 1 << 13

BRANCH_TEST = {
    EQZ: lambda s: s == 0, GTZ: lambda s: s > 0,
    NEQZ: lambda s: s != 0, GTEZ: lambda s: s >= 0,
}


class UnsupportedSemantics(Exception):
    """가정 V1-A1..A17 밖의 구성."""


def s32(x):
    return ((int(x) + (1 << 31)) % (1 << 32)) - (1 << 31)


def read_mif(path):
    words = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*(\d+)\s*:\s*([0-9a-fA-F]+)\s*;", line)
        if m:
            words[int(m.group(1))] = int(m.group(2), 16)
    return words


class Machine:
    def __init__(self, z, y, sum_neg="intent", mac="q31", neg_intent=None):
        self.Z, self.Y = z, y
        self.n_rows = (max(z) // 128 + 1) if z else 0
        self.X = [0] * 128
        self.A = {}
        self.addr = [0] * 128
        self.gpc = 0
        self.cycles = 0
        self.sum_neg = sum_neg
        self.mac = mac
        # {(gpc, core): {"plus": [...], "minus": [...]}}  (V1-A11, 생성기 의도)
        self.neg_intent = neg_intent or {}
        self.used = set()           # 실행된 (구성 이름) 집합 → 어떤 가정에 의존했는지 기록

    def row_is_empty(self, g):
        return all(self.Z.get(g * 128 + c, 0) == 0 and self.Y.get(g * 128 + c, 0) == 0
                   for c in range(128))

    def _addr_step(self, c, z, g):                                    # [V1-A9]
        mode = (z >> 14) & 3
        if mode == 0:
            self.addr[c] = 0
        elif mode == 1:
            self.addr[c] += 1
        elif mode == 2:
            raise UnsupportedSemantics(f"GPC {g} r{c}: A-bank address mode 10 (ALU) not modelled")

    def _decode(self, g):
        """행 g 를 한 번만 해석해 (활성 코어 목록, 0 이 되는 코어 목록, 분기 있음)으로 캐시한다."""
        rows = self.__dict__.setdefault("_rows", {})
        if g in rows:
            return rows[g]
        reads, ops, zeros = [], [], []
        has_branch = False
        for c in range(128):
            z = self.Z.get(g * 128 + c, 0)
            y = self.Y.get(g * 128 + c, 0)
            op = z & 0x1F
            if z == 0 and y == 0:
                zeros.append(c)                                       # [V1-A3] ADD, 빈 마스크 → 0
                continue
            if z & (MESH_RIGHT | WRITE_EN):
                raise UnsupportedSemantics(f"GPC {g} r{c}: control bits {z:#06x} (MESH_RIGHT/WRITE_EN)")
            srcs = [c + b - 16 for b in range(32) if (y >> b) & 1 and 0 <= c + b - 16 < 128]
            if op == LXY:                                             # [V1-A2]
                ops.append(("lxy", c, z, s32(y)))
            elif op <= GTEZ:
                if z & XD_MEM:                                        # [V1-A7]
                    if op != ADD or not z & A_RD or z & (A_WR | XX_LEFT_XD | SUM_NEG | HOLD):
                        raise UnsupportedSemantics(f"GPC {g} r{c}: XD_MEM combination {z:#06x}")
                    reads.append((c, z))
                    ops.append(("keep_read", c, z, None))
                elif op != ADD:                                       # [V1-A4]
                    if not z & HOLD:
                        raise UnsupportedSemantics(f"GPC {g} r{c}: compare without BRGPC_HOLD")
                    if op not in BRANCH_TEST:
                        raise UnsupportedSemantics(f"GPC {g} r{c}: branch opcode {op:#04x} (LTZ/LTEZ unused by v1)")
                    if z & (XX_LEFT_XD | A_WR | A_RD | Y_LEFT_XD):
                        raise UnsupportedSemantics(f"GPC {g} r{c}: branch with {z:#06x}")
                    has_branch = True
                    ops.append(("branch", c, z, (op, srcs)))
                else:
                    if z & (HOLD | Y_LEFT_XD):
                        raise UnsupportedSemantics(f"GPC {g} r{c}: ADD with {z:#06x}")
                    if z & A_RD and not z & A_WR:
                        raise UnsupportedSemantics(f"GPC {g} r{c}: A_BANK_RD without XD_MEM/A_BANK_WR")
                    if z & A_WR and not z & A_RD:
                        raise UnsupportedSemantics(f"GPC {g} r{c}: A_BANK_WR without A_BANK_RD")
                    if z & XX_LEFT_XD:                                # [V1-A15]
                        if z & SUM_NEG:
                            raise UnsupportedSemantics(f"GPC {g} r{c}: XX_LEFT_XD with SUM_NEG")
                        ops.append(("store", c, z, None))
                    elif z & SUM_NEG:                                 # [V1-A11]
                        if self.sum_neg == "negate":
                            coef = [(s, -1) for s in srcs]
                        else:
                            intent = self.neg_intent.get((g, c))
                            if intent is None:
                                raise UnsupportedSemantics(
                                    f"GPC {g} r{c}: SUM_NEG subtraction without generator intent")
                            minus, plus = set(intent.get("minus", [])), set(intent.get("plus", []))
                            if minus & plus:
                                raise UnsupportedSemantics(
                                    f"GPC {g} r{c}: SUM_NEG with the same core as minuend and subtrahend")
                            coef = [(s, -1 if s in minus else 1) for s in srcs]
                        ops.append(("sum", c, z, coef))
                    else:
                        ops.append(("sum", c, z, [(s, 1) for s in srcs]))
            elif op in (SMT, SRSH, LSH):
                if z & (SUM_NEG | HOLD | A_RD | A_WR | XD_MEM):
                    raise UnsupportedSemantics(f"GPC {g} r{c}: non-summation op with {z:#06x}")
                if z & XX_LEFT_XD:                                    # [V1-A14]
                    if op != SMT:
                        raise UnsupportedSemantics(f"GPC {g} r{c}: XX_LEFT_XD on opcode {op:#04x}")
                    ops.append(("mac_mult", c, z, s32(y)))
                elif z & Y_LEFT_XD:
                    raise UnsupportedSemantics(f"GPC {g} r{c}: Y_LEFT_XD without XX_LEFT_XD")
                else:                                                 # [V1-A12], [V1-A13]
                    ops.append(({SMT: "smt", SRSH: "srsh", LSH: "lsh"}[op], c, z, y))
            else:
                raise UnsupportedSemantics(f"GPC {g} r{c}: opcode {op:#04x}")
        rows[g] = (reads, ops, zeros, has_branch)
        return rows[g]

    def step(self):
        g = self.gpc
        reads, ops, zeros, has_branch = self._decode(g)
        old = self.X
        vis = old if not reads else list(old)
        new = list(old)
        wide = self.mac == "wide" and g in self._mac_gpcs     # [V1-A14] wide 는 MAC 함수 행에만
        used = self.used
        # [V1-A7] A-bank 읽기는 같은 클럭에 보인다: 먼저 읽는다
        for c, z in reads:
            bank = self.A.get(c, [])
            a = self.addr[c]
            vis[c] = s32(bank[a]) if a < len(bank) else 0
            used.add("A-bank read")
            self._addr_step(c, z, g)
        for c in zeros:
            new[c] = 0
        fired = []
        for kind, c, z, arg in ops:
            if kind == "sum":
                res = sum(vis[s] * k for s, k in arg)
                if z & SUM_NEG:
                    used.add("SUM_NEG(sub)")
            elif kind == "keep_read":
                new[c] = vis[c]
                continue
            elif kind == "lxy":
                new[c] = arg
                self._addr_step(c, z, g)
                continue
            elif kind == "branch":
                op, srcs = arg
                res = s32(sum(vis[s] for s in srcs))
                if z & SUM_NEG:                                       # [V1-A6]
                    used.add("SUM_NEG(branch)")
                    ok = BRANCH_TEST[op](s32(-res)) if self.sum_neg == "negate" else not BRANCH_TEST[op](res)
                else:
                    ok = BRANCH_TEST[op](res)
                used.add("branch")
                if ok:
                    fired.append(c)
                continue                                              # X 유지
            elif kind == "store":
                used.add("XX_LEFT_XD(store)")
                res = vis[c - 1] if c > 0 else 0
            elif kind == "mac_mult":
                used.add("MAC mult (SMT+XX_LEFT_XD+Y_LEFT_XD)")
                prod = (vis[c - 1] if c > 0 else 0) * arg
                new[c] = prod if wide else s32(prod >> 31)
                continue
            elif kind == "smt":
                used.add("SMT")
                new[c] = s32(s32(vis[c]) * s32(arg))
                continue
            elif kind == "srsh":
                used.add("SRSH")
                new[c] = s32(s32(vis[c]) >> (arg & 31))
                continue
            else:  # lsh
                used.add("LSH")
                new[c] = s32(s32(vis[c]) << (arg & 31))
                continue
            res = res if wide else s32(res)
            if z & A_WR:                                              # [V1-A8]
                used.add("A-bank write")
                bank = self.A.setdefault(c, [])
                while len(bank) <= self.addr[c]:
                    bank.append(0)
                bank[self.addr[c]] = s32(res >> 31) if wide and (g, c) in self._mac_roots else s32(res)
                self._addr_step(c, z, g)
            new[c] = res
        self.X = new
        self.cycles += 1
        if fired:                                                     # [V1-A5]
            targets = {old[c] for c in fired}
            if len(targets) > 1:
                raise UnsupportedSemantics(
                    f"GPC {g}: branch cores {fired} fire together with different targets {sorted(targets)}")
            nxt = targets.pop()
        elif has_branch:
            nxt = g
        else:
            nxt = g + 1
        self.gpc = nxt

    _mac_roots = frozenset()
    _mac_gpcs = frozenset()


def run_dir(out_dir, inputs=None, max_cycles=5_000_000, sum_neg="intent", mac="q31"):
    """eflow_out 폴더의 MIF와 symbols.json으로 프로그램 전체를 실행한다.
    inputs: {함수 이름: {배열 이름: 값 목록}} (없으면 C 초기값, V1-A10)
    반환: (machine, symbols, status, {함수 이름: {"return", "arrays", "cycles_at_exit", "status"}})"""
    z = read_mif(os.path.join(out_dir, "total_program_z.mif"))
    y = read_mif(os.path.join(out_dir, "total_program_y.mif"))
    sym = json.loads(Path(out_dir, "symbols.json").read_text(encoding="utf-8"))
    funcs = sym["functions"]
    neg = {}
    roots = set()
    for f in funcs:
        for core, intent in (f.get("sum_neg_intent") or {}).items():
            neg[(f["gpc_end"], int(core))] = intent
        if f.get("kind") == "mac":
            for a in f.get("arrays", {}).values():
                if a["dir"] == "out":
                    roots.add((f["gpc_end"], a["core"]))
    m = Machine(z, y, sum_neg=sum_neg, mac=mac, neg_intent=neg)
    m._mac_roots = frozenset(roots)
    m._mac_gpcs = frozenset(g for g, _ in roots)
    results = {}
    cur = None
    status = "timeout"
    entered = {}
    while m.cycles < max_cycles:
        g = m.gpc
        inside = next((f for f in funcs if f["gpc_start"] <= g <= f["gpc_end"]), None)
        if cur is not None and inside is not cur:
            results[cur["name"]] = _snapshot(m, cur, entered.get(cur["name"]))
        if inside is not None and inside is not cur and g == inside["gpc_start"]:
            entered[inside["name"]] = m.cycles
            for arr, info in inside.get("arrays", {}).items():         # [V1-A10]
                data = ((inputs or {}).get(inside["name"], {}) or {}).get(arr, info.get("init", []))
                m.A[info["core"]] = [s32(v) for v in data]
        cur = inside
        if not 0 <= g < m.n_rows:
            status = "invalid_gpc"
            break
        if m.row_is_empty(g) or g == sym.get("halt_gpc"):              # [V1-A16]
            status = "halt"
            break
        m.step()
    if cur is not None and cur["name"] not in results:
        results[cur["name"]] = _snapshot(m, cur, entered.get(cur["name"]), final=status)
    return m, sym, status, results


def _snapshot(m, f, entered_at, final=None):
    ret = f.get("return")
    if ret is None:
        rv = None
    elif "const" in ret:
        rv = ret["const"]
    elif "core" in ret:
        rv = s32(m.X[ret["core"]])
    else:
        rv = ret
    outs = {a: list(m.A.get(i["core"], [])) for a, i in f.get("arrays", {}).items()
            if i["dir"] == "out"}
    return {"return": rv, "arrays": outs, "cycles_at_exit": m.cycles,
            "cycles": m.cycles - (entered_at or 0),
            "completed": final is None or final == "halt"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--sum-neg", choices=["intent", "negate"], default="intent")
    ap.add_argument("--mac", choices=["q31", "wide"], default="q31")
    ap.add_argument("--max-cycles", type=int, default=5_000_000)
    a = ap.parse_args()
    try:
        m, sym, status, results = run_dir(a.dir, max_cycles=a.max_cycles, sum_neg=a.sum_neg, mac=a.mac)
    except UnsupportedSemantics as e:
        print(f"sim_unsupported: {e}")
        return 2
    print(f"status={status} cycles={m.cycles} gpc={m.gpc} constructs={sorted(m.used)}")
    for name, r in results.items():
        arrs = {k: v[:16] for k, v in r["arrays"].items()}
        print(f"{name}: return={r['return']} cycles={r['cycles']} arrays={arrs}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
