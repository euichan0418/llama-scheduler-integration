# 첫 계산 호출 한정 Prefill 고정 해시 분산 연구

현재 성능 개선을 확인한 보고서가 아니다. 기존 혼합본과 부모 고정 해시 분산을 보존하고, 독립 후보 하나의 비교 실행을 준비했다. 실제 sudo/관리자 설치/verifier/BPF attach/추론/성능은 NOT_RUN이다. 기존 STRICT_ACCEPTANCE=FAILED / safety_verdict=FAIL / OVERHEAD_REVIEW_REQUIRED를 유지한다.

## 출발점과 부모 증거

기존 worktree의 `research/new-a-prefill-selection` HEAD는 `7a8d4f113b6538d6a6c7c86e0bddf810d017293c`, clean이었다. 원래 루트 `feature/intel-hybrid-auto`의 사용자 변경, 공유 H/N 및 이 worktree/브랜치를 유지한다. 원시 결과의 소스 경로를 유지하기 위해 독립 `research/new-a-first-prefill-hash` worktree 하나만 생성했다. 모델/서버/동적 라이브러리는 재사용하며 복사하지 않는다.

부모 캠페인은 `prefill-selection-20261204/installer-entry-repair-20261204/ready`다. protocol/manifest/source/설치 receipt/실제 객체를 따라 기능8·탐색16·확대9·독립 확인18, **51/51 raw**를 공식 검증기로 재검증했다. 세 단계 재계산은 저장 JSON과 정확히 같았으며 원시 tree/hash를 별도 저장했다. 과거 표본을 새 분석에 합산하지 않는다.

이 캠페인 slot R은 **Prefill 고정 해시 분산 (기존 T)**다. 이전 전체 단계 PRNG R과 다르다. 부모 T source SHA는 `75c15da0372d8fbac943da36f9a239b1db558e4de4749d7622e70bf1a4b6aadf`, 실제 설치된 T 객체 SHA는 `e9ea2ab8e3116f741a4ba926fec689fa166a706af08cec701587a71a4c695763`다. H source SHA는 `137df2edd674a60fe7fcc74bd5e40744abb69e7f2742dfee96896c36a7292696`다.

| 부모 독립 확인6블록 | 제어 포함 완료 ms | Prefill ms | Decode ms |
|---|---:|---:|---:|
| Linux 기본 스케줄러 | 17190.617192 | 11188.948500 | 5992.977000 |
| E코어 우선 혼합본 (기존 H) | 17778.871879 | 11588.577167 | 6181.130667 |
| Prefill 고정 해시 분산 (기존 T) | 17785.891388 | 11520.827167 | 6256.118000 |

부모 T−기존 H: Prefill 평균−67.750ms·6승0패·Student t95 [−126.331251,−9.168749]ms, Decode+74.987333ms·1승5패·[−15.236360,+165.211027]ms, 완료+7.019509ms·3승3패·[−60.611418,+74.650435]ms다. 전체 완료 우위 기준은 미충족이다. Decode 손실 원인은 미확정이며 배치/캐시 잔여 효과를 확정하지 않는다. Linux보다 빠르다는 근거도 아니다.

## 방향1 — Decode에 남은 해시 비용 이동: 추가 후보 없음

실제 부모 source는 유효 gate/process identity와 X 직전 idle E 선택을 확인한 뒤 `if (gate && cpu < 0)` 안에서만 task start_boottime/PID/generation mix를 계산한다. Decode/비활성은 task lifetime 해시용 read/helper와 mix를 수행하지 않는다. 동일 gate 판정은 H의 기존 검사이며 task identity·세대 확인을 제거할 수 없다.

실제 부모 ELF의 selector를 소스 주석/분기/helper에 대조했다. gate==0/invalid는 LBB1_34로 가고, X 실패의 LBB1_28에 있는 instruction151의 추가 probe-read와 이후 mix는 우회한다. 실제 selector 함수의 비특권 logical CO-RE read 순서/idle 시도/fallback/DSQ 효과도 Decode에서 H와 대조했다. 이는 실제 BPF helper 호출 시간 계측이 아니다.

부모 T에는 H보다 추가 분기·register/spill·인라인 배치 및 tier 선택의 조건식이 남는다. 하지만 정적 명령 개수로75ms를 설명할 수 없고, 동일 CPU 반환이 같은 실행 비용을 뜻하지 않는다. 이미 제한된 해시를 다시 제한하는 코드 재배치를 동등 최적화 후보로 포장하지 않는다. **방향1=NO_CANDIDATE**다.

## 독립 정책 후보 — 첫 계산 호출 한정 고정 해시 분산

실제 식별자는 `H_FIRST_PREFILL_FIXED_HASH`, 표시 이름은 **첫 호출 한정 Prefill 고정 해시 분산**이다. baseline은 Linux, E코어 우선 혼합본, Prefill 고정 해시 분산이며 이 후보 하나만 추가한다. 내부 고정 broker slot F는 새 후보, R은 부모 T다. 기존 PRNG 후보는 이번 실행군에 없다. manifest/protocol/configuration/identity/console/CSV가 새 study `first-prefill-hash-v1`과 전체 이름을 기록한다.

| 요청 안의 상태 | 새 후보 동작 |
|---|---|
| 첫 유효 Prefill 계산 호출 | H의 X 직전 idle E 선택 먼저; 실패하면 부모 T와 같은 hash 순환 탐색 |
| 두 번째 이후 유효 Prefill 호출 | 기존 H의 X 선택과 PID 시작점 P→E→SMT 탐색 |
| Decode/비활성 | 기존 H 규칙 |
| 잘못된 phase/identity/호출 순서 등 | 기존 오류 검출·poison 및 안전 fallback, 정상 표본 불인정 |

1회 호출이면 그1회,2회이면 첫1회, 여러 회이면 첫1회만 적용한다. wall clock이나 항상2회라는 가정을 쓰지 않는다. 저장된 H-family 측정36방문에서는 Prefill 호출2회가 관측됐지만 호출별 토큰 수는 NOT_AVAILABLE다. 토큰 비율이나 기존67.750ms 이득의 보존율을 예측하지 않는다.

### 최소 상태와 동시성

기존 `request_prefill_enters`가 이미 요청마다 ARM에서0으로 초기화되고 동일 state lock 안에서 증가한다. selector가 이를 gate와 따로 읽으면 return/다음 enter 사이 ABA를 구분하지 못한다. 그래서 새로운 map/구조체 필드를 추가하지 않고, 기존 gate의 미사용 **bit62**에 첫 호출 표식을 같은 atomic CAS로 함께 게시한다.

실제 pinned `h_enter()` 본문에서 publication만 파생한 `h_first_prefill_enter()`를 새 정책 source에 inline한다. 기존 H state header와 공유 정책 코드는 변경하지 않는다. `H_MAX_GENERATION=(1<<61)-1`의 generation<<1은 bit61까지, poison은 bit63이므로 compile-time assert로 겹침을 거부한다. struct400bytes/field offset·wire H1은 동일하지만 **정책 내부 active-gate encoding은 first-call-bit62-v1**로 확장된다. 이 의미를 ABI 동일성과 혼동하지 않는다.

- validation과 첫 호출 판정은 기존 lock·같은 gate CAS 시점에 수행한다. selector는 단일 gate snapshot의 tag만 사용하고 mutable 호출 카운터를 따로 조회하지 않는다.
- 해시 입력에서 tag를 제거하여 첫 호출의 task/PID/generation seed와 CPU 시도 순서는 부모 T와 같다.
- 후속 Prefill에서는 tag만 없고 H gate는 계속 유효하므로 X 선택을 유지한다. 단순 D 복귀가 아니다.
- return은 성공/오류 모두 기존 h_disable로 tag를 포함해 닫는다. ARM/세대/취소/STOP·identity 오류·first-error 보존은 기존 계약을 따른다. 요청 카운터 overflow는 새 후보에서 H_PROTOCOL로 fail-closed하며 wrap을 첫 호출로 오인하지 않는다.
- 기존 Loader/Client는 active gate에서 generation을 역산하지 않으며 별도 generation 필드를 검증한다. poison/closed 검사와 ARM/DISARM/STOP의 gate0 계약을 대조했다. active gate를 다루는 소비자는64bit integer와 이 encoding을 알아야 한다.

이미 snapshot을 읽은 CPU 선택, queued/running 태스크는 return 시 강제로 취소하지 않는다. 이것은 기존 H의 in-flight 의미와 같다. active publication 구간의 정확한 닫힘을 모든 선택 결과/실제 CPU 배치의 즉시 원복으로 표현하지 않는다. Prefill 배치·캐시·DSQ 잔여 효과가 Decode에 남을 수 있지만 현재 원인으로 입증되지 않았다.

TGID 소속 보조 태스크도 범위에 들어올 수 있다. 계산 워커만 식별한 정책이 아니며 thread name/OpenMP index를 사용하지 않는다. CPU OpenMP·parallel1·제어된 순차 단일 요청과 검증된 Frozen 호출 경계만 지원한다. 동시 요청/MIXED/GPU/임의 클라이언트로 확장하지 않는다.

## 빌드·함수·연결 검증

부모 T를 같은 소스로 새 namespace에 빌드하고 실제 과거 T 객체와 **모든 실행 함수 byte·상대 ELF relocation·의미상 CO-RE root/access relocation**을 대조한다. debug 경로 때문에 ELF 전체 SHA는 달라질 수 있어 정확한 새 SHA를 manifest에 별도 기록한다. 공통 BTF/kernel/type layout은 그대로 검증한다.

새 후보의 허용 차이는 `llama_select_cpu`와 `h_decode_enter` 두 함수뿐이다. marker/return·다른 callback·DSQ·slice20ms·weighted-vtime·Guard는 동일해야 한다. h_state400bytes/offset·mmap flag·12프로그램·PARTIAL8 및 실제 open-only를 검사한다. 새 함수나 새 map을 별도 프로그램으로 붙이지 않는다.

| 함수/정책 | 8byte 슬롯 | 조건분기 | kernel-read 정적 지점 |
|---|---:|---:|---:|
| selector / 기존 H | 377 | 55 | 3 |
| selector / 부모 T | 480 | 66 | 4 |
| selector / 첫 호출 한정 | 510 | 64 | 4 |
| decode-entry / 기존 H·부모 T | 285 | 41 | 3 |
| decode-entry / 첫 호출 한정 | 306 | 45 | 3 |

selector map lookup 지점은 모두3, PRNG는 모두0이다. 새 후보는 명령 감소 후보가 아니다. 정적 슬롯/분기를 시간이나 성능 향상으로 환산하지 않는다. 추가 flag/entry 분기가 이득을 상쇄할 수 있다.

실제 selector와 파생 state 함수로 CPU/idle 시도/읽기 순서/DSQ/fallback을 비교한다. 첫 호출은 T와, 후속 Prefill/Decode는 H와 비교한다. 여러 topology/빈 등급/CPU1024 경계/affinity/offline/idle 경쟁·실패/map 실패·TGID/수명 identity/세대 최대값·marker 생략/중복·1/2/여러 호출·return 오류/취소/중첩/lock 경쟁/STOP를 포함한다.

실제 Loader·메모리 map·제어 socket·공식 제품 CLI·Supervisor·설치기→native broker를 연결한다. test callback delivery가 새 후보에서 실제 `h_first_prefill_enter()`를 호출하고,3세대 각각 첫 호출에만 tag가 나타남을 검증한다. 특권 kernel/root 목적지·LLM은 대역이며 실제 verifier/attach 성공이 아니다. 공통 H의 ACK/EOF/오류/시간 초과·종료 race 회귀를 포함하고 최초 오류·정리 오류를 함께 보존한다. 정책의 모든 kernel 동시성을 비특권 검사로 증명했다고 표현하지 않는다.

## 공통 실험과 사전 판정

입력920/출력128, compute4/batch8/HTTP8/parallel1, 같은 server/DSO/GGUF/fixture/seed·warmup2/측정1/cache0/출력 검증·현재 topology의 P4+E4를 유지한다. Runtime은 unified-conservative/phase-fixed/roles/scalar/mixed off다. 배포 코드에 CPU 번호를 하드코딩하지 않는다. 외부 수집기·Runtime Statistics는 OFF, H-family 기존 제어 probe/FULL Guard 비용은 포함한다. CPU Time/Migration은 검증된 공통 경계가 없어 NOT_AVAILABLE다.

측정 clock은 실제 H-family ARM 직전 또는 Linux HTTP operation 직전부터 검증/저장·실제 DISARM까지다. 후속 snapshot/STOP·기동/모델 로딩/냉각/설치는 제외한다. 순수 HTTP는 POST부터 전체 JSON 수신까지, Prefill/Decode는 서버 응답 timings다. Linux에 가짜 ARM/probe를 추가하지 않는다.

내부 순서 표기 C=Linux/H=기존 혼합본/R=부모 고정 해시/F=첫 호출 후보다.

- 기능8:4정책 각각 Audit/Clean, 모두 raw/출력/identity/Cleanup 검증을 통과해야 성능 진입.
- 탐색4블록16: CHFR / HRCF / RFHC / FCRH. 각 위치1회, 블록 내 각 방향 인접 전이1회.
- 후보의 **완료−H, 완료−T, Decode−T, Prefill−H** 각각 평균·중앙값<0, 최소3승/4쌍, 모든 한 블록 제외 평균<0을 함께 요구한다. Prefill 이득 소실·전체 악화·Decode 감소 미확인이면 확대하지 않는다. 임의2% Decode 비열등 한도를 만들지 않는다.
- 후보가 하나이므로 별도 확대 단계 없이 통과 시 새 독립8블록32: RFHC / CHFR / FCRH / HRCF / HCRF / FRCH / CFHR / RHFC. 각 위치2회, 블록 내 방향 전이2회다. 블록 사이 시간/환경/carryover는 제거되지 않는다.
- 독립 확인의 전체 성능 기준: H 대비 완료시간을 먼저, T 대비 완료시간을 이어서 각각8쌍 평균·중앙값<0·최소7승·양측 Student t95(df7) 상한<0·모든 LOO 평균<0으로 판정한다.
- Prefill−H와 Decode−T는 같은 엄격 기준의 단계 목표로 별도 출력한다. 전체 성능 목표와 단계별 목표, 둘을 모두 충족한 joint objective를 구분한다. Linux 비교와 다른 지표는 보조이며 구간만으로 전역 우위/동등성/Decode 유지 보장을 선언하지 않는다.

모든 단계의 평균/중앙값/승무패/대응 구간/LOO/위치별·블록별 값을 저장한다. 시간은 작을수록, 처리량은 클수록 좋다. 최고/최저 제외나 성공까지 표본 추가는 없다. 과거 탐색·확대·확인과 새 탐색·독립 확인은 각각 별도다. 결과가 없으므로 Prefill67.750ms 유지나 Decode 손실 해소를 보장하지 않는다.

## 권한·quota·자원·재개

새 독립 namespace에 유한 quota56/initial0을 명시적으로 생성한다. 기능8+탐색16+조건부확인32=56이며 실패 재실행 여유0이다. 과거 root 카운터를 초기화·증액하지 않는다. 이전 저장 원장/마지막 owned receipt는51사용을 입증하지만 현재 보호된 live quota는 sudo를 실행하지 않아 NOT_VERIFIED다. 새 관리자 설치기56 계약과 native ELF ROOT/RULE/limit/initial을 모두 일치시킨다.

기존0664 회귀를 유지한다. source→0644 installer snapshot→manifest→protocol 순서로 봉인하며 사용자/root는 같은 env-i/Python-I 실제 bootstrap을 사용한다. root Git 조회·전역 safe.directory·넓은 NOPASSWD는 없다. 전경 관리자 준비 후 실제 status의 quota 불변·lock 해제를 통과해야 방문이 시작된다. 이후는 고정 broker의 좁은 sudo-k-n 명령이다. 단순 auth probe를 admission으로 취급하지 않는다.

기존 worker600+정리예약390=990초/visit,4방문3960초/완전블록, 구간5400초·누적32400초·20구간과 전원/온도70°C/냉각/Guard를 유지한다. 계획14구간, 정상 경계 재개 여유6구간이다. 실패는 자동 재시도하지 않고 다음 방문을 중단한다. --resume은 완료 raw 재검증·source/boot/환경 동일·active=false·실패/미완료 방문 없음일 때만 가능하다. 원장을 편집해 재개하지 않는다.

부모 completed segments8489.971673초/51방문=166.470033초/visit 기준 기능 약22.20분, 탐색44.39분, 독립 확인88.78분, 최대 약155.37분＋설치/냉각 예상이다. 최고 냉각/실패 때도56방문을9시간 내 완료한다는 보장은 없다. 예산 소진이면 정상 경계에서 중단하고 불완전 표본을 전체 결과로 집계하지 않는다.

필수 실행 여유805306368bytes = 설치16MiB＋사용자결과128MiB＋root진단112MiB＋예비512MiB, build scratch 포함838860800bytes, 권장2GiB다. 실제 현재 여유/최종 payload와 공식 --check 결과는 최종 검증 영수증에 기록한다. source 격리 worktree 하나 외 server/model/DSO 복사0·사용자 파일 삭제0이다.

## 단일 터미널 실행

최종 커밋에서 새 자산/manifest/protocol을 생성하고 공식 비특권 사전검사를 통과한 뒤 아래 명령을 사용한다. Codex·브라우저 등 일반 앱은 사용자가 필요하면 종료하며 앱 유무는 차단하지 않는다. 실제 캠페인/server/Loader/socket 충돌과 권한·identity·전원·시간 안전 조건은 계속 차단한다.

```bash
bash /home/chan/projects/llama-scheduler/new-a-workspace/state/integration-v2/policy-directions-20261203/prefill-selection-20261204/first-prefill-hash-20261204/worktree/new-a-workspace/scripts/new-a-policy-research.sh --protocol /home/chan/projects/llama-scheduler/new-a-workspace/state/integration-v2/policy-directions-20261203/prefill-selection-20261204/first-prefill-hash-20261204/ready/protocol.json
```

한 터미널에서 사전검사→필요한 전경 sudo/설치→실제 broker status/admission→기능→탐색→통과 후보 독립 확인→분석→정리를 자동 관리한다. 실행 중 새 정책 code를 생성/설치하지 않는다. 실제 준비 신호·owner identity를 유지하고 고정 sleep으로 준비를 간주하지 않는다. 최초 오류/정리 오류/자식 exit/evidence를 보존한다.

- 연구 전 단계 검증 완료: FIRST_PREFILL_STUDY_AUDITED. 성능 개선 판정과 별개다.
- 탐색 탈락: FIRST_PREFILL_CANDIDATE_NOT_SELECTED_KEEP_H_T, cli0/tee0. 독립 확인 미실행, 부모/기존 H 유지.
- 실패: RESEARCH_FIRST_FAILURE, 실제 정책 이름/visit/primary/product/cleanup/exit/evidence와 nonzero. 다음 요청 자동 재시도 없음.

원시 결과는 새 ready/attempts·ledger·console·analysis-*에 저장하며 이전 결과를 덮어쓰지 않는다. 전 시스템 link/FD 부재는 NOT_VERIFIED이며 sched_ext disabled만으로 전 시스템 cleanup을 선언하지 않는다. 모델/거대 raw/개인 sudoers·인증정보는 Git에 올리지 않고 별도 Draft PR로 공유한다.

## 최종 비특권 검증 영수증

실행 코드 commit `ac4228a137fd196e3afc9f2ebf435dd5afe8d994`에서 최종 BPF/Loader/broker를 빌드하고 공식 --check와 실제 isolated installer validate를 통과했다(cli0/tee0). 최종 자산의 selector/state30000차등·Loader/CLI21·실제 관리자 진입5 및 관련 설치5/lifecycle16/portable9·공통 H116/CDH25 회귀를 통과했다. 명시한 kernel/root/LLM 대역 범위를 실제 특권 검증으로 취급하지 않는다.

`NEW_A_FIRST_PREFILL_FIXED_HASH_VALIDATION.json`에 code·정책/Loader·server/DSO·model·BTF SHA와 ABI/함수/재배치·실제 검사 영수증을 기록했다. 최종 자산 manifest SHA는 `5f9056cf9bb375b724d49dc5d56e26f2a8ac7d889a9fa5d74b762c029fce89d4`다. 이후 문서 commit만 추가하고 그 HEAD에서 별도 최종 ready를 봉인한다.

부모와 kernel/boot/allowed mask/effective 및 고정 전원 settings/throttle은 일치했다. AC연결, powersave governor, Turbo OFF(no_turbo=1), EPP/power profile performance, P 최대1.7GHz/E 최대1.2GHz를 변경하지 않았다. 순간 주파수·온도 snapshot은 달랐으며 같은 순간 실행 상태라고 주장하지 않는다. 준비 snapshot 최고온도47°C였다. 새 방문마다 기존 환경/냉각 검사를 다시 수행한다.

확인 루트 여유 3275235328bytes / 실행 필수 805306368bytes / 부족0이다. 최종 설치 payload 2836084bytes(반올림 2859008bytes), 권장 여유2GiB다. 이전 root quota는 읽거나 수정하지 않았으며 신규56 연구 자산은 실제 설치하지 않았다.

검증 재현은 이 worktree에서 `PYTHONPATH=new-a-workspace/tools:new-a-workspace/tools/integration_v2`로 policy_research.tests/installer_entry_tests/install_tests/lifecycle_tests를 실행한다. --stage는 `../sealed-assets`, --output은 매번 고유 경로이며 lifecycle의 --old-stage는 기존 policy-directions-20261203/approved-assets다. common H는 `python3 -m hybrid.tests.run <새 JSON 경로>`, common CDH는 `cdh.tests.run(Path(새 JSON 경로))`다. `python -m cdh.tests`는 실행 함수 호출이 없어 검사 성공으로 세지 않았다. CDH 첫 실행의 ignored state 디렉터리 부재 오류도 로그로 보존했고 정상 state 준비 후25개를 통과했다.
