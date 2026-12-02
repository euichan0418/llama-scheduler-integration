# NEW_A: Prefill 계산 호출자 한 스레드의 상태 진단

업데이트: 관리자 설치의 Git ownership 실패를 수정한 최신 절차는
[관리자 설치 경계 수정](NEW_A_CALLER_ADMIN_INSTALL_REPAIR.ko.md)을 따른다.
아래 디스크 차단·17개 검사·자산 크기는 초기 b8dceca 준비 당시 기록이다.
이후 디스크 차단은 해소됐고 새 schema2/관리자 분리 회귀는22개를 통과했다.
실제 관리자 설치·커널 검증은 아직 NOT_RUN이며 옛 봉인 실행기를 새 검증으로 사용하지 않는다.

작성: 2026-12-03. 구현·비특권 연결 검증·native/BPF 빌드 완료.
**실제 실행 준비 판정은 BLOCKED_DISK다.** 실제 sudo/설치/verifier/attach/추론/성능 측정은 NOT_RUN이다.
이 문서는 [이전 감사](NEW_A_PREFILL_LOSS_CAUSE_AUDIT.ko.md)를 대체하거나 과거 판정을 변경하지 않는다.

## 질문과 보존 범위

질문은 “유효 Prefill 계산 호출자 한 스레드의 runnable 대기와 알려진 비실행 시간이 H에서 Linux보다 증가하는가?”다.
기존 CDH에서 Prefill 평균은 C 11198.171167ms, D 11554.687833ms, H 11525.497000ms였다.
H−C +327.325833ms/0승6패는 저장 감사 결과이며 이번 관측 표본에 합산하지 않는다.
이 수집기는 callback 실행 비용, 전체 워커의 합류, P/E 체류 또는 동기화 함수별 원인을 측정하지 않는다.
호출자 대기 증가가 없어도 다른 워커의 지연을 배제할 수 없다.

부모는 감사 커밋 `bac01641a17b9675aba58dd8cfb6eae3609dc475`다.
기준 H `2a67a7faceaa04d160530d412e01c3d9d070b292`, N
`b7b8cdeb9a7a3254cb06cb715b6d1f6880142112`와 원 사용자 checkout을 바꾸지 않았다.
새 코드는 `tools/integration_v2/caller_state/`에 있으며 H/D 정책, Loader,
DSQ, idle 확보, weighted-vtime, FULL Guard, H ARM/DISARM 의미를 수정하지 않았다.
기존 CDH 설치의 source receipt를 유지하기 위해 기존 dispatcher와 CDH Python도 변경하지 않았다.
공식 신규 진입점은 이 저장소의 `caller_state/cli.py`다. 외부 research 실행기 의존성은 없다.

기존 판정은 계속 **STRICT_ACCEPTANCE=FAILED / safety_verdict=FAIL / OVERHEAD_REVIEW_REQUIRED**다.

## 구현한 측정 경계

현재 검증 서버의 CPU OpenMP/parallel1/통제된 순차 요청만 지원한다.
920/128, Compute4/Batch8/HTTP8, roles/scalar/phase-fixed/unified-conservative,
mixed off를 유지한다. 토폴로지로 검증한 P4+E4를 기존 effective 설정에서 가져오며
배포 소스에 과거 CPU 번호를 하드코딩하지 않는다.

대상은 등록 서버의 **leader TID 한 개**다. 현재 H의 검증된 계산 호출자가 leader라는
저장 증거에 한정한 지원 조건이다. 다른 TID가 marker/계산 호출을 수행하면 실패한다.
등록 TGID 전체나 OpenMP index/이름을 계산 워커 역할표로 사용하지 않는다.
pidfd, `/proc` start ticks·exe dev/inode·UID, BTF의 process/task start_boottime cookie,
context, 요청 세대와 호출 순서를 확인한다. H ON에서는 종료 시 H의 owner/cookie/context와도 대조한다.

|계층|시작과 끝|집계 범위|
|---|---|---|
|요청|새 observer BEGIN ACK → H ARM/ACK → HTTP → 출력 검증/저장 → H DISARM/ACK → observer END ACK|제어 포함 요청 완료시간. ON의 observer 제어 비용도 포함|
|순수 HTTP|공통 POST 클라이언트 직전~응답 처리 반환|서버 시작·로딩·설치·냉각·STOP 제외|
|Prefill 계산 호출|검증된 phase=1의 `llama_decode_with_options` uprobe~uretprobe|호출별 상태 시간. marker 자체는 시작/끝으로 사용하지 않음|
|측정 대상|세대3의 Prefill 호출2개|세대1/2 워밍업4개 기록과 분리. 모두 원시 기록 보존|

phase marker가 없는 연속 Prefill은 마지막 유효 분류를 유지한다. 첫 Decode 뒤 Prefill 재진입,
UNKNOWN/MIXED, 중복 marker, 누락/중첩/잘못된 return, context·수명·세대 혼입을 정상으로 추정하지 않는다.
요청당 Prefill2/Decode127의 entry/return, 총6/381, 세대3 STOP을 요구한다.
이는 이번 fixture/서버의 봉인 계약이며 다른 입력을 지원한다고 주장하지 않는다.

## 서로 겹치지 않는 시간 상태

모든 커널 관측 시각은 `bpf_ktime_get_ns()`다. 대상 필터·map lookup·identity 읽기 후,
상태 CAS lock 직전에 시각을 읽는다. 이벤트 lock을 얻은 순서의 단조성을 검사한다.
사용자 시계와 누적 task runtime을 섞어 회계하지 않는다.

|상태|의미|전이 근거|
|---|---|---|
|RUN|스케줄된 체류시간|실행 중인 호출 entry 또는 switch-in부터 switch-out까지|
|WAKE|성공 wakeup 관측 뒤 switch-in까지의 runnable 대기|SLEEP → sched_wakeup → switch-in|
|PREEMPT|preemption 뒤 switch-in까지의 runnable 대기|sched_switch의 preempt=true|
|REQUEUE|preempt=false지만 prev_state=TASK_RUNNING인 switch-out 뒤 대기|다른 runnable 재대기. preemption과 분리|
|SLEEP|잠들거나 차단된 상태의 비실행 시간|non-runnable switch-out → 성공 wakeup|
|UNKNOWN|초기/경계 상태가 확정되지 않은 시간|다른 상태로 임의 배분하지 않음. 유효 표본에서는0 필수|

`runnable_wait = WAKE + PREEMPT + REQUEUE`.
`known_nonexecution = runnable_wait + SLEEP`.
각 호출의 `return_ns - entry_ns = RUN + WAKE + PREEMPT + REQUEUE + SLEEP + UNKNOWN`을 **정수 ns로 정확히** 검산한다.
하위 범주와 합계 범주를 다시 더하지 않는다. RUN은 순수 CPU 계산 시간이 아니며
IRQ/커널·계측 비용 등을 포함할 수 있다. SLEEP을 barrier/futex 등 특정 함수 대기로 표현하지 않는다.

entry probe는 현재 호출자가 실제 실행 중이므로 RUN으로 시작한다. phase만 보고 RUN을 추정하지 않는다.
좌/우 경계의 스케줄 구간은 호출 경계에서 자르고 각 record에 clipped 표지를 남긴다.
return이 없는 열린 구간은 end=0으로 보존하고 불완전 처리한다.
관측 이전의 sleep/wakeup이나 미확정 시간을 경계 밖까지 외삽하지 않는다.

반복 wakeup이 이미 대기 중인 태스크에 도착하면 최초 대기 anchor를 유지하고 중복 횟수만 기록한다.
현재 RUN으로 관측된 태스크의 wakeup은 원격 switch-in과의 경합인지 on-CPU wake인지 구분할 수 없으므로
`CQ_WAKE_RUNNING`으로 표본을 거부한다. 임의 재정렬·sleep·허용오차로 통과시키지 않는다.
서로 다른 CPU의 이벤트는 같은 작은 상태를 CAS로 보호한다. lock 충돌도 품질 실패이며 busy-spin하지 않는다.
다른 CPU에서 timestamp 취득 후 처리 순서가 뒤집히면 `CQ_TIME`으로 남긴다.

## 작은 수집기·ABI·품질 기준

수집기는 scheduler와 별도 객체다. struct_ops나 CPU 선택 함수를 추가하지 않는다.
현재 kernel44 BTF의 raw `sched_switch(void*, bool, task*, task*, unsigned int)`와
`sched_wakeup(void*, task*)` 서명을 확인했다. 전체 시스템 raw tracepoint에는 붙지만
대상 caller만 고정 map에 집계한다. 무제한 event/ring 로그나 전체 태스크 hash map은 없다.
대상 필터 이전의 global tracepoint 비용도0은 아니며 ON/OFF 영향 평가 대상이다.

프로그램은 정확히6개다: `cps_marker`, `cps_enter`, `cps_return`, `cps_command_probe`,
`cps_switch`, `cps_wakeup`. H의12개나 D의10개 검사값을 가져오지 않는다.
state ARRAY1의 value는1216B, fault offset256, calls offset352, call144B×6이다.
config ARRAY1 value40B, map_errors PERCPU_ARRAY1 value8B다.
native sizeof/offsetof, Python ctypes, 실제 ELF BTF 모든 state 필드 offset과 open-only 프로그램/map 목록을 대조했다.

첫 오류는 CAS로 한 번만 선택해 event/time/generation/TID/cookie/비교값과 상태를 고정 기록한다.
마지막 오류와 총 횟수도 별도로 남긴다. lock 충돌 시 동시 state를 일관된 snapshot으로 가장하지 않고
`fault.state_valid=0`을 기록한다. 다음 오류로 first_error를 초기화하지 않는다.

오류 코드는 ABI2, identity3, generation4, phase5, order6, nested7, time8,
capacity9, return10, incomplete11, channel12, map13, wake-running14이고 BUSY1이다.
map lookup/안정 snapshot 실패·Runtime Statistics 활성도 별도 native 필드로 실패시킨다.
양립 불가능한 switch 순서, 누락된 wake 뒤 SLEEP→IN, 잘못된 제어 ACK, 미완료 호출,
회계 불일치, unknown>0, 종료/자원 정리 실패는 정상 표본이 아니다.

단, **관측되지 않은 OUT/IN 한 쌍처럼 일관성을 깨지 않는 완전 누락은 이 최소 관측기로 검출할 수 없다.**
이 반례도 테스트에 남겼다. 회계 일치가 모든 커널 이벤트 전달의 완전성 증명은 아니다.
실제 verifier·probe·tracepoint·동시성/RCU quiescence는 이번 작업에서 입증하지 않았다.

## 실제 제품 연결·실패 처리

`runner → 기존 ComparisonSupervisor → 신규 공식 CLI → 기존 CDH Session/서버/Client`를 사용한다.
H Loader 준비 신호·정책 enabled와 target 등록 후 공통 health LOADING503→200을 통과해야 한다.
새 native collector는 map 초기화 → 정확한 DSO/함수 probe 및 switch/wakeup 연결 →
자기 control uprobe READY 명령의 실제 state 반영 → program/link ID 확인 후 READY를 보낸다.
고정 sleep만으로 준비를 판정하지 않는다.

일반 사용자 Observer가 native stdio 채널의 BEGIN/END/STOP, 실제 root collector PID/ticks/pidfd를 확인한다.
각 요청은 BEGIN ACK 후 진행하며 END에서 해당 세대의 두 Prefill 회계를 검증한다.
H의 제어는 별도 기존 채널에서 그대로 유지한다. Linux는 SCHED_OTHER/disabled 조건이고 H probe나 가짜 ARM을 붙이지 않는다.

정상 STOP에서는 새6개 link를 닫고 해당 link IDs 부재·소유 FD EBADF를 검사한 다음 최종 state/fault를 회수한다.
그 뒤 map/program/BTF/pid FD를 닫고 before/after FD 수·자식 종료 코드를 검사한다.
새 collector 종료 후 H STOP/서버 종료/기존 Loader 종료와 기존 Cleanup을 수행한다.
실패에서는 ACK/EOF/신호/마감/서버 종료를 보존하고 ABORT, 최종 stderr hex snapshot,
실제 exit code와 후속 Cleanup 오류를 남긴다. HTTP 성공만으로 collector 실패를 성공 처리하지 않는다.
전역 모든 link/FD 부재는 NOT_VERIFIED다. disabled만으로 이를 PASS로 표시하지 않는다.

실제 supervisor의 기존 인증 안내 문구에는 `sudo -v`가 남아 있으나 이 adapter가 전달하는
실제 authentication argv는 `cps-auth-check`다. 이 자식도 두 고정 broker를
`sudo -k -n ... probe`로만 검사하고 결과 argv/rc를 기록한다. 측정 중 비밀번호를 기다리지 않는다.

## 빌드·설치 계약

`cps-build`는 현재 kernel/BTF/boot/UID/allowed·source hashes·H/CDH receipt·server contract를 봉인한다.
빌드 중 소스/BTF가 바뀌면 실패한다. 기존 server/DSO/model/H/CDH native는 재사용했다.
새 collector·broker만 빌드했고 서버/Frozen/GGUF/GGML은 수정하거나 복사하지 않았다.

생성 순서는 collector → collector 해시를 포함한 broker → 좁은 sudoers → FINAL_INPUTS → manifest다.
receipt는 broker/collector/객체/sudoers의4개 최종 해시만 담고 자기 자신이나 manifest 해시를 포함하지 않는다.
설치기는 사용자가 전경 sudo로 일회 실행한다. manifest를 O_NOFOLLOW로 읽어 전달된 해시와 대조하고,
입력 FD 내용을 검증해 새로운 root namespace에 배타적으로 복사한다. 기존 설치/실패 설치를 덮어쓰지 않는다.
최종 root 소유 sudoers 사본을 visudo 검증 후 제한 규칙으로 설치한다. 이번 실제 설치는 하지 않았다.

실험 중 허용되는 것은 root 소유 고정 native broker의 `probe`, `links`, `programs`,
`observe [CH] target ticks owner ticks`뿐이다. 임의 shell/Python/객체/경로/추가 인자는 허용하지 않는다.
broker는 kernel/boot, 해시·root 권한, target exe/UID/starttime/정책/mask, owner 수명을 다시 확인한다.
root lease를 상속해 중복 collector를 차단하고 고정 timeout 아래 native를 실행한다.
광범위 NOPASSWD/비밀번호 저장/백그라운드 갱신/sudoers timeout 변경은 없다.
설치 이후 캐시 없는 실제 권한 검증은 **NOT_RUN**이며 비특권 parser/visudo 검증과 구분한다.

일반 빌드 예시(기존 설치 경로 변수는 해당 호스트의 검증된 자산이어야 한다):

```bash
python3 -B new-a-workspace/tools/integration_v2/caller_state/cli.py cps-build \
  --installation "$H_INSTALL" --comparison "$CDH_INSTALL" \
  --engine "$ENGINE" --model "$MODEL" --source-checkout "$LLAMA_SOURCE" \
  --output "$NEW_NATIVE_STAGE"
```

## 비특권 검증의 증거와 한계

최종 `cps-test`: 실제 shared C 상태 코드로2000개의 합법 상태열과 별도 오류 사례를 검산했다.
실제 OS 스레드를 다른 allowed CPU에 배치한 순차 이벤트 전달과 동시 첫 오류 기록도 확인했다.
이는 실제 커널 switch 전달이나 모든 interleaving 증명이 아니다.

실제 native collector의 초기화·parser·READY·직렬화·pidfd·poll·EOF·STOP·FD 종료,
실제 H C lifecycle/등록/제어 채널과 Python Client, 제품 startup/HTTP 클라이언트를 연결했다.
특권 attach/map 전달과 LLM은 명시적 대역이며 native 테스트용 경로는 production binary에 포함되지 않는다.
C/H OFF/ON을 각각 요청3회까지 연결했고 H는3/3/1, Prefill6/6, Decode381/381를 확인했다.
별도로 실제 runner.run_visit → 기존 supervisor → 공식 CLI → native H/observer → HTTP → Cleanup까지 연결했다.
mock 증거를 실제 단일 진단 승인 증거로 재사용하면 거부한다.

검증에는 정상 switch, sleep/wake, preempt/requeue, 중복 wake, 연속 Prefill/Decode,
unknown/censoring, 잘못된 수명/세대/중첩/순서, ACK 누락, target 조기 종료, native SIGINT·마감,
export 실패와 첫 오류 회수, 정상 종료 경합, 실패 뒤 다음 방문 차단·완료 재검증/skip가 포함된다.
완료된 single 재개는 설치나 증거 재작성 없이 재검증만 한다. 실패 attempt가 있으면 RESUME_BLOCKED다.
기존 CDH 회귀의 실제 supervisor Ctrl+C/timeout/Loader 오류/Drain 검사도 별도로 수행했다.

로컬 보고서 `tests-final-07.json`, 원시 대역 연결 `tests-final-07/`,
`cdh-regression-02.json/log` 및 native `build-log.json`이 근거다.
첫 CDH 회귀는 새 sparse worktree의 ignored state 디렉터리 누락으로1개 실패했다.
로그를 남기고 해당 디렉터리만 준비해 재검증했다. 제품 안전 검사를 바꾸지 않았다.
정확한 수치·빌드 해시는 [검증 요약 JSON](NEW_A_CALLER_PREFILL_STATE_VALIDATION.json)에 있다.

## 두 실행 단계와 예산

첫 단계 `cps-single`은 H_ON 단일 방문이다. warmup2/measured1 뒤 상태 회계·출력·H 제어·Cleanup을
모두 검증해야 `CALLER_SINGLE_DIAGNOSTIC_PASS; comparison NOT_STARTED`를 출력한다.
이 표본은 다음 비교에 재사용하지 않는다. 실패 자동 재시도/다음 조건 실행은 없다.

|항목|한도/계획|
|---|---|
|각 방문|worker600초+비상 Cleanup390초=예약990초|
|collector/session/root|420초 / 기존 session420초 / 고정 root480초+kill-after20초|
|단일 진단|1방문·1구간, setup 포함 총5400초 상한|
|후속 비교|새 Audit/Clean8방문 + performance4블록16방문=24방문·6구간|
|후속 시간|구간5400초·diagnostic 누적10800초 이내; 기존 총32400초·42attempts·12구간도 유지|
|한 블록 예약|4×990=3960초로 구간 안. setup/실패 시간도 차감|

정상 방문 예측은 이전24방문의 새 소요3968.747617초(약66분)를 참고할 뿐이다.
단일은 약2–4분+전경 인증/냉각/설치, 비교는 약60–80분+추가 영향이 예상되나 실제 보장은 아니다.
남은 예산이 없으면 실패 시도 여유가 있어도 중단한다. 한도를 늘리거나 실패를 느린 표본으로 넣지 않는다.

첫 단일 증거를 실제 raw 검증으로 검토한 뒤에만 별도 `cps-compare`를 승인한다.
네 조건의 순서는 사전등록 코드에서 다음으로 고정한다. 각 실행 위치에 각 조건1회다.

|블록|1|2|3|4|
|---|---|---|---|---|
|1|C_OFF|C_ON|H_ON|H_OFF|
|2|C_ON|H_OFF|C_OFF|H_ON|
|3|H_OFF|H_ON|C_ON|C_OFF|
|4|H_ON|C_OFF|H_OFF|C_ON|

OFF는 새 collector 프로세스를 시작하지 않고 전후 global program inventory에서 `cps_` 잔존을 차단한다.
H 자체 marker/entry/return 제어는 ON/OFF 양쪽에서 유지한다. 모든 조건에서 같은 실제 서버/모델/워크로드와
기존 AC/Turbo/EPP/governor/70°C Guard/측정 전 냉각을 유지한다. 앱은 PID/comm 안내만 하며 자동 종료/차단하지 않는다.
서버/Loader/socket/중복 캠페인/예기치 않은 sched_ext·identity·권한 충돌은 계속 차단한다.

## 계측 영향 기준: 미승인 제안이며 현재 HOLD

과거 joint/residence의 전체 관문에는 Process CPU Time도 있었다. 현재 검증된 공통 측정값이 없어
**NOT_AVAILABLE**이며 그 관문을 PASS로 선언하지 않는다. 새 CPU 수집기를 추가하지 않았다. Migration도 NOT_AVAILABLE다.

검토할 time-only 제안은 C/H ON−OFF와 두 H−C 격차의 차이에 대해
완료/HTTP/Prefill 대응 Student t 양측95% 구간 전체가 ±10ms 안,
각 블록 Prefill 영향/격차 변화 절대≤20ms, C/H Decode tok/s 대응 변화 구간 전체가 ±0.25% 안이다.
현재 collector에 적용되는 기존 승인 기준은 아니다. `--approve-time-only-gate`의 명시적 사전 승인 전에는
비교 진입을 차단한다. 실행 후 유리하게 기준을 변경하지 않는다.

모든4쌍의 절대값·평균/중앙값·승무패·Student t df3 95% 구간·LOO·실행 위치를 저장한다.
각 블록 C ON−OFF, H ON−OFF, H−C ON, H−C OFF, 두 격차의 차이를 각각 계산한다.
대기 지표는 품질을 통과한 ON 두 호출 합에서만 산출한다.
기준 미승인/큰 영향/넓은 구간/불완전 표본이면 **HOLD**다. time-only를 통과해도 CPU 관문 통과나
OFF 손실의 인과 입증·Decode 동등성·전체 워커 원인 확정이 아니다.

## 현재 PC의 실행 준비와 공간

상세 개인 경로·boot/UID·설치 규칙은 ignored 로컬 manifest에만 둔다.
현재 준비 경로는 원 checkout의 `state/integration-v2/caller-prefill-state-20261203/`다.
`native/`에 소형 설치 자산만 저장하고 모델/서버/worktree를 추가 복제하지 않는다.
tmpfs 빌드의 generated vmlinux 헤더는 설치/공유하지 않는다.

필수 실행 여유는 **620756992B(592MiB)**다: 기존 안전 reserve536870912B + 결과67108864B + 설치/임시16777216B.
권장은1073741824B(1GiB)다. 빌드 reserve654311424B는 여유 있는 tmpfs에서 지켰다.
최종 자산6파일(객체/collector/broker/sudoers/receipt/manifest)은 **1291764B**, 4096B 반올림 **1306624B**다.
결과 예산은 이 작은 파일 크기와 별개이며 커널 map 메모리나 system allocator 전체량을 파일 크기로 추정하지 않는다.
현재 free/부족량은 로컬 `readiness.json`에 실제 바이트로 보존한다. 최소량 미달이므로 공식 준비 완료가 아니다.
사용자 데이터나 과거 증거를 삭제하지 않았고 안전 reserve도 완화하지 않았다.

일반 터미널에서 먼저 수행할 **비특권 사전검사 한 명령**:

```bash
bash /home/chan/projects/llama-scheduler/new-a-workspace/state/integration-v2/caller-prefill-state-20261203/run-single.sh --check
```

이 검사는 실제 preflight를 호출하며 현재 디스크 조건에서 차단돼야 한다. sudo/attach/추론은 없다.
공간·동일 boot/kernel/자산·환경과 공식 사전검사가 맞고 실제 단일 진단을 별도 승인한 후에만 같은 명령에서
`--check`를 제외한다. 그때 하나의 일반 터미널에서 전경 sudo 설치 → 고정 권한 검사 →
실제 Loader 준비 → 요청3회 → STOP → 원시 검증/정리를 자동 관리한다. 전체 실행기를 sudo로 실행하지 않는다.
Codex/브라우저 종료와 터미널 간 변수 공유에 의존하지 않는다. 현재 상태에서 실행 가능하다고 보장하지 않는다.

콘솔은 `console/console.*.log`, 계약/ledger는 `single/`, 방문은
`single/attempts/single-H-ON/execution/`에 생성한다. 첫 오류·Cleanup·exit는 supervisor-result와
failure JSON, collector stderr/final hex, caller-frame/cleanup, 기존 H/server/Loader 로그를 함께 확인한다.
실패 기록은 덮어쓰지 않는다. 완료 raw만 `--resume`으로 재검증/skip할 수 있고 실패 방문은 자동 재실행하지 않는다.
다른 커널/boot/소스이면 예전 manifest를 강제로 쓰지 말고 새 빌드·계약을 준비한다.

## 아직 남은 항목

- 실제 관리자 설치·cache-independent sudo 권한·verifier·uprobes/raw tracepoints·추론·실제 출력·품질·Cleanup: **NOT_RUN**.
- 새 object의 실제 동시 이벤트/lock 충돌률·on-CPU wake 분포·커널 메모리/RCU 종료: **NOT_VERIFIED**.
- 전역 모든 link/FD, 모든 이벤트 완전성, 전체 워커 역할/critical path/P↔E 실행, callback CPU 비용: **NOT_VERIFIED 또는 NOT_MEASURED**.
- ON/OFF 영향 기준: **PROPOSED_NOT_APPROVED / HOLD**. 긴 비교나 N 성능 캠페인은 실행하지 않았다.
- 현재 host read-only 상태는 disabled다. 이것만으로 위 NOT_RUN/NOT_VERIFIED를 PASS로 바꾸지 않는다.

이 진단에서 관찰한 대기 차이를 OFF 원인으로 확정하려면 이후 통제된 변경과 별도의 계측 OFF 대응 비교가 필요하다.
