# NEW_A broker 생성·설치·입장 계약 감사와 수정

이번 수정의 기준 HEAD는 `f6896417099052c12f53afe74653b64573761b42`, 브랜치는 `research/new-a-policy-directions`다. 원래 사용자 작업 트리와 H/N/F/R, 정상·실패 원시·설치·카운터를 보존한다. 실제 sudo·관리자 설치·BPF·추론·측정은 실행하지 않았다. `STRICT_ACCEPTANCE=FAILED / safety_verdict=FAIL / OVERHEAD_REVIEW_REQUIRED`를 유지한다.

## 122행과 최초 원인

실패 계약은 `policy-directions-20261203/broker-lifecycle-repair-20261203/ready/protocol.json`, 콘솔은 `console/console.qJ25Goo2.log`다. 설치된 broker SHA256과 봉인된 생성물 SHA256은 모두 `bbbf92372b99210c98ea4f2bf2d633908c018dd4cfda431881c8d7eec6740927`이다. 설치 manifest SHA256은 `e42e1898caeb63695f8965391ae83bb116d6767e306d4c16af43294b69bfe87e`다.

정확한 생성 C 122행은 다음과 같다.

```c
const char*u=getenv("SUDO_UID");unsigned long long n;
if(getuid()||geteuid()||!u||!decimal(u,&n)||n!=CDH_UID||
   sched_getscheduler(0)!=SCHED_OTHER||assets()||!statistics_off())
    return FAIL("NATIVE_PRECONDITION");
```

이 행은 **admission에 들어가기 전**이다. quota의 종류·소유권·길이·내용·형식·상한·이월 소비나 활성 flock을 아직 읽거나 획득하지 않는다. argv 구문은 121행에서 먼저 검사한다. getuid/euid=0, SUDO_UID=1000, SCHED_OTHER, kernel/boot/engine/final seal, BPF statistics OFF를 묶은 공통 조건이다. errno0은 실패한 OR 항을 알려주지 않는다.

실제 생성·설치 경로의 불일치는 다음과 같다.

| 입력 | 기대 / 설치된 값 | broker에 컴파일된 값 |
|---|---|---|
| CDH_ROOT | `/usr/local/libexec/llama-scheduler/npr-ab11f8c5fc444ce2b035b41392d10d65` | 동일 |
| CDH_RULE | `/etc/sudoers.d/llama-npr-ab11f8c5fc444ce2b035b41392d10d65` | **`/etc/sudoers.d/llama-npr-52452e104b374a2abe5765c4830aa0f6`** |
| FINAL_INPUTS 1행 | 새 broker SHA256 | 동일 |
| FINAL_INPUTS 2행 | 새 규칙 SHA256 `31cf40fcf2a4825d811ef6cc7783a58708c076b0e6dcf865a4b3bd554bc5eba9` | 위 옛 CDH_RULE 파일에 대해 비교 |
| limit / initial / remaining | 52 / 1 / 51 | limit52; 이번 실패는 quota 파싱 전 |

생성기가 옛 헤더에서 **전체 설치 root 문자열만** 교체했다. `/etc/sudoers.d/llama-npr-...`에는 그 전체 root 문자열이 없으므로 규칙 경로만 이전 namespace로 남았다. 관리자는 manifest의 새 경로에 새 규칙을 설치했지만 C의 `assets() → final_seal() → h_digest_matches(CDH_RULE, 새 규칙 해시)`는 옛 규칙을 검사했다. 원래 코드는 이 실패를 122행의 일반 메시지로만 전달했다. 해시 불일치의 strcmp 자체는 errno를 설정하지 않으므로 errno0과 양립한다. 이를 errno만으로 추정한 것이 아니라 실제 이전 설치 코드와 이전 native C를 연결해 재현했다.

현재 읽을 수 있는 옛 root의 규칙 payload SHA256은 `620123cbf034c14e267ae7d98993b4b592de84f1ac2893cf0c9e6afecc11db45`다. root 소유 전역 옛 규칙은 597bytes/0440, 새 규칙은 726bytes/0440이다. 전역 옛 규칙의 **현재 내용 해시**는 비특권 읽기가 거부되어 NOT_VERIFIED다. 이전 일반 오류만으로 당시 root 환경의 모든 다른 OR 항 값을 직접 관측했다고 주장하지 않는다. 그러나 바이너리와 manifest의 잘못된 경로 결합, 실제 파일 크기 차이, 실제 설치→native 재현은 확인됐다.

## 수정한 책임 경계

1. `native.rebind_header()`가 ROOT와 RULE을 각각 정확히 한 개의 매크로로 재생성한다. limit와 initial_used도 명시한다. 빠지거나 중복된 정의는 실패한다. 단순 부분문자열 치환으로 경로를 추정하지 않는다.
2. native ELF의 `.research_bind`에 root·rule·limit·initial·UID·kernel/boot·H/F/R Loader·server·marker 경로를 넣는다. 일반 사용자 준비 및 격리 관리자 validator가 **실제 held ELF 바이트**에서 이 section을 파싱하고 manifest와 독립 대조한다. root 단계에서 사용자 실행 파일을 검사 전에 실행하거나 Git을 조회하지 않는다. schema3는 이 계약을 필수로 요구한다.
3. 설치기는 기존 held-byte/hash/소유권/권한/하드링크/visudo 순서를 유지한다. 규칙 활성화 후 **설치된 보호된 broker의 실제 `status`**를 직접 실행한다. 이때 관리자 프로세스에서 SUDO_UID를 승인 UID로 명시하며 인증 probe나 --validate-argv로 대체하지 않는다. `status`는 읽기 전용 입장 가능 검사이며 방문을 만들지 않는다.
4. 응답의 used/limit/remaining, 전후 quota 바이트 불변, 독점 lock 재획득 후 해제를 확인한다. 초기 신규 설치는0/51/51, 이번 이월은1/52/51이어야 한다. root `installation-check.json`에 manifest/broker SHA·실제 argv/exit/stdout/stderr·정리 오류를 보존한다. **모두 유효한 뒤에만** `POLICY_RESEARCH_INSTALLED_FINITE`를 출력한다.
5. postcheck가 실패/timeout/실행 불가이면 FAIL 증거를 남기고 다음 단계로 가지 않는다. 일부 파일·활성 규칙이 남아 있어도 설치 완료로 인정하지 않는다. 같은 namespace를 덮어쓰지 않는다. 설치 후 공식 검증도 보호된 PASS checkpoint를 요구한다.
6. UID·SUDO_UID·broker policy·kernel/boot·engine asset·최종 봉인·broker/rule 해시를 구분해 reason/path/expected/observed/errno를 기록한다. 실패 해시의 추가 읽기는 진단용이며 원래 실패를 PASS로 바꾸지 않는다. 비밀번호나 전체 환경변수는 기록하지 않는다.

Guard·H gate·CPU 선택·DSQ·F/R·요청/HTTP clock·선별 기준은 변경하지 않았다. 정상 native 검사 의미를 유지하며 상세 추가 해시 진단은 실패 경로에서만 실행한다. 기존 `visit`의 owner/token/예약/pidfd/실제 잠금 보유 검사도 유지한다.

## 실제 설치 상태를 쓰는 재현·검증

새 `policy_research.install_tests`는 **실제 관리자 install/validate/copy/link/권한/규칙 활성화 코드가 최종 root에 생성한** run/active.lock/quota/봉인을 native에 전달한다. staging에는 설치 상태 파일이 없음을 검사한다. 성공 상태를 테스트가 따로 작성하지 않는다. 이전 lifecycle fixture의 digest-success 대역도 제거하여 실제 SHA256·held-file 검사·engine_guard를 사용한다.

특권 목적지/소유권만 private UID 임시 경로로 매핑한다. root entry predicate와 kmsg/BPF/scheduler 속성·LLM은 명시적 대역이다. 실제 파일 데이터·SHA·순서·잠금·quota·native stdout/exit는 대역 처리하지 않는다. Loader의 실제 mapping identity를 유지하려고 작은 테스트 DSO를 하드링크하며 실제 서버/모델은 복사하지 않는다.

검증한 연결:

- **수정 전:** Git 이력의 실제 이전 관리자 설치기와 이전 broker C로 소비1 이월 설치를 실행했다. 설치 성공 출력 후 status가 정확히 `NATIVE_PRECONDITION / line122 / errno0 / exit70`으로 실패했다. quota는1, 방문 디렉터리는0이다.
- **신규 설치:** 실제 post-install status0/51/51·quota 불변·잠금 해제 후 C→H→F→R 연속 실행. 각 방문은 워밍업2/측정1, 출력/920입력/128출력/cache0·H계열 ARM/DISARM/STOP=3/3/1과 정상 종료를 검증했다. 마지막 quota4다.
- **이월 설치:** 실제 신규 설치에서 C 방문1을 수행·종료한 상태를 부모로 삼았다. 관리자 check_replaced가 그 파일과 PID/start 종료·잠금을 확인해 새 quota1/limit52를 생성했다. C→H→F→R 후 새 quota5, 부모 quota1을 유지했다. 요청 직전 `visit` 검사는 증분 없이 기존 예약을 검증했다.
- 활성 방문 중 외부 입장, 잘못된 owner/start, quota 소진/잘못된 형식/누락을 거부했다. 실제 규칙 변조를 읽은 native가 `FINAL_RULE_DIGEST`에 정확한 기대/관측 SHA를 출력했고 quota는 증가하지 않았다. 잘못된 compiled rule은 복사 전에 거부했다.
- 설치 직후 native에 잘못된 SUDO_UID 입력을 주입했을 때 실제 exit70/검사명을 저장하고 postcheck FAIL·quota 불변·잠금 해제를 확인했다. 이 설치는 공식 설치 검증에서 거부되며 성공 문자열로 끝나지 않았다. 중복 설치도 덮어쓰지 않는다.
- 기존 lifecycle16 사례에서 owner/token·외부 잠금·부분 상태·quota·종료 기록 오류, 실제 Loader/HTTP 실패·Ctrl+C·최초/후속 오류 보존을 다시 검증했다. 기존 정책/CLI/admin 격리환경 및 CDH EOF/timeout 회귀를 유지했다.

현재 결과: 설치→native 통합5개 시나리오 PASS, lifecycle16 PASS, policy/연결/admin19 PASS, portable8 PASS, CDH25 PASS. 생성 C 엄격 빌드와 visudo 정적 검사를 수행했다. 실제 verifier·probe·root 파일 권한 실행·추론은 이 결과로 입증하지 않는다.

재현 명령(항상 새 output 사용):

```bash
PYTHONPATH=new-a-workspace/tools:new-a-workspace/tools/integration_v2 python3 -m policy_research.install_tests --stage ../approved-assets --output /absolute/new-output
PYTHONPATH=new-a-workspace/tools:new-a-workspace/tools/integration_v2 python3 -m policy_research.lifecycle_tests --old-stage ../approved-assets --output /absolute/new-output
PYTHONPATH=new-a-workspace/tools:new-a-workspace/tools/integration_v2 python3 -m policy_research.tests --stage /absolute/new-stage --output /absolute/new-output
PYTHONPATH=new-a-workspace/tools:new-a-workspace/tools/integration_v2 python3 -m policy_research.offline_tests
PYTHONPATH=new-a-workspace/tools:new-a-workspace/tools/integration_v2 python3 -m cdh.cli cdh-test --output /absolute/new-output.json
```

## 이번 실패의 상태와 새 계약

이번 ledger는 attempts={}, successes={}, active=false다. Guard·Loader·서버·요청은 생성되지 않았다. 추가 quota 소비는0이며 원래 이월1만 있다. 파일 배치·sudoers 구문 검사는 완료했지만 native 입장 가능성은 검증되지 않은 설치다. 파일이 누락된 부분 설치라고 단정하지 않는다.

현재 sched_ext disabled이며 확인 가능한 대상 프로세스/제어 socket 충돌은 없다. 현재 root 전용 run/quota·활성 lock 내부는 읽기 거부로 NOT_VERIFIED이고 전체 시스템 link/FD도 NOT_VERIFIED다. 설치 영수증의 initial1을 현재 카운터 실측값으로 표현하지 않는다. 새 관리자 갱신은 이전 실패 namespace의 **실제 quota1·lock 해제·run에 방문 상태 없음**을 확인해야 한다. 원래 첫 실패 namespace의 quota1·PID/start 종료 검사도 계속 유지한다.

기존 실패 ledger를 편집/재봉인하지 않는다. **NEW_CAMPAIGN_REQUIRED**, 재사용 가능한 정상 방문0개다. 별도 namespace·manifest·protocol을 생성하며 원래 두 실패 캠페인의 파일 tree/hash를 모두 보존/검증한다. 기존 설치·카운터·규칙은 수정하거나 삭제하지 않는다. 이번 실패에서 입장하지 않았으므로 총52/initial1/향후51을 **그대로 유지**하며 다시 증액하지 않는다. 누적 사용시간38.833074162947014초와 기존 segment1을 이월한다. 기존 누적32400초/segment5400초/worker600+긴급390초/70°C·냉각 기준은 변경하지 않는다.

실제 공유 바이너리 H/F/R·서버·모델과 요청 fixture는 재사용한다. 네 F/R 자산의 해시는 동일해야 하며 관리자 설치는 보호된 원래 inode를 하드링크한다. 기존 정책 카운터를 초기화하거나 무한 quota로 변경하지 않는다.

## 최종 실행 경로

새 사전등록은 `policy-directions-20261203/broker-install-contract-repair-20261203/ready`다. 소스 commit 후 `sealed-assets`와 protocol을 새로 생성하고 공식 **--check만** 실행한다. 정확한 HEAD/manifest/broker SHA와 마지막 check는 protocol/manifest/checks를 기준으로 확인한다. 이전 봉인은 변경하지 않는다.

사용자는 일반 터미널에서 아래 한 명령을 실행한다.

```bash
bash /home/chan/projects/llama-scheduler/new-a-workspace/state/integration-v2/policy-directions-20261203/worktree/new-a-workspace/scripts/new-a-policy-research.sh --protocol /home/chan/projects/llama-scheduler/new-a-workspace/state/integration-v2/policy-directions-20261203/broker-install-contract-repair-20261203/ready/protocol.json
```

사전검사 → 필요한 전경 sudo 갱신 → 실제 설치 admission checkpoint → 기능8 → 탐색16 → 조건 충족 시 확대9/독립확인18 → 분석/정리 순서다. 실제 요청은 재시도하지 않으며 최초 오류에서 다음 방문을 중단한다. 초기 설치 후 제한된 고정 broker의 `sudo -k -n` 경로를 사용하고 측정 중 암호를 기다리지 않는다. 일반 앱은 비차단 관측만 한다.

정상 표시: 설치 시 `POLICY_RESEARCH_INSTALL_CHECK`의 PASS 후 `POLICY_RESEARCH_INSTALLED_FINITE 52 carried=1`; 연구 종결은 선별 결과에 따라 `RESEARCH_ALL_STAGES_AUDITED` 또는 후보 중단 상태와 cli0/tee0이다. 모든 단계를 수행하지 않은 상태를 전체 완료로 보고하지 않는다. 실패 시 새 ready/console, admin JSON, attempts, root installation-check.json의 실제 첫 reason/expected/observed/stdout/stderr/정리 오류를 확인한다. 실패 시 자동 재개하지 않는다.

필수 실행 전 여유794820608 bytes·빌드 포함828375040 bytes, 권장2GiB 기준을 유지한다. 실제 여유는 final check의 disk.json에서 다시 기록한다. 최대51방문 약147분 추정(추가 냉각/설치에 따라 변동), 누적9시간 상한이다. 실제 관리자 갱신·새 root 입장·verifier·BPF attach·추론·성능은 **NOT_RUN**이다.

## 사전검사 영수증

구현 커밋 `b4ff23b1b2afc37e1536f39a96787174f8d6c218`의 clean HEAD에서 새 sealed-assets를 생성했다. ELF의 실제 root/rule/H/F/R/server/marker/kernel/boot/limit52/initial1을 manifest와 대조했다. 공식 `reviewed-preflight --check`는 `H_PREFLIGHT_PASS_NO_LOAD`, `RESEARCH_NONPRIVILEGED_PREFLIGHT_PASS`, cli0/tee0이다. 일반 Codex/Firefox는 비차단으로 관측됐다. 실제 설치/Loader/요청은 시작하지 않았다.

- 새 manifest SHA256: `f487ac492fe52aaaa6ed078d3eb21677c57b6a76ef5c1505873211482d86e2aa`
- 새 broker SHA256: `b378b5a51da9bffbe0570edacffd4a585153d38c2c889ba4fc1d3cff75d1d0dc`
- 새 installer SHA256: `694b72c6aa61a2a9c93f4558382067f71c07c5e59108e78e66b6652567411035`
- 준비한 새 namespace: `/usr/local/libexec/llama-scheduler/npr-536b7792d9d9400f8e6b1dce1114cd40` (현재 미설치)
- 준비 당시 실제 여유3670646784bytes, 부족량0; 실제 payload2829070bytes다.

이 문서 영수증 커밋 후 최종 ready를 새로 봉인하고 그 HEAD로 공식 --check를 다시 수행한다. source/manifest/payload는 그대로이고 문서 영수증만 추가된다. 최종 실행 HEAD는 ready/protocol.json, 빌드 source HEAD는 manifest의 controller_head_at_build를 따른다. 기존 두 실패 계약은 수정하지 않는다.
