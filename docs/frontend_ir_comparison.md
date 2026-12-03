# C 프런트엔드 IR 비교: GCC GIMPLE vs LLVM IR vs Clang AST (2026-12-02)

같은 2.0 백엔드(inline/recursion → streams → backend → program → sim)를 공유하고 프런트엔드만 바꿔서
C → 2.0 IR 단계를 비교했다. 기준선은 2026-12-02 로컬 2.0 작업 트리 스냅샷(커밋 d0f325ff7).

| 프런트엔드 | 파일 | 입력 | 외부 의존 |
|---|---|---|---|
| GCC GIMPLE SSA (현재) | `gcc_eoppp/v2/lower.py` (375줄) | gcc-python-plugin 안에서 GIMPLE 객체 | `python.so` 빌드, GCC 버전 정확히 일치 |
| LLVM IR | `gcc_eoppp/frontends/llvm_ir.py` (~620줄) | `clang-14 -O0` → `opt-14 -passes=mem2reg` → `.ll` 텍스트 | clang-14/opt-14 실행 파일 |
| Clang AST | `gcc_eoppp/frontends/clang_ast.py` (618줄) | `clang-14 -Xclang -ast-dump=json` | clang-14 실행 파일 |

공통: `frontends/pipeline.py`(main.py `_process_v2`와 같은 후처리), `frontends/cfg.py`(빈 블록 우회·직선 병합 —
GCC는 GIMPLE 단계에서 이미 하는 정리). 비교 하네스: `evaluation/frontend_compare.py`.
판정은 `v2_difftest.py`와 같다(함수별 반환값·전역 배열을 네이티브 `gcc -O0`와 비교, 시뮬레이터와 IR 인터프리터 둘 다).

## 결과

| 대상 | GCC | LLVM | AST |
|---|---|---|---|
| 기본 4개 | 4 일치 | 4 일치 | 4 일치 |
| 경계 39개 | 24 / 15 거부 | **28** / 11 거부 | 24 / 15 거부 |
| RTPG 10,000 | 3,506 일치 / 6,275 거부 / 219 깊이 초과 | **4,120** / 5,563 / 317 | 3,506 / 6,275 / 219 |
| 불일치(전 범위) | 0 | 0 | 0 |

- AST 프런트엔드의 판정은 RTPG 10,000개 전부에서 GCC와 파일 단위로 같다(패리티 목표대로 구현).
- LLVM이 더 받은 RTPG 614개: GCC 거부 사유 기준 enum 변수 309, "전역 스칼라/메모리 쓰기" 305
  (지역 변수 주소를 담은 포인터 등 — mem2reg가 레지스터로 승격). 쓰이지 않는 float 변수도 SSA에서 사라져 통과한다.
  모두 네이티브와 일치. 이 중 98개는 재귀 깊이 초과(resource_limit).

세 프런트엔드가 모두 일치한 RTPG 3,506개의 합계:

| | GCC | LLVM | AST |
|---|---|---|---|
| GPC 행 | 36,622 | **31,851 (−13.0%)** | 34,898 (−4.7%) |
| 사이클 | 166,867 | **164,720 (−1.3%)** | 168,012 (+0.7%) |
| 최대 코어 합 | 38,154 | **33,436 (−12.4%)** | 37,882 (−0.7%) |

LLVM이 작은 이유: mem2reg 뒤 SSA는 상수·복사가 사용 위치로 전파되고(`v0 = 76; return v0;` → `ret 76`),
결과가 쓰이지 않는 if 는 빈 블록이 되어 사라진다. GCC 플러그인은 `-O0`에서 SSA 직후 GIMPLE을 받으므로 이런
복사가 남는다. 기본 커널처럼 이미 깔끔한 코드에서는 차이가 거의 없다(기본 4개: 행 604/601/606).

프런트엔드 처리 시간(파일당 중앙값, 백엔드 포함 컴파일 전체): GCC+플러그인 82ms, clang+opt 87ms, clang AST 46ms.

## 평가

**GCC GIMPLE (현재)**
- (+) 네이티브 기준과 같은 컴파일러라 C 의미 해석이 같다. v1.0 체커·생성기가 이미 GIMPLE 위에 있다.
- (−) 플러그인이 설치된 GCC와 정확히 같은 버전으로 빌드돼야 한다. 2026-12-02에 다른 작업이 `apt-get install clang-14`를
  하면서 gcc-11이 22.04.2→22.04.3으로 올라가자 `failed to initialize plugin`으로 전체가 멈췄다(재빌드로 복구).
  gcc-python-plugin은 서브모듈 링크만 있고 .gitmodules가 없어 새 클론에서 그대로 빌드되지 않는다.
- (−) `-O0` GIMPLE은 복사가 많이 남는다. `-O1` 이상은 루프 변환(ivopts 등)으로 스트림 조건 S4 형태가 깨진다.

**LLVM IR**
- (+) 같은 거부 규칙에서도 더 많이 받고(+17.5%) 코드가 작다(행 −13%). 부호가 연산에 명시돼(`slt/ult`,
  `ashr/lshr`, `sext/zext`) 무부호 판정이 정확하고, `sext i32→i64; mul i64` 로 64비트 MAC 패턴도 드러난다.
- (+) 플러그인 빌드가 없다. clang/opt 실행 파일만 있으면 된다.
- (−) 이번 구현은 `.ll` 텍스트를 직접 파싱해서 clang-14 형식(typed pointer)에 묶여 있다. LLVM 15+는 opaque pointer라
  GEP/load 형태가 바뀐다 → 버전 고정 또는 llvmlite/C API 사용 필요.
- (−) mem2reg 외 패스(simplifycfg, instcombine, LICM, LSR)는 select·포인터 유도변수·루프 회전을 만들어 S1–S4를 깨므로
  쓰지 않았다. out-of-SSA(PHI 병합)를 직접 해야 한다(lower.py도 같은 일을 한다).

**Clang AST**
- (+) 가장 빠르고(46ms), C 구조(for, 변수 이름, 배열 첨자)가 그대로 남아 스트림 판정·MIF 주석에 유리하다.
  SSA가 아니라 out-of-SSA가 필요 없다.
- (−) C 의미(암시적 변환, 단락 평가, 복합 대입, 부수 효과 순서)를 직접 구현해야 해서 의미 오류 위험이 가장 크다.
  GCC fold 같은 대수 단순화가 없다. 최적화 효과는 GCC와 비슷한 수준(행 −4.7%).

**(2026-12-02 권장, 아래 12-03 실험으로 철회)** 당시에는 LLVM IR 로 옮기는 것을 권했다.

## 2026-12-03 추가 실험: 차이는 프런트엔드가 아니라 2.0 IR 패스와 정책에서 왔다

- 2.0 IR 단계에 **프런트엔드와 무관한 패스**를 추가했다. `gcc_eoppp/v2/propagate.py`, `EOPPP_V2_PROPAGATE=1`, 기본 꺼짐.
  - 내용: 조건부 상수 전파, 복사 전파, 죽은 코드 제거, CFG 정리.
  - 의미 보존: 접기는 `ir.Interpreter` 의미 그대로이고, load/store/call 은 보존한다.
  - 검증: 무작위 IR 3,000개 퍼징, 스트림 수락 손실 0, 시뮬레이터 242개 일치.
- GCC 경로 **정책 플래그 2개**를 추가했다. 둘 다 기본 꺼짐.
  - `EOPPP_V2_ENUM_AS_INT=1`: enum 을 int 로 받는다.
  - `EOPPP_V2_PROMOTE_LOCALS=1`: 주소가 밖으로 새지 않는 지역 int 를 IR 변수로 올린다.

| RTPG 10,000 (일치 / 거부 / 재귀 깊이 초과, **네이티브 불일치 전부 0**) | GCC | LLVM | AST |
|---|---|---|---|
| 패스 끔 | 3,506 / 6,275 / 219 | 4,120 / 5,563 / 317 | 3,506 / 6,275 / 219 |
| 패스 켬 | 3,506 / 6,258 / 236 | 4,120 / 5,540 / 340 | 3,506 / 6,258 / 236 |
| GCC + 정책 2개, 패스 켬 | **4,120 / 5,540 / 340** (파일 단위로 LLVM 과 같음) | | |

| 공통 3,506개 합계 | GCC 끔 | LLVM 끔 | AST 끔 | GCC 켬 | LLVM 켬 | AST 켬 |
|---|---|---|---|---|---|---|
| GPC 행 | 36,622 | 31,851 | 34,898 | **26,841** | **26,888** | 26,908 |
| 사이클 | 166,867 | 164,720 | 168,012 | 159,075 | 159,643 | 159,678 |
| 최대 코어 합 | 38,154 | 33,436 | 37,882 | 26,305 | 26,309 | 26,304 |

- **코드 크기:** 패스를 켜면 GCC 와 LLVM 의 행 차이가 +15.0% 에서 −0.17% 로 줄었다.
  - 파일별 차이: 3,457개는 0, 48개는 −1, 1개는 +1.
  - 남은 ±1 의 원인: GCC fold 의 `x+x→x*2`, 그리고 LLVM out-of-SSA 가 PHI 복사를 두는 위치.
- **수락률:** LLVM 만 받던 614개의 원인은 두 가지였고, 둘 다 GCC 경로 정책 플래그로 해결된다.
  - enum 변수 309개: `ENUM_AS_INT`
  - `int *p=&v; *p=…` 305개: -O0 GIMPLE 에서는 지역 변수가 메모리에 남는다. `PROMOTE_LOCALS` 로 해결된다.
  - 쓰이지 않는 float 변수는 경계 집합에 2개 있다. 쓰이지 않는 값의 타입 거부를 늦추면 될 것으로 보이며, 구현하지 않았다.
- **늦은 GIMPLE(-O1, 플러그인을 `cddce` 뒤에 붙임)도 시험했다.** 일치가 8,714 까지 늘었고 불일치는 0이었다.
  - 다만 옵션 조합이 깨지기 쉽다. ipa-pure-const 때문에 main 의 호출이 지워진다.
  - 그래서 lowering 단계의 승격이 더 간단하다.

**결론:** 고정된 백엔드(2.0 IR → Z/Y MIF)와 IR 단계 패스가 있으면, 세 프런트엔드는 정확성·수락률·코드 크기에서 사실상 같아진다.
따라서 프런트엔드 선택은 품질이 아니라 **의존성·연속성·의미 위험**으로 정한다.

**권장 (12-03):**
1. **2.0 IR 을 프런트엔드 계약으로 둔다.** 최적화(propagate)와 수용 정책은 계약 아래(2.0 IR 단계)나 lowering 의 명시적 정책으로 둔다.
2. **기본 프런트엔드는 GIMPLE 로 유지한다.** v1 빠른 경로와 같은 GIMPLE 을 쓰고, 네이티브 기준(gcc)과 같은 컴파일러다.
   - 플러그인 버전 고정 위험은 GCC 버전 고정 컨테이너와 CI 로 관리한다.
3. **LLVM(mem2reg) 은 두 번째 생산자로 둔다.** 2.0 IR 수준의 교차 검증에 쓴다. 같은 소스가 두 프런트엔드에서 다른 결과를 내면 버그 신호다.
4. AST 는 C 의미를 직접 구현해야 하는 위험 때문에 주 경로에서 뺀다.
5. 채택 전 할 일:
   - `PROMOTE_LOCALS` 에 초기화 전 읽기 검사를 추가한다.
   - propagate 와 정책 플래그를 Codex 의 최신 2.0 트리에 병합한 뒤 다시 측정한다.

결과·스크립트: `/tmp/v2prop/` (rtpg_p0/p1, rtpg_pol_p0/p1, rtpg_o1_*), `evaluation/v2_propagate_fuzz.py`.
재현: `EOPPP_V2_PROPAGATE=1 [EOPPP_V2_ENUM_AS_INT=1 EOPPP_V2_PROMOTE_LOCALS=1] python3 frontend_compare.py --rtpg rtpg_eval/programs --jobs 4 --quiet --json OUT`

## 재현

```bash
cd evaluation
python3 frontend_compare.py                                   # 기본 4개, gcc/llvm/ast
python3 frontend_compare.py eval_programs/boundary/*.c --quiet
python3 frontend_compare.py --rtpg rtpg_eval/programs --quiet --json out.json
python3 -m unittest test_clang_ast
```
