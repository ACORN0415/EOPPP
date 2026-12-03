import gcc

# --- Base Classes ---
class BaseChecker:
    def __init__(self):
        self.errors = []

    def report(self, message):
        self.errors.append(message)

# --- 공통 도우미 ---
def is_clobber(stmt):
    """스코프 끝 수명 표식 'x ={v} {CLOBBER}'. 값을 쓰지 않는 GIMPLE 산물이므로 검사에서 제외한다."""
    if not isinstance(stmt, gcc.GimpleAssign) or len(stmt.rhs) != 1:
        return False
    op = stmt.rhs[0]
    return isinstance(op, gcc.Constructor) and "CLOBBER" in str(op)


def is_global_decl(fun, decl):
    """전역(또는 정적 수명) 변수인가. 이 플러그인의 VarDecl 에는 context 속성이 없으므로
    함수의 local_decls 소속과 TREE_STATIC 으로 판단한다 (지역 static 은 전역과 같이 메모리에 산다)."""
    if not isinstance(decl, gcc.VarDecl):
        return False
    if getattr(decl, "static", False):
        return True
    return not any(decl is d for d in (getattr(fun, "local_decls", None) or []))


def _base_decl(op, depth=0):
    """접근식의 바탕 변수 (a, a[i], a.f, a[i].f[j] → a)."""
    while depth < 16 and op is not None:
        if isinstance(op, (gcc.VarDecl, gcc.ParmDecl)):
            return op
        nxt = None
        if isinstance(op, gcc.ArrayRef):
            nxt = op.array
        elif isinstance(op, gcc.ComponentRef):
            nxt = op.target
        elif isinstance(op, gcc.AddrExpr):
            nxt = op.operand
        op, depth = nxt, depth + 1
    return None


def referenced_decls(fun):
    """함수 문장(대입·조건·반환·호출 인자)이 참조하는 변수들. CLOBBER 는 참조로 치지 않는다."""
    out = []
    if not getattr(fun, 'cfg', None):
        return out
    for bb in fun.cfg.basic_blocks:
        for s in (bb.gimple or []):
            if is_clobber(s):
                continue
            ops = []
            if isinstance(s, gcc.GimpleAssign):
                ops = [s.lhs] + list(s.rhs)
            elif isinstance(s, gcc.GimpleCond):
                ops = [s.lhs, s.rhs]
            elif isinstance(s, gcc.GimpleReturn):
                ops = [s.retval]
            elif isinstance(s, gcc.GimpleCall):
                ops = [s.lhs] + list(s.args or [])
            for op in ops:
                d = _base_decl(op)
                if d is not None and not any(d is x for x in out):
                    out.append(d)
    return out


UNSUPPORTED_TYPES = (gcc.RealType, gcc.PointerType, gcc.RecordType, gcc.UnionType,
                     gcc.EnumeralType)


def type_violation(t):
    """지원하지 않는 값 타입이면 메시지, 아니면 None."""
    if t is None:
        return None
    if isinstance(t, gcc.RealType) or str(t) in ('float', 'double'):
        return f"Unsupported type: {t} (float/double)"
    if isinstance(t, gcc.PointerType):
        return f"Unsupported type: pointer to {t.dereference}"
    if isinstance(t, gcc.UnionType):
        return "Unsupported type: union"
    if isinstance(t, gcc.RecordType):
        return "Unsupported type: struct"
    if isinstance(t, gcc.EnumeralType):
        return "Unsupported type: enum"
    return None


# --- 개별 체커 구현 ---

# [수정 1] OpcodeChecker: BitAnd, BitIor, BitXor 제거 (하드웨어 미지원)
class OpcodeChecker(BaseChecker):
    def __init__(self):
        super(OpcodeChecker, self).__init__()
        # 하드웨어 Table 1 기준 지원 연산만 포함:
        #   ADD  → PlusExpr, MinusExpr
        #   SMT  → MultExpr
        #   LSH  → LshiftExpr
        #   SRSH → RshiftExpr
        # 비교 연산은 GimpleCond에서 처리되므로 여기에 포함하지 않음
        self.supported_codes = [
            gcc.PlusExpr,
            gcc.MinusExpr,
            gcc.MultExpr,
            gcc.LshiftExpr,
            gcc.RshiftExpr,
        ]

    # 정확 매칭용 whitelist 문자열 (부분문자열 매칭의 오탐 방지)
    #   예: 부분문자열이면 "plus" ⊂ "pointer_plus_expr", "mult" ⊂ "widen_mult_expr"가
    #   잘못 통과한다. exprcode 이름을 정규화해 집합 완전일치로만 허용한다.
    SUPPORTED_OPS = {"plus_expr", "minus_expr", "mult_expr",
                     "lshift_expr", "rshift_expr"}

    @staticmethod
    def _exprcode_name(exprcode):
        """gcc exprcode(type/str) → 'plus_expr' 형태의 정규화된 이름."""
        s = str(exprcode)
        # "<type 'gcc.PlusExpr'>" / "gcc.PlusExpr" / "plus_expr" 등 모두 대응
        s = s.rsplit(".", 1)[-1].strip("'>\" ")
        # CamelCase(PlusExpr) → snake_case(plus_expr)
        import re as _re
        snake = _re.sub(r"(?<!^)(?=[A-Z])", "_", s).lower()
        return snake

    # 피연산자 1개짜리 대입에서 허용하는 식 (복사·형 변환·부호 반전·메모리 접근)
    SUPPORTED_UNARY = {"ssa_name", "var_decl", "parm_decl", "integer_cst", "nop_expr",
                       "convert_expr", "negate_expr", "mem_ref", "component_ref",
                       "array_ref", "addr_expr"}

    def check(self, stmt):
        if isinstance(stmt, gcc.GimpleAssign):
            if is_clobber(stmt):
                return
            if len(stmt.rhs) == 1 and \
                    self._exprcode_name(stmt.exprcode) not in self.SUPPORTED_UNARY:
                if isinstance(stmt.rhs[0], gcc.RealCst):
                    self.report("Unsupported type: floating-point constant")
                else:
                    self.report(
                        f"Unsupported operation: {stmt.exprcode} "
                        f"(no Z-code mapping)"
                    )
                return
            if len(stmt.rhs) == 2:
                # exprcode 타입 완전일치 우선, 실패 시 정규화 이름 완전일치
                is_supported = stmt.exprcode in self.supported_codes
                if not is_supported:
                    name = self._exprcode_name(stmt.exprcode)
                    is_supported = name in self.SUPPORTED_OPS
                if not is_supported:
                    self.report(
                        f"Unsupported operation: {stmt.exprcode} "
                        f"(no Z-code mapping)"
                    )
            else:
                for op in stmt.rhs:
                    if isinstance(op, (gcc.IntegerCst, gcc.SsaName, gcc.VarDecl,
                                       gcc.ParmDecl, gcc.MemRef, gcc.ComponentRef,
                                       gcc.ArrayRef, gcc.AddrExpr)):
                        continue
                    self.report(
                        f"Unsupported operation: {type(op).__name__} "
                        f"(no Z-code mapping)"
                    )


# [수정 2] VariableChecker: 128 → 126 (r126, r127 예약)
class VariableChecker(BaseChecker):
    MAX_CORES = 126  # r0~r125 사용 가능, r126/r127 예약

    def check(self, fun):
        ssa = getattr(fun, 'gimple_ssa', None)
        if ssa is None:
            return
        ssa_names = ssa.ssa_names
        active_versions = len([name for name in ssa_names if name is not None])
        if active_versions > self.MAX_CORES:
            self.report(
                f"Core capacity exceeded: {active_versions} SSA versions "
                f"(max {self.MAX_CORES})"
            )


# [수정 4] ControlChecker: switch, goto, nested loop 감지
# Natural Loop 분석으로 순차 루프 vs 중첩 루프를 정확히 구분
class ControlChecker(BaseChecker):
    def check(self, fun):
        if not fun.cfg:
            return

        for bb in fun.cfg.basic_blocks:
            if not bb.gimple:
                continue
            last_stmt = bb.gimple[-1]
            if isinstance(last_stmt, gcc.GimpleSwitch):
                self.report(
                    f"Unsupported control flow: switch-case (BB {bb.index})"
                )
            elif isinstance(last_stmt, gcc.GimpleGoto):
                self.report(
                    f"Unsupported control flow: goto (BB {bb.index})"
                )
        # 비void 반환은 여기서 거부하지 않는다. 반환값이 코어에 보존되는지는
        # 생성 단계(EFlowGenerator._locate_return_value)에서 확인한다.
        self._check_nested_loops(fun)

    def _check_nested_loops(self, fun):
        """Natural Loop 분석으로 중첩 루프를 감지한다.
        한 루프의 header가 다른 루프의 body 안에 있으면 중첩."""
        loops = natural_loops(fun)
        for i, (hdr_i, body_i) in enumerate(loops):
            for j, (hdr_j, body_j) in enumerate(loops):
                if i != j and hdr_j in body_i and hdr_j != hdr_i:
                    self.report(
                        "Unsupported control flow: nested loop "
                        "(only single-level loops supported)"
                    )
                    return


def natural_loops(fun):
    """함수의 natural loop 목록 [(header_bb_index, body_bb_index_set)].
    1) DFS로 back-edge(조상으로 가는 edge)를 찾고
    2) 각 back-edge의 natural loop body
       = header + {header를 거치지 않고 back-edge 출발점에 도달 가능한 노드}를 구한다.
    ControlChecker(중첩 검사)와 EFlowGenerator(루프 개수 검사)가 함께 쓴다."""
    if not getattr(fun, 'cfg', None):
        return []
    bbs = list(fun.cfg.basic_blocks)
    if not bbs:
        return []

    visited, in_stack, back_edges = set(), set(), []

    def dfs(bb):
        visited.add(bb.index)
        in_stack.add(bb.index)
        for edge in getattr(bb, 'succs', []):
            dest = edge.dest
            if dest.index in in_stack:
                back_edges.append((bb.index, dest.index))
            elif dest.index not in visited:
                dfs(dest)
        in_stack.discard(bb.index)

    try:
        dfs(bbs[0])
    except RecursionError:
        return []

    bb_map = {bb.index: bb for bb in bbs}
    loops = []
    for src_idx, hdr_idx in back_edges:
        body = {hdr_idx}
        worklist = [src_idx]
        while worklist:
            n = worklist.pop()
            if n in body:
                continue
            body.add(n)
            bb = bb_map.get(n)
            if bb:
                for edge in getattr(bb, 'preds', []):
                    if edge.src.index not in body:
                        worklist.append(edge.src.index)
        loops.append((hdr_idx, body))
    return loops


# [수정 3] TypeChecker: pointer, struct, union, enum 감지 추가
class TypeChecker(BaseChecker):
    def check(self, stmt):
        """대입문 좌변의 값 타입 (ArrayType 은 A-bank, IntegerType 은 지원)."""
        if not hasattr(stmt, 'lhs') or stmt.lhs is None or is_clobber(stmt):
            return
        msg = type_violation(stmt.lhs.type)
        if msg:
            self.report(msg)

    def check_locals(self, fun):
        """문장에서 참조되는 지역 변수의 선언 타입. 필드·원소 대입(u.x = 3)은 좌변이 int 라서
        대입문 검사만으로는 지역 struct/union 변수를 놓친다. 쓰이지 않는 선언(죽은 분기 안 포함)은
        검사하지 않는다 — 수정 전 v1 과 같은 범위."""
        used = referenced_decls(fun)
        for d in (getattr(fun, 'local_decls', None) or []):
            if not any(d is u for u in used):
                continue
            msg = type_violation(getattr(d, 'type', None))
            if msg:
                self.report(f"{msg} (local '{d.name}')")

    def check_return(self, fun):
        """함수 반환 타입 검사. 대입문 좌변만 보면 'return g_struct;' 같은
        구조체/포인터/실수 반환을 놓친다 (Csmith에서 실제로 통과했던 사례)."""
        ftype = getattr(getattr(fun, 'decl', None), 'type', None)
        rtype = getattr(ftype, 'type', None)
        if rtype is None or isinstance(rtype, gcc.VoidType):
            return
        if isinstance(rtype, UNSUPPORTED_TYPES):
            self.report(f"Unsupported type: return type {rtype}")


# [수정 5] MemoryChecker: malloc/calloc/realloc/free 감지 추가
class MemoryChecker(BaseChecker):
    ALLOC_FUNCS = {'malloc', 'calloc', 'realloc', 'free',
                   'aligned_alloc', 'posix_memalign'}

    def check(self, stmt):
        # 동적 메모리 할당 감지 (GimpleCall)
        if isinstance(stmt, gcc.GimpleCall):
            fndecl = getattr(stmt, 'fndecl', None)
            if fndecl and getattr(fndecl, 'name', '') in self.ALLOC_FUNCS:
                self.report(
                    f"Unsupported memory operation: {fndecl.name}() "
                    f"(dynamic allocation not supported)"
                )
            return

        # 간접 메모리 접근 감지 (GimpleAssign)
        if not isinstance(stmt, gcc.GimpleAssign):
            return

        for rhs_op in stmt.rhs:
            t_name = str(type(rhs_op))
            base_ssa = None

            if "ComponentRef" in t_name:
                mem_ref = getattr(rhs_op, 'target', None)
                if mem_ref:
                    base_ssa = self._get_ssa_from_op(mem_ref)
            elif "ArrayRef" in t_name:
                base_ssa = getattr(rhs_op, 'index', None)

            if base_ssa and isinstance(base_ssa, gcc.SsaName):
                if self._is_defined_by_memory(base_ssa):
                    if "ArrayRef" in t_name:
                        self.report(
                            "Unsupported memory access: indirect array "
                            "indexing (A[B[i]])"
                        )
                    else:
                        self.report(
                            "Unsupported memory access: pointer chaining "
                            "(node->next)"
                        )

    def _get_ssa_from_op(self, node):
        op = getattr(node, 'operand', None)
        if op:
            if isinstance(op, (list, tuple)):
                return op[0]
            return op
        return None

    def _is_defined_by_memory(self, ssa):
        def_stmt = ssa.def_stmt
        if def_stmt and isinstance(def_stmt, gcc.GimpleAssign):
            for op in def_stmt.rhs:
                t = str(type(op))
                if any(x in t for x in ["ComponentRef", "MemRef", "ArrayRef"]):
                    return True
        return False


# --- StructureChecker (변경 없음) ---
class StructureChecker(BaseChecker):
    def __init__(self, max_depth=2):
        super(StructureChecker, self).__init__()
        self.max_depth = max_depth
        self.ignored_functions = [
            'printf', '__printf_chk', 'fprintf',
            'clock', 'time', 'memset', 'memcpy'
        ]

    def check(self, fun, current_stack=None):
        if current_stack is None:
            current_stack = []
        func_name = fun.decl.name

        # 1. 재귀 호출(순환 참조) 감지
        if func_name in current_stack:
            self.report(
                f"Recursion detected: "
                f"{' -> '.join(current_stack)} -> {func_name}"
            )
            return False

        # 2. 호출 깊이 제한 확인
        if len(current_stack) >= self.max_depth:
            self.report(
                f"Call depth exceeded (max {self.max_depth}): "
                f"{' -> '.join(current_stack)} -> {func_name}"
            )
            return False

        current_stack.append(func_name)

        if fun.cfg:
            for bb in fun.cfg.basic_blocks:
                if not bb.gimple:
                    continue
                for stmt in bb.gimple:
                    if isinstance(stmt, gcc.GimpleCall):
                        fndecl = stmt.fndecl
                        if not fndecl:
                            continue
                        target_name = fndecl.name
                        if target_name in self.ignored_functions:
                            continue

                        target_fun = getattr(fndecl, 'function', None)
                        if target_fun:
                            if not self.check(target_fun, current_stack):
                                return False
                        else:
                            self.report(
                                f"Undefined function call: {target_name} "
                                f"(cannot inline)"
                            )

        current_stack.pop()
        return True


# --- ConflictChecker (변경 없음) ---
class ConflictChecker(BaseChecker):
    def check(self, fun):
        if not fun.cfg:
            return
        for bb in fun.cfg.basic_blocks:
            if not bb.gimple:
                continue
            for stmt in bb.gimple:
                if isinstance(stmt, gcc.GimpleAssign) and stmt.lhs \
                        and not is_clobber(stmt):
                    lhs = stmt.lhs
                    if is_global_decl(fun, lhs):
                        self.report(
                            f"Write conflict: global variable '{lhs.name}'"
                        )
                    elif isinstance(lhs, gcc.ArrayRef):
                        base, index = lhs.array, lhs.index
                        if is_global_decl(fun, base) and \
                                isinstance(index, gcc.IntegerCst):
                            self.report(
                                f"Write conflict: global array "
                                f"'{base.name}' fixed index "
                                f"[{index.constant}]"
                            )


# --- 통합 검증 마스터 클래스 ---
class EOPPPChecker:
    def __init__(self, max_call_depth=2):
        self.checkers = {
            'op': OpcodeChecker(),
            'var': VariableChecker(),
            'ctrl': ControlChecker(),
            'type': TypeChecker(),
            'mem': MemoryChecker(),
            'struct': StructureChecker(max_depth=max_call_depth),
            'conflict': ConflictChecker(),
        }

    def run(self, fun):
        """전체 검사를 실행하고 위반 메시지 목록을 반환한다 (main.py가 사용)."""
        for c in self.checkers.values():
            c.errors = []

        # 1. 구조적 체크 (함수 호출 깊이 포함)
        self.checkers['struct'].check(fun)

        # 2. 함수 레벨 체크
        self.checkers['var'].check(fun)
        self.checkers['ctrl'].check(fun)
        self.checkers['conflict'].check(fun)
        self.checkers['type'].check_return(fun)
        self.checkers['type'].check_locals(fun)

        # 3. 문장 레벨 체크
        if fun.cfg:
            for bb in fun.cfg.basic_blocks:
                if not bb.gimple:
                    continue
                for stmt in bb.gimple:
                    self.checkers['op'].check(stmt)
                    self.checkers['type'].check(stmt)
                    self.checkers['mem'].check(stmt)

        all_errors = []
        for checker in self.checkers.values():
            all_errors.extend(checker.errors)
        return all_errors

    def validate(self, fun):
        """검사 후 위반 내용을 출력하고 통과 여부를 반환한다."""
        all_errors = self.run(fun)
        if not all_errors:
            return True
        else:
            print(f"\n[EOPPP Checker] {fun.decl.name}: "
                  f"{len(all_errors)} violation(s)")
            for err in all_errors:
                print(f"   - {err}")
            return False