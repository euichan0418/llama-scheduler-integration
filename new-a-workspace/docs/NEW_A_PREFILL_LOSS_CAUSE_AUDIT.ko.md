# Integration V2 NEW_A Prefill 손실: 저장 증거 감사와 다음 최소 진단

작성일: 2026-12-03. **SAVED_ONLY_AUDIT_PASS / CAUSE_UNRESOLVED / LIVE_DIAGNOSTIC_NOT_READY**.

## 1. 결론

최근 통합 CDH의 Linux 대비 D/H Prefill 손실은 원시 자료에서 재현된다. 그러나 callback 비용(A)과 배치·실행 대기·계산 합류(B)의 기여를 현재 자료로 분해할 수 없다. 둘은 함께 작용할 수 있고 다른 원인도 남는다. callback 수×정적 명령 수를 시간으로 환산하지 않았다. 새 정책이나 수집기를 억지로 구현하지 않았으며 N 장기 캠페인도 실행하지 않았다.

다음 최소 질문은 **“유효한 Prefill 계산 호출 안에서, 실제 계산 호출자 한 TID의 runnable 재대기가 H에서 Linux보다 늘어나는가?”**다. 전체 워커/이벤트 수집 대신 B의 한 성분만 확인하는 설계다. 현재는 설계 제안이며 C/H 공통 호출 경계·관측 제어·identity·오버헤드 관문·설치 계약을 실제 통합 코드에 연결하지 않았다. 디스크도 기존 최소 reserve 미달이다. 따라서 실행 명령을 제공하거나 준비 완료로 선언하지 않는다.

`STRICT_ACCEPTANCE=FAILED`, `safety_verdict=FAIL`, `OVERHEAD_REVIEW_REQUIRED`를 유지한다. 이번 실제 sudo/관리자 갱신/BPF load·attach/추론/성능 측정은 모두0회다.

## 2. 출발점과 보존

| 대상 | 실제 확인 |
|---|---|
| 원 사용자 checkout | `feature/intel-hybrid-auto`, `a7ec61c1e724bdb8199abbc0d91b613d4e8048a6`; 기존 tracked/untracked 변경 보존 |
| 기준 H checkout | `feature/new-a-prefill-gate`, clean `2a67a7faceaa04d160530d412e01c3d9d070b292` |
| N checkout | `feature/new-a-stopping-cpu-elision`, clean `b7b8cdeb9a7a3254cb06cb715b6d1f6880142112` |
| 감사 문서·저장 분석 도구 | H에서 분리한 `research/new-a-prefill-loss-audit`; H/N 정책·제품·설치 자산 변경 없음 |
| 실제 CDH 계약 | `cdh-visit-repair-20261202/ready/protocol.json`, SHA256 `efae10ecb726edf79106a668478f0ccbda998e35c188fd00586d63dfc8114777` |
| 실행 kernel/boot | `7.0.0-44-generic`; 현재 boot도 계약과 동일(정확한 machine identity는 local 증거에만 보존) |

디스크 낭비를 피하려고 문서만 sparse checkout하고 기존 H의 공식 저장 검증 모듈·객체·서버·모델을 읽었다. 새 서버/모델 복사와 BPF/native 재빌드는 없다. `prefill_loss_audit.py`는 Git의 읽기 전용 status/rev-parse 외 subprocess를 거부한다. 실행 경로·관리자 설치·추론 옵션 자체가 없다.

공식 `campaign.revalidate()`로 기능6+성능18=24세션을 다시 검증했다. 각 방문은 첫 시도1개, 총72 HTTP(각 서버 warmup2+대상1), 성능 표본은 measured18개만 사용했다. 새 분석과 기존 analysis JSON은 **전체 일치**한다. 모든 원시 파일의 해시 트리를 감사 전후 비교해 동일함을 확인했다. 이전 실패 캠페인의 봉인 파일도 변하지 않았다.

## 3. 복원된 결과

단위 ms, 각 정책 n=6. 요청 완료는 필요한 정책 제어 포함, HTTP는 별도 공통 시계, Prefill/Decode는 응답 timings다.

|정책|제어 포함 완료 평균|순수 HTTP 평균|Prefill 평균|Prefill 중앙값|Decode 평균|
|---|---:|---:|---:|---:|---:|
|C/Linux|17188.491376|17186.574545|11198.171167|11191.835000|5980.552500|
|D/PID_DIRECT|17745.673988|17745.023121|11554.687833|11550.527500|6183.948167|
|H|17642.956638|17639.942231|11525.497000|11519.376500|6108.120167|

|Prefill 대응 차이|평균 ms|중앙값 ms|Student t 양측95% 구간 ms(df5)|승/무/패(작을수록 승)|
|---|---:|---:|---|---|
|D−C|+356.516667|+363.110000|[+294.807465,+418.225869]|0/0/6|
|H−C|+327.325833|+314.355000|[+261.398862,+393.252804]|0/0/6|
|H−D|−29.190833|+10.087000|[−106.276945,+47.895279]|2/0/4|

|블록|C Prefill|D Prefill|H Prefill|H−D|
|---|---:|---:|---:|---:|
|1|11184.802|11518.269|11528.039|+9.770|
|2|11164.936|11574.559|11594.371|+19.812|
|3|11198.868|11528.871|11560.623|+31.752|
|4|11235.749|11497.778|11508.182|+10.404|
|5|11179.431|11572.184|11451.053|−121.131|
|6|11225.241|11636.466|11510.714|−125.752|

H−D 완료 평균−102.717350ms、4승2패、95% [−262.661268,+57.226568]ms로 기존 `INCONCLUSIVE_CRITERIA_NOT_MET`다. H−C 완료+454.465261ms、D−C+557.182612ms 모두0승6패다. H Prefill 평균 감소는 마지막 두 블록의 영향이 크며 일관된 개선이라고 표현하지 않는다. H−D Prefill의 모든 한 블록 제외 평균은 음수지만 이것이 2승4패·양의 중앙값·0 포함 구간을 대체하지 않는다.

과거 독립 연구 표본·단일 H 기능값·N 표본을 합산하지 않았다. 옛 Frozen 서버와 현재 통합 서버의 절대시간도 직접 비교하지 않는다.

## 4. 비교 전제 감사

**저장된 공통 서버 argv·검증 대상 DSO·모델·입력·출력·CPU mask에서 의도하지 않은 차이는 발견하지 않았다.** 이것은 전체 실행 조건의 완전 동일성 증명이 아니다. 아래 미기록 항목과 의도된 비용 차이가 남는다.

|항목|확인한 사실|제한/판정|
|---|---|---|
|서버|세 정책 모두 같은 설치 server, SHA256 `b3273d5d66a827f5d9ba4ae3567979e01da05f1e6bdb50137497c0260ef59293`|현재 자산도 receipt와 일치. controller HEAD와 runtime source revision을 동일시하지 않음|
|모델|동일 경로·manifest·현재 SHA256 `f3bdf9cf31dee4b57ae4e455a1cb0d01b5c2c1b50d72d3112141c195506c2840`|새 복사/추론 없음|
|동적 라이브러리|72 응답 경계의 mapped 목록·저장된 해시 일치. 통합 DSO7개 해시 있음|시스템 libgomp/libc/loader/libstdc++ 등6개는 경로만 있고 당시 해시 없음. 현재 해시로 과거를 채우지 않음|
|요청|fixture SHA256 `7b68e4809a1f9bca18c2bc29b87c62c637e19e2ccd3785745cc717c046999e1d`; prompt/sampling/content 전72개 일치|실제 HTTP wire bytes capture 없음. 고정 소스 `json.dumps(payload)`로 재구성한 body 해시는 실측 wire 해시가 아님|
|토큰/캐시|전72개 prompt_n920/predicted_n128/cache_n0, seed424242/temperature0/limit 종료|응답 `tokens_cached=1047`은 `slot.prompt.n_tokens()`의 종료시 보유량이다. 입력 재사용량으로 해석하지 않음; 재사용 근거는 cache_n0/실제 prompt_n920。내용 문자열 동일, token ID 배열은 비어 있어 ID 단위 정확성은 NOT_AVAILABLE|
|공통 argv|Compute4/Batch8/HTTP8/parallel1/context8192/batch512/ubatch256/GPU0/flash-attn on/spec none/phase mode/mixed none|ephemeral port와 C에 없는 selected-child 등록 wrapper/socket만 정규화해 전체 공통 argv 비교|
|Runtime|unified-conservative/phase-fixed/roles/scalar/mixed off; 실제 `NEWA_INTEGRATION_V2 ... generation=4 batch=8` 로그 동일|roles의 attached/separate 표기는 계산 전용 OS TID 역할표가 아님|
|CPU|전72개 응답과 startup의 TID별 affinity `0,2,4,6,8,9,10,11`; C policy0, D/H policy7|경계와 monitor 시점 증거. 모든 순간/모든 종료 TID를 포괄하지 않음|
|태스크 수|성능18개 모두 startup19개→measured 경계15개|같은 숫자가 같은 역할·실제 Prefill team을 증명하지 않음. 보조/HTTP 태스크 포함|
|OpenMP 환경|공통 `clean_env()`가 외부 OMP/NEWA/LD_PRELOAD를 제거. 소스로 OMP_DYNAMIC=FALSE, OMP_NUM_THREADS=8, GGML_NEWA_POOL=roles, transport scalar 등을 재구성|실행 로그는 env_keys만 저장. 실제 프로세스 environ 값·libgomp 기본 OMP_WAIT_POLICY/바인딩 등은 NOT_RECORDED|
|nice/priority/cgroup|경계 worker policy만 기록; D/H child의 sched_attr는 SCHED_EXT와 기본 nice0 요청|C nice는 부모 상속. 실제 per-TID nice·priority·cgroup 비교는 NOT_RECORDED. 차이가 있었다고도 없었다고도 단정 불가|
|기동/워밍업|같은 health classifier(정상 LOADING503→200), no-warmup, 별도 warmup2, 측정 전 냉각·busy 확인|서버·로딩·냉각·설치·STOP은 요청 시계 밖. 워밍업/이전 배치의 간접 효과까지 제거한 것은 아님|
|CPU 부하|의도한 외부 부하 없음. 대응 측정 전 whole-system busy≤5% 관문|측정 중 앱별 CPU 사용·runqueue 경쟁은 미수집. ambient는 완전 무부하를 뜻하지 않음|

런타임 build identity는 기존 `runtime-all`의 `55eed56072c2eb60a9f8f256f3bd3bccd62f101cc14680a58439c513272f4b6a`, source revision `a7ec61c1e724bdb8199abbc0d91b613d4e8048a6`다. 현재 분석 도구의 HEAD나 과거 독립 Frozen `c8b9d61…`와 다르다. 상세 DSO 해시·정규화 argv·환경 재구성값·응답/prompt 해시는 local audit JSON에 있다.

### 환경과 실행 이력

세 정책 모두 AC1、powersave、Turbo OFF(no_turbo1)、EPP performance、power profile performance、P max1700000kHz/E max1200000kHz、min400000kHz였다. 저장된 monitor 설정은 계약과 전부 일치했고 각 방문 first→last throttle counter 변화0이다. monitor 간 순간 변화/열 throttling 전체 부재를 증명한 것은 아니다.

성능 방문 whole-session 온도 범위는 C39–69°C、D39–68°C、H39–69°C다. pre-measure 냉각은 기존 ≤55°C·세 표본 편차≤2°C·두 구간 busy≤5%가 공식 raw 검증을 통과했다. 실행 중 상한70°C를 완화하지 않았다. 요청/phase 경계에 맞춘 유효 주파수·온도는 없다. CPU별 frequency_khz의 시간·정책별 표본 수가 다르므로 단순 평균을 실제 계산 가중 주파수나 손실 원인으로 해석하지 않는다. `host-samples.jsonl`에는 자체 timestamp도 없어 phase와 정밀 정렬할 수 없다.

순서는 CDH / DHC / HCD / HDC / DCH / CHD이며 각 정책이 각 위치에2회다. 시간·열·이전 방문 효과 전부 제거를 뜻하지 않는다. 배경 관측25개 모두 codex/firefox 이름을 기록했다. 비차단 안내였으며 앱별 측정 구간 CPU 소비와 방문별 영향은 없다. 이를 원인이나 사용자 실수로 단정하지 않고 다음 진단에도 PID/comm만 비차단 기록한다.

현재 완료 캠페인24방문은 모두 첫 시도다. 이전 `cdh-linux-d-h-20261202`에서 C Audit1개 성공·D 로드 방문 실패가 있었고, D identity의 프로그램 수 회귀를 수정한 새 계약이 현재 캠페인이다. 이전 정상/실패 raw는 보존했고 **재사용 표본0**이다. 이전2시도·1구간·189.046916초 예산은 ledger에 계승됐다. 현재 ledger는 누적4157.794533초이며 새24세션·setup만은3968.747617초(66.15분)다.

## 5. 정책별 추가 비용과 공통 경로

C는 SCHED_OTHER/disabled와 별도 root kmsg Guard를 쓴다. D/H는 partial sched_ext·등록 TGID·FULL callback 진단과1초 주기 map/kmsg/topology/owner 검사를 쓴다. 외부 observer OFF와 BPF Runtime Statistics OFF는 **내부 FULL 진단 OFF를 뜻하지 않는다.** H는 여기에 계산 entry/return probe·강화 marker·gate 검사·요청 ARM/DISARM/ACK를 더한다. C/D에 가짜 ARM이나 H probe를 추가하지 않았다. 이 차이는 정책 사용 비용에 포함되며 현재 자료로 CPU선택 효과와 분리되지 않는다.

제어 포함 완료−HTTP의 관측 평균은 C1.916831ms、D0.650867ms、H3.014407ms다. 이는 응답 검증·저장·시계 구간 차이도 포함하므로 순수 ARM/DISARM 시간이나 probe 전체 비용이 아니다. H−C Prefill327ms를 이 수 ms로 설명하거나 반대로 제어 비용을0으로 처리하지 않는다.

실제 포함 경로는 `tools/integration_v2/hybrid/native/h.bpf.c`, `cdh/d.bpf.c`, `tools/integration_v2/scheduler/monitor.h`다. 별도 `new-a-workspace/scheduler/monitor.h`의 오래된 AMD 고정 템플릿을 실제 Intel Guard로 오인하지 않았다. 현재 포함된 Guard는 `ug.selected`와 실제 possible CPU ID를 사용한다.

## 6. 가설 A: callback·검사·탐색 비용

|관측 필요값|현재 증거|가능한 판단|판단 불가|최소 추가 정보|
|---|---|---|---|---|
|Prefill callback별 호출수·exclusive/inclusive CPU 비용|정적 ELF와 loader lifetime running/stopping/selected 계수. BPF run_cnt/run_time은OFF 확인용0|정상 공통 경로가 반복됨|호출당 ns·Prefill 총 비용·Linux 대비 순추가 비용|유효 호출 경계의 선택된 callback timing/count; 별도 ON/OFF 필요. 이번에는 구현 안 함|
|탐색 iteration/idle claim 실패|P→E→SMT 코드, 종료 tier 누적|조기 성공/끝까지 실패가 모두 가능|실제 검사 CPU 수·동시 충돌 빈도|실패·fallback 빈도의 제한된 집계(후속 질문, 현재 선정 아님)|
|정상/오류 진단 빈도|실제 events_attempted/drop/tracking/mask 오류0|관측상 상세 오류 mask dump는 실행되지 않음|정상 map/storage/clock/Guard 비용|현재 정적/누적 자료로 시간 정량화 불가|
|H probe/gate/제어 비용|요청당 Prefill2/Decode127 진입·복귀, lifetime warmup 포함6/381, ACK 정상|H가 실제 활성이고 추가 경로 존재|probe 시간·경합/캐시 효과·H−D 차이의 비용 비중|H ON/OFF 비용 검증이 필요하나 gate를 제거한 값을 같은 H 표본으로 부르면 안 됨|

### 생성 코드와 정상 경로

실제 배포 D BPF는 `fd41a7d5c749b6fb1a643f424c8a89ef3f2f893abceef7233980d5ac103124fb`, H는 `b6f34b9517b24bf8309409f8632177970f239ae7f643313c7553d13d22b210b6`다. pre-verifier **section 슬롯**은 다음과 같다. `uprobe`는 여러 프로그램이 공유하는 section의 합이며 marker 단일 프로그램 길이가 아니다.

|section|D|H|
|---|---:|---:|
|select_cpu|241|377|
|enqueue|17|17|
|dispatch|3|3|
|running|1305|1305|
|stopping|650|650|
|set_cpumask|856|856|
|uprobe 합|28|553|
|uretprobe|없음|195|

- select: topology map、migration_disabled、online mask get/put、PID 기반 각 tier의 순환 탐색이 실제 남는다. 각 CPU에서 allowed→online→원자 idle claim, 성공 즉시 반환; 실패 tier 다음으로 진행한다. D/H의 공통 부분은 같고 H만 gate/identity·직전 E 탐색과 counter lookup을 더한다.
- running/stopping: perCPU stats map、task_storage_get(CREATE)、ktime、상태 갱신이 정상 경로다. running은 mask·migration tracking, stopping은 elapsed 누적과 slice 사용량×100/weight vtime 회계를 한다. CPU ID 미사용 조회 제거는 기존 N의 한 변경이며 이번에는 손대지 않았다.
- 큰 running/set_cpumask section에는 상세 오류 event 생성·여러 고정 mask word read 가지가 포함된다. 정상 running/stopping은 오류가 없으면 observe_event/read_mask에 진입하지 않는다. config lookup/mask 복사가 매 정상 callback마다 수행된다고 주장하지 않는다.
- enqueue는 vtime clamp 후 Shared vtime DSQ 삽입, dispatch는 Shared→Local 이동이다. 명령이 짧아도 경합·큐 대기 비용이 작다는 증거가 아니다.
- topology/config는 고정 설정이지만 task affinity/online/idle은 가변이다. H gate는 volatile/atomic 상태와 연결되고 상태 writer는 CAS로 직렬화한다. perCPU 통계·task storage·공유 vtime의 접근 방식도 그대로다. 캐싱/가드 삭제/weight DIV 변경은 하지 않았다.

D stopping은 방문별940704–944173회、H는935353–942569회다. 시작·워밍업·요청·idle 대기를 포함한 **Loader lifetime**이다. 정상 종료 때 받은 스냅샷이지 Prefill의 동적 명령 trace가 아니다. `runtime_ns`는 BPF callback 진입~종료 시간이 아니라 target의 running→stopping 관측 elapsed 누적이며 약305초라는 값을 callback 비용으로 사용할 수 없다. Linux 비용을0으로 놓고 D/H 누적을 순추가 비용으로 합산하지 않았다. helper 인라이닝/JIT·동적 분기·중첩·계측 영향이 없어 현재 A 기여 ms나 백분율은 **NOT_AVAILABLE**다.

N은 H stopping의 미사용 CPU ID 읽기만 제거해650→649, 정적 helper8 site2→1이며 다른 실행 section은 같다는 기존 정적 검증을 재확인했다. N 실측은 없고 효과 있음/없음 모두 미판정이다. N을 H로 교체하거나 장기 실험을 시작하지 않았다.

## 7. 가설 B: 배치·재대기·계산 합류

|관측 필요값|현재 증거|가능한 판단|판단 불가|최소 추가 정보|
|---|---|---|---|---|
|동시 탐색의 시작/충돌|각 tier 시작 `(u32)p->pid % count`, 현재 허용 tier P4/E4/SMT0|여러 TID가 같은 시작에 겹칠 코드 경로 존재|실제 충돌·반복 claim 실패와 ms 기여|선정 후 필요할 때만 제한 counter; 지금 후보 변경 안 함|
|Local/Shared 경로와 대기|idle 성공이면 Local, 실패 후 dfl; enqueue는 Shared; dispatch→Local|정책 경로 차이 존재|Shared 경유 횟수·DSQ 체류·preempt 후 대기|대기 관측 후 큐 세분화 검토|
|P/E 실행·재배치|selected tier 계수와 H prefill_x attempts/successes|H X가 실제 시도/성공함|Prefill 실제 P/E 실행 비율·캐시·계산 워커별 체류|target scope/경계가 검증된 별도 관측 필요|
|계산의 늦은 합류|현재 CPU OpenMP graph 경로는 parallel region·barrier 후 반환; H 요청별2/127 호출 대응|계산 반환이 합류를 기다릴 수 있는 구조|누가 늦었는지·barrier spin/sleep·임계 경로 시간|첫 단계는 계산 호출자 한 TID의 runnable 재대기|

H X 누적 attempts는 블록별63653/63564/63719/63677/63625/63677, successes는28793/28584/28768/28616/28700/28736이다. 이는 warmup2+measured1의 유효 Prefill gate 전체이며 measured만 분리되지 않는다. decode/inactive 시도 계수0과 정상 ACK/상태/소스 gate 조건을 함께 확인했다. X 성공은 직전 E idle을 확보했다는 뜻이며 그 CPU에서 태스크가 실행된 시간이나 계산 속도를 측정한 것이 아니다.

`selected[tier]` perCPU 행의 CPU는 **callback 실행 CPU**다. 해당 행을 선택된 CPU나 P/E 실행 비율로 읽지 않는다. tier3은 dfl fallback 표시이며 dfl도 idle을 확보할 수 있어 곧바로 Shared DSQ 경유 횟수가 아니다. callback 호출 수와 tier 선택 수가 다른 것도 같은 이벤트 집합이 아니기 때문이다.

H gate는 CPU 선택 시점의 상태를 읽는다. Prefill return/Decode 전환이 이미 진행 중인 선택이나 Local/Shared DSQ 태스크를 강제로 취소하지 않는다. Prefill 배치·캐시 효과가 Decode 초기에 남을 수 있는 코드상 가능성과 실제 영향은 별개이며 현재 자료로 잔여 효과 시간을 측정할 수 없다.

현재 요청 경계 Migration/Process CPU Time은 **NOT_AVAILABLE**다. 내부 task-storage의 lifetime migration 계수는 시작/워밍업/모든 등록 TGID 태스크를 포함하며 과거 독립 연구의 안정 경계 TID 집계와 다른 범위다. 이를 요청별 migration、P↔E 이동、Prefill 체류 또는 인과 증거로 전환하지 않는다. TGID 전체는 계산 워커 집합이 아니며 스레드명·OpenMP index·19→15 스냅샷만으로 batch 전용 워커를 추정하지 않는다.

**A와 B를 독립적인 배타적 원인으로 분류할 수 없다.** callback/탐색 지연이 runnable 대기에도 기여할 수 있고, 배치·wakeup 증가가 callback 빈도를 늘릴 수도 있다. 현재는 두 가설 모두 `CONSISTENT_WITH_EVIDENCE`, 비용 기여/우선 원인 판정은 `INSUFFICIENT_EVIDENCE`다.

## 8. 과거 진단 자산 감사

아래 경로의 공통 prefix는 독립 repository의 `research/`다. 보고서뿐 아니라 실제 build/static.json·collector 소스·봉인 계약·시도 terminal/first-fault/실패 기록을 대조했다. 검토 소스/문서118개 해시는 local `prior-diagnostic-source-seal.json`에 있다. 과거 테스트 PASS를 이번 실제 커널 PASS로 옮기지 않았다.

|자산|확인된 구현/실패|현재 재사용 판정|
|---|---|---|
|`standalone-prefill-joint-collector-20261128T141521Z-8c498369`|4 scheduler tracepoint+phase proxy, TID map·sum_exec_runtime와 wall 회계·END/STOP 설계, kernel44 compile/static PASS|전부 복사 금지. 이후 실제 품질 실패가 있어 완성 수집기 아님|
|`standalone-joint-first-fault-20261128T174121Z-7779ab31`|실제 C ON에서 branch13 `C_RUNTIME_DELTA_GT_WALL`; runtime1944010ns/wall1935165ns、차8845ns, CAPTURED/exit1/END 미완료|오류 보존·단일 CAS claim 아이디어만 참고. 정상 표본 아님|
|`standalone-joint-branch13-interval-audit-20261128T185300Z-efbaa5b1`|같은 입력 재현. phase clipping은 원인 아님; runtime 회계 anchor와 BPF 시각의 양 끝 정렬 미입증. phase_seq_after 필드만 수정|계산 문제 해결 아님. 허용오차·runtime 자르기·검사 삭제로 되살리지 않음|
|`standalone-prefill-event-residence-20261128T191640Z-388b8d56`|runtime 회계를 빼고 같은 이벤트 시계의 residence/wait 정의로 전환. 실제 C ON은 warmup2+functional 후 `Observer pipe closed before END`, rc1/errno2/NO_RECORD/끝내기 미완료|errno2만으로 원인 단정 안 함. 이 실행은 정상 export 아님; 새 지표도 실제 CPU 실행시간 아님|
|`standalone-residence-verifier-bounds-20261129T113240Z-230986c8`|실제 exit-state 부모의 joint_switch verifier `R5 unbounded memory access`, instruction2006、value416B。가변 wait 인덱스를 상수 슬롯으로 수정·Native 차등5386·기록상146 PASS|수정본 eb7a29…은 실제 verifier NOT_RUN·새 계약 없음. 그대로 통합 가능하다고 주장 안 함|
|`standalone-cd-decode-call-trace-20261201T014859Z-df05a613`|기존 Frozen trace 옵션과 저장 parser, source/비특권 기록36+29 PASS. 최종 prepare 당시 AC0 차단·미봉인, --check는 공식 PASS 아님|서버에 옵션/문자열이 있다고 실행 계약까지 재사용할 수 없음. 당시 AC0을 현재 AC로 오인 안 함|

branch13의 `state_since=46621331045601`, `event=46621332980766`, `state_runtime=34513161092`, `event_runtime=34515105102`를 raw first-fault JSON에서 확인했다. 두 차이는 같은 원자적 시각 구간이 아니며 단순 clipping·오차 허용으로 비교를 통과시킬 수 없다. 그 실패와 후속 race를 성공으로 재분류하지 않았다.

residence의 `sched_switch` IN→OUT wall은 scheduled residence이며 IRQ/관측 지연 등을 포함할 수 있다. 실제 CPU clock/유효 연산 시간과 다르다. first-PREFILL→first-DECODE marker는 Prefill proxy이며 END 없는 phase 신호·UNKNOWN·반복 생략의 제약이 남는다. 현재 H의 검증된 entry/return 경계가 더 좁지만 과거 수집기와 자동 연결되는 것은 아니다.

과거 진단의 runtime 조건은 HTTP2/context2048/flash off/legacy였고 현재는 HTTP8/context8192/flash on/phase다. 과거 선택 목록은P4/E8/SMT4 전체 topology를 유지하고 affinity로 거르는 계약이었고 현재 설치 topology는 허용집합으로 필터한P4/E4/SMT0이다. 서버 source·DSO도 다르다. 같은920/128·모델·mask만으로 호환/비용/표본을 승계하지 않는다.

현재 통합 source의 기존 `--server-compute-profile-trace`는 start 로그·분류/집합 구성·end 로그를 추가하고 성공 반환 뒤 `llama_synchronize()`도 호출한다. start→return에도 start 로그 비용이 들어가며 전체 계측 비용 일부는 호출 시간 밖에 있다. 기존 CDH72요청에는 trace start/end가 없다. trace만 켜면 호출별 손실 위치는 좁힐 수 있지만 **A/B를 구분하지 못하고 동기화 자체가 바뀐다**. 따라서 이번 첫 진단으로 선택하지 않았다.

## 9. 다음 최소 진단 한 가지 — 설계만

**목적 한 문장:** 동일 C/H 환경에서 유효 Prefill 계산 호출자 한 TID가 runnable인데 실행되지 못한 관측 시간이 늘어나는지 확인한다.

선정 이유: 실제 H8세션 모두 계산 owner_tid=target_tgid임을 확인했고 현재 DSO에 marker와 `llama_decode_with_options`가 있다. kernel44 headers의 sched_switch는 preempt/prev/next/prev_state, wakeup은 대상 task를 제공한다. 모든 TGID 태스크를 역할 없이 수집하는 것보다 범위가 작고, B의 재대기 한 성분을 직접 관측할 수 있다. 실제 probe ABI/verifier의 사용 가능성은 아직 입증하지 않았다.

후속 구현이 필요할 때의 최소 범위는 다음과 같다. **이 목록은 구현 완료나 실행 허가가 아니다.**

1. C/H 동일한 진단 BEGIN/END epoch와 등록 identity를 사용하되 C에 H 정책 ARM을 흉내내지 않는다. H의 기존 ARM/DISARM/STOP은 유지한다. 새로운 observer 제어와 H 정책 제어를 별개로 구분한다.
2. leader PID/start cookie/DSO/context、실제 marker actor、계산 entry/return、요청 세대의 일치를 검사한다. Prefill 호출 구간만 교집합으로 집계하고 Decode 후 재활성화·중첩·누락·중복·서버 restart/재사용·EOF/ACK 누락은 불완전 결과다. marker만 남은 stale phase로 열지 않는다.
3. 대상은 **확인된 호출자 한 TID**만이다. sched_switch의 대상 IN/OUT와 sched_wakeup을 사용해 runnable 재대기·sleep/block·scheduled residence를 구분한다. 고정 크기 상태/집계만 두고 모든 task map/전체 event ring/새 hot-path log를 만들지 않는다. 같은 monotonic 이벤트 시계만 쓰며 sum_exec_runtime≤wall 검사를 복사하지 않는다. CPU residence를 실제 CPU 실행시간으로 이름 바꾸지 않는다.
4. 진행 중/잘린 구간·미확인 초기 상태·first fault·누락 가능성을 별도 표기한다. 존재하지 않는 switch-out이나 시간을 만들지 않는다. per-call 합과 HTTP 전체를 같은 값으로 강제하지 않는다.
5. 기존 single-terminal supervisor에 실제 준비 ACK 후 서버/요청을 연결하고 STOP→link/FD close→서버/Loader 종료를 검증해야 한다. 고정 root broker·정확한 자산·인자만 허용하며 sudo 비밀번호 저장/무기한 갱신/범용 NOPASSWD는 금지한다. 이번에는 이런 새 broker나 권한 규칙을 만들지 않았다.

해석 범위: 양의 대기 차이가 반복되면 **호출자 runnable 재대기가 관측된 손실 성분**이라는 근거가 생긴다. callback 비용이 그 대기를 유발했는지는 여전히 미확정이다. 차이가 없더라도 다른 워커의 P/E 배치·spin/barrier·메모리/캐시·실행 중 callback 비용은 배제되지 않는다. 모든 worker의 늦은 합류를 한 TID로 입증할 수 없다. 관측 합을327ms에서 빼 “나머지는 A”로 계산하지 않는다.

### 독립 ON/OFF 영향 검증 제안

진단은 OFF 성능 표본과 분리한다. 동일 통합 서버·모델·fixture·4/8/HTTP8/parallel1/P4+E4·warmup2+대상1·cache0、FULL Guard、전원/70°C/냉각/마감을 유지한다. 4조건 `C_OFF/C_ON/H_OFF/H_ON` Audit/Clean8세션 뒤에만 탐색4블록16방문을 고려한다. 같은 슬롯의 OFF를 과거 CDH에서 가져오지 않는다.

|블록|순서 제안|
|---|---|
|1|C_OFF → C_ON → H_ON → H_OFF|
|2|C_ON → H_OFF → C_OFF → H_ON|
|3|H_OFF → H_ON → C_ON → C_OFF|
|4|H_ON → C_OFF → H_OFF → C_ON|

각 조건 각 위치1회、각 정책의 ON→OFF/OFF→ON2회다. 기능 증거 부족·Guard·identity·출력·정리 실패는 이후 방문을 차단한다. 실패를 느린 시간으로 집계하거나 자동 재측정하지 않는다. 완료 raw 재검증과 명시적 정상 경계 재개 조건이 먼저 구현돼야 한다.

각 블록에서 `C_ON−C_OFF`, `H_ON−H_OFF`, `(H_ON−C_ON)−(H_OFF−C_OFF)`를 HTTP·제어 포함 완료·Prefill·Decode별로 따로 계산한다. 평균/중앙값/블록값·Student t 95%·LOO를 보존한다. ON에서 보인 현상이 OFF 손실 원인이라는 결론은 허용하지 않는다. 원인 확인은 나중에 통제된 변경과 계측 OFF 대응 성능 검증이 필요하다.

기존 joint/residence 계약에는 HTTP/Prefill ON−OFF와 gap interaction 각각±10ms、Decode 처리량±0.25%、Process CPU Time±0.25s、블록 Prefill/interaction 절대20ms、n≥4이고 전체95% 구간이 예산 안이어야 PASS라는 사전 기준이 있다. 별도 call-trace 계약은±20ms/블록40ms로 **다른 기준**이었다. 이를 섞어 유리한 기준을 선택하지 않는다.

이번 소형 C/H 진단에 ±10ms/20ms를 채택하는 것은 **제안값**이며 새 계약에서 영향 기준/품질 관문을 확정해야 한다. 특히 현재 공통 Process CPU Time은 NOT_AVAILABLE이므로 기존 모든 관문 PASS를 선언할 수 없다. CPU metric을 조용히 삭제하거나 새 수집기를 추가해 범위를 확대하지 않는다. 기준 미승인·CI가 넓음·관측 영향 큼·자료 부족이면 HOLD로 두고 병목 판단을 보류한다. 불명확하다는 이유로 반복 수를 자동 늘리지 않는다.

## 10. 이번 구현·비특권 검증과 미실행

이번 새 코드는 저장 증거 감사 도구뿐이다. 실제 공식 H `campaign.revalidate`/raw validator와 기존 분석 함수를 사용해 전체24세션→18개 대응 표본 재계산을 통과했다. 공통 argv 차이、mask와 policy 불일치、온도/설정/throttle 변화、출력 덮어쓰기 차단과 제안의 비실행/비통과 상태·순서 검증6개 테스트 및 Python compile이 통과했다. 이것은 Loader/IPC/kernel 진단 구현 테스트가 아니다.

새 진단 BPF/Loader/control ABI를 구현하지 않았으므로 요구된 field offset/직렬화/동시 상태/READY→요청/ACK·EOF/실제 SIGINT/마감/종료 경쟁/FD·link/provenance 연결의 **신규 진단 통합 검증은 NOT_RUN**이다. 기존 H 성공과 N의 과거 모의 검증을 이번 진단 성공으로 대신하지 않았다. 새 native/BPF build는 해당 없음이며 기존 실제 ELF/hash와 kernel44 헤더를 읽었다.

## 11. 자원·시간·차단 조건

감사 시작 디스크 여유는511823872바이트였다. 정확한 최종 여유·이 작업의 영구 파일 logical/block bytes는 local `resources.json`에 기록한다. 기존 공식 H reserve536870912바이트(512MiB)보다 낮아 현재 live preflight는 불가하다. N을 포함한 기존 비교 실행 필요량620756992바이트(592MiB)、권장1073741824바이트는 기존 기준이며 완성되지 않은 새 진단의 정확한 설치 요구량으로 둔갑시키지 않는다.

이번 자원 기록 시점의 여유는498274304바이트、512MiB reserve 대비38596608바이트 부족、기존592MiB 실행 기준 대비122482688바이트 부족이었다. 새 감사 작업의 파일 logical1210627바이트/block 할당1327104바이트이며 이후 작은 문서/commit 기록으로 변할 수 있다. 이 수치는 기록 시점 값이고 실행 때는 반드시 재검사해야 한다.

이번 저장 분석은 새 설치0바이트、모델/서버 복사0바이트、결과 상한8388608바이트(8MiB)를 자체 도구에서 제한한다. 새 진단의 executable/map/program 크기와 설치 자산은 없으므로 **진단 설치·결과의 정확한 필요량/실측 overhead는 NOT_FINALIZED**다. 이것도 준비 완료를 막는 조건이다. 기존 모델/연구 증거/사용자 파일을 삭제하지 않았다.

기존 통합 supervisor는 visit600초+비상정리390초=예약990초、session420/root480초、구간5400초、누적32400초、42시도/12구간을 사용한다. ON/OFF 초안의 한 블록4방문 예약은3960초로5400초 안이다. 기능8+성능16=24방문/6구간 정상 설계이며 자동 실패 재시도는 없다. 기존 독립 진단은 wall10800초 상한도 있었으므로 새 통합 계약에서 이 제약과 누적 예산 binding을 확정해야 하고 임의로 한도를 늘리지 않는다.

직전 CDH24세션66.15분은 참고 실행기록이다. 같은24서버여도 추가 진단의 동기화/후킹/냉각 비용을 모르므로 새 진단이 같은 시간에 끝난다고 보장하지 않는다. 현재 정확한 실행 시간 적합성은 NOT_VERIFIED다.

실행 준비 차단: (1) reserve 미달, (2) 소형 진단 구현/ABI/실제 사용자 공간 연결 미검증, (3) C/H 호출 경계·제어·고정 권한/설치 manifest 미봉인, (4) ON/OFF 영향 기준·미수집 CPU metric 처리 미확정, (5) 실제 verifier/attach/출력/Guard/Cleanup 미실행. **따라서 실제 진단 단일 실행 명령은 아직 없다.** N run.sh를 대신 실행하지 않는다.

## 12. 증거와 저장 자료 재계산

원래 project의 `new-a-workspace/state/integration-v2/` 기준:

- 원시/계약: `cdh-visit-repair-20261202/ready/`.
- 기존 분석: `ready/analysis-4661c9e0b98945f8b126ecf2248ffb3a/{analysis.json,analysis.ko.md,blocks.csv}`.
- 최종 저장 감사: `prefill-loss-audit-20261203/saved-audit-02/{audit.json,inputs.sha256.json,immutability.json}`. 이전01 출력도 보존했다.
- 실행/검토 기록: `prefill-loss-audit-20261203/audit-02.log`, `prior-diagnostic-source-seal.json`, `resources.json`.
- N 보존 확인: `h-stopping-cpu-elision-20261202/{native/manifest.json,readiness.json}`와 별도 N worktree.

다음은 **저장 자료만 재분석하는 비특권 명령**이다. `--output`은 존재하지 않는 새 경로여야 한다. 기본값으로 실험/설치/권한 진입점을 부르지 않으며 원시 폴더 내부 출력은 거부한다.

```bash
python3 new-a-workspace/tools/prefill_loss_audit.py \
  --reference /absolute/H-worktree \
  --campaign /absolute/cdh-visit-repair/ready \
  --analysis /absolute/cdh-visit-repair/ready/analysis-ID/analysis.json \
  --n /absolute/h-stopping-cpu-elision-20261202 \
  --output /absolute/new-saved-audit-output
python3 -m unittest discover -s new-a-workspace/tools -p test_prefill_loss_audit.py -v
```

Git에는 문서·감사 도구·작은 제안 JSON·테스트만 포함한다. 대형 원시 파일·모델·바이너리·개인 자산/권한 규칙은 포함하지 않는다. 기준 H/N을 변경하지 않고 별도 Draft로 공유하며 자동 merge하지 않는다.
