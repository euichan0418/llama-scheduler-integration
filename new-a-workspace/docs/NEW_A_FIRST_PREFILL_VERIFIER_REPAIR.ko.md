# 첫 호출 한정 Prefill 고정 해시 정책: verifier 복잡도 수정

## 판정과 작업 범위

기존 실제 F 로드는 `llama_select_cpu` 검증 중 누적 명령 검사 한도에 걸렸다. 수정본은 CPU 선택 의미를 보존하는 구조 변경으로 빌드와 비특권 연결 검증을 마쳤다. **수정본의 실제 verifier·설치·attach·추론·성능은 NOT_RUN**이다. 비특권 검사를 실제 커널 성공으로 해석하지 않는다. 기준 H(기존 혼합본)와 T(전체 유효 Prefill 고정 해시 분산)는 바꾸지 않았다.

기존 판정 `STRICT_ACCEPTANCE=FAILED`, `safety_verdict=FAIL`, `OVERHEAD_REVIEW_REQUIRED`를 유지한다. 성능 개선이나 Decode 손실 해소를 주장하지 않는다.

## 실패 자산과 최초 오류

원본 작업본은 `research/new-a-first-prefill-hash`, HEAD `a28f1fc05ee9e168a536775a2783ad541515419c`다. BPF 빌드 시점은 `ac4228a137fd196e3afc9f2ebf435dd5afe8d994`이며 이후 문서는 별도다. 원본과 사용자 변경을 보존하고 독립 브랜치 `research/new-a-first-prefill-hash-verifier`에서 수정했다.

기준 경로는 다음과 같다.

```text
new-a-workspace/state/integration-v2/policy-directions-20261203/
  prefill-selection-20261204/first-prefill-hash-20261204/
    ready/attempts/functional-audit-F/d53c47c2a34b47bc94999d3d498648ef/execution
    verifier-repair-20261204/
```

실패 F의 source SHA256은 `928b4ee4e000cff88437945c85e336476ab2dd826d002001a19145d36684f4c1`, ELF SHA256은 `d361535ead1746c73a25ab0badaf02ccf959c7ada90ad79fd29a5fdec948c41c`, Loader SHA256은 `a5577da1b292c2f3155d78b75638632769b13ad074d6dee1adddd1817d0d0efc`다. 봉인 manifest, 준비 자산, 실제 설치 `/usr/local/libexec/llama-scheduler/npr-e79107599e7849ccb3e0804005778b45`의 해시를 대조했다. 다른 ELF를 실행한 문제는 아니다. 전체 verifier 로그는 그대로 보존했다(SHA256 `53fd669b71e6fb7cf6d371cd98eb596be2c97e89c1b6acbc57a07f926a64a9d0`).

실제 종료 경로는 다음과 같다.

```text
prepare/preflight/authentication/post-auth = 0
Loader: llama_select_cpu load → -7(E2BIG) → exit 1; tee=0
Supervisor: WAIT_READY / Loader exited before readiness: 1
후속 cleanup_errors: Root broker/tee cleanup failed
product_failure=null, cleanup=null, result=null
```

`llama_select_cpu`는 정적 510 슬롯인데 verifier는 경로와 상태를 반복 검사해 `processed 1000001 insns (limit 1000000)`을 기록했다. `total_states=25292`, `peak_states=843`, `max_states_per_insn=32`다. 마지막 추적은 E등급 목록의 반복 offset 145 부근이고, 시작점이 scalar로 남은 원형 인덱스 계산과 mask/idle 분기를 통과하고 있었다. 이 값들은 정적 코드 크기와 다르다.

T에서 첫 호출 표식에 따른 `hash_gate`를 추가한 F는 선택 상태가 세 등급의 인라인 순회로 함께 들어간다. 원형 계산 `start+offset`, wrap 분기, 가변 count와 helper 결과가 여러 경로를 만든다. 이 경로에서 한도가 소진됐다는 것은 직접 증거다. 각 분기의 기여량이나 수정본의 누적 검사량은 실제 verifier 없이 확정하지 않는다.

F는 준비 신호 전에 실패했다. target TGID·ARM·호출 카운터가 0이고 서버/요청 파일도 없다. **F 워밍업·측정 요청은 시작되지 않았다.** 이를 출력 검증 실패나 인증·온도 문제로 재분류하지 않는다.

## 구조 변경 하나와 의미 보존

정책 선택을 tier마다 순회 진입 전에 확정하고, 공통 `scan_idle_ring(p, cpus, count, online, start)`를 BPF-to-BPF 비인라인 함수로 분리했다. 이 함수는 gate·seed를 인자로 받지 않는다. 기존 cyclic 순서와 같은 `[start,count)` 다음 `[0,start)` 두 단조 증가 순회를 쓴다. 나눗셈과 정책 선택은 반복 바깥에 있고 매 CPU의 wrap 분기를 없앴다.

목록 상한은 원래 `NEW_A_MAX_CPUS=1024`다. 호스트 CPU 수로 줄이지 않았고, 빈 목록·1024 초과 목록 처리도 같다. 각 비어 있지 않은 tier에서 PID 또는 seed를 선택하고 나머지를 구하는 시점은 기존과 같다. PID·affinity·online을 callback 사이에 캐싱하지 않는다. 각 후보의 허용 mask → online mask → 원자적 idle 확보 순서와 조기 종료를 유지한다. 두 번째 순회 전에 mask를 고정 snapshot으로 바꾸지 않는다.

| 조건 | 유지한 선택 |
|---|---|
| 첫 유효 Prefill 호출 | 기존 H의 직전 idle E 우선 시도 → 실패하면 T와 같은 고정 해시 시작점으로 P→E→SMT |
| 후속 유효 Prefill | 기존 H의 직전 idle E 우선 시도 → PID 시작점 P→E→SMT |
| Decode·비활성 | 기존 H의 PID 시작점 P→E→SMT 및 기존 fallback |
| 실패·잘못된 identity | 기존 오류·poison·fallback 규칙 |

첫 호출 표식은 기존과 같은 bit62, poison은 bit63이다. 최대 세대 `(1<<61)-1`을 왼쪽 한 비트 이동한 값과 bit62가 겹치지 않는 compile-time 검사와 최대 세대 테스트를 유지한다. 기존 잠금 아래의 Prefill 호출 번호와 동일 gate CAS로 표식을 발행한다. marker 없는 연속 호출, 요청 세대 변경, return/error/ARM/DISARM/STOP의 정리도 바꾸지 않았다. `h_decode_enter`의 실제 명령·CO-RE 재배치는 실패 F와 동일하다.

Shared/Local DSQ, slice 20ms, weighted-vtime, FULL Guard, 요청 ACK·identity·호출 대응·오류 검사는 그대로다. 비인라인 호출은 실행 비용과 verifier의 인자/참조 검증에 영향을 줄 수 있다. 실제 동시성 전체의 동등성이나 성능 향상을 비특권 검증만으로 증명하지 않는다.

## 생성 명령과 ELF 검토

기존과 동일한 커널 `7.0.0-44-generic`, BTF와 clang BPF `-O2 -g -Wall -Werror`를 사용한다. verifier 한도·커널·CPU 목록·허용 검사를 바꾸지 않는다. 공식 build 명령에 `--failed-campaign`을 추가해 실패한 소스·설치 자산·원장·기존 성공 원시 검증을 함께 묶는다. 과거 원시 검증은 과거의 봉인된 controller를 별도 프로세스로 실행한다. 새 코드로 과거 source 검사를 통과시키는 예외는 없다.

| 정적 지표 | 실패 F | 수정 F |
|---|---:|---:|
| select_cpu 슬롯 | 510 | 370 |
| select_cpu 조건 분기 지점 | 64 | 43 |
| 공통 scan 슬롯 | 없음 | 88 |
| 공통 scan 조건 분기 지점 | 없음 | 17 |
| 부착 대상 BPF 프로그램 | 12 | 12 |
| h_state ABI 크기 | 400 bytes | 400 bytes |
| ops.flags | 8(PARTIAL) | 8(PARTIAL) |

부모 T의 selector는 480 슬롯·66개 조건 분기 지점이고 실제 기존 기능 Audit에 성공했다. 첫 호출 F는 510 슬롯·64개 분기 지점인데도 거부됐다. 분기 지점 수만으로 verifier의 누적 복잡도를 예측할 수 없음을 보여준다.

수정 F는 selector에서 scan을 세 지점에서 호출한다. scan의 두 반복에는 나눗셈·나머지·gate 선택이 없다. mask/idle kfunc는 두 구간에 각각 남아 있으며 동적 시도 순서는 같다. scanner를 포함한 고유 정적 슬롯 458을 verifier 누적 검사량이라고 부르지 않는다. 정적 helper 호출 지점과 실제 호출 횟수도 구분한다.

실패 F 대비 바뀐 실행 함수는 `llama_select_cpu`와 추가한 `scan_idle_ring`뿐이다. T 대비 추가로 다른 `h_decode_enter`는 기존 F의 첫 호출 표식 구현이며 이번에 바꾸지 않았다. 나머지 실행 함수·상대 재배치·의미상 CO-RE 경로를 검사한다. T 실행 함수는 그대로다. 정적 코드와 debug 경로가 달라 전체 ELF 해시가 달라지는 것은 최종 manifest에 따로 기록한다.

## 비특권 검증

실패 F source의 SHA를 고정하고 해당 실제 함수를 `REF`로 컴파일해 수정 F와 대조했다. 첫 호출은 부모 T, 후속/Decode는 H 참조와도 비교한다. 반환 CPU만 비교하지 않고 allowed/online mask 조회의 순서, atomic claim 시도 순서·결과, map/CO-RE 논리적 읽기, mask 참조 get/put, fallback과 DSQ 부작용·오류 상태를 비교한다.

포함한 경계는 첫/후속/여러 호출, 세대 전환과 최대 세대, marker 생략·중복·MIXED·중첩, 취소·오류 반환·STOP, PID/TID 수명 불일치, gate가 선택 도중 닫힘, idle 경쟁 실패, 비어 있거나 단일 CPU인 등급, offline/affinity 제한, 1024개 전체 소진과 잘못된 count다. mask helper 관측 사이 allowed/online이 바뀌는 경우도 실패본과 같은 순서를 확인했다. 모든 커널 동시 순서를 열거한 증명은 아니다.

실제 Loader C와 실제 객체 열기·프로그램 목록·IPC·공식 Python 요청 경로를 연결해 C/H/F/T의 startup 503→200, 자동 요청 시작, 워밍업 2회+측정 1회, ACK·세대·호출·STOP·FD 정리를 검증했다. 특권 map/attach와 LLM만 대역이다. 설치기는 실제 격리 환경의 입력 선택/바이트 검증부터 실제로 생성한 상태와 native broker의 status·visit까지 연결했다. 과거 ROOT/RULE·quota·자기 잠금·부분 설치·변조·EOF·취소·최초 오류 보존 회귀도 유지한다.

검증별 결과와 정확한 자산 해시는 `NEW_A_FIRST_PREFILL_VERIFIER_REPAIR.validation.json` 및 로컬 검증 디렉터리에 기록한다. 실제 커널 검증은 사용자 수동 실행 체크포인트로 남긴다.

## 기존 방문·quota·Cleanup

과거 성공 C/H/T 기능 Audit 3방문은 각 3요청으로 공식 재검증에 통과했다. 원본 계약에서 유효하며 실패 F와 함께 보존한다. 성능 표본은 0개다. 이번 수정 계약은 자산·controller·봉인이 달라 기존 성공을 새 원장으로 이식하지 않는다. 실패 방문을 다시 성공으로 덮어쓰지 않는다. 판정은 **기존 캠페인 RESUME_BLOCKED / NEW_CAMPAIGN_REQUIRED**다. 이는 과거 성공 데이터가 무효라는 뜻이 아니다.

실패 F 직전 저장 status는 used3/limit56/remaining53이다. 실제 broker가 입장을 예약한 후 Loader를 실행하므로 실패 뒤 소비는 **4, 잔여 52로 추론**된다. root 보호 quota의 현재 직접 읽기는 권한 거부로 NOT_VERIFIED다. 원장을 근거로 살아 있는 카운터를 확정하거나 직접 수정하지 않았다.

새 준비는 별도 UUID 설치 경로에 **초기 소비0·유한 신규 grant56**을 명시한다. 기존 namespace는 보존한다. 이 작업으로 허용하는 총 신규 입장은 56이고, 기존의 추론 소비4를 합한 두 준비의 최대 누적 입장은60이다. 추가 실패 자동 재시도 여유는 없다. 새 기능 Audit은 F→C→H→T 순서로 먼저 verifier 실패를 확인하고, Clean은 C→H→T→F다. 성능 순서·측정 경계·선별 기준은 기존과 같다. F가 실패하면 다음 방문을 시작하지 않는다.

과거 사용시간 530.159038초와 구간1개를 새 시간 이력에 포함한다. 누적32400초, 구간5400초, 구간수20, visit600초+긴급정리390초 한도를 늘리지 않는다. 처음 남은 누적 시간은31869.840962초이며, 남은19구간 중 새 계획은 최대14구간이다. worst-case 56×990초를 전부 보장하는 예산은 아니며 기존 경계 관문에서 중단할 수 있다.

실패의 직접 관리 PID들은 현재 없다. 최종 sched_ext는 disabled다. 기존 cleanup은 null/후속 오류와 부분 증거가 있으므로 전체 Cleanup PASS로 바꾸지 않는다. root 잠금/현재 quota와 전역 BPF link·FD inventory는 비특권으로 완전히 확인하지 못했다. 새 실행의 실제 설치/status/충돌/Guard/정리 관문을 그대로 유지한다.

## 실행 계획과 사용자 명령

CPU OpenMP, parallel1, Compute4/Batch8/HTTP8, 입력920/출력128, cache0, 기존 P4+E4 및 서버·모델을 재사용한다. 외부 수집기와 Runtime Statistics는 OFF다. AC·전원 설정·70°C·Guard·마감을 바꾸지 않는다. 일반 앱은 관측·안내만 하고 실제 캠페인·서버·Loader·소켓 충돌은 차단한다.

기능8 + 탐색4블록16 + 선별 통과 때만 독립 확인8블록32 = 최대56방문이다. 탐색·확인 표본은 합산하지 않는다. 기존의 F−H 완료시간, F−T 완료시간/Decode, F−H Prefill 선별과 독립 확인 기준을 유지한다. Prefill 이득만으로 전체 개선으로 채택하지 않으며 Decode 비열등성도 선언하지 않는다.

과거 완료51방문의 누적8521.275467초에서 평균 약167.084초/방문이었다. 참고 예상은 기능+탐색24방문 약67분, 최대56방문 약156분이며 설치·냉각·열 상태에 따라 길어질 수 있다. 기존 단일 기능 측정값이나 과거 성능 표본을 새 분석에 합치지 않는다.

필수 실행 여유805306368 bytes, 빌드 포함838860800 bytes, 권장2147483648 bytes다. 설치 예산16MiB, 사용자 결과128MiB, root 진단112MiB, 예비512MiB(빌드 scratch32MiB 별도)다. 현재 실제 여유와 설치 payload 바이트는 최종 validation/ready 체크에 기록한다. 모델·서버는 복사하지 않는다.

로컬 준비물의 상위 경로를 `.../first-prefill-hash-20261204/verifier-repair-20261204`로 두었을 때, 일반 사용자 터미널에서 한 명령으로 실행한다.

```bash
cd /home/chan/projects/llama-scheduler/new-a-workspace/state/integration-v2/policy-directions-20261203/prefill-selection-20261204/first-prefill-hash-20261204/verifier-repair-20261204 && bash worktree/new-a-workspace/scripts/new-a-policy-research.sh --protocol "$PWD/ready/protocol.json"
```

명령은 실제 사전검사→필요한 전경 sudo 설치→설치 검증/status→F 우선 기능→탐색→통과 시 독립 확인→분석/정리를 수행한다. sudo가 비밀번호를 터미널에서 직접 받는다. 전체 실행기를 root로 실행하지 않는다. 설치 후에는 한정된 고정 broker의 `sudo -k -n`을 사용한다. 광범위 NOPASSWD·sudoers 시간 변경·백그라운드 인증 갱신은 없다.

정상 연구 완료 표시는 `FIRST_PREFILL_STUDY_AUDITED`, 후보 탈락 정상 종료는 `FIRST_PREFILL_CANDIDATE_NOT_SELECTED_KEEP_H_T`, 실패는 `RESEARCH_FIRST_FAILURE`와 `RESEARCH_FAILED_NO_AUTOMATIC_RETRY`다. `ready/console`, `ready/attempts`, `ready/failure-*.json`, `ready/ledger.json`에 증거가 남는다. 실패 시 다음 방문은 시작하지 않고 자동 재측정도 하지 않는다. 성공한 구간 경계에서만 동일 계약의 공식 `--resume`을 검토할 수 있고, 실패한 방문이 있으면 그대로 재개하지 않는다.

이번 준비의 공식 `--check` PASS는 실제 설치 입장·verifier 성공을 보장하지 않는다. 새 실제 로드의 verifier 로그를 반드시 확인해야 한다.

최종 빌드·공식 비특권 사전검사는 코드 커밋 `2f2e8b8e1dd9ffea6cbce7854dc372e695499189`에서 PASS(cli0/tee0)다. F ELF SHA256은 `a8461786208091b4bf25138663bf7c064258e2a32e3414f60114a7d4141a1d50`, manifest SHA256은 `9a0b2d1fb5cb13ffd9880724a52c98ea1c864c4d77251590c3321164b4442f2a`다. 검토 시 실제 루트 여유는 3147337728 bytes, 필수량 대비 부족량0, 설치 payload 2844712 bytes였다. 문서 커밋 이후 최종 HEAD와 실행 경로는 별도 `ready/protocol.json`으로 봉인한다.
