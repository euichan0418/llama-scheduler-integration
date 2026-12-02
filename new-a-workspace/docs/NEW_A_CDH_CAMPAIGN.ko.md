# 통합 서버 Linux / D / H 대응 비교 사전등록·실행 안내

이번 변경은 **준비·구현·비특권 검증**이다. 새 관리자 설치·sudo·BPF load/attach·추론·성능 측정은 NOT_RUN이다. 사용자가 실제 실행한 H 단일 기능 검증(커밋 `5e1c4e8`, 이후 문서 `014f426`)은 출발점이며 이번 비교의 표본이 아니다. 성능 결과표는 새 유효6블록이 완성된 뒤에만 생성한다. `STRICT_ACCEPTANCE=FAILED`, `safety_verdict=FAIL`, `OVERHEAD_REVIEW_REQUIRED`를 유지한다.

## 출처·정책 차이

| 조건 | 실제 경로 | 금지한 대체 |
|---|---|---|
| C / Linux | 동일 root 소유 통합 서버, 실제 SCHED_OTHER·sched_ext disabled, 별도 read-only kernel/owner Guard | sched_ext가 붙은 서버를 Linux로 분류하지 않음 |
| D | 정확한 `D_PID_DIRECT`, P 대표 → E → P SMT idle tier, Shared/Local DSQ·slice·weighted-vtime·FULL Guard | 통합 observe/Neutral을 D로 간주하지 않음 |
| H | 실제 단일 기능 검증의 원본 H 객체·Loader 재사용. 유효 Prefill 호출의 gate에서만 previous-E idle을 먼저 시도, 나머지는 D | Q/L/enqueue 변경·산술 후보·정책 최적화 추가 없음 |

D 출처는 최종 HDQL 계약 SHA256 `8408ad5a6f28fa44df8788c929032d2d8fcfd9b52812312cd0ef0c8eb4dec1a7`의 inputs가 가리키는 D 소스다. 현재 `cdh/d.bpf.c` SHA256은 `ef1a0d4b233aa29b7bcf9cfdb809e83c522c3082680a5ce8c6f9d224917323f5`이며 독립 파일·봉인 입력·기존 reference와 같다. 출처는 [기존 provenance](../tools/integration_v2/hybrid/research-provenance.json)에도 남아 있다. 과거 객체·Loader나 과거 서버를 새 비교에 실행하지 않는다.

D Loader는 검증한 H lifecycle의 공통 등록·identity·owner·FULL Guard·종료 경로를 유지하면서 H state/channel/entry·return probe만 명시적으로 제거해 생성한다. 입력 H source SHA가 달라지면 생성 자체를 거부한다. D BPF는 H의 gate를 강제로 닫아 만든 변형이 아니라 정확한 별도 D 소스다. 정적 검사는 D/H 공통8개 callback의 명령·재배치 동일성, D의10개 프로그램·PARTIAL8·H map/호출 probe 부재를 확인한다. H는12개 프로그램이다. BPF 선택/DSQ 알고리즘은 수정하지 않았다.

실제 H source와 기존 `h-once`/Loader는 바꾸지 않았다. 새 `cdh-*`는 성공한 `Product`/`Supervisor`를 상속하고 기존 typed health503 분류·실제 `Client`·정리 함수를 재사용한다. C/D/H의 서버 시작·요청·출력 검증·시계를 하나의 공통 세션으로 연결했다. H 단독 기능 시험과 달리 이번에는 세 조건 모두 같은 기존 냉각을 적용하므로 과거17.555059초를 새 표본에 합산하지 않는다.

## 서버·모델·환경

현재 PC 준비는 동일 H root 설치의 서버/DSO를 빌리며 복사하지 않는다. 서버 SHA256은 `b3273d5d66a827f5d9ba4ae3567979e01da05f1e6bdb50137497c0260ef59293`, H 객체는 `b6f34b9517b24bf8309409f8632177970f239ae7f643313c7553d13d22b210b6`, H Loader는 `ae84f3870db182f05b27d40c3e452c3b81358c8e802adbdf4c190722a202434a`다. engine build ID는 `55eed56072c2eb60a9f8f256f3bd3bccd62f101cc14680a58439c513272f4b6a`, source revision은 `a7ec61c1e724bdb8199abbc0d91b613d4e8048a6`이다. 실행 controller commit은 각 protocol의 head로 따로 고정한다.

GGUF SHA256은 `f3bdf9cf31dee4b57ae4e455a1cb0d01b5c2c1b50d72d3112141c195506c2840`이다. 독립 broker가 고정한 옛 서버 SHA `4f9a99d2...`는 현재 통합 서버와 다르므로 그 broker·sudoers를 재사용하지 않았다. 외부 research 디렉터리는 출처 감사용이며 실행 의존성이 아니다.

공통 조건은 CPU OpenMP/all-markers, Compute4/Batch8/HTTP8/parallel1, unified-conservative/phase-fixed/roles/scalar/mixed off, context8192, batch512/ubatch256, GPU0, 내장 warmup off다. 매 독립 서버에서 동결920입력/128출력 요청을 warmup2/measured1 순서로 수행한다. seed424242/temperature0/ignore_eos true/stream false/cache_prompt false/n_cache_reuse0을 고정한다.

현재 i5-1240P의 실제 자동 resolver는 P 대표4+E4, `0,2,4,6,8,9,10,11`을 선택했다. 제품 코드에 CPU 번호를 넣지 않는다. 일반 배포의 AMD/Intel 수동·자동 모드는 유지하고, 이 캠페인 builder는 승인된4/8·P4+E4 범위가 아니면 거부한다. root 제어 CPU는 selected mask 밖에서 탐지해 고정한다. 서버 worker의 실제 mask·정책은 각 방문에서 별도로 확인한다.

현재 공식 공유 제품 prepare/preflight는 실제 root H 자산·모델·topology·AC·kernel/BTF·70°C Guard를 비특권으로 통과했다. 관측은 kernel7.0.0-44-generic, AC1, Turbo off, powersave governor, EPP/performance profile, P400–1700MHz/E400–1200MHz였다. 전원 설정을 바꾸지 않는다. source/HEAD/boot/allowed mask/모델/receipt/settings가 달라지면 실행을 차단한다. 새 CDH 공식 `--check`는 아래 순서에서 clean commit에 다시 적용한다.

방문 전 readiness는 기존180초 안에5초 CPU busy≤5%·loadavg≤1을 확인한다. warmup 후에는5초 간격3표본의 최고온도≤55°C·범위≤2°C, 두 CPU busy 구간≤5%를 확인한다. 요청 동안 기존70°C·throttle counter 불변·FULL Guard를 유지한다. 냉각은 primary clock 밖이며 session deadline을 연장하지 않는다. Codex/브라우저/Discord 등 일반 앱은 PID·comm만 관측해 안내하며 실행을 차단하지 않는다. 명령줄 인자를 저장하거나 앱을 자동 종료하지 않는다. 실제 캠페인·대상 서버·Loader·제어 소켓 충돌, 공유 measurement lock 및 전원/온도/권한 Guard는 계속 차단한다.

## 요청 시간과 계측 경계

1차 지표 `request_with_policy_control_ms`는 동결 payload를 읽은 뒤 공통 monotonic clock으로 시작한다. H는 실제 ARM ACK → HTTP → 출력/토큰/캐시 검증·응답 저장 → DISARM ACK를 포함한다. C/D는 같은 operation의 시작/종료 경계를 쓰며 가짜 ARM/DISARM이나 H probe를 추가하지 않는다. ACK 증거 저장 등 H 사용에 필요한 비용도 포함한다.

`http_ms`는 POST 연결부터 전체 응답 body/JSON 읽기 완료까지이며 이후 검증·저장은 제외한다. Prefill/Decode ms·tok/s는 서버 응답의 timings다. 서버 기동·모델 로딩·설치·빌드·냉각·후속 worker/library snapshot·STOP은 primary에 포함하지 않는다. 이 경계는 과거 독립 실험의 전부와 동일하다고 주장하지 않는다.

Runtime Statistics OFF는 커널 BPF program runtime statistics를 뜻한다. broker는 sysctl0과 새로 로드한 대상 program의 run_cnt/run_time_ns0을 요청 전후에 검증한다. 외부 observer/tracing은 OFF다. **기존 FULL Guard의 수동 counter·감시와 H의 uprobes/제어 비용은 남는다.** 정책별 안전/제어 비용까지 포함한 통합 경로 비교이며 순수 select_cpu 비용만의 비교가 아니다.

요청별 Process CPU Time·Migration의 검증된 공통 수집기가 없어 둘 다 NOT_AVAILABLE로 남긴다. lifetime BPF runtime/migration을 서버 요청 clock·P↔E 이동·phase별 체류시간으로 대체하지 않는다. token-ID 배열·TTFT/TPOT·P/E 체류시간도 NOT_AVAILABLE다. 입력·생성 토큰수, 실제 fixture, sampling, cache_n0, 완료/비절단과 문자열 hash의 요청 내·정책 간 동일성을 검증한다.

## 사전 순서와 기능 admission

기능은 C/D/H Audit 각1회와 Clean 각1회, 총6세션이다. Audit/Clean은 별도 반복 기능 검증이며 둘 다 동일 FULL Guard·statistics OFF·외부 observer OFF를 쓴다. H의 세대1–3, 각 ARM/DISARM ACK·등록 identity·Prefill2/2·Decode127/127, 최종6/6·381/381, STOP·오류0·gate/armed/call_depth0을 검증한다. X 시도 양수도 필요하다. decode/inactive X counter의0만으로 음성 활성화 증거라고 주장하지 않는다.

6세션의 공식 raw 재검증·출력 동일성·정책 라우팅·Cleanup이 모두 유효해야 performance에 진입한다. 기능 시간은 성능 표본이 아니다.

| 블록 | 성능 실행 순서 |
|---|---|
|1|C → D → H|
|2|D → H → C|
|3|H → C → D|
|4|H → D → C|
|5|D → C → H|
|6|C → H → D|

각 정책은 각 위치에2회씩 등장한다. 전체 정상 실행은24세션(기능6+성능18), 총72 HTTP 요청이며 **성능 표본은 새 measured18개만**이다. 매 방문에서 새 서버·새 root nonce와 독점 output을 사용하고 정상 종료·disabled 확인 뒤 전환한다. 블록 사이 시간·열·순서 효과까지 제거했다고 주장하지 않는다.

## 기존 예산과 구간

| 항목 | 고정 한도/예약 |
|---|---:|
| 전체 시도 |42, 정상24 이외 명목18 여유|
| 구간 실행 |12, 정상8구간 이외 명목4 여유|
| 구간 wall time |5400초|
| 누적 controller time |32400초|
| worker / 긴급 Cleanup 예약 |600 /390초|
| 방문당 예약 |990초|
| 기존 session / root timeout |420 /480초(+기존 kill grace20초)|

기능 Audit3개, Clean3개를 각각 한 구간으로, 성능은 완전한 한 블록3개를 한 구간으로 나눈다. 한 구간 예약2970초≤5400초다. 두 블록은5940초로 초과하므로 묶지 않는다. 단일 사용자 명령이 정상8구간을 자동 진행한다. 초기 관리자 준비·인증 시간도 계상한다. Root505초+후속 정리30초가600+390 예약을 넘지 않도록, root 시작 전에 남은 worker 시간이145초 미만이면 load를 거부한다.

24정상 방문의 예약 총23760초이며 누적 한도까지8640초가 남는다. 명목 실패 여유 전체가 시간 예산에도 항상 들어간다는 뜻은 아니다. 각 방문과 구간 시작 전 예약을 다시 검사한다. crash의 미결 구간은5400초를 보수적으로 차감한다. 한도를 자동 확장하지 않는다.

기록된 H 기능 실행은 모델 준비와3개 요청에 약1분 이상이었다. common readiness5초와 warmup 후 최소10초 냉각, identity/권한 검증을 더한 계획상 예상은 **약35–60분**이다. 실제55°C 안정화·시스템 부하·인증 대기 등에 따라 길어지거나180초 Guard에서 중단될 수 있다. 이 예상은 이전 표본을 새 성능 분석에 넣는 것이 아니다.

## 제한 관리자 자산과 단일 터미널

새 extension은 기존 H root engine/DSO/객체/Loader를 빌리고 D 객체·D Loader·고정 native broker·topology·최종 receipt만 설치한다. 모델·서버를 복사하지 않는다. root 목적지는 새 `cdh-<uuid>` namespace이며 기존 H·research 설치를 덮어쓰지 않는다.

broker는 생성 시 kernel/BTF·boot·UID·allowed/selected mask·별도 제어 CPU와 모든 실행 자산 hash에 고정한다. 허용 동작은 probe, 고정 C/D/H 실행, 해당 nonce의 stop, 읽기 전용 programs/links뿐이다. 숫자 PID/start ticks와32자리 nonce를 실제 C parser가 검증한다. Root Guard 입력은 root private run 디렉터리에서 생성한다. user-writable 객체·Python·shell·임의 경로/명령을 NOPASSWD에 넣지 않는다. PID/start/UID/affinity를 확인하고 stop은 root 기록과 같은 broker identity의 pidfd에만 보낸다.

생성 순서는 D 객체 → D Loader → 고정 broker → 정확한 sudoers → `FINAL_INPUTS.sha256`의 broker/policy 두 줄 → manifest다. broker 내부에 자신의 hash나 최종 policy hash를 넣지 않는다. 설치기는 source/artifact SHA를 확인해 새 root에 복사하고 실제 visudo 검사 후 해당 한 규칙만 마지막에 설치한다. 실패한 부분 설치는 보존하며 자동 덮어쓰지 않는다. 실제 설치·정책 authorization 성공은 현재 NOT_RUN이다.

처음 한 번의 설치는 foreground sudo가 정확한 설치 명령에 직접 비밀번호를 받는다. 별도 sudo-v 성공과 실제 설치 사이의 cache 간격을 만들지 않는다. 전체 실행기는 일반 사용자다. 이후 모든 고정 작업은 `sudo -k -n <고정 broker> ...`로 cache를 무시한다. 부모 터미널과 실제 controller처럼 새 세션을 만든 문맥 모두에서 허용 동작을 load 전에 확인한다. controller도 서버 실행 전에 같은 고정 probe를 확인한다. 권한이 없으면 요청 전에 차단하며 측정 중 비밀번호를 기다리지 않는다. sudoers timeout·백그라운드 keepalive·비밀번호 저장은 없다.

성공했던 실제 `Supervisor`의 owner 생존·실제 ready·pipe/tee·STOP·drain·최초/정리 오류 보존을 상속했다. Linux는 disabled 외에 root Guard identity/pidfd도 확인한다. 실제 root Guard/Loader 종료 시 다음 요청을 막는다. H는 등록 뒤 marker+entry+return probe가 준비되고 정확한 loading503→200을 통과해야 ARM한다. 정상 외503/500/POST 오류는 재시도하지 않는다. Ctrl+C/timeout에서 identity가 맞는 서버·Launcher만 정리하고 root는 고정 stop과 기존 timeout으로 종료한다. 단일 terminal 실행으로 돌아가며 A/B 타이밍 조정은 필요 없다.

## 팀원 준비와 실행

먼저 [H 설치/빌드 안내](NEW_A_PREFILL_GATE.ko.md)대로 CPU all-markers engine과 root H 설치, 정확한 GGUF를 준비한다. 새 checkout의 실제 kernel 검증은 별도로 남는다. 아래는 repo root에서 실행하는 준비 명령의 예이며 기존 경로가 있으면 새 이름을 선택한다.

```bash
bash new-a-workspace/scripts/integration_v2.sh cdh-test --output /absolute/new-tests.json
bash new-a-workspace/scripts/integration_v2.sh cdh-build \
  --installation /usr/local/libexec/llama-scheduler/h-EXACT-INSTALL-ID \
  --engine /absolute/existing-h-engine --model /absolute/model.gguf \
  --output /absolute/new-native-stage
bash new-a-workspace/scripts/integration_v2.sh cdh-prepare \
  --stage /absolute/new-native-stage --output /absolute/new-campaign
bash new-a-workspace/scripts/integration_v2.sh cdh-campaign \
  --protocol /absolute/new-campaign/protocol.json --check
```

`--check`는 실제 source/HEAD·kernel/BTF·boot·모델·topology·전원·공식 H root prepare/preflight·디스크를 검증하며 sudo/install/load/추론을 하지 않는다. `CDH_PREPARATION_PASS_NO_LOAD`는 현재 설치될 broker의 실제 권한이나 verifier 성공을 뜻하지 않는다. root 자산·고정 규칙·실제 C/D/H 기능은 사용자의 다음 명령에서 먼저 검증한다.

실제 실행을 승인한 사용자는 필요에 따라 Codex/브라우저/Discord를 직접 종료한 뒤 일반 터미널에서 다음 한 명령을 수행한다. 일반 앱 실행 자체는 차단 사유가 아니다. 준비한 현재 PC용 run.sh는 동일한 공식 진입점을 사용하며 모든 경로·변수를 안에서 설정하고 console exit/log를 보존한다.

```bash
bash new-a-workspace/scripts/integration_v2.sh cdh-campaign --protocol /absolute/new-campaign/protocol.json
```

정상 최종 표시는 `CDH_CAMPAIGN_AUDITED 6 functional sessions;18 performance visits;6 paired blocks`다. `CDH_SEGMENT_COMPLETE`는 명시적으로 선택한 일부 구간 완료이며 전체 캠페인 완료가 아니다. 내부 상속 supervisor의 legacy `H_ONE_TERMINAL_FUNCTIONAL_PASS` 문자열은 C/D의 정책명이 아니다. 실제 정책은 `comparison-visit-result.json`의 C/D/H와 worker·object proof로 판단한다.

## 저장·실패·재개

protocol/schedule/seal, ledger, checks, unique `attempts/<visit>/<nonce>/execution/`, 모든 raw response/ACK/identity/argv/worker/library/Guard/cleanup/exit code, 분석 JSON·Markdown·CSV를 별도 캠페인에 보존한다. copied research 모듈을 import하지 않는다. 각 attempt를 실제 protocol SHA·visit ID·경로에 결합한다. 완료 seal 뒤에는 원시 파일을 쓰지 않는다. 완료 방문은 파일 seal과 공식 의미 검증을 다시 통과해야 skip한다.

동일 boot/source/HEAD/build/model/power/allowed mask 및 Cleanup이 유지되고 실패한 방문이 없는 정상 경계는 다음으로 명시적으로 이어갈 수 있다.

```bash
bash new-a-workspace/scripts/integration_v2.sh cdh-campaign \
  --protocol /absolute/new-campaign/protocol.json --resume
```

자동 재실행은 없다. 오류/Guard/실패한 측정을 느린 값으로 합산하지 않는다. `--approve-failed VISIT-ID --resume`은 원시 기록·무실행·Cleanup·identity 검사를 통과한 **load 이전 인증/preflight/시간 예약 실패**에만 명시적으로 허용한다. 이미 loader/controller가 시작됐거나 Cleanup이 미확인인 실패는 RESUME_BLOCKED이며 이 플래그로 우회할 수 없다. 온도·실제 요청/정책 실패는 별도 증거 감사와 승인된 복구 계약이 필요하다. 코드/boot/환경 불일치는 새 캠페인을 요구하고 완료 데이터를 보존하며 표본을 합치지 않는다.

저장된 전체 결과만 다시 분석할 때는 관리자 권한 없이 `cdh-analyze --protocol ...`을 사용한다. 분석 출력은 매번 새 폴더다. 모델·원시 대량 자료·개인 root 설치/규칙·PID/boot ID·비밀정보는 Git에 올리지 않는다.

## 디스크와 남은 검증

모델·engine의 새 복사는0이다. 실제 새 설치 데이터는 준비 bundle에서 byte 단위로 계산하고 filesystem block 반올림 값도 따로 기록한다. metadata와 root run 자료는 별도 보수 예약이다. 빌드 전 필수 여유는 **624MiB**(512 reserve+64 raw+16 설치/run+32 build scratch), 빌드 후 실행 전은 **592MiB**다. 권장은1GiB이며 충족하지 않아도 필수 한도와 실제 예산을 통과하면 실행할 수 있다. 매 방문 전에512MiB reserve와64MiB 결과 예산을 다시 확인한다. 공간 부족 시 삭제·예산 확대를 하지 않고 중단한다.

현재 최종 staging은 D 프로그램10/PARTIAL8/공통8 callbacks 동일/open-only, native broker·Loader Werror build, visudo 구문 검사를 통과했다. 실제 C/D/H 세션의 health/HTTP/등록/H IPC/정리 연결은 커널 authority·probe delivery·LLM만 대역으로 검증했다. supervisor 정상/인증실패/Loader실패/timeout/실제 SIGINT와 최초·정리 오류, 논리 controller의24방문·8구간·명시적 재개·완료 skip·분석도 별도로 확인했다. 물리 BPF map/verifier/attach/actual sudo 성공으로 해석하지 않는다.

남는 항목은 새 fixed root 설치·두 문맥의 실제 NOPASSWD, D verifier·attach와 C/D/H 기능6세션, 본 성능18방문, 실제 Ctrl+C/timeout·권한 실패 복구다. 전역 FD 누수 부재는 NOT_VERIFIED다. owned API link close/exit/disabled와 global link inventory의 수집·scope 검증을 구분한다. H의 기존 단일 정상 기능 성공을 이 새 캠페인의 성공으로 전용하지 않는다.

## 사전 판정과 해석

1차 비교는 H−D의 제어 포함 완료시간이다. 새6쌍 전체, 평균·중앙값 음수, 최소5승, 대응 평균 Student t 양측95% 구간(df5) 상한<0, 모든 한 블록 제외 평균<0을 모두 요구한다. 나머지는 `INCONCLUSIVE_CRITERIA_NOT_MET`다. H−Linux/D−Linux와 HTTP·Prefill·Decode는 주요 보조 비교다. 시간은 음수, tok/s는 양수가 앞 정책 우세다.

정책별 블록 절대값·평균·중앙값, 대응 차이·승/무/패·95% 구간·6개 leave-one-out 평균, 위치별 값(n=2/위치), 실패/재개 이력을 출력한다. 다른 정책의 phase 값을 합성하거나 최고값만 고르지 않는다. 극값을 사후 제외하지 않고 과거 독립/통합 단일 결과를 합산하지 않는다. 여러 비교·지표를 검토하므로 보조 구간만으로 광범위한 확증 주장을 하지 않는다. Decode 비열등 한도는 미설정이며 구간에0이 들어간다고 동등성이나 유지 보장을 뜻하지 않는다. 결과의 범위는 이 호스트·이 고정 워크로드다.

## clean release 사전검사 기록

커밋 `eedbf51988896e67a23bb26c7da8855ca9360449`에서 사전등록 후 공식 `cdh-campaign --check`가 실제 자산을 읽어 `CDH_PREPARATION_PASS_NO_LOAD`로 완료됐다. 상세 기계 판독 범위는 [준비 검증 JSON](NEW_A_CDH_PREPARATION_VALIDATION.json)에 있다. 신규 root 설치·실제 NOPASSWD·D verifier·기능6/성능18은 수행하지 않았다. 문서만 갱신된 후속 commit에서는 HEAD를 새 protocol에 고정하고 같은 check를 다시 수행한다. 일반 앱은 비차단 관측 대상이며, 실제 idle/cooldown은 사용자 실행 시 검사한다.


## D 첫 방문 실패 수정과 새 계약

이전 release `886b6ca`의 사용자 실행은 C Audit 한 방문(워밍업2·측정1)만 정상 완료하고 D Audit의 `WAIT_READY`에서 중단됐다. D/H/성능 요청은 시작되지 않았다. D Loader가 실제 D 객체의10개 program ID·BTF ID·tag를 모두 출력한 직후, H에서 가져온 `object_identity.h:runtime_identity_loaded()`의 `count == 12` 계약 때문에 `-EUCLEAN`을 반환했다. `llama_scx: Structure needs cleaning`은 이 반환의 strerror다. Guard/verifier/인증/HTTP 오류나 사용자가 타이밍을 놓친 문제가 아니다. supervisor의 최초 오류는 `Loader exited before readiness: 1`, Loader/tee는1/0, product_failure는null, 후속 Cleanup 감사 오류는`Root broker/tee cleanup failed`였다. `Visit failed`는 그 뒤 캠페인이 전달한 오류다.

H 헤더·정책은 그대로 두고, SHA로 고정한 원본에서 D 전용 `d_object_identity.h`를 생성해 **정확히10개**를 요구한다. ID·BTF·ELF hash 검사를 유지하고 수 불일치에 expected/actual 진단을 출력한다. D의 이전/새 객체 전체10개 실행 섹션과 relocation, H 공통8 callbacks는 동일하다. ELF hash 차이는 빌드 debug 경로 차이다. H 상태/channel/probe를 D에 추가하지 않는다.

기존 비특권 검사는 생성 D lifecycle만 include해 `new_a_object_load()`와 identity helper를 생략했다. 이번에는 실제 생성 **전체 Loader와 실제 D ELF**를 사용해 libbpf open/hash/map 크기/프로그램 열거/사용자 공간 초기화를 실행한다. 커널 load·FD/probe 정보·root 권한만 대역이다. 같은 입력에서 수정 전12개 검사는10개 출력 후 exit1·준비 신호 없음으로 재현됐고, 수정 후 등록·health503 LOADING→200·워밍업2/측정1·정상 종료로 연결됐다. 실제 H C lifecycle·Python ACK client도 연결한다.

추가 연결 검사는 실제 캠페인과 ComparisonSupervisor, 공식 `cdh-session-run` CLI·서버 시작/HTTP/client를 연결해 기능6세션→성능 한 블록 C/D/H의9방문을 실행한다. root 설치/권한·커널·LLM·긴 호스트 샘플 대기는 명시적 대역이다. 해당 방문들의 실제 사용자 공간 모의 프로세스 종료·H ACK/STOP·출력/캐시·완료 seal 재검증·건너뛰기를 확인하고, 수정 전 D를 넣은 연결에서는 C 이후 D 실패가 다음 H 방문을 차단함을 확인한다. 별도의 논리24방문/8구간/분석 저장 시험, 오류/EOF/timeout/SIGINT/최초+Cleanup 오류 시험을 함께 유지한다. 모의 검증은 실제 verifier·attach·추론 성공이 아니다.

캠페인은 공통 legacy supervisor 성공 문자열만 검사하지 않고 `CDH_RAW_REVALIDATED` 결과의 실제 C/D/H policy도 요구한다. 실패 시 `campaign-failure-summary.json`과 콘솔에 visit·policy·최초 오류·product failure·Cleanup 오류·실제 exit code·Loader 오류 행·증거 경로를 함께 출력한다. 실패를 성공으로 바꾸거나 다음 방문을 시작하지 않는다.

이전 C 성공은 원래 계약으로 공식 재검증을 통과하며 그대로 보존한다. D는 이미 Loader가 시작된 실패이고 Cleanup report도null이므로 기존 `--approve-failed` 대상이 아니다. 소스·D Loader·고정 broker/설치 receipt가 바뀌므로 **RESUME_BLOCKED / NEW_CAMPAIGN_REQUIRED**다. 기존 ledger나 failure를 수정하지 않는다. 새 `cdh-prepare --supersedes /absolute/previous/protocol.json`은 기존 raw tree와 계약을 봉인하고 원래 워크로드/순서/환경/H·D 정책 소스의 동일성을 확인한다. 이전 C 기능 표본을 새 성공으로 이식하지 않으며 과거 성능 표본도 합산하지 않는다. 과거에 유효 성능 방문이 있으면 이 경로로 조용히 교체하지 못한다.

새 계약은 이전 소모2시도·1구간·189.046916초를42/12/32400초 한도에 차감한다. 새 정상24방문/8구간 완료 시 누적26시도/9구간이다. 새로 허용되는 명목 실패 여유는16시도/3구간이며 시간·Cleanup 조건이 더 엄격하게 제한할 수 있다. 자동 재시도는 없다.

D Loader hash가 바뀌고 고정 broker가 그 hash와 root 경로를 봉인하므로 새 소형 root namespace 설치가 필요하다. 기존 설치는 덮어쓰지 않고 모델/통합 서버/DSO/H BPF/H Loader는 재사용한다. 새 실제 설치·cache-independent sudo authorization·D attach·기능6/성능18은 **NOT_RUN**이다. 전역 link/FD 완전 부재는 비특권으로 입증하지 않았으며 NOT_VERIFIED다. `STRICT_ACCEPTANCE=FAILED`, `safety_verdict=FAIL`, `OVERHEAD_REVIEW_REQUIRED`도 유지한다.
