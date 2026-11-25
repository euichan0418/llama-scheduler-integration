# Intel Integration V2 최종 호환성·성능 보고서

## 1. Executive Summary

Intel 4/8 설정 전달과 실행 검증은 성공했다. 사용자가 수동 실행한 신규 18 visits / 36 measured cohorts 결과는 AUDITED이며, 원본에 쓰지 않는 재감사에서 18/18 visits가 통과했다. 그러나 **Neutral과 Prefill-Pcore 모두 네 조건에서 Linux보다 평균 처리량이 낮았다**. Prefill-Pcore도 모든 조건에서 Neutral보다 평균적으로 낮았다. 설정 검증 성공과 스케줄러 성능 우위를 구분한다.

Linux-only B0/I 12 visits는 별도 대체 profile 탐색이다. I/B0 paired 평균은 ambient +8.31%, cpu25 +9.77%지만 n=3이며 변동이 크다. 정확한 A는 NOT_AVAILABLE이고 AMD pressure profile의 Intel 재현으로 해석하지 않는다. Intel Hybrid auto 기능은 설정 구현·비특권 검증이며 새 성능 결과가 아니다.

## 2. Repository and Build Identity

원본은 `codinghuman0/llama-scheduler`, 기준 branch `integration-v2`, 측정 runtime revision `2050ff940a38177405f0b00f858349a39209c65a`다. Git 이력과 GPL-2.0/MIT 및 원래 기여자 고지를 유지한다. 원본 remote는 보존하고 독립 Private 배포 대상은 `euichan0418/llama-scheduler-integration`, branch `feature/intel-hybrid-auto`다. 배포 작업의 새 commit을 과거 측정 binary revision으로 표기하지 않는다.

Runtime build ID: `246eb8325d9b885d74ab8f8932a3348088e00375f74d0caa51541ba7e99d2630`. OpenMP, state-only, AVX2/FMA/F16C/SSE4.2 source/compile/artifact checks를 통과한 동일 binary를 세 arm에 사용했다. Model SHA256: `f3bdf9cf31dee4b57ae4e455a1cb0d01b5c2c1b50d72d3112141c195506c2840`. Kernel: `7.0.0-43-generic`. 알고리즘 C/C++/BPF는 이번 수정에서 변경하지 않았다. 상세 소스 기여는 `new-a-workspace/experiments/team-integration-v2/NOTICE.md`와 `sources.lock.json`을 따른다.

## 3. Previous Intel 5/6 Audit

기존 캠페인 36 visits / 72 cohorts는 AUDITED이며 raw 재감사 36/36 PASS다. Resources intel-fixed6, compute/batch 5/6, HTTP/parallel8/8, affinity 0,2,4,6,8,9(4P+2E), policy fixed6, roles/state, mixed off였다. 외부 부하는 E-core CPU9였다. 원본 결과는 수정하지 않았다.

## 4. Host CPU Topology and Power

i5-1240P는 online/allowed 0–15, 물리 4P+8E다. P representatives는 0,2,4,6이며 SMT siblings는 1,3,5,7이다. 4/8 affinity는 0,2,4,6,8,9,10,11(4P+4E)이고 E8–11은 L2를 공유한다. CPU 번호는 detector 결과이며 자동 구성에서 하드코딩하지 않았다.

5/6 governor는 performance, 4/8의 동결된 governor는 powersave였다. cpuinfo_max_freq 기록도 P/E 1.7/1.2 GHz와 4.4/3.3 GHz로 다르다. 과거 no_turbo는 NOT_VERIFIED, 4/8 실행 전 no_turbo=0이 관측됐다. 이 값들은 측정 구간의 실제 실행 주파수가 아니다. AC는 연결 상태였다. 4/8 전원 profile은 performance였고 이를 변경하지 않았다. 온도 함수는 빈 dict를 반환하여 온도·throttling time series는 미확인이다.

## 5. Resource Configuration Root Cause

과거 portable 경로가 doctor와 visit에 resources auto를 다시 넘겨 Intel fixed6의 5/6을 선택했다. 이는 탐지 실패가 아니라 profile 전달·선택 문제다. 명시 resource, 동결 expected configuration, 실행 전 doctor/prepare/run 비교로 수정했다. fixed6/pressure는 legacy 5/6·6 CPU 계약이 있으므로 4/8에 강제하지 않았다. 기존 phase-fixed를 세 arm에 동일하게 사용했다.

## 6. Implementation Changes and Intel Hybrid Auto

새 intel-hybrid-auto는 usable online/allowed logical CPUs // 2를 batch, available physical P-core count를 compute로 쓴다. 모든 P 대표와 필요한 추가 E-core를 선택하고 SMT를 physical core로 중복 계산하지 않는다. auto는 검증된 Intel Hybrid에서만 새 profile을 선택한다. AMD auto/5/6 및 ordinary Intel 분기는 보존하고 명시 intel-4-8/intel-fixed6/physical은 덮어쓰지 않는다. HTTP/parallel은 8/8로 유지한다.

4P+8E, 6P+8E, 8P+8E, 8P+16E 합성 환경은 각각 4/8, 6/10, 8/12, 8/16이다. partial SMT/offline/cpuset, P-only의 유효 SMT envelope도 검증한다. 불확실한 P/SMT, 부족한 E/physical envelope, stale masks, quota/policy 불일치는 fail-closed다. 자세한 명령은 `new-a-workspace/docs/INTEL_HYBRID_AUTO.ko.md`에 있다. 원래 정책·userspace optimization 구현은 보존했다.

## 7. Intel 4/8 Scheduler Experiment

3 blocks × 2 loads × 3 arms = 18 visits, 각 8요청64tokens 및 singleton64tokens로 36 measured cohorts다. 동일 runtime/model/OpenMP/profile/pool/transport/CPU set과 기존 fixture/warmup/sampling을 사용했다. 비교 순서는 사전에 고정했다. 부하 대상은 기존과 동일한 CPU9이며 기존 0.22–0.28 core 및 block spread 0.025 계약을 raw 감사에서 검증했다.

아래 tok/s는 arm별 산술평균이다.

| Condition | 5/6 Linux | 5/6 Neutral | 5/6 Pcore | 4/8 Linux | 4/8 Neutral | 4/8 Pcore |
| --- | --- | --- | --- | --- | --- | --- |
| ambient-eight | 23.778 | 21.905 | 21.757 | 32.324 | 30.215 | 29.526 |
| ambient-single | 14.038 | 12.313 | 12.176 | 20.295 | 18.260 | 16.159 |
| cpu25-eight | 21.892 | 17.731 | 17.678 | 27.802 | 27.568 | 24.499 |
| cpu25-single | 13.419 | 10.180 | 9.584 | 19.792 | 16.341 | 14.798 |

4/8의 블록 대응 변화율(평균 처리량의 단순 비율이 아님):

| Condition | Contrast | Mean % | Median % | SD pp | Min/Max % | W/T/L | n |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ambient-eight | neutral/linux | -5.299% | -12.474% | 14.863 | -15.214/+11.790 | 1/0/2 | 3 |
| ambient-eight | prefill-pcore/linux | -7.073% | -13.214% | 21.131 | -24.453/+16.449 | 1/0/2 | 3 |
| ambient-eight | prefill-pcore/neutral | -2.525% | -0.846% | 7.671 | -10.897/+4.167 | 1/0/2 | 3 |
| ambient-single | neutral/linux | -10.004% | -9.240% | 1.482 | -11.712/-9.059 | 0/0/3 | 3 |
| ambient-single | prefill-pcore/linux | -20.516% | -13.256% | 15.914 | -38.766/-9.527 | 0/0/3 | 3 |
| ambient-single | prefill-pcore/neutral | -11.577% | -1.749% | 18.278 | -32.666/-0.316 | 0/0/3 | 3 |
| cpu25-eight | neutral/linux | -0.231% | +1.249% | 10.445 | -11.338/+9.395 | 2/0/1 | 3 |
| cpu25-eight | prefill-pcore/linux | -11.920% | -11.705% | 5.351 | -17.375/-6.680 | 0/0/3 | 3 |
| cpu25-eight | prefill-pcore/neutral | -10.905% | -7.831% | 12.320 | -24.471/-0.414 | 0/0/3 | 3 |
| cpu25-single | neutral/linux | -17.425% | -17.515% | 1.643 | -19.021/-15.739 | 0/0/3 | 3 |
| cpu25-single | prefill-pcore/linux | -25.163% | -18.152% | 15.879 | -43.341/-13.996 | 0/0/3 | 3 |
| cpu25-single | prefill-pcore/neutral | -9.543% | -2.863% | 18.099 | -30.032/+4.267 | 1/0/2 | 3 |

개별 4/8 블록 tok/s:

| Condition | Block | Linux | Neutral | Pcore |
| --- | --- | --- | --- | --- |
| ambient-eight | 1 | 36.043 | 31.547 | 31.280 |
| ambient-eight | 2 | 27.546 | 30.794 | 32.077 |
| ambient-eight | 3 | 33.383 | 28.304 | 25.220 |
| ambient-single | 1 | 20.842 | 18.401 | 18.079 |
| ambient-single | 2 | 20.101 | 18.243 | 18.186 |
| ambient-single | 3 | 19.943 | 18.136 | 12.212 |
| cpu25-eight | 1 | 30.762 | 27.274 | 27.161 |
| cpu25-eight | 2 | 26.523 | 26.854 | 24.751 |
| cpu25-eight | 3 | 26.122 | 28.577 | 21.584 |
| cpu25-single | 1 | 19.628 | 16.539 | 16.065 |
| cpu25-single | 2 | 19.958 | 16.162 | 11.308 |
| cpu25-single | 3 | 19.790 | 16.324 | 17.020 |

arm별 median/SD/min/max/n과 추가 지표는 공유용 `published-summary.json`에 보존했다. n=3 bootstrap 구간은 탐색 참고값이며 확증으로 해석하지 않는다.

## 8. Intel B0/A/I Runtime Experiment

모든 arm이 SCHED_OTHER인 별도 Linux-only 3 blocks × 2 loads × B0/I = 12 visits다. 8 concurrent requests ×128 tokens=1024 tokens/cohort, 같은 양의 warmup 후 측정했다. B0 revision `7a2db1a0cf38e5f4eb278a58c3903d295258d0ea`, I revision `2050ff940a38177405f0b00f858349a39209c65a`. CPU/threads 4/8, HTTP/parallel8/8, unified-conservative/phase-fixed/roles/state, mixed off다. A의 정확한 AMD frozen identity가 없어 A/B0와 I/A는 NOT_AVAILABLE다.

AMD measured new-1/new-2 raw fixtures가 로컬에 없어 공통 reference heldout-1/2를 사용했다. legacy pressure는 4/8과 호환되지 않아 profile 이름을 바꾸고 별도 experiment identity로 측정했다. 이 실험을 AMD pressure-profile 재현 또는 모든 runtime 기능의 추가 기여 분리로 주장하지 않는다.

| Load | B0 mean tok/s | I mean tok/s | Paired mean % | Median % | SD pp | W/T/L | n |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ambient | 36.299 | 39.051 | +8.310% | +2.143% | 12.963 | 2/0/1 | 3 |
| cpu25 | 34.350 | 37.710 | +9.772% | +5.233% | 9.823 | 3/0/0 | 3 |

| Load | Block | Fixture | B0 tok/s | I tok/s | Paired I/B0 |
| --- | --- | --- | --- | --- | --- |
| ambient | 1 | heldout-1 | 43.362 | 43.181 | -0.417% |
| ambient | 2 | heldout-2 | 33.385 | 41.133 | +23.205% |
| ambient | 3 | heldout-1 | 32.150 | 32.839 | +2.143% |
| cpu25 | 1 | heldout-1 | 39.203 | 41.255 | +5.233% |
| cpu25 | 2 | heldout-2 | 33.821 | 40.937 | +21.043% |
| cpu25 | 3 | heldout-1 | 30.027 | 30.939 | +3.039% |

모든 paired generated token IDs와 warmup/measured count, request ordering, sampling, cache_n=0 계약이 일치했다. n=3에서 ambient 2승1패·cpu25 3승이며 성능 우위를 확정하지 않는다.

## 9. Cross-Platform Comparison

각 값은 해당 캠페인 내부의 mean paired percentage다. 서로 다른 캠페인의 표본·CI를 합치지 않았다. 5/6→4/8에는 thread 수 외에도 policy, P/E 비율, CPU 집합, 전원/주파수 조건과 표본 수가 달라진다. 절대 tok/s 상승을 자원 구성의 인과적 효과로 단정하지 않는다.

| Condition | Contrast | AMD 5/6 | Intel 5/6 | Intel 4/8 |
| --- | --- | --- | --- | --- |
| ambient-eight | neutral/linux | +0.16% | -7.87% | -5.30% |
| ambient-eight | prefill-pcore/linux | -0.58% | -8.51% | -7.07% |
| ambient-eight | prefill-pcore/neutral | -0.70% | -0.68% | -2.53% |
| ambient-single | neutral/linux | +1.04% | -12.14% | -10.00% |
| ambient-single | prefill-pcore/linux | +1.84% | -13.17% | -20.52% |
| ambient-single | prefill-pcore/neutral | +0.82% | -1.15% | -11.58% |
| cpu25-eight | neutral/linux | -0.53% | -18.51% | -0.23% |
| cpu25-eight | prefill-pcore/linux | -0.63% | -18.73% | -11.92% |
| cpu25-eight | prefill-pcore/neutral | -0.10% | -0.30% | -10.91% |
| cpu25-single | neutral/linux | -11.09% | -23.75% | -17.43% |
| cpu25-single | prefill-pcore/linux | -3.20% | -28.04% | -25.16% |
| cpu25-single | prefill-pcore/neutral | +9.43% | -5.82% | -9.54% |

AMD runtime 결과와 Intel 대체 profile 비교:

| AMD campaign | Load | Contrast | AMD paired % | Intel paired % |
| --- | --- | --- | --- | --- |
| 1 | ambient | I/B0 | +18.11% | +8.31% (대체 profile) |
| 1 | ambient | A/B0 | +17.44% | NOT_AVAILABLE |
| 1 | ambient | I/A | +0.57% | NOT_AVAILABLE |
| 1 | cpu25 | I/B0 | +32.88% | +9.77% (대체 profile) |
| 1 | cpu25 | A/B0 | +33.79% | NOT_AVAILABLE |
| 1 | cpu25 | I/A | -0.68% | NOT_AVAILABLE |
| 2 | ambient | I/B0 | +17.92% | +8.31% (대체 profile) |
| 2 | ambient | A/B0 | +17.14% | NOT_AVAILABLE |
| 2 | ambient | I/A | +0.68% | NOT_AVAILABLE |
| 2 | cpu25 | I/B0 | +37.43% | +9.77% (대체 profile) |
| 2 | cpu25 | A/B0 | +36.77% | NOT_AVAILABLE |
| 2 | cpu25 | I/A | +0.49% | NOT_AVAILABLE |

## 10. Policy Activation and Fallback

Intel 4/8 Prefill-Pcore는 실제 attempts/hits가 비영이며 PREFILL/DECODE phase_seen bit와 state receiver를 raw audit에서 검증했다. 단순 CPU 탐지 성공만으로 활성화를 판단하지 않았다. 아래 카운터는 warmup·측정 및 사이 구간을 포함한 visit 전체다.

| Arm | Metric | Intel 5/6 | Intel 4/8 |
| --- | --- | --- | --- |
| neutral | visits | 12 | 6 |
| neutral | attempts | 0 | 0 |
| neutral | hits | 0 | 0 |
| neutral | mask_violations | 0 | 0 |
| neutral | tracking_failures | 0 | 0 |
| neutral | fallback_count | NOT_AVAILABLE | NOT_AVAILABLE |
| neutral | per_core_type_runtime | NOT_AVAILABLE_LITE | NOT_AVAILABLE_LITE |
| neutral | phase_seen_bitmask | 14 | 14 |
| neutral | object_sha256 | c1a64367b50f54d39d17132420389ecdd38cd4dd6c2eda043bbebeae5c5d93e8 | c1a64367b50f54d39d17132420389ecdd38cd4dd6c2eda043bbebeae5c5d93e8 |
| prefill-pcore | visits | 12 | 6 |
| prefill-pcore | attempts | 601150 | 406954 |
| prefill-pcore | hits | 446745 | 258365 |
| prefill-pcore | mask_violations | 0 | 0 |
| prefill-pcore | tracking_failures | 0 | 0 |
| prefill-pcore | fallback_count | NOT_AVAILABLE | NOT_AVAILABLE |
| prefill-pcore | per_core_type_runtime | NOT_AVAILABLE_LITE | NOT_AVAILABLE_LITE |
| prefill-pcore | phase_seen_bitmask | 14 | 14 |
| prefill-pcore | object_sha256 | 9c7cefce86ba6d435b9d230ebf832bc9778a48034b75c2de93d5db16519eba21 | 9c7cefce86ba6d435b9d230ebf832bc9778a48034b75c2de93d5db16519eba21 |

AMD placement는 P representatives가 없어 attempts=hits=0인 NEUTRAL_FALLBACK_NO_P_REPRESENTATIVES였다. 이를 P placement 최적화 성공으로 해석하지 않는다. attempts−hits를 fallback 횟수라고 부르지 않는다. Lite per-P/E runtime 및 상세 fallback 횟수는 NOT_AVAILABLE다.

## 11. CPU Time, Migration and Phase Metrics

아래는 4/8 cohort별 arm 산술평균이다. CPU time은 서버 전체 thread CPU 합이며 migration은 안정된 TID/starttime의 /proc sched 차이다. Prefill/Decode tps는 기존 request timing 합산 지표로, 동시 요청이 겹치므로 cohort 처리량·TTFT와 동일하지 않다.

| Condition | Arm | Server CPU s | Migrations | Request Prefill tps | Request Decode tps |
| --- | --- | --- | --- | --- | --- |
| ambient-eight | linux | 85.24 | 650.0 | 23.052 | 6.826 |
| ambient-eight | neutral | 88.26 | 1329.3 | 22.791 | 6.186 |
| ambient-eight | prefill-pcore | 87.82 | 9828.3 | 24.827 | 5.634 |
| ambient-single | linux | 15.16 | 103.3 | 116.733 | 31.673 |
| ambient-single | neutral | 16.29 | 809.7 | 111.234 | 27.629 |
| ambient-single | prefill-pcore | 18.85 | 2444.3 | 101.420 | 24.133 |
| cpu25-eight | linux | 93.69 | 1967.7 | 19.985 | 5.913 |
| cpu25-eight | neutral | 80.83 | 1634.3 | 22.233 | 5.359 |
| cpu25-eight | prefill-pcore | 89.57 | 10057.7 | 20.903 | 4.599 |
| cpu25-single | linux | 15.03 | 286.0 | 112.627 | 31.079 |
| cpu25-single | neutral | 16.05 | 988.3 | 98.123 | 24.909 |
| cpu25-single | prefill-pcore | 17.83 | 2580.7 | 91.559 | 22.245 |

P의 migration과 wall time 증가가 함께 관측되더라도 migration이 원인이라고 확정하지 않는다. callback cost, CPU selection, DSQ, worker synchronization이 분리되지 않았다. TTFT/TPOT, streaming P50/P95 및 Lite P/E 실행 시간은 NOT_AVAILABLE다.

## 12. Correctness, Safety and Tests

36/18 scheduler visits 및 B0/I 6쌍 raw readback PASS. 모델·DSO·server argv·worker policy/affinity·CPU load·receiver·selected-child isolation·exit/cleanup guard를 유지했다. 신규 커널 캠페인은 사용자가 AGENTS.md에 따라 수동 실행했고, 이번 배포 준비에서 커널 로드나 새 성능 실험은 하지 않았다. SCX_OPS_SWITCH_PARTIAL과 기존 알고리즘은 변경하지 않았다.

신규 scheduler 각 visit은 loader exit/worker cleanup/disabled 상태 검사를 통과했고 현재 sched_ext는 disabled다. 전역 BPF link inventory는 비특권 조회가 거부되어 NOT_VERIFIED이며 모든 링크 부재를 주장하지 않는다. Model-free 101 tests, attribution audit test, canonical build/reuse, make 및 make check를 재검증한다. make check의 2개 dependency skip은 기존 제한이다. auto profile로 새 실제 worker/performance 검증은 별도 후속 과제다.

## 13. Root Cause Hypotheses

| Hypothesis | Assessment | Reason |
| --- | --- | --- |
| A resource mismatch | CONSISTENT_WITH_EVIDENCE | 설정 전달 문제는 확인; 성능 변화는 policy/power confounded |
| B topology awareness | CONSISTENT_WITH_EVIDENCE | 새 Neutral도 모든 조건 평균에서 Linux보다 낮음 |
| C shared infrastructure | CONSISTENT_WITH_EVIDENCE | N/P 공통 저하; 최소 reference와 분리 안 됨 |
| D external load handling | INSUFFICIENT_EVIDENCE | cpu25-eight Neutral은 평균 -0.23%이나 표본 작고 변동 큼 |
| E placement side effects | CONSISTENT_WITH_EVIDENCE | 정책 활성화에도 P/N 모두 음수; 인과 분리 없음 |
| F userspace/kernel interaction | CONSISTENT_WITH_EVIDENCE | Linux B0/I 평균 증가와 N/P 저하 공존; profile 차이로 인과 미확정 |

어느 가설도 ROOT_CAUSE_CONFIRMED가 아니다. Linux arm은 통합 I이며 B0가 아니다. N/L 차이를 전부 BPF callback overhead로 간주하지 않는다.

## 14. Research Limitations

전원/governor/cpuinfo_max 기록·runtime policy·선택 CPU/P:E·revision·kernel·sample size·workload 차이가 있다. Intel 4/8 n=3은 기존 n=6 확증을 대체하지 않는다. A 및 원래 AMD pressure 재현, 온도/주파수 time series, P/E CPU time, TTFT/TPOT은 미해결이다. raw model outputs, TIDs/PIDs와 빌드는 새 Git commit에 싣지 않고 로컬에 보존했다. 공유용 숫자 요약과 raw 결과 해시/경로를 아래에 남긴다.

## 15. Next-Step Recommendation

호환성 수정과 자동 구성 기능을 유지하고 성능 최적화는 별도 연구로 한다. Case B/C에 따라 Minimal Neutral reference와 Integration Neutral을 비교해 공통 infrastructure와 placement policy 영향을 분리한다. 이후 P/E execution time, phase별 synchronization/migration, DSQ/CPU selection의 controlled ablation을 검토한다. 이번 변경에는 Minimal Neutral이나 새 알고리즘이 없다. 같은 power/policy에서 resource 효과를 통제한 후에만 6-block 확증을 제안한다. Userspace B0/I 탐색치는 보존하고 A identity/pressure 호환성 확보 전 전체 기능 기여를 확정하지 않는다.

## 16. Evidence Paths and Reproduction

공유용 숫자 요약: `new-a-workspace/experiments/intel-4-8-validation-v1/published-summary.json`.

| Campaign | Local raw path (not uploaded) | results.json SHA256 |
| --- | --- | --- |
| Intel 5/6 | state/integration-v2/prefill-smoke-placement.Wc0DU4Xk/campaign | 248fd0f82d7bbd94b2241f3f1b06f2a58ef912ec51cc7c71b91d9a27733b0bbf |
| Intel 4/8 | state/integration-v2/prefill-smoke-placement.I5X4xedq/campaign | c5e0eb5a1979d4cb9cd6a824583a19cde726674ffb2389674aae2927b29d079f |
| Intel B0/I | state/integration-v2/intel-4-8-runtime-attribution-20261125 | 3f97567fb784cd8411e04aeef02dc9c27f427ca82227b4cf5850d7386b88af76 |

경로는 new-a-workspace 기준 로컬 보존 위치다. raw evidence가 없는 새 clone에서 원시 결과 재감사를 수행했다고 주장할 수 없다. portable summary로 이 보고서를 재생성하는 명령은 다음과 같다.

```bash
python3 -B new-a-workspace/experiments/intel-4-8-validation-v1/report.py
python3 -B new-a-workspace/tools/integration_v2/runtime.py test
python3 -B -m unittest discover -s new-a-workspace/experiments/intel-4-8-validation-v1 -p 'test_*.py'
make -j2
make check
```

새 호스트 설정 확인·build/run 예시는 README 및 INTEL_HYBRID_AUTO.ko.md를 따른다. 과거 캠페인을 재실행·덮어쓰지 않는다. freeze된 원시 source snapshots는 캠페인 안에 있으며 후속 harness 변경과 구분한다. 커널 로드는 항상 수동 체크포인트다.
