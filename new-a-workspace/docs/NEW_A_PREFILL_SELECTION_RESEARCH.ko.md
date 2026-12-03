# NEW_A 유효 Prefill 선택 원리 비교 — P / T

관리자 설치 진입의0664 권한 오류를 수정했다. 최초 준비 기록은 보존하며 최신 실행 경로·근거는 `NEW_A_PREFILL_SELECTION_INSTALLER_REPAIR.ko.md`를 따른다.

이번 산출물은 **새 성능 개선 결과가 아니라 검증된 실행 준비물**이다. 실제 sudo·관리자 설치·BPF load/attach·추론·성능 측정은 실행하지 않았다. 기준 H를 교체하지 않는다. 작업 설명의 A/B/C는 과거 산술 A, Linux B, NEW_A E 등의 실험 이름이 아니다.

## 출발점·기존 결과 재검증

원래 연구 worktree는 `policy-directions-20261203/worktree`, branch `research/new-a-policy-directions`, HEAD `77381b23ed9086a4114f8ac5cdab4bca2fe83d07`였고 clean이었다. 이 브랜치와 공유 H `2a67a7faceaa04d160530d412e01c3d9d070b292`, N, 원래 루트의 사용자 미커밋 변경을 보존했다. 새 `research/new-a-prefill-selection` worktree에서 작업한다. 공통 서버·모델은 복사하지 않았으며 독립 소스 checkout은 약78MiB다.

완료된 `broker-install-contract-repair-20261203/ready`의 기능8·탐색16·전체24 성공을 **원래77381b2 소스의 공식 raw validator**로 재검증했다. 중복/누락 없이 모두 검증됐고 재계산 JSON은 `analysis-explore-bc4ffa98d7d541dca5e0da4716d2ff36/analysis.json`과 정확히 같았다. 원시 tree/hash는 보존했다. 확대·확인 결과는 없으며 사전 선택 결과는 NO_CANDIDATE_PASSED_EXPLORATION_KEEP_H다.

| 이전 정책 | 완료 평균 ms | Prefill 평균 ms | Decode 평균 ms |
|---|---:|---:|---:|
| C Linux | 17123.369986 | 11198.865250 | 5917.545000 |
| H | 17728.650274 | 11564.908250 | 6153.049750 |
| F: Shared FIFO | 17757.033855 | 11576.750500 | 6171.153000 |
| R: 전체 단계 PRNG | 17880.909432 | 11496.381750 | 6375.308750 |

R−H Prefill은 평균−68.526500ms·4승0패, 블록별−56.054/−61.771/−116.410/−39.871ms다. Decode+222.259000ms·0승4패, 완료+152.259158ms·0승4패이므로 전체 R을 채택하지 않는다. F도 확대하지 않는다. 이 수치는 새 표본에 합산하지 않는다. R Prefill과 H Decode의 평균 합은 P/T 예측값이 아니다.

## 실제 R의 범위

봉인된 R 소스는 부모 H SHA256 `137df2edd674a60fe7fcc74bd5e40744abb69e7f2742dfee96896c36a7292696`의 `pick_idle_from_list()` 내 `p->pid % count` 한 곳을 `bpf_get_prandom_u32() % count`로 바꿨다. 소스·객체·생성기·명령을 대조했고 테스트용 전체 R reference의 SHA는 봉인된 R source SHA와 일치했다.

- helper는 정상 비어 있지 않은 등급을 탐색할 때마다 새 난수를 읽는다. 소스 함수1곳이 인라인되어 객체에는3개 정적 호출 지점이 있다. 한 callback에서 실제0~3회이며, 빈/비정상 count에서는 호출하지 않는다.
- H의 검증된 gate가 열려 있고 직전 E CPU가 허용/온라인/원자적 idle 확보에 성공하면 X가 먼저 반환한다. 이때 tier PRNG는0회다.
- X 실패 뒤 P→E→SMT 순서로 순회한다. **Decode·비활성에도 그 직접 탐색 helper가 호출되므로 전체 R은 Prefill 전용이 아니다.**
- count가1..1024인 경우에만 modulo하고, cyclic index와 CPU ID 범위를 검사한다. 후보 CPU마다 현재 affinity·online·atomic idle 확보를 확인한다. 모두 실패하면 기존 default helper를1회 호출한다.
- enqueue/dispatch/running/stopping, weighted-vtime,20ms slice, DSQ, Guard, H 제어·probe는 공통이다. 현재 kernel에서 PRNG 호출이 있는 과거 R의 실제 verifier/실행 성공은 저장 raw로 확인됐으나 새 후보의 verifier 성공으로 대신하지 않는다.

## 후보와 슬롯 identity

기존 검증된 유한 broker는 F/R 두 후보 슬롯을 사용한다. 그 실행·권한 구조를 재사용하되 **새 study ID/이름/소스·객체 해시로 구별**한다. 이전 F/R의 이름을 새 정책이라고 숨기지 않는다. manifest/protocol/요청 configuration/identity/ready/console/분석/CSV가 별칭을 기록하며 틀린 study/후보명은 차단한다. 옛 F/R worktree·계약은 그대로다.

| 실제 새 Arm | 실제 식별자 | 내부 broker 슬롯 | 상태 |
|---|---|---|---|
| C | Linux | C | 기준 |
| H | 기준 H | H | 원본 보존 |
| P | H_PREFILL_RANDOM_TIER_START | F | 구현·빌드·비특권 검증 |
| T | H_PREFILL_LIFETIME_HASH_START | R | 구현·빌드·비특권 검증 |
| DFL Prefill 대조 | 현재 HWE 구현 동일성 미확인 | 없음 | 보류·실행군 제외 |

### P — 작업 설명의 후보 A

H의 **유효 gate snapshot**과 process-cookie 확인 뒤, X의 직전 idle E 선택을 먼저 유지한다. 실패한 Prefill에서만 등급별 시작점을 새 PRNG로 정한다. Decode·비활성·poison·다른 TGID·identity 불일치는 H의 PID 시작점/기존 fallback을 사용한다. 별도 phase 값만 보는 구현이나 detach/attach가 아니다.

counts map 누락을 그 callback에서 직접 확인하면 기존 h_fail/poison을 유지하고 local gate도 닫는다. 알려진 실패 뒤에 이전 snapshot으로 새 후보를 실행하지 않도록 하는 안전 처리다. 이를 정상 표본으로 인정하지 않는다.

Decode CPU 선택 **규칙**이 H와 같아도 분기 비용·Prefill에서 남은 배치/캐시·진행 중 선택/DSQ 잔여 효과가 같다고 보장할 수 없다.

### T — 작업 설명의 후보 C

H도 이미 PID modulo로 시작점을 유지한다. 따라서 “H에는 안정성이 없다”는 주장은 틀리다. T는 R 이득이 매회 난수의 변동 때문인지, 다른 분산 매핑 때문인지 조사할 **탐색 대조**다. L의 직전 CPU 우대나 P의 callback별 재추첨과 다르다. 효과의 직접 근거는 아직 없다.

- 유효 Prefill에서 X 실패 후 한 번 읽은 task start_boottime, PID와 요청 세대를 담은 검증 gate로32bit mix를 계산한다. 같은 태스크·세대에서 시작점은 반복 호출 간 동일하다. marker 없는 연속 Prefill에서도 같은 세대를 사용한다.
- 별도 map/캐시/selected CPU 저장은 없다. 요청 종료·Decode·새 ARM에는 기존 H gate가 닫혀 자동 비활성화된다. PID가 재사용돼도 이전 태스크 상태를 조회하지 않는다. hash 충돌은 identity 인증 수단이 아니며 허용된다. 프로세스 재사용은 기존 H cookie/세대 계약이 차단한다.
- 등급 순서는 P→E→SMT이고 X가 먼저다. hash는 topology 등급 목록의 cyclic 시작점이다. 실효 선호는 그 순서에서 현재 허용·온라인인 CPU이며 idle 확보가 실패하면 즉시 다른 CPU를 찾는다. 특정 CPU를 기다리거나 affinity를 고정하지 않는다.
- affinity 제한 시 균등 분산은 보장하지 않는다. 후보마다 같은 CPU로 충돌할 수 있으며 atomic claim 실패와 전체 순회/fallback으로 처리한다. 현재 affinity/online/idle 상태를 캐싱하지 않는다. 실험 중 topology/affinity 변경을 허용하도록 Guard를 완화하지 않는다.
- 유효한 task lifetime 읽기가0이면 h_fail/poison 후 H 경로로 닫고 표본을 거부한다. X가 이미 성공한 경우에는 불필요한 lifetime 읽기를 하지 않는다.
- 태스크 이름/OpenMP index로 batch 전용 워커를 추정하지 않는다. 등록 TGID의 보조 태스크도 적용 대상일 수 있다. 독립 서버·CPU OpenMP·parallel1·제어된 순차 요청 범위다.

## DFL helper 조사와 보류 이유

현재 `/proc/version_signature`는 Ubuntu7.0.0-44.44~24.04.1-generic /7.0.14이며 source package는 linux-hwe-7.0이다. 실제 BTF SHA는 `b46a7adb3d4d3738fce0038feb494055ca43ed398cad4148c52954d3e68e7825`이고 `scx_bpf_select_cpu_dfl`의4인자 원형(p,prev_cpu,wake_flags,is_idle)을 확인했다. H에도 이미 최종 fallback으로 존재한다. 이는 Linux 기본 스케줄러 전체가 아니다.

관련 [Ubuntu7.0.0-44.44 ext_idle.c](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/kernel/sched/ext_idle.c?h=Ubuntu-7.0.0-44.44)와 header를 확보했다. 참조 구현은 affinity·migration 제한과 RCU/태스크 lock을 다루며 idle test-and-clear 경로가 있다. 내부 성공이면 is_idle=true, 일반적인 idle 미선택이면 is_idle=false/prev_cpu를 반환한다. **WAKE_SYNC에는 원자적 idle clear 없이 waker CPU를 반환하는 경로도 있어, true를 모든 경로의 atomic idle 확보 증거라고 해석하면 안 된다.** DSQ 삽입은 caller의 몫이다.

그러나 실행 중인 정확한 HWE 태그 경로에서는 유효한 소스를 받지 못했다(Invalid OpenID transaction/접근 실패). 관련 Ubuntu 원문과 HWE 바이너리의 구현 동일성은 미확인이다. 따라서 BTF 원형만 믿고 후보 B를 만들어 실행군에 넣지 않았다. ABI/kfunc 존재를 unsupported라고 판정한 것도 아니다.

후속 구현에는 정확한 HWE 소스/patch 대응, wake-sync/nonidle/migration 및 호출 문맥 검증이 필요하다. helper를 한 번 호출하고 결과의 의미대로 local dispatch/기존 enqueue를 처리해야 하며, 재 test-and-clear 또는 무조건 추가 custom fallback을 붙이지 않는다. 이번에는 관련 대조를 구현·측정하지 않는다.

## 실제 함수·빌드 검증

실제 생성 selector와 실제 h_state 함수를 native로 컴파일했다. P의 유효 gate는 봉인된 전체 R reference와 CPU·idle 시도 순서·PRNG 호출 횟수·DSQ/mask/default 효과를 비교하고, 비활성/Decode/오류는 H와 비교했다. T는 명시된 hash 매핑과 H의 동일 cyclic 탐색으로 비교했으며 H와 항상 같은 CPU를 요구하지 않는다.

48000개 직접 차등 사례 외에 count0/1/1024/1025/UINT_MAX, PRNG0/UINT_MAX, 빈 등급·제한된 mask·offline·idle 실패/경쟁·process/TGID 불일치·task lifetime0·map 실패를 확인했다. 기본 helper에 원래 task identity/prev/wake flags를 전달하고, 기존 claim 뒤에 default helper를 다시 부르지 않으며, mask get/put·local insert/claim이 중복되지 않음을 검증했다. gate가 claim 중 닫히는 순서를 주입하여 기존 H처럼 이미 시작한 선택은 취소하지 않는 snapshot 한계를 확인했다.

실제 H 상태 함수로 연속 Prefill·return 경계·첫 Decode·새 요청 세대·stale phase·UNKNOWN/MIXED·정상 STOP을 검사했다. 실제 Loader/제어 socket/공식 CLI/Supervisor 경로의21회귀·16 lifecycle·5 설치 연결과 공통 CDH25를 실행해 통과했다. kernel/kmsg/권한 목적지·LLM은 대역이며, 실제 파일/SHA/lease/flock/quota/IPC는 구현을 사용한다. root 설치기가 만든 파일을 실제 native broker가 읽으며 이상적 상태를 별도로 만들어 성공시키지 않는다. EOF/ACK/서버 실패/Ctrl+C/마감·정리 경쟁·최초/후속 오류 보존 회귀도 유지한다.

과거 자기 잠금 충돌의 재현은 **별도 historical stage**로, 실제 새 P/T Loader 객체는 **current stage**로 분리했다. 과거 객체로 새 후보 연결 검증을 대신하지 않는다. ROOT/RULE 혼합·ELF/manifest 불일치·설치 후 status 실패·인증과 admission 구분·quota 소진·정책별 객체/program 목록을 계속 검증한다. 모의 성능 결과는 실제 raw 재개에서 거부된다.

정적 객체에서 H와 P/T의 executable 차이는 **llama_select_cpu section 하나**다. 나머지 callback/probe byte와 relocation, H 상태 ABI·12프로그램·SCX_OPS_SWITCH_PARTIAL=8을 검사했다.

| 객체 | select_cpu 8byte 슬롯 | 조건분기 지점 | PRNG helper 정적 지점 | kernel-read helper 정적 지점 |
|---|---:|---:|---:|---:|
| H | 377 | 55 | 0 | 3 |
| 이전 전체 R | 379 | 55 | 3 | 3 |
| P | 422 | 58 | 3 | 3 |
| T | 480 | 66 | 0 | 4 |

map lookup의 일반 helper 지점은 모두3개다. 이는 source/helper static call site이며 실행 빈도·호출당 시간·ms 비용이 아니다. P의 gate 분기와 T의 identity read/mix 비용이 이득을 상쇄할 수 있다. compiled slots 감소를 목표로 삼거나 성능 이득으로 환산하지 않았다.

## 새 실험 계약과 사전 선별

실행 가능한 전체 후보 P/T만 C/H와 비교한다. 서버·DSO·모델·fixture·입력920/출력128·compute4/batch8/HTTP8/parallel1·동적 topology로 검증된P4+E4·roles/scalar/mixed off·워밍업2/측정1·cache0·출력 검증을 유지한다. Runtime Statistics와 외부 수집기는 OFF다. H 계열 제어·FULL Guard 비용은 포함하며 분리하지 못했다. Process CPU Time/Migration은 NOT_AVAILABLE이다.

- 기능8: C/H/P/T 각각 Audit/Clean, 모두 공식 raw 검증과 같은 출력이어야 성능으로 간다.
- 탐색4블록16방문: **C H P T / H P T C / P T C H / T C H P**. 각 arm이 모든 위치에1회씩 있다.
- P/T의 Prefill 평균·중앙값<0,4쌍 중3승 이상, 모든 Prefill LOO 평균<0과 **완료시간의 같은 기준**을 함께 요구한다. Decode 평균 증가2% 이하는 탐색 screen이며 비열등/동등성 한도가 아니다. 완료시간이 나쁜 Prefill-only 후보는 확대하지 않는다.
- 모두 통과하면 완료시간 차이 평균이 더 작은1개만 선정, 정확한 동률은 우선순위 P를 먼저 택한다. 유리한 극값을 제거하거나 방문 수를 늘리지 않는다.
- 확대3블록9방문: C/H/선정 후보가 각 위치1회. Prefill·완료 평균/중앙값<0·각2승 이상과 같은 Decode screen을 요구한다.
- 독립 확인6블록18방문: C/H/선정 후보의6순열을 사용하고 각 위치2회다. 새6쌍에서 완료시간의 평균/중앙값<0·최소5승·대응 Student t95 상한<0·모든 LOO 평균<0을 H에 대한1차 기준으로 둔다. Linux 보조 비교와 Prefill/Decode도 별도 보고한다. phase 동등성이나 Decode 유지 보장은 선언하지 않는다.

기능·탐색·확대·확인 표본은 합산하지 않는다. 탐색 평균1위와 독립 우위를 구분하며, 모든 단계에 블록별 값·방향·구간·LOO·실행 위치를 출력한다. 위치 균형은 inter-block carryover·온도/배경 환경 효과를 제거하지 않는다. schedules의 파일 해시와 protocol의 orders/study/alias/정의가 실제 코드와 일치해야 실행한다.

## 권한·quota·자원·시간

기존 root 카운터는 읽기/초기화/수정하지 않는다. 새 연구용 namespace의 **새 유한 quota51, initial0**을 봉인한다. 최악의 계획8+16+9+18=51이며 실패 재실행 여유는0이다. 하나라도 실패하면 다음 방문은 중단하고 실패/cleanup을 보존한다. 정상 경계 재개는 --resume과 기존 완료 raw/identity 재검증만 허용한다. 실패한 원장을 편집해 재개하지 않는다.

이전24방문 완료 구간은4068.926661초, 방문당169.538611초였다(과거 실패/설치 대기를 제외한 completed segment 기준). 기능 약22.61분, 탐색45.21분, 확대25.43분, 독립 확인50.86분, 최대 약144.11분이다. 설치·냉각·호스트 변화로 늘 수 있다. per-visit worker600+정리390=990초 예약,4방문 블록3960초<구간5400초, 누적32400초·구간20회 상한을 유지한다. 예상15구간과 정상 경계 재개 여유5구간이며, 최악 시간에51회를 반드시 끝낸다는 보장은 아니다.

실행 전 필수 여유794820608bytes(install16MiB+user results128MiB+root diagnostics102MiB+reserve512MiB), 빌드 scratch 포함828375040bytes, 권장2GiB다. 현재 확인 여유3521945600bytes로 부족량0이며 최종 --check에서 다시 기록한다. 모델/서버 복사0, 기존 증거/사용자 파일 삭제0이다.

일회성 root 설치는 일반 터미널의 전경 sudo가 암호를 받는다. root 단계는 Git 없이 held-byte·ELF 내장 계약·root 자산/권한을 독립 검사하고 규칙을 마지막에 활성화한다. **설치된 broker의 실제 status·quota 불변·lock 해제 PASS 뒤에만 설치 성공**이다. 이후는 고정 broker의 좁은 sudo -k -n 명령만 사용한다. 전체 실행기를 root로 돌리지 않고 무한 인증 갱신/범용 shell/Python·임의 객체 NOPASSWD를 추가하지 않는다.

## 단일 터미널 실행과 증거

코드 commit `6540fd4fe0f40ddadd3f08270d379c2aeb63b1f5`에서 새 sealed-assets를 빌드했다. 공식 --check는 NONPRIVILEGED_PREFLIGHT_PASS·cli0/tee0이었다. 최종 문서 receipt를 commit한 HEAD에서 별도 ready를 다시 봉인한다. 이전 F/R ready는 변경하지 않는다. 일반 앱은 비차단 관측/안내만 하며, 실제 캠페인/server/Loader/socket 충돌·sched_ext·전원·온도70°C/냉각·identity·권한·시간 기준은 유지한다.

```bash
bash /home/chan/projects/llama-scheduler/new-a-workspace/state/integration-v2/policy-directions-20261203/prefill-selection-20261204/worktree/new-a-workspace/scripts/new-a-policy-research.sh --protocol /home/chan/projects/llama-scheduler/new-a-workspace/state/integration-v2/policy-directions-20261203/prefill-selection-20261204/installer-entry-repair-20261204/ready/protocol.json
```

이 한 명령이 사전검사→필요한 전경 관리자 준비/실제 status→기능→탐색→조건부 확대/독립 확인→분석→정리를 수행한다. 검증하지 않은 새 코드를 실행 중 생성하지 않는다. 실제 요청의 자동 재시도는 없다.

- 전체 계획 완료: RESEARCH_ALL_STAGES_AUDITED, cli0/tee0.
- 탐색 탈락: NO_CANDIDATE_PASSED_EXPLORATION_KEEP_H, cli0/tee0. 확대/확인은 미실행이며 개선 성공이 아니다.
- 확대 탈락: CANDIDATE_FAILED_EXPANSION_KEEP_H, cli0/tee0.
- 실패: RESEARCH_FIRST_FAILURE의 실제 arm/slot/visit·primary/product/cleanup/exit/evidence를 보존하고 nonzero. 새 ready/console·attempts·ledger 및 root installation-check를 확인한다.

실제 verifier/attach·권한 실행·추론·성능·현재 kernel의 후보 기능은 **NOT_RUN**이다. 단일 함수/프로세스 대역 PASS를 실제 커널 성공으로 표현하지 않는다. 전 시스템 link/FD 부재와 현재 보호된 과거 quota는 NOT_VERIFIED다. STRICT_ACCEPTANCE=FAILED / safety_verdict=FAIL / OVERHEAD_REVIEW_REQUIRED를 유지한다.

공유한 작은 근거는 `policy_research/prefill-study.json`이다. 비공개 근거는 새 state의 prior-audit.json/prior-tree.json/kernel-helper-audit.json/static-review.json/time-budget.json/selection-complete·regression-final·installed-final·lifecycle-reviewed 및 최종 ready/checks다. 삭제된 미통합본은 실행 의존성이 아니다.

## 최종 비특권 검증 영수증

`NEW_A_PREFILL_SELECTION_VALIDATION.json`에 실제 생성 object/Loader/broker·server/DSO·model SHA, 프로그램/section 검증, 실제 테스트 출력 및 공식 사전검사 영수증을 저장했다. 새 실행 root는 manifest가 지정하는 독립 namespace이며 현재 설치하지 않았다. 빌드 commit과 최종 문서 commit의 차이는 문서뿐이며 실행 소스 해시는 동일해야 한다.

최종 payload는 2825273bytes(파일시스템 반올림 2846720bytes), 확인 시 루트 여유 3499819008bytes다. 필수 794820608bytes 대비 부족량0이다. 설치 실제 목적지·sudo 권한·verifier/attach는 NOT_RUN이며, 사용자 실행 중 관리자 관문에서 다시 검증한다.

검증 재현은 이 branch의 worktree에서 다음처럼 수행한다. `--old-stage`는 과거 실패 재현용이고 새 후보 검증은 `--stage`를 사용한다. 해당 로컬 stage 경로는 Git에 포함되지 않는다.

```bash
export PYTHONPATH=new-a-workspace/tools:new-a-workspace/tools/integration_v2
python3 -m policy_research.offline_tests
python3 -m policy_research.tests --stage ../sealed-assets --output ../review-tests-UNIQUE_ID
python3 -m policy_research.lifecycle_tests --stage ../sealed-assets --old-stage /home/chan/projects/llama-scheduler/new-a-workspace/state/integration-v2/policy-directions-20261203/approved-assets --output ../review-lifecycle-UNIQUE_ID
python3 -m policy_research.install_tests --stage ../sealed-assets --output ../review-install-UNIQUE_ID
```

48000차등 검증은 `policy_research.selection_tests.run(Path(고유 출력경로))`를 호출한다. 위 테스트가 연결하는 실제 native/Loader/IPC는 사용자 공간이며 특권 kernel·권한 목적지·LLM은 명시적인 대역이다.
