# 호출자 Prefill OFF/ON: 무출력 broker 70과 제한된 재개

2026-12-03. 기준 진단 브랜치 `diagnostic/new-a-caller-prefill-state`, 원본 실행 revision `9ebdbcf04cef470e8720c9be6537dd59f95d7ceb`. 이 수정에서는 sudo·설치·BPF load/attach·LLM·새 성능 측정을 실행하지 않았다.

## 중단 지점과 증거의 강도

원본 `comparison-preparation-20261202T182653Z/campaign`의 `block-3-H_ON`은 prepare / preflight-before-auth / authentication / preflight-after-auth가 모두 0, Loader proxy 70, tee 0이다. 실제 자식 명령은 `sudo -k -n <기존 CDH 설치>/broker H <고유 token> <살아 있는 supervisor PID> <start ticks>`다. 여기서 이름이 loader인 직접 관리 프로세스는 sudo proxy이며, 실제 BPF Loader의 70으로 해석하지 않는다. controller는 시작되지 않았고 서버·warmup·측정 응답·H 제어 결과가 없다.

확인한 실제 C 분기는 `cdh/broker.c:execute()`의 설치 수명 quota 검사다.

```c
int attempts = *q ? atoi(q) : 0;
if (attempts >= 42) return 70;
```

카운터는 캠페인별 ledger가 아닌 **같은 설치의 `run/quota`** 에 있다. 정책 실행마다 Guard 생성·Loader fork 전에 증가하며, auth의 `probe`는 자산/권한만 검사하고 quota를 검사하지 않는다. 따라서 인증 검사 0 뒤에도 실제 load가 거부될 수 있다.

같은 설치 manifest SHA256 `6d02a19caaf6e0272449b0371de49efa61ceb2a95258d4a903a8a95c436b2a3d`를 사용하는 과거 CDH 24회, 정상 단일 진단 1회, 이번 정상 17회를 각각 공식 원시 검증기로 재검증했다. 총 42개의 서로 다른 정상 입장이 확인되며, 다음 방문이 위 한도에 걸리는 순서와 일치한다. 지난 25회는 quota 조사에만 사용하며 이번 비교 표본에 합산하지 않는다.

**한계:** 보호된 quota/실패 token 디렉터리를 비특권으로 직접 읽을 수 없고, 구 broker의 초기 `return 70`들은 이유를 기록하지 않는다. 따라서 원 실행 당시의 정확한 분기 PC나 quota 스냅샷을 소급 관측했다고 주장하지 않는다. 설치 수명 quota 소진은 확인한 소스·42회 입장·재현이 지지하는 원인이다. 새로운 관리자 관문에서 반드시 `quota == 42`와 실패 token 디렉터리 부재를 확인한다. 일치하지 않으면 원인 판정을 확장하지 않고 재개를 차단한다. 인증·verifier·온도 실패로 재분류하지 않는다.

### 로그가 없고 cleanup이 null인 이유

`hybrid.one_terminal.Supervisor.start_loader()`는 sudo stdout와 stderr를 하나의 pipe로 묶고 실제 tee가 콘솔과 `checkpoint/loader.log`에 그대로 복제한다. 기존 quota 분기는 출력 없이 반환하므로 0바이트 로그와 tee 0이 가능하다. 필터나 verifier 로그 억제가 아니다.

`cdh.backend.ComparisonProduct.cleanup_audit()`는 Loader/tee 0/0 조건에서 먼저 예외를 내고 반환하지 않는다. supervisor는 이를 `cleanup_errors`에 보존하지만 `cleanup` 반환값은 null로 남긴다. 이는 Cleanup PASS도, Cleanup 미시도라는 뜻도 아니다. 원본의 primary / product_failure(null) / cleanup_errors / 직접 자식 종료 코드를 바꾸지 않았다.

이전 정상 H_ON과 실패 H_ON은 같은 정책·설치 receipt·서버·BPF·Loader·owner identity·환경을 사용한다. token/시도 경로는 의도대로 다르다. 정상 방문의 요청 결과와 달리 실패 방문에는 준비 신호·등록·probe·요청 로그가 없다.

## 변경 범위

기존 `caller_state`, `cdh`, `hybrid`, H/N 정책과 서버·모델·수집기 파일은 byte 동일하다. 기존 source receipt를 사후 갱신하지 않기 위해 새 sibling `tools/integration_v2/caller_recovery`만 추가했다.

- `native.py`: 설치가 봉인한 실제 `cdh/broker.c`에서 유일하게 일치하는 구간만 변환한다. 기존 Guard/owner mask/housekeeping/Loader argv/선택·DSQ/vtime/480+20/505초 수명주기와 stderr 전달은 유지한다. 입장만 별도 유한 grant로 제한하고 초기 70에 function/line/reason/errno snapshot을 기록한다. `errno_snapshot`은 보조 값이며 논리적 quota 초과를 errno로 재분류하지 않는다.
- `prepare.py`: 원본 전체 파일 tree, 실패 단계, 17개 complete seal, 기존 sources/자산/manifest, 남은 방문 순서를 검증하고 별도 amendment와 설치 payload를 만든다.
- `admin.py`: env-i / Python-I / held bytes bootstrap으로 실행하는 Git-free 관리자 검증이다. 원본 root quota를 초기화·삭제·증가시키지 않는다. 과거 active lease를 배타적으로 확보하고 quota 42, 실패 token 부재를 검사한 뒤 별도 `cgr-<uuid>`를 설치한다. 영수증·H/CDH/CPS 자산·kernel/boot/BTF·visudo hash·ELF·정확한 고정 규칙을 독립 검증한다. 부분 설치를 덮어쓰지 않는다.
- `run.py`: 실제 CPS Product와 기존 ComparisonSupervisor/Loader/client를 사용한다. 고정 grant의 상태와 다음 정책을 요청 전에 검사하고 정상 준비 신호 후 요청을 시작한다. STOP도 같은 새 broker를 사용한다. 실패 시 최초 이유·실제 자식 코드·부분 Cleanup을 함께 보존하며 다음 방문은 중단한다.
- `controller.py`: 공식 CPS 진입점에 연결한 세션 adapter다. Linux 정상 Cleanup의 STOP도 실제 token을 소유한 새 grant broker로 전달한다. 봉인 comparison.json과 정책 자산 extension은 그대로이며 Cleanup 동안의 소유 broker 선택만 바꾼다. H 요청·ARM/DISARM 경로는 기존 구현이다.
- `tests.py`, `regressions.py`: 실제 C 실패 분기와 supervisor/tee 재현, parent 보존/재개 루프, 기존 실제 사용자 공간 연결 회귀다.

새 grant는 **남은 7개 정책 순서 `H,C,C,H,C,H,C`만 7회** 허용한다. 누락/변조 quota를 0으로 복원하지 않는다. 잘못된 정책·quota·동시 실행은 fail-closed이며 기존 설치의 active lease도 공유한다. root 소유 broker/고정 객체만 제한적으로 `sudo -k -n` 실행한다. 범용 shell/Python/임의 객체 NOPASSWD는 추가하지 않는다. 최초 설치에서만 사용자의 전경 sudo가 비밀번호를 받는다.

이는 같은 설치의 42를 올리는 수정이 아니다. 별도 재개 계약에 묶인 최소 실행 권한이며 원래 **이번 캠페인**의 42시도·12구간·5400초/구간·32400초 전체·10800초 진단 누적·600+390초 방문 한도는 그대로 계승한다. 다른 캠페인의 설치 수명 계수와 이번 캠페인 시도 예산을 구분한다.

## 보존과 공식 재개 조건

기존 기본 `cps-compare --resume`은 실패 기록이 있어 `RESUME_BLOCKED`가 맞다. ledger나 실패를 PASS로 바꾸지 않는다. 별도 amendment의 조건부 재개는 다음을 모두 요구한다.

1. 원본 17개 재검증: 기능 8개 + 성능 9개. 각 원본은 원래 protocol SHA를 계속 사용한다.
2. 원본 protocol/ledger/성공·실패 tree·기존 측정 코드·BPF·Loader·서버·fixture·호스트 조건의 동일성.
3. 새 관리자 관문의 quota/실패 token/이전 broker lease 확인. 이 단계는 아직 **NOT_RUN**이다.
4. `--approve-preload-resume block-3-H_ON`으로 명시적 재개 승인과 block 3 중단 간격을 인지.
5. 남은 7개만 새 디렉터리·새 protocol SHA로 실행. 새 성공도 공식 원시 검증 후 skip한다. 새 실패 또는 active 구간의 중단은 자동 재시도하지 않는다.

남은 순서: block3 H_ON → C_ON → C_OFF, block4 H_ON → C_OFF → H_OFF → C_ON. 8개 기능 세션을 다시 실행하거나 기존 완료 방문을 복사하지 않는다. 최종 분석은 원본 9개 성능 방문과 신규 7개를 각각의 계약으로 검증한 후 원래 4블록 배열에 넣고, 계약 lineage와 block 3의 시간 간격을 별도 표시한다. 이전 캠페인의 표본을 추가하지 않는다.

현재 원래 ledger는 18시도(성공17/실패1), 5구간, 누적 3059.859222142026초다. 정상 완료하면 25시도·7구간이다. 남은 예약은 7×990=6930초, 합계 9989.859222초로 원래 10800초 이내다. 설치·대기 시간도 추가 계상하며 부족하면 load 전에 중단한다. 최근 정상 방문 약 180초/방문 기준 약 21분+설치/냉각/검사 시간을 예상하지만 115.5분은 남은 방문 예약량이며 시간을 늘려 주는 별도 한도가 아니다.

**현재 판정:** `RESUME_AVAILABLE`은 위 관리자 관문을 통과한 경우에 한정한 조건부 경로다. 현재 실특권 입장과 재개 실행은 NOT_RUN이고, 원래 CLI의 무조건 재개는 BLOCKED다. 사용자가 새 계약을 승인하지 않으면 기존 17개는 보존한 채 비교는 불완전 상태로 남는다. 처음부터 새 장기 캠페인을 요구하지 않는다.

## 검증 결과와 남은 제한

- 실제 수정 전 C `execute()`에 quota 42를 주면 **70 / stdout 빈 값 / stderr 빈 값**, token/Guard/Loader fork 없음이 재현된다. root main의 실제 인증·kernel 동작을 테스트한 것은 아니다.
- 새 실제 C 분기를 같은 파일/lock 경로로 실행하면 `QUOTA_EXHAUSTED_BEFORE_GUARD_OR_FORK`와 70을 기록한다. 파일 소유권만 root 대역이며 파일·quota parser·flock·순서·C 분기·pipe·tee·supervisor는 실제 코드다. 빈/비정상 quota와 잘못된 정책도 거부하고 카운터를 바꾸지 않는다.
- supervisor 연결에서 controller 미시작, loader70/tee0, primary WAIT_READY, 최초 native reason, PARTIAL cleanup, 모든 직접 자식 reap을 확인했다. 실제 취소 신호 상태에서 고정 새 STOP 경로와 실제 sleep/tee 자식 종료도 확인했다.
- 재개 루프에서 17개 skip, 정확히 7개 신규 호출, 정상 완료 재진입 시 재측정0, 실패 후 다음 방문 및 자동 재개0, 실제 분석 저장/CLI schema를 확인했다. LLM/새 방문 결과는 명시적 대역이며 성능 표본이 아니다.
- 새 회귀 14개 PASS. 새 controller 세션으로 C/H OFF/ON의 실제 요청·H Loader/collector 사용자 공간 코드와 정상 STOP 연결도 수행했다(커널/root/LLM만 대역). 기존 공식 회귀 22개 PASS: 실제 Loader C·observer state/IPC·공식 제품·서버 대역·HTTP 503→200·H ACK·EOF/누락 ACK/취소/마감·Cleanup을 포함한다. 이미 실제 설치된 native fixture 때문에 초기 설치 실패 테스트의 전제만 테스트 프로세스에서 “아직 미설치”로 분리했다. 제품 검증이나 설치 성공을 모의 PASS로 바꾸지 않았다. 기존 테스트 파일과 receipt도 그대로다.
- native C `-Wall -Wextra -Werror` 빌드, 실제 `--validate-argv` C/H 허용·D/임의 경로 거부, visudo 문법 PASS. 새 BPF나 collector 빌드는 필요하지 않다.
- 공식 --check에서 root 설치를 사용자 staging으로 잘못 전달한 새 경로 오류도 소유권 검사가 차단했다. 기존 사용자 native staging을 새 amendment에 명시하고 설치 manifest와 SHA가 같은지 확인한 뒤 공식 검사를 호출하도록 수정했다. 검사나 owner 조건은 완화하지 않았다. 첫 준비 봉인과 실패 콘솔은 보존했다. 정상 C STOP의 소유 broker 연결도 실제 C/H OFF/ON startup/HTTP/H native·observer IPC/Cleanup으로 검증한 최종 `-v3` 경로를 사용한다.
- 현재 비특권 snapshot: 실패 시도의 직접 관리6 PID와 owner 부재, 보이는 대상 프로세스0, 실패 token 소켓0, sched_ext disabled. 일부 root `/proc` 접근과 전역 BPF link 조회는 권한 거부다. **전역 link/FD 부재는 NOT_VERIFIED**, 과거 `cleanup=null`을 PASS로 바꾸지 않았다.
- 새 root 설치/제한 sudo 권한/실제 verifier·probe·재개 요청은 **NOT_RUN**. 기존 root H/CPS 성공이 새 root grant 실행 성공을 보장하지 않는다.

최종 payload는 114980B(4096B 단위 합126976B), 서버/모델/정책/수집기 추가 복사0이다. 실행 최소 여유620756992B(기존592MiB), 권장1073741824B. 확인 시 실제 여유3997720576B였다. 결과는 기존64MiB 한도에 원본+재개를 함께 계상하며 512MiB 예비를 유지한다. 파일시스템 메타데이터와 run 기록은 기존 여유 예산 안에서 처리한다.

최종 코드 a8e92cc의 실제 사용자 staging/설치 자산/원시17개/호스트에 대한 공식 비특권 --check는 `CGR_OFFICIAL_PREFLIGHT_PASS_NO_LOAD`, `cli=0 tee=0`이다. 새 root 입장·설치·권한/커널 검증은 이 PASS에 포함되지 않는다.

부분 비교로 계측 영향 PASS나 병목 원인을 선언하지 않는다. 승인된 기존 time-only 수치 기준은 그대로지만 block 3 중단·계측 불확실성의 인과 판정은 HOLD다. `STRICT_ACCEPTANCE=FAILED`, `safety_verdict=FAIL`, `OVERHEAD_REVIEW_REQUIRED`, Process CPU/Migration NOT_AVAILABLE 및 한 caller TID 한계도 유지한다.

## 로컬 증거와 한 터미널 명령

기준 경로는 원 checkout의 `new-a-workspace/state/integration-v2/caller-prefill-state-20261203/`다.

- 실패: `admin-install-repair-20261202T172930Z/ready/comparison-preparation-20261202T182653Z/{console/console.RovBJSfW.log,campaign/attempts/block-3-H_ON/execution}`.
- 새 봉인: `quota-repair-ready-20261203-v3/{amendment.json,parent-tree.json,revalidated-parent.json,prior-25-revalidated.json,stage/manifest.json}`.
- 재현: `quota-repair-tests-final-v3/{original-42-reproduction.json,finite-quota-reproduction.json,supervisor-native-70/,cancel-pipeline/,tests.json}`.
- 기존 회귀: `quota-repair-regressions-02.json` 및 동일 접두 폴더. 개발 중 실패한 테스트/준비물도 보존한다.
- 현재 Cleanup snapshot: `quota-repair-cleanup-snapshot-20261203.json`.

사용자 일반 터미널에서 다음 명령 하나만 실행한다. 전체 실행기를 sudo로 실행하지 않는다. 실행 전 Codex/브라우저 종료는 사용자가 선택하며 앱을 검사해 차단하거나 자동 종료하지 않는다.

```bash
bash /home/chan/projects/llama-scheduler/new-a-workspace/state/integration-v2/caller-prefill-state-20261203/quota-repair-ready-20261203-v3/run.sh
```

같은 명령에 `--check`를 붙이면 비특권 공식 사전검사만 수행한다. 전경 관리자 관문이 quota42/failed-token 부재를 확인한 경우에만 설치→기존 기능 증거 재검증→남은7방문→분석→Cleanup 순서로 진행한다. 무조건적인 실제 실행 성공을 보장하는 명령이 아니다.

정상 완료 표시는 `CALLER_CONTINUATION_COMPLETE ...; cause HOLD`와 `CALLER_CONTINUATION_COMMAND_EXIT cli=0 tee=0`이다. 콘솔은 새 ready의 `console/`에, 새 원장은 `continuation/ledger.json`, 새 실패는 `continuation/failure-*.json`과 해당 `attempts/<visit>/execution/{supervisor-result.json,checkpoint/loader.log,cleanup-failure-evidence.json}`에 남는다. 정상 경계의 중단만 같은 명령의 `--resume`으로 재개할 수 있다. 실패한 새 방문·active 구간·quota/완료 수 불일치는 별도 증거 검토 전 재개하지 않는다. 두 터미널이나 타이밍 맞추기는 필요 없다.
