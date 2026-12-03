# NEW_A 다원리 정책 연구 준비 — H_SHARED_FIFO / H_RANDOM_TIER_START

> 설치 직후122행 실패의 생성/설치 계약 수정은 [설치 계약 보고서](NEW_A_BROKER_INSTALL_CONTRACT_REPAIR.ko.md)를 따른다. 이전 수명 주기 수정도 원인·검증 범위를 보존한다. 새 계약은52/이월1/향후51이며, 설치된 실제 broker의 읽기 전용 입장 검증을 통과한 뒤에만 설치 성공을 표시한다.

> 첫 실제 Linux 기능 방문의 broker 입장 충돌을 수정했다. 아래 최초51회 준비 기록은 당시 이력으로 보존하며, 현재 정식 교체는 [방문 수명 주기 수정 보고서](NEW_A_BROKER_VISIT_LIFECYCLE_REPAIR.ko.md)를 따른다. 기존 실패·quota1은 유지하고 별도52회 상한/initial1/미래51회 계약을 사용한다. F/R 정책이나 선별 기준은 변경하지 않았다. 실제 새 커널 실행은 NOT_RUN이다.

이번 산출물은 **개선이 확인된 정책이 아니라**, 두 독립 후보를 기능 관문·대응 탐색·선별 확대·독립 확인으로 평가하는 준비물이다. 실제 sudo, 설치, verifier, BPF attach, 추론, 성능 측정은 이 개발 작업에서 실행하지 않았다. 기존 공유 H를 교체하지 않는다.

## 출발점과 보존

- 원래 저장소: `/home/chan/projects/llama-scheduler`, `feature/intel-hybrid-auto`, `a7ec61c1e724bdb8199abbc0d91b613d4e8048a6`. 기존 runtime/scx/test/STATUS 수정과 미추적 연구 파일은 그대로 보존한다.
- 별도 연구 브랜치: `research/new-a-policy-directions`. 코드 출발점은 진단 감사 `d24f6f7153921c7a99b0ff30ffe42aceb64996df`; 정책 부모는 공유 H 작업본 `2a67a7faceaa04d160530d412e01c3d9d070b292`의 H다. 진단·연구 브랜치를 구분한다.
- 실제 H 최소 기능 성공 코드 `5e1c4e8ffc93b294d12bdd95a6d2e3e2b29ccf8b`와 이후 공통 health 503/정상 종료 수정이 적용된 공유 실행 경로를 재사용한다.
- 부모 H 소스 SHA256: `137df2edd674a60fe7fcc74bd5e40744abb69e7f2742dfee96896c36a7292696`. 생성기는 이 해시와 유일한 변경 지점을 검사한다.
- H/N worktree·Git 이력·정상/실패 원시 자료는 변경하지 않았다. 삭제된 미통합본과 benchmark-results는 입력 또는 실행 의존성이 아니다.

기존 기준 CDH 캠페인: `new-a-workspace/state/integration-v2/cdh-visit-repair-20261202/ready`. 공식 원시 검증기로 기능 6·성능 18방문을 다시 검증했고, 공식 분석기의 재계산 JSON은 저장 분석과 일치했다. 아래 과거 값은 연구 근거이며 새 비교 표본에 합산하지 않는다.

| 정책 | 제어 포함 완료 ms | HTTP ms | Prefill ms | Decode ms |
|---|---:|---:|---:|---:|
| Linux C | 17188.491376 | 17186.574545 | 11198.171167 | 5980.552500 |
| D | 17745.673988 | 17745.023121 | 11554.687833 | 6183.948167 |
| H | 17642.956638 | 17639.942231 | 11525.497000 | 6108.120167 |

H−D 완료 평균 −102.717350ms, 4승 2패, Student t 95% [−262.661268,+57.226568]ms로 우위 미확증이다. H−D Prefill은 평균 −29.190833ms이나 중앙값 +10.087ms·2승 4패다. H는 C보다 완료시간/Prefill 모두 6블록 느렸다. 호출자 ON/OFF 감사의 `HOLD_INFLUENCE_LARGE_OR_UNCERTAIN`도 유지한다. 호출자 한 TID의 계측 ON 대기 차이로 OFF 손실이나 전체 워커 병목을 확정하지 않는다.

## 서로 다른 방향의 검토

| 방향 | 가설·기존 후보와 차이 | 적용/변경 범위·필요 기능 | 위험·검증·실행 비용 | 근거와 선정 |
|---|---|---|---|---|
| Shared FIFO F | weighted-vtime 큐 순서/삽입 경로가 합류 순서에 영향. Q의 enqueue idle 재확인과 다름 | 모든 phase; shared 삽입 helper 한 곳. 기존 `scx_bpf_dsq_insert` 사용 | 가중 공정성 변경; shared FIFO 내부 새 무제한 우선순위 없음. 실제 함수/ELF/Guard 검증. 짧은 탐색만 우선 | 코드상 실현 가능, 실행 비용/queue 대기는 미측정. **독립 후보 구현**, 큰 이득 예상 근거 없음 |
| 탐색 시작점 R | PID%count의 고정 시작점이 반복 충돌·편중을 만들 가능성. L의 직전 CPU 우대와 다름 | H의 D fallback tier마다 `bpf_get_prandom_u32()%count`; 기존 P→E→SMT 유지 | random helper 비용·캐시 지역성 저하 가능. 실제 helper 입력과 모든 idle 확보 시도 순서 검증 | 정적 반복 시작점 확인; 실제 충돌 비용은 미확인. **독립 후보 구현**, 효과 미확인 |
| 5ms quantum S | 긴 실행 예산과 합류 지연 가설 | Local/Shared quantum과 차감 변경을 개발 빌드·모의 검증 | core의 기본20ms refill 시 5ms 기반 잔여 slice 회계 전제 불충족 가능 | **실행 전 차단·보존**. 정확한 kernel dispatch/refill 경로 검토 없이는 실행하지 않음 |
| 유효 Prefill 기본 helper | topology tier 선택과 helper 선택 대조. neutral 전체 적용과 다름 | 유효 gate에서만, helper의 원자적 idle 확보와 삽입 의미 검토 필요 | 이중 idle 확보 위험; 실제 커널 구현 확인 후 별도 검증 필요 | 현 커널에 symbol/BTF는 존재하나 설치 헤더에 정확한 구현 본문 없음. **보류**, Linux 전체 스케줄러와 같다고 주장하지 않음 |
| 탐색 분산/직전 CPU | 워커 선택 충돌·지역성 | select_cpu와 tier 내부 순서 | Q/L/X와 중복 가능; X 전체 적용 Decode 악화 이력 | 새 근거 없이 재포장하지 않고 **보류** |
| 공통 실행 비용 | callback helper/진단 접근 누적 | 정상 경로; N은 stopping CPU 조회 한 개 제거 | 관측 시점·Guard 검출을 바꾸면 동등 최적화가 아님 | N의 650→649 슬롯만 확인, 성능 미측정. **기존 N 보존·낮은 우선순위**, 장기 실행 안 함 |
| 큐 분할/stealing | 공유 경쟁과 워커 합류 | 여러 DSQ·dispatch·steal | affinity/기아/수명 복잡성 큼 | 실제 queue wait/경쟁 비용 없음. 작은 FIFO 대조 전 **미구현** |
| 스레드/OMP 설정 | 자원 비용과 속도 교환 | 별도 C에도 같은 탐색 필요 | 정책 효과와 혼합 위험 | 고정 4/8 정책 비교가 먼저. 이번 준비물에는 **미포함** |

이전 H 방문의 running/stopping은 약 93.5만~94.3만 회/방문이며, 이 집계는 워밍업·요청·전체 등록 TGID 구간이다. 측정 요청 Prefill의 호출 빈도가 아니다. snapshot에는 TID 15개가 있으나 전부 계산 워커 또는 runnable이라고 볼 수 없다. H block1의 선택 tier 카운터는 P 900363/E 33309/fallback 638이다. 성공 tier 선택은 Local DSQ 삽입을 뜻하지만, enqueue 횟수·Shared DSQ 체류·callback당 시간은 없으므로 Shared 큐 비용이나 손실 ms를 계산하지 않는다. FIFO는 이 불확실성을 가진 작은 정책 대조이며 병목을 확인한 최적화가 아니다.

우선순위는 CPU tier 공정성/queue 계약을 유지하는 R, 이어 공정성 변화가 있는 F다. 두 후보 모두 성능 근거는 미확정이므로 기능 이후 짧은 탐색만 우선한다. S는 실행 전 탈락, N 및 helper/stealing/설정 방향은 보류다.

## 정확한 후보 의미

### F = H_SHARED_FIFO

`llama_enqueue()`의 shared 삽입을 `scx_bpf_dsq_insert_vtime`에서 `scx_bpf_dsq_insert`로 교체한다. 이 객체의 Shared DSQ에는 FIFO 삽입만 사용한다. Local DSQ의 idle 경로, select_cpu, running/stopping의 vtime 회계, slice, H gate/identity/ACK/probe/Guard는 그대로다. 컴파일러가 사용되지 않는 enqueue vtime-clamp 계산을 제거한다. 따라서 큐 정책과 그에 필요한 삽입 경로 전체의 대조이며 단순 동등 최적화가 아니다.

공정성은 기존 weight 비례 정렬과 다르다. 새 우선순위·무제한 우대는 없지만 전체 시스템 기아 방지를 증명하지 않았다. Shared FIFO 안의 대기 순서와 유한 workload만 가정하며 Local 우회는 부모에도 있던 동작이다. 실제 서버 TID의 nice=0을 요청 시계 밖에서 기록·검사한다. cgroup/환경 차이도 기록하며 전역 cgroup을 변경하지 않는다.

### R = H_RANDOM_TIER_START

`pick_idle_from_list()`에서 `start = (u32)p->pid % count`만 `start = bpf_get_prandom_u32() % count`로 변경한다. count=0 또는 과대 count는 원래처럼 helper 호출 전에 거부한다. 각 비어 있지 않은 tier 탐색 때 작은 scalar 하나를 새로 읽고, 원래의 순환 탐색·allowed/online 검사·원자적 idle 확보와 실패 처리를 그대로 수행한다. CPU mask/idle/task 상태를 캐싱하지 않는다. P→E→SMT tier 순서와 H의 유효 Prefill 직전 E-core 시도는 유지한다. 나머지 DSQ·weighted-vtime·20ms slice·Guard·요청 제어도 같다.

이는 CPU 선택 순서가 달라지는 정책 변경이다. 이전 X처럼 E 등급을 요청 전체에서 우선하지 않고, L처럼 직전 CPU를 tier 안에서 먼저 선택하지도 않는다. kernel PRNG의 실제 값을 고정하거나 전역 seed를 바꾸지 않는다. 모의 검증에서는 임의 helper 반환을 주어 가능한 시작점·전부 idle 실패·빈 등급·CPU 확보 시도 순서와 fallback을 실제 부모 루프와 비교한다. random helper가 추가되는 비용과 locality 악화 위험도 있다. PID 기반 반복이 실제 성능 손실이었다는 직접 증거는 없다.

### S = H_QUANTUM_5MS — 실행 대상에서 제외

개발 중 20→5ms 발급과 `(5ms−remaining)` 차감의 native 검사는 통과했으나, 현재 커널 `include/linux/sched/ext.h`는 BPF가 refill을 놓치면 `SCX_SLICE_DFL=20ms`로 slice를 보충한다고 명시한다. 기존 dispatch가 `prev` slice를 명시적으로 refill하지 않는 경로에서 5ms만 발급된다고 가정할 수 없고, 20ms 잔여값을 5ms에서 빼면 unsigned vtime 회계가 잘못될 수 있다. 실제 dispatch/core 계약이 검증되지 않았으므로 **BLOCKED_KERNEL_REFILL_CONTRACT**로 보존했다. 오류를 clamp하거나 무시하여 통과시키지 않았고, 작은 상수 변경으로 재포장하지 않았다.

`generate_archived_slice()`와 기존 개발 산출물로 최초 구현을 보존하되, 활성 생성기·새 manifest·broker·sudo rule·실행 스케줄은 S를 거부한다. 실제 S 성능이 나쁘다고 판정한 것이 아니라 구현 전제가 미검증되어 탈락한 것이다. 다음 원리는 CPU 탐색 분산 R이며 S와 혼합하지 않는다.

활성 F/R 두 후보는 H의 모든 phase에서 적용되며 Decode에도 영향을 줄 수 있다. 정책별 변경을 혼합하거나 H를 N으로 바꾸지 않는다.

## 생성 코드와 실제 검증

현재 커널 `7.0.0-44-generic`의 BTF로 clang BPF·전체 C Loader·고정 native broker를 빌드한다. libbpf **open-only**는 load/verifier가 아니다. H/F/R 모두 H 제어 ABI와 12개 프로그램·PARTIAL flags=8을 유지한다. D의 10개 검사기를 후보에 재사용하지 않는다.

| BPF section 슬롯(8바이트 단위) | H | F | R |
|---|---:|---:|---:|
| select_cpu | 377 | 377 | 379 |
| enqueue | 17 | 6 | 17 |
| running | 1305 | 1305 | 1305 |
| stopping | 650 | 650 | 650 |

F는 enqueue만, R은 select_cpu만 실행 section과 relocation이 달라진다. H state의 크기·필드 offset 및 고정 헤더, 나머지 실행 section/relocation을 비교한다. BTF 내부 type ID 번호는 ABI가 아니므로 번호 자체를 동일성으로 사용하지 않는다. JIT 실행시간·동적 helper 비용·Prefill 손실 비중은 이 슬롯 표로 추정하지 않는다.

실제 정책 함수의 native harness는 CPU 반환·mask·idle claim·fallback·get/put 부작용을 비교하고, 실제 enqueue/running/stopping/dispatch/enable 본문에서 유지한20ms quantum·weight·sleeper credit을 검사한다. 빈 등급·mask 제한·online 차이·claim 실패·유효/비활성/오염 gate도 포함한다. 실제 커널의 모든 동시성 증명은 아니다.

실제 **전체 H Loader C**의 ELF hash→map 초기화→PID identity 등록→probe 준비→실제 Python Client ARM/DISARM/STOP을, C/H/F/R startup/health 503 LOADING→200/HTTP/종료에 연결한 비특권 검증을 수행한다. 커널 map/load/attach·권한·실제 LLM만 명시적 대역이다. 전체 Loader의 실제 FD 개수 전후도 비교한다. 모의 HTTP 결과는 실제 측정 표본으로 인정하지 않는다.

기존 CDH 회귀는 실제 Supervisor/CLI/프로세스/EOF/Ctrl+C·시간 초과·Cleanup 경쟁을 포함한다. 새 campaign의 선별·관문·51회 상한·완료 건너뛰기·실패 중단은 별도 control-flow 검증으로 대조한다. 이 두 층을 실제 커널 end-to-end 성공으로 표현하지 않는다. 실제 root admission·설치·verifier·attach·추론은 **NOT_RUN**이다.

## 단계별 사전 계획과 탈락

| 단계 | 구성 | 방문/입장 | 실행 위치 |
|---|---|---:|---|
| 기능 | C/H/F/R 각각 Audit·Clean | 8 | 각 기능 세션 출력·cache·제어·Guard·Cleanup 통과 필수 |
| 탐색 | C/H/F/R, 4블록 | 16 | CHFR / HFRC / FRCH / RCHF: 각 위치 1회 |
| 확대 | 선정 W와 C/H, 3블록 | 9 | CHW / HWC / WCH: 각 위치 1회 |
| 독립 확인 | 동일 W와 C/H, 새 6블록 | 18 | WHC / HCW / CWH / CHW / HWC / WCH: 각 위치 2회 |

기능 실패·지원 불가·Guard/정확성/Cleanup 실패 시 다음 방문을 중단한다. 기능 성공만으로 성능 우위는 아니다. 탐색은 완전한 4쌍을 모두 사용한다. 후보−H 제어 포함 완료시간의 평균·중앙값<0, 최소 3승, 모든 한 블록 제외 평균<0, Decode 평균 증가≤2%를 통과한 후보만 확대한다. **2%는 탐색 탈락용 사전 screen이며 Decode 비열등성/동등성 한도가 아니다.** 둘 다 통과하면 완료시간 대응 평균이 더 작은 한 후보, 정확히 동률이면 기존 weighted-vtime 공정성을 보존하는 R을 선택한다. 둘 다 미통과면 H 유지로 종료한다. Prefill만 좋아지고 완료시간이 나빠지면 통과하지 못한다.

확대는 새 3쌍의 평균·중앙값<0, 최소 2승, 같은 Decode screen을 적용한다. 탈락하면 다른 후보로 갈아타거나 방문 수를 추가하지 않고 종료한다. 독립 확인은 확대·탐색과 표본을 합치지 않는다. 1차 W−H는 완전한 6쌍, 평균·중앙값<0, 최소 5승, 대응 평균 Student t 양측95% 구간 상한<0, 모든 한 블록 제외 평균<0를 요구한다. W−C는 같은 방식의 핵심 보조 비교다. H 대비만 좋아진 경우 Linux 격차가 해결됐다고 하지 않는다. 여러 지표/비교의 탐색이라는 제한과 Decode 동등성 미입증을 유지한다. 어떤 결과도 공유 H 자동 교체나 merge를 일으키지 않는다.

모든 단계에서 평균·중앙값·표준편차·블록 차이·시간은 작을수록/처리량은 클수록 승리·구간·모든 한 블록 제외·실행 위치별 결과를 저장한다. 실패/Guard 종료를 느린 측정값으로 넣지 않고, 극값도 제거하지 않는다. 최고값을 골라 다른 정책의 Prefill/Decode와 합성하지 않는다.

## 동일 조건과 측정 경계

동일 설치 H 엔진·동적 라이브러리·GGUF·920/128·4/8·HTTP8·parallel1·토폴로지로 검증된 P4+E4·워밍업2/측정1·cache0·출력 일치·외부 collector OFF·BPF Runtime Statistics OFF를 유지한다. 서버/모델은 복제하지 않는다.

현 호스트의 관측 baseline은 AC=1, governor=powersave, Turbo OFF(no_turbo=1), EPP/performance profile=performance, P max1.7GHz/E max1.2GHz다. 이를 변경하지 않는다. 70°C Guard, 워밍업 후 ≤55°C/온도 drift≤2°C/CPU busy≤5%·세 번의 5초 간격 표본 등 기존 냉각 검사를 유지한다. CPU ID는 배포 코드에 하드코딩하지 않으며 manifest의 검증된 cpus/allowed를 사용한다. 현재 P4+E4는 0,2,4,6,8,9,10,11이다.

주 시계는 실제 H 계열 ARM 직전(또는 C HTTP operation 직전)부터 응답 검증·기록 및 DISARM 직후까지다. HTTP는 POST 시작부터 전체 JSON 응답 수신까지이고 응답 검증/기록보다 앞에서 끝난다. H 제어/probe 비용을 포함하되 C에 가짜 ARM을 추가하지 않는다. 서버 시작·모델 로드·냉각·후속 snapshot·STOP은 주 시간에서 제외한다. Prefill/Decode는 서버 응답의 timings다. 전체 생성 처리율도 방문별 `128000/http_ms`와 `128000/request_with_policy_control_ms`로 따로 산출한다. 이는 각각 기록된 전체 HTTP/제어 포함 시간으로 계산한 단일 요청 생성 처리율이며, 서버 Decode tok/s 또는 동시 처리량과 다르다. 방문별 비율의 평균과 평균 시간의 역수는 혼용하지 않는다. 고정 128토큰의 요청 시간 단축은 이 workload 처리율과 관련되지만 동시 요청 성능으로 확대하지 않는다.

공통의 검증된 Linux/H Process CPU Time·Migration 측정 경로는 없으므로 이번 지표는 **NOT_AVAILABLE**이다. H FULL 내부 runtime/migration을 Linux의 Process CPU Time 또는 P↔E 체류로 바꾸어 비교하지 않는다. CPU 자원 절감 판정도 하지 않는다. 새 대규모 수집기는 추가하지 않았다.

## 설치·권한·quota·디스크·시간

- 기존 H 엔진/BPF/Loader와 CDH의 검증된 root 자산을 차용한다. 후보 객체/Loader 두 개와 native broker만 새 root namespace `npr-<id>`에 설치한다. H의 실제 객체 hash는 그대로다. 후보의 native 제어 family 문자열은 H이며 **variant ID+별도 객체 SHA256**으로 H/F/R을 구분·검사한다. 후보가 기준 H 객체로 오인되지 않도록 별도 identity/ready 증거를 저장한다.
- root 설치기는 stdlib·held-byte manifest/payload hash·실제 root 소유 차용 receipt/파일/alias·권한·kernel/boot/BTF·visudo hash를 독립 검증한다. 사용자 Git을 조회하지 않는다. 검증한 byte를 그대로 exclusive copy하고 rule은 마지막에 활성화한다. 부분 설치를 덮어쓰거나 성공으로 취급하지 않는다.
- 첫 설치만 전경 `sudo env -i ... python3 -I`가 비밀번호를 직접 받는다. 이후 호출은 root 소유 고정 broker의 `sudo -k -n`이다. 임의 실행기·객체·경로·추가 인자를 허용하는 NOPASSWD는 없다. 전체 실행기를 root로 실행하지 않는다. 상속된 Supervisor가 표시하는 sudo-v 안내는 공통 banner이며, 실제 방문 인증 argv는 전경 비밀번호 요청이 아닌 고정 broker의 `sudo -k -n status`이다.
- 새 quota는 **최대 51회**로 명시적 봉인(8+16+9+18)한다. 이전 42회 및 7회 grant를 초기화/확대하지 않는다. status의 실제 used/remaining과 ledger를 매 방문 전 비교하고 현재 단계 전체의 입장 여유를 요구한다. 인증 probe가 성공했다는 사실만으로 입장 가능성을 인정하지 않는다. 실패 재실행용 추가 입장은 없다.
- 구간 5400초, worker 600초+긴급 정리390초, session420초, root Loader480초/parent505초, 방문 예약990초와 누적32400초를 유지한다. 최대 예정 구간은 기능2+탐색4+확대3+확인6=15개, 정상 경계 재개 호출 여유를 포함한 구간 원장 상한은20이다. 설치/전경 인증 대기도 누적 시간에 계상한다. 완전한 블록의 나머지 예약을 확보하지 못하면 시작하지 않는다. 남은 전체 연구가 최악 시간에도 완료된다는 보장은 아니다.
- 기존 24방문의 원장 시간4157.794533초에서 평균173.241439초/방문을 얻었다. 같은 냉각 조건이면 초기24방문 약69.3분, 모든51방문 약147.3분(약2시간27분)이다. 설치·추가 냉각·호스트 변화로 늘 수 있고 9시간 상한을 넘기지 않는다. 이는 예측이며 성능 표본이 아니다.
- 설치 allowance16MiB + 사용자 raw 결과 allowance128MiB + root 진단 allowance102MiB(51×2MiB) + 보존 reserve512MiB = 실행 전 **794820608 bytes(758MiB)**, 빌드 scratch32MiB 포함 **828375040 bytes(790MiB)**를 요구한다. 권장 실제 여유2GiB. root broker는 성공 내보내기를 파일당2MiB 이하로 제한한다. 실패 시 그 검사 전에 생성된 부분 dump 및 일시 로그의 추가량은 reserve에서 감당하며 다음 방문을 실행하지 않는다. 사용자128MiB는 방문 전 검사하는 allowance이고 절대적인 파일시스템 hard quota는 아니다. allowance는 실제 filesystem metadata/일시 로그 증가의 정확한 예측이 아니다. 기존 모델·사용자 파일·증거는 삭제하지 않는다. 실제 payload/블록 반올림량·현재 여유/부족량은 준비 경로 `checks/*/disk.json`에 저장한다.

## 단일 터미널 사용과 중단

팀원은 이 브랜치의 문서화된 `new-a-workspace/scripts/new-a-policy-research.sh --protocol /absolute/prepared/protocol.json` 한 명령을 사용한다. 준비한 현 PC 전용 경로·정확한 커밋·해시·명령은 옆의 `NEW_A_POLICY_DIRECTIONS_VALIDATION.json` 및 최종 전달에 기록한다. 일반 앱(Codex/브라우저/Discord)은 안내·PID/comm 관측만 하며 차단하거나 자동 종료하지 않는다. 민감한 명령줄 인자를 저장하지 않는다. 중복 캠페인/서버/Loader/소켓, sched_ext/권한/identity/전원/온도/시간 검사는 유지한다.

실행기는 실제 Loader 준비 신호·객체/프로그램 identity·정책 상태 확인 후 자동 서버/요청을 시작한다. 고정 sleep으로 준비를 추정하지 않는다. owner PID는 Supervisor 수명 동안 유지한다. 실패 시 정책/방문/최초 오류/제품 오류/후속 Cleanup 오류/실제 종료코드/증거 경로를 출력하고 다음 방문은 시작하지 않는다. 기존 시도/로그를 덮어쓰지 않으며 요청 자동 재시도가 없다. Ctrl+C·시간 초과도 기존 owned STOP/서버·Loader 정리 경로를 사용한다.

정상 완전 구간 경계에서는 `--resume`을 명시해야 하며 완료 방문의 전체 seal과 공식 원시 검증·동일 커밋/자산/출력/환경이 통과한 경우에만 건너뛴다. 실패/미완료 시도가 하나라도 있거나 비정상 active 원장이 남으면 **RESUME_BLOCKED**다. 실패 원시 기록을 지워 재개하지 않는다. 별도 Cleanup/identity 감사와 새 승인 계약 없이는 실패 방문을 재실행하지 않는다. `--segment`도 고정 계획의 완전 블록/기능 구간에만 사용한다.

정상 종료 표시는 `RESEARCH_ALL_STAGES_AUDITED`, 또는 사전 탈락에 따른 `NO_CANDIDATE_PASSED_EXPLORATION_KEEP_H` / `CANDIDATE_FAILED_EXPANSION_KEEP_H`다. 탈락도 정상 연구 결과이며 우위 PASS를 뜻하지 않는다. 분석 JSON/CSV/한국어 요약, 원장 결정 이유와 사용 표본, 실행 위치와 원시 결과를 같은 새 캠페인에 저장한다. 최종 sched_ext disabled와 owned 프로세스/link 정리는 검사하지만 전체 시스템 FD 부재는 **NOT_VERIFIED**다.

## 유지하는 판정

```
STRICT_ACCEPTANCE=FAILED
safety_verdict=FAIL
OVERHEAD_REVIEW_REQUIRED
ACTUAL_VERIFIER=NOT_RUN
ACTUAL_ATTACH=NOT_RUN
ACTUAL_INFERENCE=NOT_RUN
ACTUAL_PERFORMANCE=NOT_RUN
```

계측 HOLD나 과거 안전성 판정을 이번 모의 검사로 PASS로 바꾸지 않는다. 후보 이득이 확인되지 않으면 H를 유지하고, 관측 평균 1위와 독립 확인 우위를 구분한다.

## 빌드·재검증 명령

검증된 기존 H/CDH 설치와 같은 커널·BTF·통합 엔진이 전제다. 새 PC에 설치된 것처럼 가정하지 않는다. 새 PC는 먼저 `NEW_A_PREFILL_GATE` 및 CDH 문서의 기준 설치/기능 관문을 확인해야 한다. 이 연구는 현 4/8 P4+E4 자원 계약에 한정되며, 다른 topology의 자동 thread 수가 달라지면 새 자원 계약 없이 강제로 실행하지 않는다.

아래 변수는 **같은 일반 사용자 터미널**에서 설정한다. `H_ROOT`, `CDH_ROOT`, `ENGINE`, `MODEL`에는 자신의 검증된 자산 경로를 넣는다. `NEW_DIR`은 기존 증거가 없는 새 경로다.

```bash
cd /path/to/research/worktree
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/new-a-workspace/tools/integration_v2:$PWD/new-a-workspace/tools"
python3 -B -m policy_research.cli build --installation "$H_ROOT" --extension "$CDH_ROOT" --engine "$ENGINE" --model "$MODEL" --output "$NEW_DIR/assets"
python3 -B -m policy_research.tests --stage "$NEW_DIR/assets" --output "$NEW_DIR/nonprivileged-validation"
python3 -B -m policy_research.cli prepare --stage "$NEW_DIR/assets" --output "$NEW_DIR/campaign"
bash new-a-workspace/scripts/new-a-policy-research.sh --protocol "$NEW_DIR/campaign/protocol.json" --check
```

정식 실행은 마지막 `--check`를 제거한 한 명령이다. 이 개발 작업에서는 실행하지 않는다. 정상 구간 경계 재개는 같은 명령에 `--resume`을 명시한다. 실패 방문에는 적용되지 않는다. 준비 당시 commit과 실행 commit이 달라지면 검사가 차단한다. 문서만 바뀌어도 새 protocol을 만들어야 하며, native/source hash가 같은 stage는 검증 후 재사용할 수 있다.

비특권 검증에서 새 후보별 전체 Loader/CLI 연결 18개 사례, 실제 selector 차등 96000개 입력, enqueue/quantum 회계 48000개 입력을 확인했다. 부모 H 전체 회귀 116개(기존 selector48000 포함), CDH 회귀25개와 portable/CI offline 검사를 통과했다. 테스트 개수는 커널·성능 성공을 뜻하지 않는다. 설치 권한과 실제51회 admission은 사용자 실행 때 검사하며 지금은 NOT_RUN이다.

구현 커밋 `8089f8ec8b2593a90cb376a94f0ec8d3ee6d595f`에서 새 F/R 실행 자산을 빌드했고 전체 비특권18회귀를 다시 통과했다. 이 커밋의 공식 `--check`는 `H_PREFLIGHT_PASS_NO_LOAD`와 `RESEARCH_NONPRIVILEGED_PREFLIGHT_PASS`, `cli=0 tee=0`으로 끝났다. 일반 Codex/Firefox가 관측됐지만 차단하지 않았다. 실제 설치·캐시 없는 admission·verifier·attach·추론은 실행하지 않았다. 문서 후속 커밋으로 재봉인한 최종 protocol도 같은 코드/자산을 사용하며 최종 전달의 단일 명령으로 찾을 수 있다.
