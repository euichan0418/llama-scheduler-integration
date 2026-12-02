# NEW_A H 공통 경로 조사·N 후보·CHN 비교 준비

**CANDIDATE_PREPARED_NOT_PERFORMANCE_VALIDATED.** N은 `H_STOPPING_CPU_READ_ELISION`이다. 고정 H의 미사용 stopping CPU ID 읽기 하나만 제거했다. 반복 연산과 정적 명령 감소를 확인했지만 Prefill 병목·성능 개선은 아직 가설이다. 새 sudo/설치/load·attach/LLM/성능 측정은0회다. `STRICT_ACCEPTANCE=FAILED`, `safety_verdict=FAIL`, `OVERHEAD_REVIEW_REQUIRED`를 유지한다.

## 기준과 기존 증거

공유 H의 실제 clean HEAD와 완료 CDH protocol은 `2a67a7faceaa04d160530d412e01c3d9d070b292`였다. 독립 후보 브랜치는 `feature/new-a-stopping-cpu-elision`이며 원 사용자 worktree와 공유 H는 변경하지 않는다. CDH 기능6/성능18,24개 모두 공식 원시 검증했고 기존 최종 analysis JSON과 재계산이 전체 일치했다.

|기준 정책|제어 포함 완료 평균 ms|HTTP 평균 ms|Prefill 평균 ms|Decode 평균 ms|
|---|---:|---:|---:|---:|
|C/Linux|17188.491376|17186.574545|11198.171167|5980.552500|
|D/PID_DIRECT|17745.673988|17745.023121|11554.687833|6183.948167|
|H|17642.956638|17639.942231|11525.497000|6108.120167|

H−D 완료−102.717350ms,4승2패,95% Student t [−262.661268,+57.226568]ms로 `INCONCLUSIVE_CRITERIA_NOT_MET`다. Prefill−29.190833ms지만 중앙값+10.087ms·2승4패다. 블록1–4는+9.770/+19.812/+31.752/+10.404ms,5–6은−121.131/−125.752ms로 **일관된 개선이 아니다**. H−C Prefill+327.325833ms와 D−C+356.516667ms는 모두0승6패다. 이 격차의 원인을 BPF callback 비용 하나로 확정하지 않는다.

기준 H source `137df2edd674a60fe7fcc74bd5e40744abb69e7f2742dfee96896c36a7292696`, 실제 H BPF `b6f34b9517b24bf8309409f8632177970f239ae7f643313c7553d13d22b210b6`, H Loader `ae84f3870db182f05b27d40c3e452c3b81358c8e802adbdf4c190722a202434a`를 재사용한다. 통합 서버는 `b3273d5d66a827f5d9ba4ae3567979e01da05f1e6bdb50137497c0260ef59293`, 모델은 `f3bdf9cf31dee4b57ae4e455a1cb0d01b5c2c1b50d72d3112141c195506c2840`이다. Frozen/GGUF/GGML·서버/DSO·Runtime 정책은 변경하지 않는다.

## 공통 callback 조사

|항목|실제 소스·생성 코드에서 확인|판단|
|---|---|---|
|select_cpu|D241/H377슬롯. P→E→SMT 실패 진행 때 등급별 PID 직접 읽기/modulo와 CPU별 allowed→online→원자 idle이 남음|길이/반복만으로 병목 미확정. PID 수명/exec 및 mutable mask/online/idle을 추가 가정해 캐시하지 않음|
|running|1305슬롯 중 상당량은 진단 오류 가지. CPU ID는 mask 검사와 migration tracking에 사용|CPU 읽기·stats/task storage 생성과 실패 검사 유지|
|stopping|650슬롯, 진입 slot3 CPU ID 반환은 정상/실패 모두 미사용. 오류 event의 별도 CPU ID 읽기는 필요|첫 미사용 읽기 한 개만 제거|
|진단 config/mask|config lookup·최대16-word 복사는 observe_event에 남음. 정상 running/stopping은 호출하지 않음|기존 성능 방문 events_attempted=0. 긴 오류 코드를 정상 hot path 비용으로 간주하지 않음|
|task storage·clock|tracking/실행시간/오류 포착에 사용|캐시·검사 삭제 안 함|
|weighted-vtime|weight DIV가 남음|기존 weight==100 미확증 후보를 반복하지 않음. 산술·slice·공정성 그대로|

H 방문의 running/stopping 누적은 각각935516/938885/942569/942050/938532/935353이며 D stopping은940704–944173이다. **Loader lifetime**(startup·warmup2·measured1 포함) 계수다. Prefill/측정 요청 전용 빈도·callback 시간/cycles·P/E 체류시간은 미측정이다. 실제 오류/tracking/mask/event drop은0이었다. 이 빈도는 미사용 읽기가 반복된다는 근거이며 Prefill 격차를 설명하는 시간 근거는 아니다.

## 변경 한 줄과 의미 보존

`chn/n.bpf.c`는 고정 H와 다음 한 줄만 다르다. `policy.validate_source()`가 매 빌드/자산 검증에서 이를 강제한다.

```c
/* H */ u32 key = 0, cpu = bpf_get_smp_processor_id();
/* N */ u32 key = 0, cpu = running ? bpf_get_smp_processor_id() : 0;
```

running=true 읽기는 같은 위치에서 유지된다. stopping=false의 첫 반환은 모든 경로에서 미사용이다. 별도 오류 event CPU 읽기·mask 검사/오류 보고·stats/task storage/clock·weighted-vtime와 CPU 선택/DSQ·slice를 유지한다. 새 캐시·affinity/online 불변성 가정·무효화 규칙은 없다. 전체 stopping에 적용되므로 Prefill뿐 아니라 Decode에도 영향 가능성이 있다. H gate/identity/세대/ACK/호출/STOP 소스와 ABI는 동일하다. Q/L/전체 X/산술 후보는 섞지 않았다.

현재 kernel7.0.0-44 UAPI는 BPF 프로그램 내 CPU ID 안정성을 기술한다. 참고 [upstream helper](https://github.com/torvalds/linux/blob/master/kernel/bpf/helpers.c)는 CPU 번호를 반환하고 [verifier](https://github.com/torvalds/linux/blob/master/kernel/bpf/verifier.c)는 helper를 변환할 수 있다. upstream master를 현재 Ubuntu 소스와 동일시하지 않는다. 실제 translated/JIT 명령·cycles는 **NOT_VERIFIED**며 pre-verifier call 하나를 비싼 함수 호출 한 번으로 간주하지 않는다.

현재 BTF/같은 compiler·flags로 stopping650→649슬롯, helper8 정적 site2→1(남은 것은 오류 event용)이다. 삭제 slot3과 이후 분기/relocation 위치 보정 외의 명령·helper 순서가 같음을 기계적으로 검사한다. 새 분기는 없다. select_cpu/running/enqueue/dispatch/enable/init/exit/set_cpumask/marker/entry/return 등 다른 실행 section/relocation은 H와 byte-identical이다. H/N 각각12프로그램·PARTIAL8·동일 map/state ABI이며 기존 D10은 그대로다.

clock 호출의 논리 지점과 계산식은 유지하지만 실제 시간이 달라지면 timestamp 값도 달라질 수 있다. 차등 검증은 같은 입력/clock 반환의 계산 동일성을 확인한다. 실제 시간값과 모든 커널 동시성을 보장한 것은 아니다.

## 검증

- 실제 H/N read_mask/observe_event/observe_runtime/running/stopping/enqueue/dispatch를 추출·컴파일했다.2만 케이스에서 상태·events·tracking·mask·vtime/slice·DSQ와 유지 helper 인자/순서를 비교했다.5천 stopping에서 첫 미사용 CPU 읽기만 빠진다. map/task storage 실패, mask 위반, config 없음/잘못된 bits, event 소진/read 실패, 관측 사이 mask/task 변경을 포함한다.
- 실제 H/N selector4.8만 케이스에서 반환CPU뿐 아니라 allowed/online·idle claim 시도/실패·get/put·fallback 인자·Local DSQ 전체 순서를 비교했다. 빈 등급/경계CPU/제한mask/online 변화/idle 실패/활성·비활성·fault gate를 포함한다.
- N ELF의 실제 libbpf open/hash/map/program 열거와 원본 H **전체 Loader C 초기화**, Python Client·ARM/DISARM/세대/entry/return/STOP·startup/HTTP/종료를 연결했다. root/커널 map·probe/LLM·긴 호스트 대기만 대역이다. 실제 캠페인/supervisor/공식 CLI로 기능6→한 블록 C/H/N9방문·완료 seal/skip/정상 resume, POST/cookie 오류를 검증했다.
- H116+48000selector, 기존 CDH25(D10 초기화 포함), integration24/rootCI22 회귀를 수행한다. EOF/ACK/timeout/실제 SIGINT·최초+Cleanup 오류 경로를 유지한다. N 실제 verifier/attach·신호 정리는 NOT_RUN이다.
- D/H/N의 exact policy/object hash/count를 검사하고 N10/H표기/N13을 거부한다. 공통 supervisor 성공 label만으로 승인하지 않고 raw policy/visit/binding/요청/정리까지 확인한다. 일반 앱은 PID/comm만 비차단 관측하고 캠페인/서버/Loader/socket·lock·sched_ext·권한·전원/온도 Guard를 유지한다.

## 새 CHN 계약과 분석

C=실제 Linux/SCHED_OTHER·disabled, H=같은 기준 자산, N=이번 후보다. N Loader는 H C 소스와 제어 ABI 그대로 객체/identity/root seal만 N에 맞춰 빌드한다. `H_PROBES_READY/H_TERMINAL_STATE` 및 `llama_new_a` ops 이름은 공통 ABI이며 실제 정책은 manifest·객체·N identity로 구분한다. H를 N으로 대체하지 않는다.

공통 CPU OpenMP,920입력/128출력, Compute4/Batch8/HTTP8/parallel1, 검증된 P4+E4, unified-conservative/phase-fixed/roles/scalar/mixed off, 같은 fixture/seed/sampling/output·cache_n0, 매 독립 서버 warmup2/measured1이다. CPU ID는 실제 resolver 결과를 봉인한다. 전원 설정은 바꾸지 않는다. 기존70°C, 방문 전5초 busy≤5%/loadavg≤1, warmup 후55°C·온도범위≤2°C·5초 두 구간 busy≤5%/180초 냉각과 마감을 유지한다.

기능 Audit/Clean C/H/N 총6세션이 원시/출력/정책/ACK/Guard/Cleanup을 모두 통과해야 성능에 진입한다.

|블록|성능 순서|
|---|---|
|1|C→H→N|
|2|H→N→C|
|3|N→C→H|
|4|N→H→C|
|5|H→C→N|
|6|C→N→H|

정책별 각 위치2회. 성능18방문/6블록, 기능 포함24서버·72 HTTP 요청이며 새 measured18개만 분석한다. 과거 표본/단일값 미합산, 극값 미제외, phase 평균 합성 없음. 블록 사이 시간/열/순서 효과까지 제거됐다고 주장하지 않는다.

1차 N−H 제어 포함 완료시간은 H/N의 ARM→HTTP→검증/저장→DISARM을 포함한다. C는 같은 공통 시계의 HTTP operation이며 가짜 ARM/probe는 없다. HTTP는 POST 연결→body/JSON 읽기까지, Prefill/Decode는 서버 timings다. startup/모델로딩/설치/냉각/STOP은 분리한다. Process CPU Time/Migration/token IDs/단계별 P/E 체류시간은 NOT_AVAILABLE이며 새 수집기는 없다.

완전6쌍·평균/중앙값<0·최소5승·대응 Student t 양측95%(df5) 상한<0·모든LOO<0이 1차 기준이다. Prefill 핵심 보조, Decode 회귀와 N−C/H−C도 보고한다. 전체 선정은 1차 기준 외 평균 HTTP/Prefill 감소도 필요하다. Prefill만 개선하고 HTTP 악화면 NOT_SELECTED다. Decode 비열등 한도는 미설정이며 동등성/유지 미입증이다. 평균순위와 통계우위를 구분하고 현재 host/고정 워크로드에 한정한다.

## 빌드·권한·단일 실행

공식 chn-*는 기존 성공 CDH 캠페인·Product/Supervisor·request/cleanup/분석을 scoped study binding으로 재사용한다. cdh-* 기본값은 그대로이며 study 혼용을 거부한다. 외부 research 실행기나2터미널 타이밍은 필요 없다.

팀원 full checkout에서는 [H 준비](NEW_A_PREFILL_GATE.ko.md) 뒤 다음과 같이 별도 준비한다.

```bash
bash new-a-workspace/scripts/integration_v2.sh chn-test --output /absolute/new-tests.json
bash new-a-workspace/scripts/integration_v2.sh chn-build \
  --installation /usr/local/libexec/llama-scheduler/h-EXACT-ID \
  --engine /absolute/verified-engine --model /absolute/model.gguf \
  --output /absolute/new-native-stage
bash new-a-workspace/scripts/integration_v2.sh chn-prepare \
  --stage /absolute/new-native-stage --output /absolute/new-campaign
bash new-a-workspace/scripts/integration_v2.sh chn-campaign \
  --protocol /absolute/new-campaign/protocol.json --check
```

현재 sparse worktree는 chn-build의 `--source-checkout /absolute/existing-same-source`로 기존 full Frozen 소스를 명시적으로 재사용한다. local manifest에 경로를 고정하고 원래 server_contract의 전체 source/compiler/artifact 검사를 유지한다. full checkout에서는 옵션 불필요다. 모델·서버/DSO는 재빌드/복사하지 않고 source/경로 불일치는 차단한다.

현재 PC용 run.sh 한 명령은 공식 --check→필요한 전경 sudo 설치→기능6→raw gate→성능18→분석/정리를 관리한다. commit/hash/정확한 설치 argv·환경/disk는 local readiness.json에 고정한다. 앱은 직접 닫을 수 있으나 실행 여부 자체로 차단하지 않는다.

새 chn-UUID root namespace의 고정 native broker만 쓴다. 설치는 sudo가 터미널에서 직접 인증하고 이후는 cache-independent sudo -k -n의 고정 C/H/N·probe/stop/programs/links만 허용한다. D·범용 shell/Python·임의 객체/경로/인자를 NOPASSWD로 허용하지 않는다. 전체 runner는 일반 사용자다. kernel/BTF/boot·UID/mask·asset hash를 봉인하고 broker/sudoers 뒤 receipt/manifest를 생성해 자기참조를 피한다. 기존 설치는 덮어쓰지 않는다.

기존42시도/12구간/구간5400초/누적32400초, worker600+긴급정리390초/방문예약990초, session420/root480+20초 유지. 정상8구간(기능3+3,성능 한 블록3개씩)/24방문으로 명목18시도/4구간 여유이며 실제 시간/정리가 더 제한한다. 완전 한 블록2970초 예약, 두 블록5940초는 구간한도 초과다. 완료 raw 재검증 후 정상 경계만 명시적 --resume으로 skip한다. loaded/측정/Guard 실패·Cleanup 미확인은 자동 재실행하지 않는다. 최초+후속 오류/exit/증거 위치를 console·supervisor-result·campaign-failure-summary에 보존한다.

정상 최종 표시는 `CHN_CAMPAIGN_AUDITED 6 functional sessions;18 performance visits;6 paired blocks`다. 내부 CDH_SESSION_PASS/H_ONE_TERMINAL_FUNCTIONAL_PASS는 개별 단계 label이며 전체 성공이 아니다.

## 디스크·시간·한계·재계산

빌드 필수654311424바이트(624MiB), 실행 필수620756992바이트(592MiB)=536870912 reserve+67108864 raw+16777216 설치/run이다. 권장1073741824바이트다. tmpfs에서 빌드하고 영구 N 준비물/설치 약1.5MB만 저장한다. 모델/engine 추가복사0. byte/block 반올림 설치량·실제 여유는 local disk-budget/readiness에 기록하고 실행 전 재검사한다. 기존 연구/사용자/모델 파일은 삭제하지 않는다.

직전 새24세션 기록은3968.748초(66.15분,이전 실패189.047초 제외)다. 이번 예상은 약60–80분+사용자 인증 대기다. 냉각/환경에 따라 길어지거나 마감 중단될 수 있다. 성능 예상치나 한도 연장이 아니다.

실제 새 관리자 설치/양쪽 문맥 권한·N verifier/attach·H/N 실제 제어/출력/cache/worker·기능6/성능18·신호 정리는 NOT_RUN. 전역 link/FD 완전 부재·JIT/cycles·Prefill 전용 비용은 NOT_VERIFIED다. 기존 H 성공이 N 성공을 대신하지 않는다.

원 checkout의 `state/integration-v2/h-stopping-cpu-elision-20261202/` evidence에는 baseline seal/recalculated, published-audit/audit.json·objdump.gz, 차등/연결·회귀 JSON/log, native build/실패 로그·실제 템플릿 검증을 보존한다. source/테스트/문서만 Git에 올리고 모델·native binary·대량 raw·개인 규칙/경로/PID/boot/비밀은 올리지 않는다.

```bash
bash new-a-workspace/scripts/integration_v2.sh chn-audit \
  --baseline-protocol /absolute/old-CDH/ready/protocol.json \
  --baseline-analysis /absolute/old-CDH/ready/analysis-ID/analysis.json \
  --candidate-object /absolute/new-native-stage/n.bpf.o \
  --output /absolute/new-audit-output
```

후속 연구는 먼저 새 N−H와 N−C의 완료/HTTP/Prefill/Decode를 확인한다. 효과가 없으면 Guard를 제거하거나 다른 후보를 섞지 않는다. 필요시 phase별 큐 대기·wakeup/synchronization·P/E 배치/재배치·실제 JIT 비용을 별도 진단으로 조사한다. 현재 누적 counter로 그 원인을 확정하지 않는다.


## 현재 실제 실행 차단 기록

코드/빌드/비특권 검증은 완료했지만 준비 중 실제 디스크 여유가 실행 필수620756992바이트 아래로 떨어졌다. 모의 연속 검사도 실제512MiB reserve 검사에서 중단한 기록을 보존했다. 검사/예산을 줄이지 않고 순수 모의 작업공간만 tmpfs로 옮겨 마지막 연결 검증을 통과했다. 실제 캠페인은 원 디스크를 계속 검사한다. 이 상태를 준비 완료나 실제 preflight PASS로 표기하지 않으며, 마지막 clean commit의 공식 check 결과와 정확한 여유/부족량은 local readiness와 공개 validation JSON에 기록한다. 기존 연구·모델·사용자 파일은 삭제하지 않았다. 같은 단일 명령은 여유가 충분해지기 전 설치/요청 전에 중단한다.


디스크 때문에 공식 protocol 생성 자체가 H host의512MiB 검사에서 중단됐다. 따라서 현재는 **봉인된 실행 설계(plan)**이며 실제 실행 가능한 preflight PASS protocol이라고 주장하지 않는다. 같은 단일 명령의 `chn-plan-run`은 plan의 HEAD·source/manifest·일정/한도/통계를 검증한 뒤 공식 chn-prepare→공식 --check→실제 campaign을 순서대로 호출한다. 자원이 충분해지기 전 관리자/요청 단계에 진입하지 않으며 plan이나 실패 기록을 수정하지 않는다. 실제 생성된 protocol은 plan과 다시 대조한다. check-only·준비 실패 차단·정상 전달·다른 worktree의 실제 CLI 충돌/앱 비차단을 검사했다. 전체 CHN24방문 논리 fixture의 분석 저장/schema도 확인했고 native/HTTP 실제 연결9방문과 구분한다. 이 추가 launcher는 namespace 충돌을 피한 launch.py이며 실제 shell CLI 부팅에서 검증했다.
