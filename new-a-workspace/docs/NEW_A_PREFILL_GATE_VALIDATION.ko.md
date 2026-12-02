# NEW_A H 통합 검증 기록 (2026-12-02)

> 이 문서는 실제 재검증 이전 단계의 기록이다. 아래 당시 NOT_RUN/실패 판정을 보존한다. 이후 커밋 `5e1c4e8`의 실제 정상 경로 성공은 [실제 기능 검증 감사](NEW_A_PREFILL_GATE_FUNCTIONAL_VALIDATION.ko.md)에 별도로 기록했다.

이 기록은 비특권 빌드·정적·모의 검증 결과다. 실제 관리자 설치·BPF verifier/load/attach·추론·성능 검증은 NOT_RUN이다. [팀원 사용 절차](NEW_A_PREFILL_GATE.ko.md)와 [기계 판독 기록](NEW_A_PREFILL_GATE_VALIDATION.json)을 함께 본다.

## 저장소와 빌드

- 저장소: `llama-scheduler`, 기준 HEAD `a7ec61c1e724bdb8199abbc0d91b613d4e8048a6`.
- 독립 브랜치: `feature/new-a-prefill-gate`. 원 작업 트리의 `feature/intel-hybrid-auto`와 미커밋 13개 파일은 해시가 동일하다.
- 작업 트리: `new-a-workspace/state/integration-v2/h-integration-20261202/worktree` (원 저장소의 별도 worktree).
- 커널: `7.0.0-44-generic`. 현재 BTF로 빌드했으며 설치나 로드는 하지 않았다.
- 새 all-markers OpenMP engine build ID: `55eed56072c2eb60a9f8f256f3bd3bccd62f101cc14680a58439c513272f4b6a`. engine source revision: `a7ec61c1e724bdb8199abbc0d91b613d4e8048a6`. 기존 state-only engine은 보존했다.
- H 객체 SHA256: `b6f34b9517b24bf8309409f8632177970f239ae7f643313c7553d13d22b210b6`. 이 hash는 이번 컴파일 결과이며 원 연구 객체와 동일한 byte라고 주장하지 않는다.
- 원 연구 H BPF source `137df2edd674a60fe7fcc74bd5e40744abb69e7f2742dfee96896c36a7292696`는 그대로 유지했다. H state/channel/identity 핵심도 봉인 출처와 대조했다.

## 실행한 비특권 검사

| 검사 | 결과 | 범위 |
|---|---|---|
| 기존 `integration_v2.sh test` | PASS, 101개 (53+22+24+2) | 기존 topology/AMD/Intel/runtime/portable 회귀 |
| 공식 `integration_v2.sh h-test` | PASS, 68개 | 실제 C 상태, 프로세스, pidfd, 제어 IPC, 오류/취소/종료 |
| 실제 D/X/H selector 함수 대조 | PASS, 48,000 시나리오 | 비활성/poison H=D, 유효 Prefill H=X, mask/online/idle claim/DSQ fallback |
| SIGINT/SIGTERM | PASS | 실제 별도 모의 제어 프로세스의 제품 핸들러와 서버/채널 정리 |
| root asset 함수 | PASS | 실제 SHA 함수, root owner chain, 변조·symlink 거부. 실제 설치는 아님 |
| `h-build` | PASS | 서버·H BPF·Loader·selected child 컴파일. engine/GGUF/GGML source 변경 없음 |
| `h-check` | STATIC_PASS_NOT_VERIFIER | PARTIAL flags 8, 12 programs, mmap H state 400 bytes, libbpf open-only |
| D 공통 콜백 8개 | PASS | 컴파일 명령과 재배치 동일성. 비용/성능 동등성 검증은 아님 |
| 기존 FULL/Lite × 6 policies 빌드 | PASS, 12 variants | observe, decode-handoff, locality-decode, locality-active, neutral, prefill-pcore 및 기존 C unit |
| 저장된 H 8방문 로그에 제품 검증기 적용 | PASS | 과거 증거 파서 호환성. 새 통합 kernel 성공을 뜻하지 않음 |
| 필수 root CI unit | PASS, 7+10+5개 | M10B, M11R 및 patch-history 회귀 |
| shell/Python syntax 및 diff check | PASS | root CI 규약과 새 코드 |
| 미설치 staged 경로·동시성 flag 거부 | PASS | root-owned 설치 이전 실행, parallel8 우회 차단 |

H 모의 테스트는 LLM 대신 실제 HTTP 프로세스 대역을 사용하고 probe·SCHED_EXT·link 통계를 모의한다. 루트 UID peer의 실제 성공 연결은 이번에 만들지 않았다. 실제 SO_PEERCRED를 읽어 비특권 peer를 거부하는 검사는 통과했으며, mock에서만 기대 peer UID를 현재 계정으로 명시했다. 테스트 PASS를 실제 kernel/worker/모델 검증으로 옮기지 않는다.

현재 호스트의 doctor 계산은 Decode 4/Prefill 8/HTTP 8, CPU `0,2,4,6,8,9,10,11`, scalar다. 이 번호는 관측 결과이며 제품 코드 상수가 아니다. H 제품 경로의 parallel1와 실제 worker SCHED_EXT는 코드/모의 범위이고 실제 추론 검증은 남았다.

## 발견해 해결한 문제와 유지한 한계

첫 C 빌드에서 SHA 구현의 부모 include가 누락됐고, 첫 engine 포장 검사는 정상 SONAME symlink 체인을 거부했다. include를 바로잡고 bin 안의 봉인 파일로 끝나는 상대 체인만 허용했다. 검사 자체를 제거하지 않았다.

요청 E2E에서는 STOP 후 `/proc` 소멸과 pidfd readiness 사이 경쟁으로 실제 mock Loader 종료 71을 재현했다. 제어 EOF를 서버 회수 뒤로 옮기고, 깨끗한 STOP 상태에만 동일 pidfd 종료 확인을 최대 기존 1초 poll 간격 안에서 수행한다. 살아 있는 identity 불일치는 계속 거부하는 결정적 음성 검사도 통과했다. 실패 로그를 삭제하거나 최초 오류를 정상 결과로 바꾸지 않았다.

기존 AMD/일반 CPU test 명령에 H의 libbpf 개발 의존성을 강제로 추가하지 않고 별도 h-test로 분리했다. 기존 run/serve/정책 알고리즘·자원 자동 선택 함수는 변경하지 않았다. H는 별도 명시 경로다.

원 연구의 108개 source seal, 기능 8세션·성능 32방문을 저장 state/개별 재검증/응답 hash/cleanup과 대조했다. 원 분석의 H-D 대응 Student t 구간도 재계산했다. 원시 파일을 쓰거나 실험을 반복하지 않았다. `STRICT_ACCEPTANCE=FAILED`, `safety_verdict=FAIL`, `OVERHEAD_REVIEW_REQUIRED`는 유지한다.

첫 GitHub push/PR CI는 깊이 1 checkout에서 부모 이력이 없어 `git show --check HEAD`가 전체 과거 트리를 검사하면서 실패했다. 실제 로그에는 이번 patch가 아닌 Frozen/vendor의 기존 공백이 나왔다. 해당 파일을 수정하거나 공백 검사 규칙을 완화하지 않았다. checkout 이력을 확보하고 실제 PR base/push before부터 diff를 검사하도록 바로잡았다. 작은 Git fixture 5개로 과거 공백의 잘못된 재검사, 누락 이력 거부, 새 공백 오류 거부와 root/new-branch 처리를 검증했다. 이 변경은 H 실행/빌드 소스나 연구 계약에 영향을 주지 않는다. 최종 원격 CI 상태는 draft PR의 Checks에서 확인한다.

## 증거 보존과 다음 체크포인트

커널43 main 877/Pilot 171, 커널44 main 875/Pilot 171 파일이 이전 감사 해시와 동일하다. 원 작업 트리 13개 미커밋 파일과 기존 branch/HEAD를 보존했다. 모델, build artifact, 거대한 연구 raw, 인증 정보는 Git 공유에 포함하지 않는다.

로컬 감사 자료는 원 저장소 기준 `new-a-workspace/state/integration-v2/h-integration-20261202/`에 있다. `research-raw-audit.json`, `archived-h-parser-check.json`, `h-tests-sharing.json`, `h-static-sharing.json`, `h-doctor.json`, `negative-cli.json`, `preservation-before-commit.json` 및 모든 실패·빌드·테스트 log를 보존했다. 공유용 요약 JSON에는 개인 실행 PID나 root 설치 상태를 포함하지 않는다. 이 ignored 자료나 외부 연구 디렉터리는 제품 실행 의존성이 아니다.

실제 실행한 주요 명령은 `integration_v2.sh test`, `integration_v2.sh h-test --output ...`, `integration_v2.sh build ... --markers all`, `integration_v2.sh h-build ...`, `integration_v2.sh h-check ...`, `integration_v2.sh build-scheduler ...`, `integration_v2.sh doctor ... --transport scalar`, root CI 두 Python test, shell/Python syntax와 `git diff --check`다. staging 디렉터리의 h-prepare 거부와 h-run parallel8 거부도 별도 기록했다.

다음은 사용자 승인·수동 실행 단계다: 관리자 설치, 승인된 partial load/verifier, 세 probe와 실제 호출 짝, 단일 요청 기능/출력/worker mask, 오류·신호 정리와 global BPF link inventory. 정확한 명령은 사용 절차에 있다. 어떤 항목도 이 보고서에서 PASS로 올리지 않았다. Draft PR 검토 후에 진행한다. 새 성능 실험·sudo·관리자 설치·BPF load/attach·추론 실행 횟수는 모두 0이다.
