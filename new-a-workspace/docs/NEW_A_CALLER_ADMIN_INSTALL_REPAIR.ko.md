# 호출자 Prefill 진단: 관리자 설치 경계 수정

2026-12-03. 제품 수정·빌드·비특권 재현/회귀 완료. 실제 root 설치·sudo·BPF·추론은 NOT_RUN이다.
이 문서는 초기 b8dceca 진단 준비의 관리자 설치 절차를 대체한다. 수집기·H 정책의 의미는 바꾸지 않는다.

## 최초 원인과 실제 설치 상태

사용자가 실행한 `console.I74PrfK7.log`의 첫 실패는 비밀번호나 verifier 문제가 아니다.
`sudo env -i ... cli.py cps-install`이 `assets.install → assets.verify →
build.server_contract → runtime.verify_build → source_inputs → git rev-parse HEAD`를 호출했다.
root가 일반 사용자 소유 H worktree를 조회했으며 Git이 dubious ownership/128로 거부했다.
일반 사용자 사전검사의 성공으로 이 관리자 호출을 검증한 것은 아니었다.

실패는 `root.mkdir` 이전이다. 실제 옛 install_root와 sudoers 규칙 모두 없고,
ledger의 attempts/successes는 빈 값, segments0이다. 설치 준비 시간 약3.588초만 기록됐다.
Loader·서버·추론 요청은 시작되지 않았다. 원본 콘솔·manifest·protocol·ledger 해시는 로컬 failure-seal에 고정했다.
실패 기록을 PASS로 바꾸거나 같은 봉인 파일을 수정하지 않았다.

## 책임 분리

|단계|실제 검증|하지 않는 일|
|---|---|---|
|일반 사용자 `assets.verify`|실제 Git HEAD/소스 파일/컴파일러·빌드 입력/서버 호출 구조·심볼·H/CDH 코드/모델/자산·토폴로지|root로 실행 금지|
|관리자 `admin_install.validate`|승인된 manifest 원본 해시, schema2·대상 namespace·UID, kernel/BTF/boot, ABI, payload 해시·ELF·권한, 기존 root H/CDH 영수증과 모든 자산·alias, H root 영수증의 build identity, 정확한 고정 sudoers·visudo 해시|Git·사용자 제품 모듈·컴파일러·서버를 호출하지 않음|
|관리자 복사/검산|검증한 메모리 바이트만 배타적 복사, root 소유권/권한·내용 재검산, visudo, 규칙 생성·검산|기존/부분 설치 덮어쓰기 금지|
|설치 후 일반 사용자/고정 broker|설치 manifest 해시를 최초 승인값과 대조, source provenance 재검증·공식 사전검사, 실제 sudo -k -n probe의 규칙/자산 검증 후에만 방문|설치 실패/권한 불일치 뒤 요청 시작 금지|

root는 사용자의 PASS 문자열을 믿지 않는다. 승인된 **원본 manifest 해시**가 payload와 provenance를 함께 묶는다.
관리자는 실제 root 소유 H 영수증의 build_id/source_revision과 승인 metadata를 대조한다.
현재 사용자 Git의 진실성 검사는 사용자 단계가 담당하며 root가 Git HEAD를 독립 재조회했다고 주장하지 않는다.
소스가 변경되면 설치 후 사용자 검증 또는 요청 전 공식 사전검사에서 중단한다.

schema2에는 현재 H source HEAD와 기존 runtime의 build_id/build source revision,
engine inputs/manifest 해시를 기록한다. 두 revision이 같은 의미라고 표현하지 않는다.
사용자 단계의 실제 Git 결과와 일치해야 한다. manifest/provenance를 바꾸면 최초 승인 해시와도 달라진다.

## 관리자 실행 환경과 교체 경쟁

정식 관리자 진입점은 stdlib만 사용하는 `caller_state/admin_install.py`다.
일반 사용자 runner가 **처음 전달받은 manifest 해시**를 그대로 root까지 전달한다.
중간에 바뀐 manifest를 다시 해시해 새 승인으로 취급하지 않는다.

일회성 sudo 뒤 `env -i PATH=/usr/bin:/bin python3 -I -B -c <고정 bootstrap>`을 사용한다.
bootstrap은 설치기를 O_NOFOLLOW로 열어 승인된 source 해시·regular type·권한을 검증하고,
그 **검증한 바이트를 재개방 없이 compile/exec**한다. 관리자 모듈은 caller_state/runtime/cdh/hybrid를 import하지 않는다.
제품 CLI는 root이면 사용자 제품 모듈 import 전에 거부한다. 옛 혼합 `assets.install` 경로도 닫았다.

payload/manifest는 held FD에서 읽은 원본 바이트를 검증한다. 읽는 동안 inode·크기·mtime/ctime이 바뀌면 실패한다.
검증 후 경로가 교체돼도 복사는 held bytes를 사용한다. manifest·installer·payload의 교체 검증을 각각 유지한다.
새 staging 파일은 명시적0644/0755이며 설치기 source도 group/other write가 없어야 한다.
기존 staging의 권한을 조용히 바꾸지 않고 새 생성물에 적용했다.

safe.directory 예외·전역 Git 설정·chown·광범위 환경 보존은 추가하지 않았다.
범용 Python/shell에 NOPASSWD를 주지 않는다. 최초 설치만 전경 인증이고 이후는 기존 고정 native broker다.

## 다른 관리자 경로 감사

|함수/실행 경로|확인 결과|
|---|---|
|옛 CPS 설치 전 verify 및 설치 후 verify|양쪽 모두 사용자 server_contract/Git로 전이했음. 새 관리자 모듈로 대체|
|새 CPS 관리자 validate/copy/종료|stdlib 읽기·해시·소유권과 visudo만 사용. Git 실행 없음|
|CPS 사용자 prepare/preflight/session/auth|normal-user CLI만 허용. 실제 소스/서버 검증 유지|
|기존 H install / CDH install|source 파일·native 영수증 검사. 현재 CPS 단일 실행기에서 호출하지 않음|
|기존 H controller update|controller source identity와 영수증 전이 경로. CPS Product는 업데이트를 요청하지 않음|
|기존 controller_revision helper|과거 command-scoped safe.directory 코드가 있으나 새 관리자 흐름에서 호출하지 않고 수정도 하지 않음|
|H/CDH/CPS 고정 native broker|Git 없음. 기존 root 자산·활성 sudoers 내용 검증 유지|

공유 H/CDH의 source receipt를 무효화하지 않도록 그 파일은 변경하지 않았다.
기존 고정 broker의 활성 규칙 내용 검사는 실제 권한 probe에서 수행하며, 새 설치기의 성공만으로 권한 PASS로 간주하지 않는다.

## 재현과 회귀 근거

공식 `cps-test`에 관리자 회귀5개를 추가해 총22개 PASS다. 다음은 개수와 별개로 실제 연결한 범위다.

- 실제 사용자 소유 H 소스에서 `build.server_contract → verify_build → source_inputs → 실제 git`을 실행했다.
  Git의 `GIT_TEST_ASSUME_DIFFERENT_OWNER=1` 입력으로 원래 dubious ownership/128을 재현했다.
  Git의 반환을 성공으로 모의하지 않았다. root 실행을 했다는 뜻은 아니다.
- `env -i`, PATH 고정, Python `-I/-B`, 사용자 Git 설정 분리, 실제 root 소유 H/CDH 파일 읽기/해시,
  실제 관리자 검증·복사 순서·visudo를 자식 프로세스에서 연결했다. Git 등 subprocess가 나타나면 시험을 실패시킨다.
- 특권 목적지 쓰기/소유권 경계만 사용자 임시 tree로 매핑했다. 실제 root UID 인증·/etc 설치는 NOT_RUN이다.
  실제 bootstrap도 일반 사용자로 호출해 root 인증에서 거부되는 것을 별도로 확인했다.
- manifest/provenance·payload·installer 변조, group-write, 검증 후 경로 교체, 중복·부분 설치 보존,
  규칙 활성 전 실패, 실패 뒤 캠페인 attempts0/segments0·다음 방문 미시작을 확인했다.
- 기존 actual C state/native IPC/H lifecycle/공식 제품 startup/HTTP/STOP·Cleanup 회귀도 함께 통과했다.
  특권 커널 전달과 LLM은 대역이다. native/BPF Werror·libbpf open-only·ABI·visudo 빌드 검증은 실제 수행했다.

초기 개발 중 발견한 staging 권한 문제와 테스트의 check=True 실패 전달 대역 문제도 로그를 남기고 수정했다.
최종 근거는 로컬 `tests-final-04.json/log` 및 연결 증거다. root 실제 성공이나 verifier 성공으로 해석하지 않는다.

## 새 시도와 실행

기존 native/실패 single/console은 유지한다. 새 schema2 자산과 새 namespace를 `admin-install-repair-*/ready/native`에 생성했다.
현재 서버·DSO·모델·H BPF/Loader는 그대로 재사용한다. collector/core/BPF/broker source는 b8dceca와 byte 동일하다.
새 namespace를 코드에 봉인하므로 소형 native 자산은 재빌드했다. 모델·서버 복사는 없다.

새 `ready/run-single.sh`는 새 commit·manifest를 고정하고 한 터미널에서 다음을 처리한다.
일반 사용자 공식 검사 → 필요한 전경 관리자 설치 → 사용자 설치 검증 → 고정 권한 probe →
기존 Loader/observer 실제 READY → warmup2/measured1 → STOP/Cleanup.
정상 완료 표시는 `CALLER_SINGLE_DIAGNOSTIC_PASS; comparison NOT_STARTED`다.
실패하면 다음 단계 없이 최초 오류·후속 정리·실제 종료 코드를 새 console/attempt에 남긴다. 자동 재시도하지 않는다.

옛 setup 약3.588초는 새 ledger에 근거 해시와 함께 차감 계승한다. 옛 측정 재사용0이며 새 실제 방문은 아직0이다.
worker600+cleanup390, session420/root480, 단일5400초 및 기존 시간/온도/전원/Guard를 유지한다.
실제 사용자 단일 명령과 공식 --check 결과는 로컬 준비 완료 보고서의 정확한 경로를 따른다.
팀원 환경에서 생성할 경우 `cps-build`와 `cps-single --stage ... --manifest-sha256 ... --expected-head ...`를 사용한다.

관리자 실제 설치 후 공식 사전검사/권한·verifier·attach·추론·수집 품질·실제 Cleanup은 여전히 NOT_RUN이다.
비특권 사전검사 PASS를 이 항목들의 PASS로 바꾸지 않는다. 과거
STRICT_ACCEPTANCE=FAILED / safety_verdict=FAIL / OVERHEAD_REVIEW_REQUIRED와 ON/OFF 영향 HOLD를 유지한다.
