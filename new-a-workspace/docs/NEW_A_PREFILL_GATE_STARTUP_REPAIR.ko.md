# H startup / 등록 / 제어 연결 실패 분석과 수정

> 이 문서는 실제 재검증 이전 단계의 기록이다. 아래 당시 NOT_RUN/실패 판정을 보존한다. 이후 커밋 `5e1c4e8`의 실제 정상 경로 성공은 [실제 기능 검증 감사](NEW_A_PREFILL_GATE_FUNCTIONAL_VALIDATION.ko.md)에 별도로 기록했다.

이 수정은 실제 실패한 통합 커밋 `43fa7e4f2c9ddb40b50e86537b3f896ae5f380e1` 이후의 제품 수정이다. 새 제품의 실제 sudo·관리자 갱신·verifier·attach·추론은 **NOT_RUN**이다. 비특권 재현 성공을 커널 실행 성공으로 표현하지 않는다.

## 최초 원인과 파생 오류

실패 자료는 원 저장소의 `new-a-workspace/state/integration-v2/h-one-terminal-43fa7e4-20261202/attempt`다. 원시 파일은 보존했다.

- `supervisor-result.json`: 외부 primary는 `Loader failed during requests: 1`.
- 같은 파일과 `checkpoint/failure.json`의 제품 primary는 `H HTTP 503; request not retried`.
- 제품 Cleanup에는 `InterruptedError: H controller signal 2`가 추가됐다.
- `server.log`: 모델을 로딩 중인 서버의 실제 등록 ACK가 기록됐다. 요청 response/ARM 증거는 없었다.
- Loader는 marker/decode-entry/decode-return의 세 probe 연결과 등록에 성공한 뒤 `H_TERMINAL_STATE`에 first_error16/fault_event7을 기록했다.

해당 빌드의 `h_state.h` enum에서 **16은 H_STOP**, **7은 H_STOP_EVENT**다. `h_channel.h`의 IO 이벤트는8이다. ABI 실패·identity 실패·verifier 오류로 재분류하지 않는다.

이 관측 상태를 만드는 분기는 `neutral_lifecycle.c`의 `out:`에 있다. `target_tgid != 0 && !stopped`이면 0 actor로 `h_fail(h_live, H_STOP, H_STOP_EVENT, actor, 0)`를 기록한다. 여기서 poison gate가 설정되고 최초 오류가 없으면 first_error/fault 값이 고정된다. 오류·세대를 초기화해서 정상으로 바꾸지 않았다.

초기 제품 `SequentialSession.start()`는 등록 직후 `/health`를 조회한다. `http()`가 non-200을 RuntimeError로 만들지만 startup catch는 OSError/ValueError/HTTPException만 받았다. 검토된 `server-http.cpp`는 모델 로딩 중 다음을 정상 준비 상태로 반환한다.

```json
{"error":{"message":"Loading model","type":"unavailable_error","code":503}}
```

실제 실패 경로는 **등록 ACK → 로딩 중 health503을 치명적 요청 오류로 처리 → 제품 cleanup의 서버 종료 → Loader가 pidfd 종료를 관측 → 정상 STOP이 없으므로 H_STOP16/event7 → 외부 실행기가 Loader1을 보고 아직 정리 중인 제품에 SIGINT 추가**다. 외부 오류 보고 순서와 실제 최초 제품 오류를 구분한다.

`process_cookie/owner_tid/context`가0인 것은 `h_register()`가 ABI1과 target_tgid만 설정하고, 등록 identity 필드는 이후 `h_pin` 결과로 따로 채우기 때문이다. process/task cookie는 유효한 armed marker의 `h_actor_ok(bind=1)`에서 결합된다. 이 실행은 ARM 전에 중단됐다. `/proc` start ticks를 BPF cookie로 잘못 변환했다고 단정할 근거는 없다. 등록 start ticks는 실제 `/proc` ticks이며 BPF actor cookie는 별도의 task/group leader identity다.

## 설치 자산과 ABI 대조

설치 namespace는 `/usr/local/libexec/llama-scheduler/h-410fe407514343ce9f168a126fef4b4a`다. 실패 당시 bundle과 root 설치의 모든 files SHA256을 대조했다.

| 자산 | SHA256 |
|---|---|
| llama-server | b3273d5d66a827f5d9ba4ae3567979e01da05f1e6bdb50137497c0260ef59293 |
| H BPF | b6f34b9517b24bf8309409f8632177970f239ae7f643313c7553d13d22b210b6 |
| Loader | ae84f3870db182f05b27d40c3e452c3b81358c8e802adbdf4c190722a202434a |
| Frozen model | f3bdf9cf31dee4b57ae4e455a1cb0d01b5c2c1b50d72d3112141c195506c2840 |

H BPF source는 여전히 `137df2edd674a60fe7fcc74bd5e40744abb69e7f2742dfee96896c36a7292696`이다. BPF/Loader/marker ABI/state/channel/identity 및 D/X 선택 알고리즘은 수정하지 않았다.

실제 C header의 sizeof(h_state)=400, alignment=8, ABI offset0, gate64, target_tgid96, registered_starttime_ticks376을 확인했다. Loader는 `.data.hybrid` value size와 mmap flag를 검사하고 mmap한다. 최초 상태는0, 등록 함수에서 ABI/target을 설정하고 실제 exe device/inode/start ticks를 저장한다. marker와 decode DSO를 실제 inode·mapping으로 확인한 뒤 probe를 연결하고 등록 ACK를 보낸다. 첫 H1 ARM은 준비 완료 뒤 별도 control connection에서 온다. generation0 STATUS나 가짜 ARM을 초기화에 추가하지 않았다.

## 독립 성공 구현과의 차이

최종 HDQL 캠페인의 봉인 `campaign.json` inputs/copies가 가리키는 full_session/campaign/bench step10 경로를 확인했다. 독립 구현도 H mmap/register/actor binding의 핵심은 같았다. 다만 성공 경로는 등록 후 client를 준비하고, `step10.health()`가 non-200이면 False를 반환해 `wait_until`의 기존 deadline 안에서 server health를 기다렸다. 통합 경로의 신규 RuntimeError 변환·catch 조합은 달랐다. BPF source 동일성만으로 startup/IPC 연결 성공을 보장하지 못했던 이유다.

기존 테스트의 `MockAttachmentSession.start()`는 제품 start를 통째로 대체했고 health 단계도 없었다. 이전 로컬 단일 실행기 테스트도 제어 연결의 실제 startup503을 만들지 않았다. 개별 상태기계나 정상 HTTP200 시험만으로 이 경로를 검증했다고 판단한 범위를 바로잡았다.

## 최소 제품 수정

1. typed HTTPStatusError에 실제 status/method/endpoint/body를 남긴다. **GET /health + 정확한 reviewed loading503 JSON**만 로딩 상태로 처리한다. 등록 PID를 유지하고 200 `{"status":"ok"}`를 확인해야 ready다. `startup-health.jsonl`에 관측 순서를 보존한다.
2. 원래420초 deadline과 poll 간격을 유지한다. 다른503/500/잘못된200/추론 POST 오류는 즉시 실패한다. 추론 요청 재시도·새 sleep·오류 무시·상태 reset은 없다.
3. 공식 `h-once`로 단일 터미널 소유자를 제품에 연결했다. Loader가 먼저 끝나도 제품 소유자가 자신의 cleanup을 끝내도록 기존45초 graceful budget 안에서 기다린다. 즉시 SIGINT로 최초 오류/cleanup을 훼손하지 않는다. 실제 사용자 취소·timeout의 bounded cleanup은 유지한다.
4. 외부 primary보다 내부 제품 failure primary를 보존하고 Loader exit와 후속 정리 오류를 별도로 남긴다. 실제 직접 관리 프로세스의 종료 코드를 기록한다.

## native 재빌드 없이 controller seal 갱신

manifest의 source seal에는 Python controller도 포함돼 있다. 제품 변경 뒤 old manifest를 묵인하지 않는다. 공식 `h-stage-controller-update` / `h-install-controller-update`는 명시적 controller-only 갱신이다.

- 허용 변경은 session.py/build.py/cli.py/one_terminal.py뿐이다. native/topology/server/BTF/객체·Loader/engine/file·alias가 달라지면 이 절차를 거부하고 정식 재빌드를 요구한다.
- staging은 비특권이며 설치에 쓰지 않는다. 현재 checkout revision과 모든 source·artifact hash를 검사한다.
- 수동 관리자 단계는 root 소유 자산을 다시 확인하고 기존 manifest를 `h-manifest.before-<SHA256>.json`에 독점 백업한 뒤 새 manifest를 fsync/atomic replace한다. 바이너리는 복사·교체하지 않는다. 실패한 백업·pending 자료는 남긴다.
- env-i root 단계의 read-only Git revision 확인에는 해당 정확한 checkout만 일회성 safe.directory로 지정한다. 전역 Git 설정은 바꾸지 않는다.
- 단일 실행기가 disabled 경계에서 전경 sudo 인증을 요청하고 이 receipt 갱신을 먼저 수행한다. 이후 새 manifest로 실제 h-prepare/h-preflight를 통과해야만 load한다. 현재 PC의 실제 root 갱신은 NOT_RUN이다.

## 같은 실제 연결의 수정 전후 재현

`tests/lifecycle_kernel_double.c`는 **production neutral_lifecycle.c를 직접 include**한다. 별도 간소화 H_MOCK event loop로 등록·종료를 대체하지 않는다. 원래 selected-child의 fork/exec/registration/wait 코드도 사용하며 kernel state/policy authority만 double이다.

실제 서버 ELF·DSO mapping·PID/PPid/UID/start ticks·pidfd, REGISTER/ACK, C h_register/h_pin, control socket과 h_service/h_command/h_ack, 실제 Python Client, 공식 h-run dispatcher와 제품 start/http/request/cleanup을 연결한다. 작은 C HTTP 서버가 첫 health503, 다음200, 제어된3개 요청을 제공한다. C DSO가 공유 mmap의 실제 h_state 함수에 callback을 전달한다. 이는 BPF mmap/uprobes/LLM의 대역이며 실제 kernel probe delivery·verifier 성공을 증명하지 않는다.

| 동일 연결 | 수정 전43fa | 수정 후 사용자 공간 재현 |
|---|---:|---:|
| health 관측 | 503에 즉시 중단 | 503 LOADING →200 READY |
| first_error / fault_event |16 /7 |0 /0 |
| ARM / DISARM / STOP |0 /0 /0 |3 /3 /1 |
| Prefill enter/return |0 /0 |6 /6 |
| Decode enter/return |0 /0 |3 /3 |
| pre-ARM 정상 callback 별도 시험 |기존 커버 없음 |inactive enter/return1/1, 오류0 |
| 실제 사용자 공간 Loader FD 수 |4 →4 |4 →4 |
| 실제 control/decode FD / H mapping 정리 |닫힘 / 해제 |닫힘 / 해제 |

추가로 같은 연결에서 다른503·500·POST503·잘못된 ABI·H2 protocol·cookie 변경·서버 조기 종료·계속 로딩 deadline·실제 SIGINT/SIGTERM을 검증했다. 기존 native 검사의 PID/exec 재사용·ACK 누락·EOF·메시지 순서·STOP/pidfd 경쟁도 유지한다. 공식 h-once의 실제 모의 프로세스는 Loader 실패 중 cleanup을 다시 interrupt하지 않는 회귀까지 포함한다.

receipt backup/replace/검증과 replace 실패 보존은 사용자 소유 임시 경로에서 root 권한 경계만 double로 시험했다. 실제 root 설치 성공으로 부르지 않는다. 실패한 테스트 fixture/증거 저장 로그도 ignored audit 경로에 보존했다.

## 실행과 남은 검증

공식 인터페이스:

```bash
bash new-a-workspace/scripts/integration_v2.sh h-once \
  --configuration /absolute/path/config.json --output /absolute/path/new-attempt
```

configuration은 검증할 worktree/head/branch, 기존 bundle/engine/installation/manifest_sha256/model, 고정할 전원 settings와 이전 증거 경로를 갖는다. 현재 PC의 정확한 단일 명령과 config는 원 저장소 `state/integration-v2/h-startup-repair-20261202/ready/`에 따로 준비한다. 개인 경로·설치 상태·원시 결과를 Git에 추가하지 않는다. 새 팀원은 기존 사용 문서로 all-markers OpenMP 자산을 준비해야 하며 이 갱신 절차는 기존 설치를 재사용할 때의 좁은 경로다.

실제 신규 sudo/receipt 설치, verifier/load/attach, 정확한 DSO probe delivery, H gate의 실제 CPU 선택, 워밍업2/측정1과 출력·920/128·cache 검증은 **NOT_RUN**이다. 과거43fa에서 load/register가 됐다는 사실을 새 controller 기능 PASS로 전용하지 않는다. Global BPF link/FD inventory는 접근 제한에 따라 NOT_VERIFIED다. disabled 하나만으로 전역 cleanup PASS를 선언하지 않는다. 요청별 Process CPU Time과 내부 server/launcher의 숫자 wait status는 변경하지 않은 기존 소유자에서 NOT_AVAILABLE다.

실패 attempt의 cleanup FAIL과 모든 원시 파일은 그대로 둔다. 새 시도는 새 owner/socket/경로에서 딱 한 번만 실행한다. 실제 완료 뒤 `H_ONE_TERMINAL_FUNCTIONAL_PASS`는 출력·control·제품 cleanup·Loader exit·disabled 감사를 통과한 경우만 표시된다. 한 번의 기능 검증으로 성능 개선·Linux 우위·Decode 동등성을 주장하지 않는다. Draft PR은 실제 커널 검증 대기 상태를 유지한다.


## 검증 기록 위치

기계 판독 요약은 [startup 수정 검증 JSON](NEW_A_PREFILL_GATE_STARTUP_REPAIR_VALIDATION.json)에 있다. 최종 h-test는116개/selector48,000 시나리오, 기존 통합 회귀101개, root CI22개를 통과했다. native 정적 검사는 STATIC_PASS_NOT_VERIFIER(12 programs, PARTIAL8, mmap state400 bytes, D 공통8 callbacks 동일)다. 각 수치는 모의/정적 검사의 범위이며 새 커널 실행 성공 수치가 아니다.

로컬 전체 raw는 원 저장소 `new-a-workspace/state/integration-v2/h-startup-repair-20261202/`의 `tests-ready-final.json/log`, `tests-ready-final-connection/`, `tests-ready-final-supervisor/`, `receipt-tests.log`, `base-tests.log`, `static-reused.json`, `independent-startup-seal.json`, `failure-seal.json`에 보존했다. 독립 full_session/campaign/bench step10의 관련 입력3개와 복사본을 최종 계약의 hash로 대조했다. 실패한 최초 test fixture/archival 로그도 덮어쓰지 않았다.

`h-once --check`는 기존 controller receipt 갱신이 필요하면 `ONE_TERMINAL_CONTROLLER_UPDATE_REQUIRED_NO_LOAD`(exit2)를 표시한다. 준비를 위한 staging·native/model/host 검증 상태이며 실제 기능 실패나 kernel PASS가 아니다. 일반 실행에서는 같은 터미널에서 좁은 관리자 receipt 갱신 후 공식 h-prepare/h-preflight를 수행한다. 사용자에게 별도 수정·설치 명령을 여러 차례 요구하지 않는다.


게시 전 실제 읽기 전용 준비에서 새 resource factory의 `relaxed_host_checks` 기본값 누락을 발견했다. 공식 h-prepare와 동일한 False/action 기본값을 설정하고 실제 resolver + Intel topology fixture 회귀를 추가했다. 이 준비 실패는 로컬 `ready/preparation-audit/`에 보존했으며 실제 sudo/load/추론은 없었다. 모의 owner 테스트만으로 환경 준비를 통과했다고 간주하지 않고 최종 checkout에서 별도의 읽기 전용 점검을 수행한다.
