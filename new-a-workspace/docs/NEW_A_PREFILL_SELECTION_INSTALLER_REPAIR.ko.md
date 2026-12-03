# P/T 관리자 설치 진입 경로 수정

## 실제 최초 오류

실패 콘솔은 `prefill-selection-20261204/ready/console/console.x9WrgOuu.log`다. 이는 관리자 준비 단계 실패이며 일반 앱/정책 성능과 무관하다. 일반 사용자 git worktree HEAD는 `576773d325daa46cf001672733d8c4e8b186c66f`였고 원래 루트의 사용자 변경은 보존했다.

관리자 `env -i PATH=/usr/bin:/bin python3 -I -B -c BOOTSTRAP`는 stage의 installer가 아닌 worktree의 `policy_research/admin.py`를 직접 열었다. 검사식은 regular file, `not st_mode & 0022`, 최대 길이, SHA를 하나의 OR/일반 오류로 처리했다. 실제 실패 입력은 다음과 같다.

| 항목 | 기대/실제 |
|---|---|
| 길이 | 14847 bytes |
| protocol source / manifest / 실제 SHA | 모두 `694b72c6aa61a2a9c93f4558382067f71c07c5e59108e78e66b6652567411035` |
| 소유자 | uid1000 / gid1000 |
| 실제 모드 | **0664**, group-write bit 존재 |
| 거부 조건 | `s.st_mode & 0022 == 0020` |
| Git 기록 모드 | 100644 (일반 비실행 파일; 실제 checkout의 그룹 쓰기 비트는 기록하지 않음) |

`6540fd4`, `576773d`, 현재 Git blob과 실제 원본은 동일하다. 576773d의 변경은 문서3개뿐이다. 템플릿·줄바꿈·인코딩·해시 생성 후 내용 변경은 발견되지 않았다. 원본 mtime/ctime은 2026-12-04 00:08:39+09:00으로 초기 worktree 생성 시점과 맞고, 현재 umask0002로 생성한 일반 파일의0664와 일치한다. 당시 umask의 별도 로그는 없으므로 생성 모드 원인의 직접 증거와 이 일치를 구분한다. **오래된 SHA 오류가 아니라, 봉인 대상/실행 경로와 권한 계약을 연결하지 않은 생성·검증 결함**이다.

수정 전 Git의 실제 BOOTSTRAP과 실제 원본 바이트·0664를 사용해, 같은 env -i / Python -I 경계에서 종료1 및 동일 오류를 비특권 재현했다. 설치 본문은 호출되지 않았다. 최초 감사 및 재현은 새 `installer-entry-repair-20261204/audit-before.json`에 있고 기존 ready·console·ledger·manifest는 수정하지 않았다.

## 원인 수정과 봉인 순서

1. 일반 사용자 단계에서 Git/source provenance에 연결된 `admin.py`를 no-follow FD로 읽고 inode/크기/mtime/ctime/소유권/모드 안정성과 승인 SHA를 검증한다. 원본 worktree 권한은 바꾸지 않는다.
2. 승인 바이트를 새 stage의 `installer.py`로 독점 생성한다. **fchmod0644 → byte write → flush/fsync**로 checkout umask와 독립적으로 최종 자산을 만든다. 설치기 Python 본문은 변경하지 않는다.
3. 최종 snapshot SHA와 filename/uid/mode·bootstrap SHA를 `manifest.installer_entry`에 연결한다. 그 뒤 manifest를 저장·0644로 확정하고, 마지막에 protocol과 manifest SHA를 봉인한다. installer 본문에는 자신의 SHA/manifest SHA를 삽입하지 않아 순환 참조가 없다.
4. runner의 check와 install은 같은 명령 생성기 및 같은 stdlib-only BOOTSTRAP을 사용한다. 관리자는 worktree source가 아닌 정확히 `stage/installer.py`를 연다. directory FD/no-follow, 파일 owner/type/mode, held-byte 안정성, manifest digest, 승인 slot/installer digest를 다시 검증한 뒤 **그 읽은 바이트**만 compile/exec한다.
5. `--check`에서도 실제 clean-environment 입력 선택·부트스트랩·설치기 validate()를 끝까지 수행한다. 관리자 단계에서는 동일 검사 뒤 실제 main()/install()이 root payload를 독립 검증한다. 사용자 PASS만 믿고 root 검증을 생략하지 않는다. root Git 조회·safe.directory 예외가 없다.
6. 파일 권한·소유권·종류·크기·SHA·경로/manifest binding 오류를 서로 다른 `RESEARCH_INSTALLER_ERROR.check`와 안전한 기대/관측값으로 표시한다.

원래 설치기의 group/world-write 거부를 완화하지 않았다. 실행 대상 snapshot과 manifest는 정확히0644여야 한다. 복사/검증 사이 원본 교체는 승인 byte digest와 held FD 검사를 거치며, admin은 held payload로 설치한다. 설치 규칙은 마지막에 활성화하고 실제 native status·quota 불변·lock 해제를 확인해야 성공한다.

## 실제 연결 검증

과거21개 회귀 중 AdministratorEnvironment는 별도로 만든 hash-only 로딩 코드로 validate()를 불렀으며 실제 BOOTSTRAP 권한 검사를 통과하지 않았다. 이를 실제 명령 생성기와 BOOTSTRAP으로 교체했다. 기존 설치5개 검사도 main 부트스트랩 이전을 건너뛰었으므로 새 `installer_entry_tests`로 다음 경로를 추가했다.

`runner.install → 실제 env -i / Python -I argv → 실제 bootstrap/입력 선택 → 실제 installer main/validate/install → 실제 생성 파일 → 실제 native broker status`

비특권 subprocess에서 sudo 권한 및 root 소유 목적지만 private UID 임시 경로로 대역 처리한다. 기존 kernel/LLM 대역을 유지한다. BOOTSTRAP·파일/SHA·직렬화·입력 선택·copy 순서·flock/quota/status를 성공값으로 대체하지 않는다. 실제 root/커널 검증으로 표현하지 않는다.

검사에는 원래0664 실패, 올바른 최종 자산,1byte 추가, 다른 worktree 경로, 옛 installer, 잘못된 protocol/manifest 기대값, 권한 변경·symlink 교체, 연속 생성 byte/reference 동일성, 실패 후 다음 방문 차단을 포함한다. 설치기가 실제 만든 quota는51/초기0이고 status는 이를 소비하지 않으며 lock을 남기지 않는다. 실제 C/H/P/T Loader·CLI·Supervisor/제어 요청 경로의 연속 warmup2/측정1 및 정상 종료도 연결한다. 별도 기존 회귀는 ROOT/RULE·ELF 내장 계약·부분 설치·중복 설치·소진/외부 충돌을 유지한다.

같은 입력의 installer snapshot 바이트와 SHA/entry 참조는 반복 생성에서 동일하다. 새 preparation의 provenance 경로와 protocol/manifest digest는 의도적으로 별도 봉인되며, 이를 같은 manifest 바이트라고 주장하지 않는다. 실제 재생성 결과와 최종 테스트 영수증은 별도 state/검증 JSON에 기록한다.

## 기존 실패 상태와 새 준비물

실패 원장은 attempts0/successes0/segments0/used_seconds0/active=false, 관리자 자식 rc1이다. 감사 당시 target `/usr/local/libexec/llama-scheduler/npr-9fe4e0c30f7442939ea8beff44184e87`와 해당 sudoers가 모두 lstat ENOENT였다. 해당 quota/active.lock/방문도 없다. 서버·요청은 시작되지 않았고 정책 표본은0이다. 다른 설치의 보호된 카운터나 전역 link/FD 부재는 NOT_VERIFIED다. sched_ext는 disabled였으며 이것만으로 전 시스템 cleanup을 PASS로 선언하지 않는다.

정식 `installer-repair-build`는 이전 protocol/manifest seal·Git 원본·정책 생성 SHA·payload SHA·빈 원장·미설치 namespace를 확인한다. 동일 native payload를 새 stage에 재사용하며 승인된 **동일 namespace/동일 quota51·초기0**를 유지한다. 기존 카운터를 초기화하거나 새 입장을 늘리지 않는다. 설치 파일이 하나라도 생겨 있거나 실패 방문이 있으면 이 복구 경로를 거부한다. H/P/T/BPF/Loader/broker·서버·모델·측정 경계·순서·선별 기준은 변경하지 않았다.

이는 완료 표본을 다시 측정하는 resume가 아니다. 재사용할 완료 방문은0이고, 기존 실패를 보존한 새 실행 계약이다. 기존 ready는 다시 실행하지 않는다.

## 사용자 실행

최종 소스를 commit한 뒤 아래 새 경로에 native payload와 installer snapshot/계약을 봉인하고 공식 --check를 수행한다. 추가 특권 검증은 NOT_RUN이며 사용자 터미널에서만 수행한다.

```bash
bash /home/chan/projects/llama-scheduler/new-a-workspace/state/integration-v2/policy-directions-20261203/prefill-selection-20261204/worktree/new-a-workspace/scripts/new-a-policy-research.sh --protocol /home/chan/projects/llama-scheduler/new-a-workspace/state/integration-v2/policy-directions-20261203/prefill-selection-20261204/installer-entry-repair-20261204/ready/protocol.json
```

한 터미널에서 공식 사전검사/실제 installer check → 필요한 전경 sudo → 설치·실제 status → 기능8 → 탐색16 → 조건부 확대9/독립확인18 → 분석/Cleanup을 관리한다. 요청 자동 재시도는0이다. 성공/후보 탈락/실패 표시는 기존 계약과 같다. 실패 시 새 ready/console·installer-precheck·admin 영수증과 ledger/attempt를 보존한다.

실제 sudo/root 설치·실제 admission·verifier·BPF load/attach·추론·성능은 NOT_RUN이다. 기존 STRICT_ACCEPTANCE=FAILED / safety_verdict=FAIL / OVERHEAD_REVIEW_REQUIRED를 유지하며 어떤 성능 주장도 추가하지 않는다.

## 최종 검증 영수증

소스 commit `a96f2a0650055ab4f6b11212f516089708c59974`에서 실제 정식 installer-repair-build를 두 번 수행했다. installer 바이트·entry SHA/참조·native payload는 동일하고 manifest 차이는 별도 보존 경로의 `preserved_campaign`뿐이었다. 최종 봉인 자산의 실제 관리자 진입 연결5개와 정책/Loader21개 회귀, 설치기/native5개·lifecycle16개·portable9개 회귀를 통과했다. root 쓰기/커널/LLM은 대역 범위다.

공식 --check는 NONPRIVILEGED_PREFLIGHT_PASS·cli0/tee0이며 같은 실제 부트스트랩/설치기 validate의 clean-env 검사도 rc0이다. 원래 실패 ready의23파일 SHA가 모두 그대로다. `NEW_A_PREFILL_SELECTION_INSTALLER_REPAIR_VALIDATION.json`에 source/installer/bootstrap/manifest/native SHA와 검증 결과를 저장했다. 이 뒤 문서 변경만 commit하고 최종 HEAD의 새 ready를 봉인한다.

확인 여유 3471425536bytes, 실행 필수 794820608bytes, 부족량0이다. 관리자 설치 payload 2826496bytes이고 model/server 복사0이다. 실제 커널·특권 검증은 수행하지 않았다.
