"""
spec.py — v1.0 수용 판정을 IR 독립적으로 정의한 공통 명세 (IR 비교 실험용).

v1.0 컴파일러(checker.py 7개 모듈 + prechecker.py + 생성 단계 구조 조건)가 거부하는 이유를
범주로 나눈다. 각 IR 백엔드(gimple / llvm / ast)는 같은 범주 이름으로 결과를 낸다.

check(src) 반환 형식 (모든 IR 공통):
  {
    "targets": [main() 이 부르는 사용자 함수, 호출 순서, 무시 함수 제외],
    "functions": {
       이름: {"ir":  [범주, ...],      # IR 분석만으로 찾은 범주
              "aux": [범주, ...],      # IR 밖 보조 정보(소스 텍스트, debug info 등)로 찾은 범주
              "structural": [범주, ...],  # 생성 단계 구조 조건
              "notes": [str, ...]}
    },
    "file_aux": [범주, ...],         # 파일 단위 보조 검사 (예: GIMPLE 경로의 소스 텍스트 prechecker)
    "error": None | str             # 프런트엔드 자체 실패 (컴파일 오류 등)
  }

판정 규칙 (v1.0 과 같다)
  - 체커 단계 거부  = targets 중 하나라도 ir ∪ aux 범주가 있음
  - 전체 거부       = 체커 단계 거부 또는 structural 범주가 있음
  - 검사 대상: main() 이 직접 부르는 함수(target)의 문장/타입/제어. 호출 그래프(재귀·깊이·본문 없는 호출)만
    피호출 함수까지 따라간다 (StructureChecker 와 같음). printf/__printf_chk/fprintf/clock/time/memset/memcpy 는 무시.
"""

CATEGORIES = {
    # 타입 (TypeChecker) — target 함수 안에서 정의·사용되는 값/지역 변수/반환 타입
    "float":        "float/double 값",
    "pointer":      "포인터 값 (지역 포인터 변수, 주소 연산)",
    "struct":       "구조체 값/변수",
    "union":        "공용체 값/변수",
    "enum":         "열거형 값/변수",
    # 메모리 (MemoryChecker)
    "malloc":       "malloc/calloc/realloc/free/aligned_alloc/posix_memalign 호출",
    "double_idx":   "메모리에서 읽은 값을 배열 인덱스로 사용 (A[B[i]])",
    "ptr_chain":    "메모리에서 읽은 포인터로 다시 접근 (node->next)",
    # 제어 (ControlChecker + prechecker)
    "goto":         "goto 문",
    "switch":       "switch 문",
    "nested_loop":  "중첩 루프",
    # 연산 (OpcodeChecker) — + - * << >> 외 이항 연산 (/ % & | ^ 등), 단항 ~
    "unsafe_op":    "하드웨어 매핑이 없는 연산",
    # 호출 구조 (StructureChecker)
    "recursion":    "재귀 (호출 그래프 순환)",
    "call_depth":   "호출 깊이 > 2 (target 을 깊이 0 으로 셀 때 깊이 2 이상 함수 호출)",
    "undefined_call": "본문 없는 함수 호출 (무시 목록 외)",
    # 쓰기 충돌 (ConflictChecker)
    "global_write": "전역 스칼라 쓰기 또는 전역 배열의 상수 인덱스 쓰기",
    # 용량 (VariableChecker + prechecker)
    "varcount":     "선언된 지역 변수+매개변수 > 127 (코어 r0~r125 126개 + 루프 카운터 1개; v1 prechecker 기준)",
}

STRUCTURAL = {
    "multi_loop":       "계산 루프(본문에 조건이 있는 natural loop)가 둘 이상",
    "post_loop_effect": "마지막 루프 뒤에서 반환 변수 대입 또는 메모리 쓰기",
    "preloop_nonconst": "루프 이전 코드(진입점부터 실행 순서)가 상수로 접히지 않음: 메모리 읽기/쓰기, 호출, 상수 아닌 조건",
}

# RTPG 기능 태그 → 그 태그를 '검출했다'고 볼 범주
TAG_CATEGORIES = {
    "has_float": {"float"},
    "has_pointer": {"pointer", "ptr_chain"},
    "has_struct": {"struct"},
    "has_union": {"union"},
    "has_enum": {"enum"},
    "has_malloc": {"malloc"},
    "has_goto": {"goto"},
    "has_switch": {"switch"},
    "has_nested_loop": {"nested_loop"},
    "has_double_idx": {"double_idx"},
    "has_recursion": {"recursion"},
    "has_unsafe_op": {"unsafe_op"},
}

IGNORED = {'printf', '__printf_chk', 'fprintf', 'clock', 'time', 'memset', 'memcpy'}
MAIN_IGNORED = {'printf', '__printf_chk', 'clock', 'time', 'fprintf'}
ALLOC = {'malloc', 'calloc', 'realloc', 'free', 'aligned_alloc', 'posix_memalign'}
MAX_VARS = 127          # prechecker.MAX_VARS 와 같다
MAX_CALL_DEPTH = 2


def verdict(result, use_aux=True, use_structural=True):
    """'pass' | 'reject' — v1.0 판정 규칙."""
    if result.get("error"):
        return "reject"
    if use_aux and result.get("file_aux"):
        return "reject"
    for name in result["targets"]:
        f = result["functions"][name]
        cats = set(f["ir"]) | (set(f["aux"]) if use_aux else set())
        if cats or (use_structural and f["structural"]):
            return "reject"
    return "pass"


def categories(result, use_aux=True):
    out = set(result.get("file_aux", [])) if use_aux else set()
    for name in result.get("targets", []):
        f = result["functions"][name]
        out |= set(f["ir"]) | (set(f["aux"]) if use_aux else set())
    return out
