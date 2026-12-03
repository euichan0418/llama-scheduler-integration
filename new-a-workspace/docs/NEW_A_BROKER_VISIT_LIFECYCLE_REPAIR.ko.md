# 정책 방향 연구 broker 방문 수명 주기 수정

## 판정과 보존

기준 코드는 `research/new-a-policy-directions`의 `36e5ae74ca40e7a1a700a68ad908f390ae64ad42`다. 원래 사용자 작업 트리, 공유 H/N, F/R 정책·BPF·Loader·서버·모델과 기존 실패 증거를 보존했다. 이번 수정은 연구 broker의 입장/활성 방문 검증과 정식 교체 준비에 한정한다. 실제 sudo·관리자 설치·verifier·attach·추론·성능 측정은 실행하지 않았다.

`STRICT_ACCEPTANCE=FAILED`, `safety_verdict=FAIL`, `OVERHEAD_REVIEW_REQUIRED`를 유지한다. 비특권 연결 검증은 실제 커널 실행 성공을 뜻하지 않는다.

## 최초 실패의 증명

원래 캠페인 `policy-directions-20261203/ready`의 `functional-audit-C/bb01c6408828415fb537a607128cbd07/execution`을 조사했다. 설치된 broker와 원래 staging broker의 SHA256은 모두 `e4b6d2076749a225706061a580ddaefc027d6a689cc129982d723656ea4014c4`다. 설치 manifest SHA256은 `608374eb1526126f93cf192ea6141e5e89ff03be9a8a84a814c960e2aaffb589`이며, 당시 소스 revision과 생성 C를 대조했다.

원래 생성 C의 `admission()` 84행은 다음 두 실패를 같은 이름으로 보고했다.

```c
int lock=open(CDH_ROOT "/run/active.lock",O_RDWR|O_NOFOLLOW|O_CLOEXEC);
if(lock<0||flock(lock,LOCK_EX|LOCK_NB))return FAIL("ACTIVE_OR_PARTIAL_INSTALL");
```

실제 순서는 다음과 같다.

1. Supervisor owner `614364/start=46023507`가 준비·인증 사전검사를 통과했다. 입장 전 status는 used=0/limit=51이었다.
2. `broker C <token> 614364 46023507`가 독점 잠금을 잡고 quota를 1로 올렸다. broker `614466/start=46026052`가 `CDH_LINUX_GUARD_READY`를 출력했다.
3. Supervisor가 준비 신호를 확인하고 공식 `policy_research.cli session-run`을 시작했다.
4. `Session.start() → Session.validate() → admission() → sudo -k -n broker status`가 동일 파일을 다른 open file description으로 다시 잠그려 했다. 그때 정상 실행 중인 현재 broker가 이미 잠금을 보유하고 있었다.
5. 두 번째 flock이 EAGAIN(errno=11)로 거부되어 broker status가 70, 요청 CLI가 1을 반환했다. 최초 단계는 `PRODUCT_REQUEST`다. 후속 “Visit failed”는 원인이 아니다.

이 경우는 **부분 설치나 다른 캠페인의 잠금이 아니라 현재 방문의 정상 잠금과 새 입장 검사 간 충돌**이다. 같은 프로세스 계열이라는 이유로 독립 open의 flock이 재진입 가능해지지 않는다. 이는 로그의 준비 신호·owner/token과 실제 C 재현으로 확인했다. 일반적으로 errno11만 보고 자기 충돌이라고 판정하지 않는다.

서버를 시작하기 전 validate에서 실패했다. `server.log`, `processes.json`, summary, 워밍업/측정 응답은 없으며 HTTP 요청은 0회다. saved return codes는 준비/전후사전검사/인증/Loader/tee=0, controller=1이다. product_failure의 최초 broker 오류와 Supervisor의 후속 REQUESTS 오류를 모두 보존했다.

## 검사 책임과 구현

| 단계 | 수정 후 검사 | quota/잠금 효과 |
|---|---|---|
| 설치 확인 | immutable asset/hash/권한, `probe`의 설치 layout | 새 입장 없음 |
| 입장 전 | `status`: 정상 layout·quota·새 독점 잠금 가능 여부 | 검사만 수행, 소비 없음; 다른 실행은 ADMISSION_BUSY |
| 방문 입장 | 실제 owner PID/start/UID/SCHED_OTHER, 기존 부모와 교체 namespace fence, quota 상한 | 한 번 예약·증가; 잠금 유지 |
| Guard/Loader 시작 | 원래 Guard/partial switching/객체 identity/실제 준비 신호 | RUNNING lease 발행 |
| 서버 시작 전 및 각 요청 직전 | `visit POLICY TOKEN OWNER START RESERVATION` | 기존 방문만 읽기 검증; 새 flock이나 quota 증분 없음 |
| 워밍업2/측정1 | 기존 출력·토큰·캐시·H 제어·Guard | 측정 경계 유지 |
| STOP/종료 | 기존 종료 흐름, lease ended 기록, 실제 자식 종료/정리 검증 | 종료 기록 후 잠금 해제; 기록 실패도 nonzero |

`lease.h`는 root 전용 run directory의 고정 ABI lease에 정책·token·owner identity·broker identity·lock FD·예약 번호를 연결한다. `visit`은 owner와 broker 시작 ticks, PID 생존, 정확한 broker executable inode/device, 실제 `/proc/PID/fd/FD`의 lock 파일 identity와 `/proc/PID/fdinfo/FD`의 FLOCK WRITE 보유자, RUNNING/ended 상태, 현재 quota, 정책별 sched_ext 상태를 검증한다. pidfd를 잡고 재확인한다. root 소유권·비가변 경로·O_NOFOLLOW 검사는 유지한다. 이 확인은 다음 시점까지의 실행 생존을 보장하지 않으며 기존 Guard/pidfd/요청 deadline 검사가 계속 필요하다.

설치 누락은 PARTIAL_INSTALL, 새 입장 경쟁은 ADMISSION_BUSY, lease/owner/token/예약/실행 상태 오류는 각각 별도 오류다. 임의 token으로 검사를 통과시키지 않고 `visit` 인자를 좁은 sudoers 정규식에만 추가한다. 범용 shell/Python 권한을 추가하지 않는다.

`Session.validate()`와 워밍업/측정 직전은 예약 유효성을 확인한다. 총4개의 receipt를 저장하고 공식 raw 감사에서도 정책·owner·token·broker·예약의 일관성을 검증한다. 요청 전 확인은 기존 primary/HTTP clock **앞**이다. 기존 요청 본문·검증·ARM/DISARM·primary/HTTP 시작/종료 코드가 부모와 동일함을 AST로 검사했다. 이전/이후의 방문 절대시간을 새 표본에 합산하지 않는다.

## 실제 코드 기반 재현과 회귀

`policy_research.lifecycle_tests`는 보존된 실제 이전 생성 broker C와 당시 Python `Session.validate()`를 실행한다. 새 경로도 실제 생성 C broker, 실제 flock/quota/lease/PID/fdinfo, 실제 Supervisor, fork된 공식 CLI, 실제 H Loader의 초기화·직렬화·등록·제어 socket/ACK·클라이언트·STOP을 연결한다. 입장/활성 검사 함수나 응답을 모의 PASS로 대체하지 않는다.

대역 범위는 root 파일 권한·kmsg·BPF/kernel scheduler 속성·LLM/호스트 냉각이다. 테스트 UID 치환은 별도 테스트 빌드에만 적용하고 제품 기본 ROOT_UID=0은 바꾸지 않는다. Loader의 `clearenv()`도 실제 실행한다. 테스트 커널 상태/메모리 경로는 진단 argv로 연결하며 임의 env 보존을 제품에 추가하지 않는다. 대역 attach/detach 메시지는 KERNEL_DOUBLE로 표시한다.

- 이전 코드: Guard READY와 quota1 이후 같은 status가 errno11/70, 요청 CLI PRODUCT_REQUEST 실패, 서버 미시작을 재현했다. 최초 오류와 주입한 후속 Cleanup 오류가 함께 저장됐다.
- 수정 코드: C/H/F/R를 각각 두 번, 총8회 연속 실행했다. 각 방문은 워밍업2/측정1, 출력/920입력/128출력/cache0, H계열 ARM/DISARM/STOP=3/3/1, 정상 종료를 검증했다. 시작 검증+요청3회의 기존 예약 확인 뒤에도 quota는 입장당1씩만 증가했다.
- 활성 방문 중 새 status/다른 token의 새 입장은 거부한다. 설치 probe는 성공하더라도 입장 권한으로 해석하지 않는다. 잘못된 owner/start/token/reservation, 종료된 lease, 부분 설치·quota 소진을 거부한다.
- 실제 Loader의 잘못된 topology 실패는 서버/요청을 시작하지 않는다. HTTP503은 재시도하지 않으며 최초 HTTP 오류와 후속 종료 오류를 보존한다. Ctrl+C는 REQUESTS 단계에서 실제 자식을 회수한다. 원래 Supervisor의 EOF·timeout·종료 경쟁 회귀도 실행했다.
- 교체 승인 검사도 실제 잠금과 파일을 이용해 활성 잠금/바뀐 quota/바뀐 broker identity를 거부하고, 정확한 quota1·잠금 해제·이전 identity 종료 때만 통과했다. 새 cap52/initial1에서 첫 예약2 및 요청별 무증가를 확인했다. 종료 기록 생성 실패는 broker70을 유지한다.

검증 결과: 전체 lifecycle 16개, 기존 정책/연결/관리자 격리환경 18개, portable 7개, 공통 CDH 25개가 PASS다. 숫자는 커널 검증의 대체물이 아니다. 기존 개별 연결 테스트는 Session.validate를 대역 처리하여 이 결함을 놓쳤다. 새 lifecycle 검증에서는 해당 함수를 대역 처리하지 않는다. 기존 작은 테스트의 authority seam은 그대로 명시한다.

비특권 재현 명령(각 output은 새 경로):

```bash
PYTHONPATH=new-a-workspace/tools:new-a-workspace/tools/integration_v2 python3 -m policy_research.lifecycle_tests --old-stage ../approved-assets --output /absolute/new-output
PYTHONPATH=new-a-workspace/tools:new-a-workspace/tools/integration_v2 python3 -m policy_research.tests --stage /absolute/new-stage --output /absolute/new-output
PYTHONPATH=new-a-workspace/tools:new-a-workspace/tools/integration_v2 python3 -m policy_research.offline_tests
PYTHONPATH=new-a-workspace/tools:new-a-workspace/tools/integration_v2 python3 -m cdh.cli cdh-test --output /absolute/new-output.json
```

## 실패 시도 Cleanup와 재개

원본 loader log의 Guard FINAL PASS(samples2), stop return0, loader/tee0/0, cleanup PASS/errors[], links-after `[]`를 확인했다. 기록된 서버는 없으며 현재 owner/proxy/broker/controller PID와 해당 abstract control socket은 없다. 현재 sched_ext는 disabled이고 확인 가능한 대상 server/Loader/broker/campaign 충돌은 없다.

다만 root 전용 `run`의 **현재** quota/lock은 비특권으로 직접 읽지 않았다. saved 실행 순서에서 quota 소비1이 증명되지만 현재값까지 검증됐다고 표현하지 않는다. 전체 시스템 link/FD inventory도 NOT_VERIFIED다. disabled만으로 전체 Cleanup PASS를 선언하지 않는다.

완료·재사용 가능한 방문은 **0개**다. 기존 ledger/원시/실패는 그대로 두고, 코드·broker·manifest·권한 계약이 달라 **기존 캠페인 RESUME_BLOCKED / NEW_CAMPAIGN_REQUIRED**로 판정한다. 새 계약이 이전 표본을 이식하거나 실패를 성공으로 바꾸지 않는다.

`repair-build`는 원래 protocol/ledger/시도/cleanup/source provenance/설치 receipt와 파일 해시를 확인하고, 정확한 이번 pre-server 실패에만 교체를 준비한다. 원래 ready 파일 전체 tree/hash를 보존하고 이후 check마다 불변성을 검사한다. F/R의 소스 SHA와 BPF/Loader 네 파일은 원래와 완전히 같아야 한다. 서버·모델은 복사하지 않는다. 새 설치에서 네 파일은 기존 root 소유 자산과 하드링크하며 기존 객체 경로도 보존한다.

## 정식 교체 예산과 관리자 갱신

원래 계획의 미래 방문은 8기능+16탐색+최대9확대+18독립확인=51회 그대로다. 측정 전 결함으로 소비한1회를 숨기지 않기 위해 **새 namespace 총 상한52, initial_used=1, 미래 입장51**로 명시한다. 원래 51회 카운터나 sudoers를 초기화/삭제/수정하지 않는다. 이는 기존 계약의 묵시적 재개나 무제한 quota가 아닌 별도 교체 계약이다.

사용자의 전경 sudo 설치 단계는 기존 부모 fence를 잡은 뒤 원래 namespace의 실제 잠금 해제·quota=`1\n`·저장 broker PID/start identity 종료를 독립 검증한다. 다르면 설치/다음 방문을 중단한다. 일부 설치가 있으면 덮어쓰지 않는다. 새 payload는 승인 manifest·installer·held-byte hash로 검증하고 sudoers는 마지막에 활성화한다. root 단계는 사용자 Git 조회에 의존하지 않는다.

이전 소모 시간 `26.987485452962574s`와 segment1도 새 원장에 이월한다. 기존 5400s/segment, worker600s+긴급정리390s, 누적32400s/segment20 상한과 냉각·70°C Guard를 늘리지 않는다. F/R 정책·실행 순서·측정 경계·선별/우위 기준은 불변이다. 실패를 자동 재시도하지 않는다. 정상 구간 재개는 새 계약의 완료 raw/identity 재검증 및 명시적 --resume 조건으로만 가능하고, 새 실패/중간 active 상태는 자동 재개하지 않는다.

## 실행 준비와 남은 검증

새 준비 경로는 `policy-directions-20261203/broker-lifecycle-repair-20261203/`다. `sealed-assets/manifest.json`과 `ready/protocol.json`은 정식 생성기로 새로 만든다. 원래 `ready`는 그대로 보존한다. 저장된 lifecycle 재현은 `lifecycle-reviewed/`, 원본 감사는 `initial-audit.json`, `original-ready-tree.json`, 현재 경계 기록은 `current-boundary.json`에서 찾을 수 있다. 공식 비특권 --check 결과와 정확한 실행 HEAD는 새 `ready/checks/*`, protocol의 head/source_identity를 기준으로 확인한다.

사용자 일반 터미널의 단일 실행 명령:

```bash
bash /home/chan/projects/llama-scheduler/new-a-workspace/state/integration-v2/policy-directions-20261203/worktree/new-a-workspace/scripts/new-a-policy-research.sh --protocol /home/chan/projects/llama-scheduler/new-a-workspace/state/integration-v2/policy-directions-20261203/broker-lifecycle-repair-20261203/ready/protocol.json
```

이 명령이 사전검사 → 필요한 전경 sudo 관리자 갱신 → 기능 관문 → 탐색/조건부확대/독립확인 → 분석/정리를 관리한다. 최초 설치 이후에는 제한된 broker의 `sudo -k -n`만 사용하며 측정 중 비밀번호를 기다리지 않는다. 일반 앱은 비차단 안내/관측만 한다. 새 코드나 정책을 실행 중 생성하지 않는다.

정상 종결은 선정 단계에 따라 `RESEARCH_ALL_STAGES_AUDITED`, `NO_CANDIDATE_PASSED_EXPLORATION_KEEP_H` 또는 `CANDIDATE_FAILED_EXPANSION_KEEP_H`와 cli0/tee0이다. 첫 번째만 모든 단계 완료를 뜻한다. 실패하면 `RESEARCH_FIRST_FAILURE`의 visit/variant/primary/product/cleanup/exit_codes/evidence와 새 console/attempt/ledger를 확인하고 자동 재실행하지 않는다.

실행 전 필수 여유794820608 bytes, 빌드 포함828375040 bytes, 권장2147483648 bytes다. 이번 확인 여유3709534208 bytes로 부족량0이다(최종 check에서 다시 계산). 기존 자료 기준 최대51방문 약147.3분이며 추가 냉각/설치로 늘 수 있다. 9시간 상한을 늘리지 않는다.

실제 새 관리자 설치·root 환경의 live lease 확인·verifier·BPF attach·실제 추론·온도/Guard 실행은 **NOT_RUN**이다. 준비 코드/모의 검증으로 실제 실행이 실패하지 않는다고 보장하지 않는다. 새 결과가 없으므로 성능 개선 주장도 없다.

## 공식 사전검사 영수증

구현 커밋은 `e333ff658670ae7c876220673f08ef6bb8c110b7`이다. 해당 clean HEAD에서 새 `sealed-assets`를 빌드하고 `reviewed-preflight/protocol.json`을 봉인한 뒤 공식 실행기의 **--check만** 실행했다. 결과는 `H_PREFLIGHT_PASS_NO_LOAD`, `RESEARCH_NONPRIVILEGED_PREFLIGHT_PASS`, cli0/tee0이다. 일반 Codex/Firefox는 비차단 관측으로 기록됐다. Loader·요청은 시작하지 않았다.

아래 문서 영수증 커밋 후 최종 `ready/protocol.json`은 다시 새 경로에 봉인한다. 소스/설치 payload는 그대로 재사용하며 최종 HEAD의 --check를 다시 확인한다. 문서 HEAD와 실제 빌드 소스의 차이는 문서 영수증뿐이다. 최종 protocol의 head가 실행 기준이며 설치 manifest의 controller_head_at_build는 위 구현 커밋이다.

- 새 설치 namespace: `/usr/local/libexec/llama-scheduler/npr-ab11f8c5fc444ce2b035b41392d10d65`
- Manifest SHA256: `e42e1898caeb63695f8965391ae83bb116d6767e306d4c16af43294b69bfe87e`
- Broker SHA256: `bbbf92372b99210c98ea4f2bf2d633908c018dd4cfda431881c8d7eec6740927`
- Installer SHA256: `de810f8871ae46e71ade346ae4f6720df2d67be54c33ae9176b39e409caedfa3`
- 실제 관리자 검증/입장/attach/추론은 여전히 NOT_RUN이다.
