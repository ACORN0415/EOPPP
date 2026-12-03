# v1.0 MIF 정답 확인 장치 (시뮬레이터 + 네이티브 대조)

> 목적: v1.0 컴파일러(prechecker + checker + generator)가 만든 eFLOW MIF가 **C 의미대로 동작하는지**를
> "MIF 실행 결과 == C 네이티브 실행 결과"로 판정한다. 출력 형식(MIF)과 Z/Y 인코딩은 고정이며,
> 하드웨어 의미가 문서화되지 않은 부분은 아래 가정(V1-A*)으로 명시한다.

구성 요소

| 파일 | 역할 |
|---|---|
| `gcc_eoppp/generator.py` | MIF와 함께 `symbols.json` 출력 (MIF 내용 불변, 아래 §4) |
| `main.py` | `main()`의 호출 인자(상수)를 `symbols.json`에 기록 |
| `evaluation/v1_sim.py` | v1 MIF 시뮬레이터 (2.0 `sim.py`에서 출발, v1 저장소 안에 독립) |
| `evaluation/v1_difftest.py` | v1 컴파일 → 시뮬레이션 ↔ `gcc -O0` 네이티브(함수마다 새 프로세스) 비교 |

```bash
python3 evaluation/v1_difftest.py --suite kernels --suite boundary --suite cex --jobs 8
python3 evaluation/v1_difftest.py --suite rtpg --suite diff --suite holdout --jobs 8 --quiet
python3 evaluation/v1_sim.py <EOPPP_OUT_DIR> [--sum-neg intent|negate] [--mac q31|wide]
```

---

## 1. 실행 구조 (v1)

```
GPC 2k   : 함수 k 초기화 행 — 활성 코어마다 LXY(Z=0x001F, Y=초기값). 분기 코어의 초기값 = outLoop GPC(2k+2)
GPC 2k+1 : 함수 k 연산 행 — 루프 몸체 전체가 한 행. 종료 분기 코어가 참이 될 때까지 같은 행 반복
           (루프가 없는 함수는 상수 1 > 0 종료 코어로 1클럭 뒤 탈출)
2n       : 빈 행 → 정지 (symbols.json halt_gpc)
```

배열은 A-bank 순차 스트림(읽기 코어/쓰기 코어), MAC(FIR)은 [var][mult][store] 그룹 + 환원 트리,
반환값은 "루프 탈출 시 rN 코어에 남는 값"(`generator._locate_return_value`)이다.

## 2. 가정 표

확신도: **문서** = 백서·정책 문서·인코딩 모듈 주석에 의미가 적혀 있음 / **의도** = 생성기 코드·주석의 의도로 추정 /
**미확인** = 근거 없음(시뮬레이션에 필요해서 생성기 의도를 따른 가정, 대안을 옵션으로 둠) / **하네스** = 비교 규약.

백서 쪽수는 "MORUMI_EOPPP_WhitePaper_v1.0" PDF의 쪽 번호다. 백서에는 Z 제어 비트 수준의 정의가 없다
(§5.1 p.46-47은 명령 그룹 수 25 = 누산 8 + 비누산 7 + 옵션 10만 적는다).

| 번호 | 구성 | 가정 | 근거 | 확신도 |
|---|---|---|---|---|
| V1-A1 | 클럭 | 한 클럭에 GPC 행 하나. 코어 c는 주소 g·128+c의 Z/Y 실행. 모든 코어는 이전 클럭의 X를 읽고 클럭 끝에 쓴다 | 백서 §4.3 p.35-36 (단일 GPC 동기), §4.7 p.41·§3.5 p.31 (덧셈/곱셈 1클럭); generator.py 375-378행 "모든 코어는 이전 사이클 값을 읽는다" | 문서 |
| V1-A2 | LXY 0x1F | X ← Y | eoppp_zcode.py `ZOp.LXY` "Y → X 직접 로드 (Init GPC 전용)" | 문서 |
| V1-A3 | ADD 0x00 | X ← Σ X[s], Y 비트 b ↔ s = c+b−16 (b∈[0,31]); 빈 마스크 → 0; 32비트 wrap | 백서 §4.5 p.37-38 (32-input Adder Network, 경로 설정 겸 합산); eoppp_zcode.add_mask; 수작업 MIF `ydmem4096x32-1.mif` GPC 1의 비트 계산 주석 "(0-4=-4)->(16+4=20)" | 문서 (wrap은 미확인) |
| V1-A4 | 분기 EQZ/GTZ/NEQZ/GTEZ + BRGPC_HOLD | Σ를 시험, 참이면 다음 GPC = 분기 코어의 X(초기화 행의 outLoop), 분기 코어 X 불변; 분기 코어가 있는데 참이 없으면 같은 행 반복, 없으면 g+1 | generator.py `_add_exit_core`·`_pass_cond` 주석, 정책 문서 B4; `ydmem4096x32-1.mif` Fibonacci 조건 코어 r7/r8 초기값 = "2 (outLoop)"; 2.0 M2/M3 | 의도 |
| V1-A5 | 동시 참 | 목표가 같으면 그 목표, 다르면 UnsupportedSemantics | 백서 §4.7 p.41 "32-condition branch … Priority Encoder + MUX" (우선순위 순서는 미기재). v1은 함수 내 모든 분기 목표가 같은 outLoop | 문서(존재)/미확인(순서) |
| V1-A6 | SUM_NEG(비트 8) + 분기 | 시험의 **여집합**: GTEZ+NEG ≡ Σ<0, GTZ+NEG ≡ Σ≤0 | 정책 문서 B3 "LTZ, LEZ 직접 사용 금지: GEZ, GTZ + SUM_NEG로 변환"; generator `_pass_cond` COND_OP_MAP | **미확인** (대안 `--sum-neg=negate`: −Σ를 시험) |
| V1-A7 | A-bank 읽기 (ADD+XD_MEM+A_BANK_RD, 모드 01) | 행 실행마다 현재 주소 원소를 읽고 주소+1. 읽은 값은 **같은 클럭**에 소비 코어에 보인다 | generator.py 377행 "배열 로드 → A-bank 스트림 값"(이번 반복 값으로 취급), `_apply_generic_streams`; MAC pSt 주석(입력 1 → 곱 2 → store 3) | 의도 |
| V1-A8 | A-bank 쓰기 (ADD+A_BANK_RD+A_BANK_WR, 모드 01) | X ← Σ, 같은 값을 현재 주소에 쓰고 주소+1. XD_MEM 없는 A_BANK_RD는 X에 영향 없음 | generator `_apply_generic_streams` "FIR 최종 코어와 동일" | 의도 |
| V1-A9 | 주소 모드 Z[15:14] | 00=0, 01=+1(접근 뒤), 11=유지, 10=ALU(미사용→Unsupported). 행 실행 시 적용 → 초기화 행 LXY(모드 00)가 주소를 0으로 | eoppp_zcode.py `ZCtrl.A_ADDR_*` 주석 | 문서(필드)/의도(사후 증가) |
| V1-A10 | 배열 로딩 | 함수 진입(gpc_start) 시 외부 로더가 그 함수의 배열 A-bank를 C 초기값(또는 시험 입력)으로 채움. 함수 사이 배열 전달은 모델링 안 함 | 2.0 M7a와 동일 | 하네스 |
| V1-A11 | SUM_NEG + ADD (뺄셈) | 기본: `symbols.json`의 `sum_neg_intent`(생성기 의도 op1 − op2)로 소스별 부호 결정 | Y-마스크는 소스 순서를 담지 못해 MIF만으로 어느 소스를 빼는지 정할 수 없음. eoppp_zcode 주석 "합산 부호 반전 (뺄셈)" | **미확인** (대안 `--sum-neg=negate`: X ← −Σ) |
| V1-A12 | SMT 0x08 (XX_LEFT_XD 없음) | X ← low32(X × s32(Y)) | eoppp_zcode "부호 곱셈"; generator 일반 경로 `x = x * k`(자기 코어 × 상수) | 의도 (하위 32비트는 미확인) |
| V1-A13 | SRSH 0x0A / LSH 0x0B | X ← X >> (Y&31) 산술 / X ← low32(X << (Y&31)) | eoppp_zcode "부호 우시프트", "좌시프트" | 문서 |
| V1-A14 | MAC 곱 SMT+XX_LEFT_XD+Y_LEFT_XD | 피승수 = 왼쪽 코어(c−1)의 이전 X, 승수 = Y(계수). Y_LEFT_XD("왼쪽 XD → Y")는 Y=계수와 충돌하므로 무시. 기본 `--mac=q31`: (a·h)>>31, 32비트 코어. 대안 `--mac=wide`: 정확한 곱·합, 루트가 A-bank에 쓸 때 >>31 | generator `_pass_mac_pipeline`, eoppp_zcode `decide_ctrl_bits('mac_left')`; C의 `>> 31`은 MIF 어디에도 없음 | **미확인** |
| V1-A15 | MAC store ADD+XX_LEFT_XD | X ← 왼쪽 코어(c−1)의 이전 X (마스크 자기 비트 무시) | 2.0 sim "1.0 MAC store 코어"; 정책 문서 3.4 pSt=3 | 의도 |
| V1-A16 | 정지 | 모든 Z/Y가 0인 행 또는 halt_gpc 도달 → 정지; MIF에 없는 행 → invalid_gpc | — | 하네스 |
| V1-A17 | 반환값 | 함수의 op 행을 벗어나는 순간 `return.core`의 X (또는 상수) | generator `_locate_return_value` "held in rN at loop exit" | 의도 |
| — | MESH_RIGHT(5), WRITE_EN(10), UMT, BAND/BXOR/BOR/BNOT, LTZ/LTEZ | v1 생성기가 내지 않음 → 만나면 Unsupported | generator.py(해당 플래그를 켜는 코드 없음) | — |

V1-A7과 V1-A1은 MAC 파이프라인 단계 주석(pSt)과 서로 맞는다: 입력(읽기, pSt1)과 xv0 복사가 같은 클럭,
곱 pSt2, store pSt3, 트리 레벨마다 +1. 그래서 MAC 출력의 지연은 **2 + 트리 깊이** 클럭이다.

## 3. 차등 검증 규약

- 대상 함수: `main()`이 호출하는 순서(=GPC 순서). 각 함수는 C 초기 상태의 새 프로세스에서 `main()`과 같은
  상수 인자로 호출한다(인자가 상수가 아니면 `error`).
- 비교: 반환값(반환형이 void가 아니면), 출력 배열(A-bank 쓰기 배열) 전체. 배열 크기를 넘는 A-bank 쓰기도 문제로 기록.
- 시행: C 초기값 1회 + 입력 배열이 있는 함수는 무작위 입력 1회(`--trials`, 파일 이름으로 시드 고정, 원소형 범위 안의 값).
- 상태: `match` / `mismatch` / `v1_rejected` / `sim_unsupported`(가정 밖 구성, 사이클 한도 2,000,000 초과) / `error`.
- 판정에는 쓰지 않는 기록: `observable`(상수가 아닌 비교값이 있는가), `alt`(SUM_NEG·MAC 대안 의미에서의 일치),
  `mac_comp`(MAC 지연을 보정한 앞부분 비교).
- 불일치·오류 사례는 `/tmp/v1oracle/keep/<스위트>__<파일>/`에 MIF·symbols.json·하네스와 함께 보존.

## 4. symbols.json (2.0 형식 호환)

```json
{"format": "eoppp-v1-symbols/1", "halt_gpc": 10, "mif_rows_emitted": 16,
 "functions": [{"name": "first_diff", "kind": "generic", "gpc_start": 6, "gpc_end": 7, "exit_gpc": 8,
   "return": null, "return_type": "void", "call_args": [],
   "arrays": {"fd_in": {"core": 0, "dir": "in", "size": 32, "init": [...], "elem_type": "int"},
              "fd_out": {"core": 1, "dir": "out", ...}},
   "sum_neg_intent": {"1": {"plus": [0], "minus": [3]}},
   "trip_count": 32, "mac": null, "vars": {...}, "cond_rhs_negated": []}]}
```

`return`은 `{"core": N}` / `{"const": N}` / `null`. 생성 실패 시 해당 함수에 `symbols_error`만 남고 MIF에는 영향이 없다.
MIF 불변 확인: `v1_regress.py snap`(boundary, bench, diff) 수정 전후 → PASS→PASS MIF 변화 0, 판정 변화 0
(boundary 18/21, bench 2/1, diff 1,949/2,181).

## 5. 결과 (2026-12-03, 기본 가정: `--sum-neg=intent --mac=q31`)

| 대상 | 프로그램 | match | mismatch | sim_unsupported | error | match 중 관찰 가능 |
|---|---|---|---|---|---|---|
| eoppp_kernels.c + eoppp_test.c | 2 (7 함수) | 0 | 2 | 0 | 0 | — |
| boundary v1 PASS | 18 | 18 | 0 | 0 | 0 | 1 |
| RTPG v1 PASS (manifest_v1 expected=pass) | 2,590 | 2,590 | 0 | 0 | 0 | 803 |
| diff_suite v1 PASS | 1,949 | 1,915 | 34 | 0 | 0 | 1,219 |
| holdout_suite v1 PASS | 2,069 | 2,031 | 38 | 0 | 0 | 1,115 |
| counterexamples v1 PASS | 20 | 16 | 4 | 0 | 0 | 14 |

함수 단위로 보면 kernels의 일반 경로 3함수(prefix_sum, first_diff, moving_sum4)는 C 초기값·무작위 입력 모두 일치하고,
checkclkfibo는 void·지역 변수뿐이라 비교할 관찰값이 없다. 불일치는 MAC 3함수(fir8, fir16, checkclkfir)다.

### 5.1 불일치 분류

| 분류 | 개수 | 예 | 원인 |
|---|---|---|---|
| (a) MAC 출력 지연 미보상 | 59 | fir8, fir16, checkclkfir, cl_name_zz, k_fir* 55개 | 출력 스트림이 2+깊이 클럭 늦게 쓰이고, 루프가 반복 수만큼만 돌아 마지막 L개 출력은 쓰이지 않는다. `--mac=wide`에서 지연을 보정하면 C 초기값·무작위 입력 모두 일치 → 탭·계수·트리 배치는 맞다 |
| (a) MAC 경로가 루프 종료 조건을 잘못 고름 | 8 | k_fir8__continue_loop(`if (i>1000) continue;`), k_fir8__if_in_loop, k_fir8__break_loop(×각 fir8/fir16, diff/holdout) | 몸체 안 `if`가 종료 분기가 되고 헤더 조건 `i<32`가 사라진다. continue/if는 첫 클럭에 탈출(출력 전부 0), break는 1,001회 돌며 배열 끝을 넘어 쓴다 |
| (a) MAC 경로가 인덱스 식을 무시 | 4 | k_fir8__offset_idx(`x8[i+1]`), k_fir8__idx_minus1(`x8[i-1]`, C에서도 x8[-1] 접근) | 입력 스트림을 항상 0번부터 읽는다 (일반 경로의 "인덱스는 루프 카운터" 검사가 MAC 경로에는 없다) |
| (a) MAC 경로의 전역 루프 상한 | 2 | k_fir8__bound_global(`i < mgN`, int mgN=32) | 상한 코어 초기값이 0(−32여야 함) → 첫 클럭에 탈출 |
| (a) 반복 안 상수 피연산자 누락 | 2 | cl_constg(`B[i] = i + K`, const int K=3), cl_constarr(`T[2]`) | 상수로 접힌 3에 코어가 없어 Y-마스크에 소스 i만 남는다 → B[i]=i |
| (a) 반복 안 복사값의 1클럭 지연 | 1 | cl_tmp(`int t = i; B[i] = t;`) | t가 자기 코어를 갖고 B[i]가 t의 이전 값을 읽는다 → B[i]=i−1 |

모든 불일치는 (a) v1 컴파일러의 실제 오컴파일로 판단했다. (b) 시뮬레이터 가정 문제·(c) 하네스 문제로 판정된 사례는
남아 있지 않다. MAC 지연 59건은 V1-A1·A7(1클럭 단계, 백서 p.41 "MAC 2 cycles through an inter-core
pipeline", 생성기 pSt 주석)에 기대는 판정이다. 어떤 가정에서도 마지막 L개 출력을 계산하는 클럭이 MIF에 없으므로
지연을 어떻게 해석하든 C 의미와 같지 않다.

추가 재현 예(스위트 밖, `/tmp/v1oracle/probe/`):

| 예 | 결과 | 원인 |
|---|---|---|
| nine.c (함수 9개) | f8 미실행, invalid_gpc | `_write_mif_file`이 GPC 0–15만 기록 → 9번째 함수 행이 MIF에 없음 (2.0에서 고친 결함) |
| retbound.c (`for (i=0;i<n;i++) …; return n;`) | 반환 −10 ≠ 10 | 루프 상한 변수는 음수로 저장(`cond_rhs_names`)되는데 반환값 코어로 그대로 보고 |
| ltexit.c (`while (x >= 5)`) | 일치 (V1-A6 아래). `--sum-neg=negate`면 불일치 | GTZ+SUM_NEG 종료 조건 |

### 5.2 가정 민감도

- SUM_NEG(V1-A6, A11)를 `negate`로 바꾸면, 기본 의미에서 일치하던 diff 14개, holdout 14개가 불일치가 된다
  (SUM_NEG 사용 프로그램: diff 61, holdout 61, kernels·boundary 4). 이 프로그램들의 정답 판정은 SUM_NEG 의미 확인에 달려 있다.
- MAC 곱(V1-A14): `q31`(곱마다 >>31)은 C 초기값(임펄스 입력)에서만 지연 보정 후 일치하고, 무작위 입력에서는 반올림 차이로
  불일치한다. `wide`(정확한 합 후 >>31)는 지연 보정 시 두 시행 모두 일치. 하드웨어가 어느 쪽인지 미확인.

## 6. 이 장치로 말할 수 있는 범위와 한계

말할 수 있는 것
- 위 가정 V1-A1..A17 아래에서, 시험한 입력에 대해 **일반 경로(비 MAC) v1 MIF는 스위트 전체에서 C와 일치**한다.
  단 cl_constg, cl_constarr, cl_tmp(counterexamples)와 스위트 밖 재현 예(함수 9개 이상, 루프 상한 변수 반환)는 실제 오컴파일이다.
- **MAC(FIR) 경로의 MIF는 C 의미와 같지 않다**(출력 지연·꼬리 누락). 계수·탭·트리 배선은 맞다(지연 보정 시 일치).

한계
- 정확성 증명이 아니라 시험 입력에 대한 차등 검증이다. RTPG 프로그램은 입력 배열이 없어 무작위 시행이 없고,
  match 중 관찰 가능한 값(상수가 아닌 반환값 또는 출력 배열)이 없는 경우가 boundary 17, RTPG 1,787, diff 696,
  holdout 916, counterexamples 2개다. 이들은 사실상 "상수 반환값을 맞게 적었다"만 확인한다.
- SUM_NEG, MAC 곱 크기, A-bank 같은 클럭 읽기, 32비트 wrap은 하드웨어 문서로 확인되지 않았다. 확인되면 v1_sim.py만 고쳐 다시 돌린다.
- SUM_NEG 뺄셈은 MIF에 소스 순서가 없어 생성기가 남긴 의도(`sum_neg_intent`)를 쓴다. 이 부분은 MIF만의 독립 검증이 아니다.
- 함수 사이 배열 전달, 전역 스칼라, 호출 인자가 상수가 아닌 경우는 모델링하지 않는다.
- 한 번의 `main()` 실행이 아니라 함수마다 C 초기 상태에서 비교한다 (V1-A10).
