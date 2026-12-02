# NEW_A H: 호출 구간으로 제한한 Prefill 정책 통합

이 기능은 **명시적으로 선택하는 제한된 단일 요청 기능**이다. 기본 Linux/observe/Neutral/Prefill-Pcore 경로와 AMD/Intel 자원 선택은 유지한다. 2026-12-02 실제 커밋 `5e1c4e8ffc93b294d12bdd95a6d2e3e2b29ccf8b`에서 관리자 controller receipt 갱신·BPF load/attach·워밍업 2회/측정 1회·정상 STOP을 통과했다. [실제 기능 검증 감사](NEW_A_PREFILL_GATE_FUNCTIONAL_VALIDATION.ko.md)에 자산 식별과 남은 검증을 기록했다. 성능 우위와 일반 안전성 승인은 입증되지 않았으며 Draft PR을 유지한다.

## 출처와 선정 근거

독립 연구 HEAD는 `59abec45fe0919de20550ce7cdcf363d9f7bbe5a`, 최종 캠페인은 `standalone-hdql-provenance-path-repair-20261201T144200Z-6d135a54`다. 최종 계약은 `preparations/20261201T144248Z-878b8189/formal/campaign.json`, 분석 접두는 `formal/analysis/20261201T184118Z-a59e0706`이다. 파일 수정 시각이나 후보 이름으로 선택하지 않았다.

계약의 H 객체는 `df16673492b8192dc35ac44e3a156e2b94060953c4da23ce0d586fffe83922cb`, Loader는 `21a5bc813ff77976d9bdba6860637649e391d6e860b84ec33b05015f01a6d07c`다. 계약이 가리키는 원본 H BPF 소스의 SHA256은 `137df2edd674a60fe7fcc74bd5e40744abb69e7f2742dfee96896c36a7292696`이다. 이 소스를 그대로 `hybrid/native/h.bpf.c`로 가져왔다. H 상태기계·채널 ABI·identity 함수도 봉인된 구현에서 가져왔다. 제어 계층의 적응은 아래에 별도로 기록한다.

최종 준비 소스 108개 해시, H/D 객체와 Loader 해시, 성공 state가 가리키는 기능 8세션·성능 32방문, 개별 원시 재검증 JSON, 응답 해시, 방문 seal과 Cleanup을 대조했다. 상세 경로·해시·요약은 [research-provenance.json](../tools/integration_v2/hybrid/research-provenance.json)에 있다. 외부 연구 저장소는 출처이며 실행 의존성이 아니다.

독립 연구는 같은 Frozen 서버·모델, 입력 920/출력 128 tokens, Compute 4/Batch 8, parallel 1, P4+E4, 워밍업 2회/측정 1회였다. H/D/Q/L 8블록이며 각 정책이 각 실행 위치에 두 번씩 등장했다. 외부 관측기와 BPF runtime statistics는 OFF였다. Linux는 이 장기 비교에 없었다.

| 정책 | 제어 포함 완료 평균 ms | 순수 HTTP 평균 ms | Prefill ms | Decode ms | 서버 Process CPU s |
|---|---:|---:|---:|---:|---:|
| H | 18411.085039 | 18406.679648 | 12615.069750 | 5785.448250 | 109.332464 |
| D | 18418.176910 | 18416.693534 | 12646.360000 | 5764.084375 | 109.455293 |
| L | 18426.357597 | 18424.867196 | 12637.657500 | 5781.045875 | 109.445712 |
| Q | 18515.005276 | 18512.861095 | 12647.336250 | 5859.252875 | 109.623898 |

| H-D | 대응 평균 차이 ms | 95% 구간 ms | 승/무/패 (짧은 시간 우세) |
|---|---:|---|---|
| 제어 포함 완료 | -7.091871 | [-134.366096, +120.182354] | 6/0/2 |
| Prefill | -31.290250 | [-52.561626, -10.018874] | 7/0/1 |
| Decode | +21.363875 | [-89.057331, +131.785081] | 3/0/5 |

이 구간은 원 분석기의 대응 차이 Student t 구간(df=7, critical=2.364624251)이다. bootstrap 구간으로 바꾸어 부르지 않는다. H는 사전 선정 규칙인 전체 8블록 **관측 평균 1위**에 따라 선택됐다. H-D 우위 판정은 `INCONCLUSIVE_CRITERIA_NOT_MET`다. 완료시간은 7번 또는 8번 블록을 제외하면 평균 차이 부호가 바뀐다. Prefill 차이 방향은 모든 한 블록 제외 분석에서 유지됐다. Decode 비열등 한도는 미설정이며 유지·동등성은 입증되지 않았다. 탐색적 다중 비교 결과를 전역 우위로 해석하지 않는다.

기존 판정 `STRICT_ACCEPTANCE=FAILED`, `safety_verdict=FAIL`, `OVERHEAD_REVIEW_REQUIRED`를 유지한다. 기능 성공과 안전성 승인, 평균 1위와 확증적 우위는 각각 구분한다. Linux 우위나 D 대비 확실한 우위를 주장하지 않는다. Process CPU는 root broker/controller를 제외한 서버 전체 스레드 clock이다. Migration은 양 경계에서 안정적으로 연결한 TID의 계상값이며 전체 태스크·phase별 P/E 이동·체류시간을 뜻하지 않는다.

기존 분석기는 파일 저장 후 반환값의 `status` 필드 접근에서 표시 오류를 냈다. 저장된 JSON/Markdown/CSV와 개별 재검증 자료를 읽어 확인했으며 실험을 반복하거나 과거 계약·실패 판정을 수정하지 않았다. 이 통합 CLI는 해당 research dispatcher를 호출하지 않는다.

## 정책 의미와 연결

| 구성 | 현재 연결 |
|---|---|
| D 부모 | 직접 PID 읽기와 P representative -> E -> P SMT 선택. Shared/Local DSQ, slice, weighted-vtime, affinity/online/idle claim 유지 |
| H Prefill | 등록 identity·요청 세대·활성 계산 호출이 유효할 때만 `try_previous_e_idle()`을 먼저 시도 |
| Decode/비활성/X 실패 | D 선택. Q enqueue 변경, L tier 내부 우선순위, 산술 A 후보는 추가하지 않음 |
| 호출 경계 | scalar `llama_scx_phase_v1`, `llama_decode_with_options` 진입 uprobe와 복귀 uretprobe |
| Loader | 지정된 root 소유 engine과 BPF 해시, DSO inode/매핑, 선택 child/TGID/UID·pidfd·start ticks 확인 |
| 요청 소유자 | 일반 사용자 `h-run`이 워밍업 각각과 측정 요청에 ARM/DISARM, ACK, 세대·identity·잔류 호출을 확인 |
| 종료 | STOP ACK 후 서버를 종료·회수하고 제어 FD 종료. Loader가 선택 대상과 link·FD를 정리하고 disabled 복구 확인 |

마지막 phase 분류와 활성 호출을 분리한다. marker 없는 연속 Prefill 호출은 처리하지만, 첫 Decode 이후 같은 요청에서 X를 다시 열지 않는다. UNKNOWN/MIXED, 잘못된 순서·identity·세대·중첩·복귀는 gate를 닫고 오류를 고정한다. X idle 선택 실패 후 D로 돌아가는 것은 정책의 정상 경로다. 신호·identity 오류로 D fallback한 실행은 정상 H 표본으로 인정하지 않는다. 호출 복귀와 DISARM 확인 전에 다음 요청을 시작하지 않는다.

gate는 **CPU 선택 시점**의 등록 TGID 범위다. 배치 전용 OS TID를 판별하지 않는다. OpenMP 4/8 팀은 워커를 공유하며 보조 태스크도 TGID 범위에 포함될 수 있다. 전환 이전의 Local/Shared DSQ 항목이나 진행 중 선택을 취소하지 않는다. Prefill의 배치·cache 영향이 Decode에 남을 수 있다. D와 같은 CPU 선택 결과가 D와 같은 실행 비용을 뜻하지 않는다.

### 제어 계층에서 적응한 부분

- 실험 PC의 CPU 번호·possible CPU 수를 제거하고 기존 Integration V2 `guard_domain.h`를 재사용했다. owner UID/start ticks/allowed, online/possible, 선택 mask, FULL Guard와 read-only kernel log 검사를 유지한다.
- 객체·서버·DSO는 새 제품 namespace의 root 소유 자산으로 검증한다. 원 연구 broker, `/opt/new-a-*`, 사용자 전용 sudoers, NOPASSWD 설정을 이식하지 않았다.
- 설치 manifest는 마지막에 생성하며 자신의 hash를 포함하지 않는다. Loader에는 engine/BPF hash만 들어가고 Loader 자신의 최종 hash/manifest hash는 들어가지 않는다. SONAME의 상대 symlink 체인은 봉인한 bin 내부 파일로만 연결한다.
- 오류 후 client를 재사용하지 않는다. 최초 요청 오류와 후속 DISARM·cleanup·증거 저장 오류를 함께 남긴다. 실패·완료 checkpoint 재실행은 exclusive 시작 receipt로 차단한다.
- 제품 client는 SO_PEERCRED로 제어 peer의 UID=0을 확인한다. 비특권 mock에서만 기대 UID를 현재 테스트 계정으로 명시한다. Loader 쪽의 일반 사용자 peer UID·선택 child 등록 검사도 유지한다.
- 실제 모의 프로세스 시험에서 STOP 후 `/proc` 소멸과 pidfd 종료 통지 사이의 경쟁으로 종료 코드 71을 재현했다. 소유자는 서버 회수 뒤 제어 FD를 닫는다. Loader는 깨끗한 STOP·gate 닫힘·호출 없음 상태에서만 동일 pidfd를 최대 기존 poll 간격(1초) 기다린다. pidfd가 종료되지 않으면 identity 실패를 계속 거부한다. BPF 선택/DSQ 알고리즘은 바꾸지 않았다.

## 지원 경계와 Runtime 차이

새 경로는 검토한 통합 소스의 **CPU OpenMP / parallel 1 / 순차 단일 요청 / phase-fixed / roles / scalar / mixed off**만 받는다. 단일 서버 안에서 워밍업 2회와 측정 역할 1회를 제어한다. 서버를 임의 클라이언트에게 열어 H 적용을 주장하는 serve 모드는 제공하지 않는다. loopback과 세션별 API key를 쓰고 key는 증거·Git에 기록하지 않는다.

기존 state-only 서버에는 scalar marker가 없어 명시적으로 거부한다. 새 all-markers 빌드는 기존 Frozen·GGUF·GGML 소스를 수정하지 않는다. 통합 서버의 marker -> 계산 호출, `llama_decode()` -> `llama_decode_with_options`, CPU graph의 동기 실행과 OpenMP 합류를 읽어 확인했다. scalar에서는 trace run_id=0이며 trace scope가 비활성이다. 전체 서버 source tree, 빌드 manifest, 실제 symbol을 검사하고 검토되지 않은 서버는 차단한다. 임의 revision·GPU 비동기 실행·MIXED·동시 요청 지원은 주장하지 않는다. 위 실행 커밋·호스트에서 실제 probe/호출 대응을 확인했다. 다른 서버·커널·실행 모드로 이 검증을 확대하지 않는다.

기존 통합 R/E 등 userspace 코드는 유지하며 기존 실행기의 semantic compute profile, Q4/Q6 설정과 roles 경로를 사용한다. H는 state-v2 수신 대신 원 연구의 scalar+호출 경계 계약을 쓰는 별도 명시 모드다. 원 장기 비교와 통합 서버는 동일 바이너리가 아니다. 원 비교의 성능을 새 통합본 성능으로 전용하지 않는다.

원시 command.json에서 독립 연구는 HTTP threads 2/context 2048이었고, 새 통합 경로는 기존 통합 실행기의 HTTP threads 8/context 8192를 유지한다. parallel은 양쪽 1, batch/ubatch는 양쪽 512/256이다. 새 기능 시험의 시간 값은 제어·검증·증거 저장 비용도 포함하므로 과거 장기 비교와 동일한 성능 실험으로 취급하지 않는다.

자원 선택은 기존 `intel-hybrid-auto`, `intel-4-8`, `intel-fixed6` 등 resolver를 사용한다. P/E 판별은 실제 CPUID·물리 코어·SMT·online/allowed mask에 따른다. H에는 검증된 P와 E 선택 집합 및 서버 범위 밖 제어 CPU가 필요하다. 모델별 CPU ID를 넣지 않는다. 다른 Hybrid CPU는 구성/native 선택 시험 범위이며 실제 커널 검증은 호스트별로 남는다. AMD의 기존 모드는 그대로 두고 H 경로에서는 Intel Hybrid 이외를 거부한다.

HTTP threads는 기존 8을 유지하고 parallel만 명시적으로 1로 제한한다. 현재 fixture는 동결된 920/128 요청, seed 424242, temperature 0, prompt cache off다. strict topology/affinity, 실제 worker SCHED_EXT와 시작 로그, 로드한 project DSO/OpenMP/model 매핑을 검증한다. state/worker debug 로그나 기존 parallel-8 expected-configuration schema를 H에서 조용히 무시하지 않고 거부한다.

## 비특권 빌드와 검사

전제 도구는 기존 CPU 빌드 도구, clang/LLVM, bpftool, libbpf/libelf/zlib 개발 헤더와 현재 커널 BTF다. 초기 비특권 구현 단계에서는 관리자 설치를 실행하지 않았다. 이후 사용자의 실제 실행에서 설치 자산과 controller receipt 갱신을 확인한 결과는 별도 실제 검증 보고서에 있다. 팀원 환경에 도구가 없다면 관리자에게 기존 저장소 설치 절차로 준비를 요청한다. 새 커널·bootloader·systemd 설정은 필요하지 않다.

아래 단일 터미널 안내의 별도 clone으로 브랜치를 받은 뒤 저장소 루트에서:

```bash
bash new-a-workspace/scripts/integration_v2.sh test
bash new-a-workspace/scripts/integration_v2.sh h-test
engine="$PWD/new-a-workspace/state/integration-v2/h-engine"
bundle="$PWD/new-a-workspace/state/integration-v2/h-bundle"
bash new-a-workspace/build.sh --build-dir "$engine" --backend openmp --markers all --jobs 2
bash new-a-workspace/scripts/integration_v2.sh h-build --build-dir "$engine" --output "$bundle"
bash new-a-workspace/scripts/integration_v2.sh h-check --bundle "$bundle" \
  --output "$PWD/new-a-workspace/state/integration-v2/h-static-check.json"
```

기존 사용자 변경이 있는 checkout에서는 임의 switch/복원을 하지 말고 별도 clone 또는 worktree를 사용한다. 출력 경로가 이미 있으면 새 이름을 선택한다. 기존 실패·완료 디렉터리를 삭제하거나 덮어쓰지 않는다.

`h-build`는 컴파일만 한다. `h-check`는 D의 공통 8개 콜백의 명령/재배치 동일성, PARTIAL flags=8, 12개 프로그램과 mmap 가능한 400-byte H state를 libbpf **open-only**로 확인한다. verifier/load/attach 성공을 뜻하지 않는다. 소스·engine·kernel/BTF가 달라지면 재빌드한다.

기존 AMD/일반 CPU용 `test`에는 H의 libbpf 개발 의존성을 추가하지 않았다. H를 사용할 때는 별도 공식 `h-test`도 실행한다. `h-test --output 새파일.json`으로 기계 판독 결과를 보존할 수 있다.

## 단일 터미널과 startup 수정

43fa7e4 실제 등록 뒤 health503을 치명적 오류로 처리해 정상 STOP 전에 종료된 문제와 수정 전후의 실제 사용자 공간 연결 재현은 [startup 수정 보고서](NEW_A_PREFILL_GATE_STARTUP_REPAIR.ko.md)에 기록했다. 기존 BPF/Loader 알고리즘은 유지한다. 새 공식 `h-once --configuration ... --output 새경로`는 필요한 controller receipt 갱신부터 owner 생존·foreground auth·실제 Loader ready·h-run·STOP/cleanup까지 관리한다. 등록 TGID가 준비됐다는 사실과 HTTP200으로 서버가 실제 사용 가능하다는 사실을 구분한다. 이후 실제 실행은 `H_ONE_TERMINAL_FUNCTIONAL_PASS`로 끝났으며 3개 요청의 ACK/호출/출력과 정상 Cleanup을 감사했다. 이전 실패 증거와 그 판정은 보존한다.

아래 A/B는 수동 진단 경로로 보존한다. 다른 터미널의 변수와 owner PID를 공유한다고 가정하지 않는다. 단일 터미널 경로와 동시에 실행하지 않는다.

## 관리자 설치와 최소 실제 기능 검증: 사용자 수동 실행 절차

다음 명령은 새 환경에서 검토 후 관리자가 **직접** 실행할 명령이다. 기존 PC에서의 실제 검증 결과가 팀원 환경의 설치·커널 성공을 보장하지 않는다. 설치는 `/usr/local/libexec/llama-scheduler/h-<bundle-id>`에 읽기 전용 자산을 만들며, 기존 설치를 덮어쓰지 않는다. 기본 시스템 라이브러리는 배포판의 root 관리 파일을 사용한다. 설치 실패 시 불완전 디렉터리는 증거로 남고 완성 manifest 없이는 실행하지 않는다. sudoers·비밀번호 저장·백그라운드 인증 갱신·자동 서비스는 없다.

```bash
sudo /usr/bin/env -i PATH=/usr/bin:/bin /usr/bin/python3 -B \
  "$PWD/new-a-workspace/tools/integration_v2/runtime.py" h-install --bundle "$bundle"

installation=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["install_root"])' "$bundle/h-manifest.json")
checkpoint="$PWD/new-a-workspace/state/integration-v2/h-functional-01"
bash new-a-workspace/scripts/integration_v2.sh h-prepare \
  --installation "$installation" --model "$HOME/projects/model.gguf" \
  --resources intel-hybrid-auto --profile unified-conservative \
  --policy phase-fixed --pool roles --transport scalar \
  --owner-pid "$$" --output "$checkpoint"
```

`h-prepare`는 비특권이며 로드·서버 실행을 하지 않는다. AC, 전원 설정, thermal throttle counters, 70°C 이하의 읽을 수 있는 coretemp, 512 MiB 여유 공간을 요구한다. 전원 설정을 바꾸거나 온도 기준을 완화하지 않는다. 이것은 kernel 43/44 6-arm 캠페인 재실행이 아니다.

**AGENTS.md 커널 로드 체크포인트:** 사용자 승인을 받은 뒤 Terminal A에서 생성된 정확한 명령을 수동 실행한다. 준비한 owner shell을 유지한다.

```bash
bash "$checkpoint/load.sh"
```

스크립트는 먼저 비특권 `h-preflight`로 disabled·owner·hash·환경을 재검사한다. 이후 전경 sudo가 필요하면 일반 터미널에서 비밀번호를 받는다. 인증 실패 시 attach/추론을 진행하지 않는다. root Loader는 깨끗한 환경과 480초 timeout으로 실행하고 verifier·kernel dump·종료 코드를 남긴다. Loader가 `waiting for selected child`를 표시한 뒤 Terminal B에서 `h-prepare`가 출력한 절대 checkpoint 경로를 사용한다:

```bash
# Terminal B: Terminal A에서 출력한 실제 경로를 사용한다.
checkpoint="$PWD/new-a-workspace/state/integration-v2/h-functional-01"
bash new-a-workspace/run.sh --h-prefill-gate --checkpoint "$checkpoint"
```

이는 기존 `integration_v2.sh h-run --checkpoint ...`와 같은 제품 경로다. 요청·ACK·세대·토큰수·deterministic content·worker·매핑·FULL Guard·link/Loader 종료·disabled 증거를 감사한다. host/power/thermal/worker 오류 시 중단하고 SIGINT/SIGTERM, 요청 오류, EOF, 서버 조기 종료에서 정리를 우선한다. host monitor는 1초 표본이므로 표본 사이 변화를 완전히 포착하지는 못한다. 비정상 cleanup이나 강제 종료는 성공으로 처리하지 않는다.

시작 receipt가 있으면 성공/실패에 관계없이 자동 재실행하지 않는다. `failure.json`, `cleanup.json`, `loader.log`, `loader-exit.txt`, raw response/control 파일을 보존한다. 같은 boot/source/build/model/환경과 disabled, 잔존 프로세스·link 정리를 별도로 검토한 뒤 **새 승인과 새 checkpoint**로만 재검증한다. cleanup 실패 중 sudo 재인증을 기다리지 않는다. root timeout/owner Guard를 우회하지 않는다.

서버 시작 전의 검증 실패처럼 일반 사용자 경로가 대기 중 root Loader를 정리할 수 없는 경우에는 Terminal A의 전경 Loader를 `Ctrl+C`로 종료하고 `cat /sys/kernel/sched_ext/state`가 `disabled`인지 확인한다. 남은 root 자산/link를 확인할 수 없으면 재실행하지 않고 관리자 감사를 요청한다. 이 경우도 cleanup PASS로 바꾸지 않는다.

`H_CONTROLLED_SINGLE_REQUEST_PASS`는 좁은 기능 검증 결과다. 과거 안전성 FAIL을 PASS로 바꾸거나 성능 우위를 선언하지 않는다. 이번 실제 실행의 verifier/load/attach·정상 종료 증거는 별도 감사 보고서에 있다. Global BPF link/FD inventory는 여전히 NOT_VERIFIED다.

## 기존 정책으로 복귀·비교

H를 사용하지 않을 때는 `--h-prefill-gate`를 붙이지 않는다. H 종료 후 disabled와 cleanup을 확인한 뒤 기존 `new-a-workspace/run.sh`의 Linux 경로나 기존 `prepare-scx --scheduler-policy observe` 절차를 사용한다. 그 명령에는 기존 parallel 8·state-v2 등의 계약이 그대로 적용된다. 기존 Neutral/Prefill-Pcore 경로도 바꾸지 않았다. H 요청 중 policy를 detach/attach해 교체하지 않는다.

D의 직접 PID 읽기는 H 부모에 들어 있으며 비활성/Decode 선택의 native 참조와 정적 공통 콜백 비교로 검증했다. 기존 observe는 E 통합본이므로 별도 연구 D binary와 동일하다고 부르지 않는다. `tests/reference`의 D/X는 의미 대조용이며 추가 제품 정책으로 자동 로드하지 않는다.

## 검증 범위와 남은 항목

비특권 검사는 실제 공유 H 상태 함수, BPF에서 추출한 실제 D/X/H 선택 함수, 실제 C mock Loader 프로세스·pidfd·SOCK_SEQPACKET·ACK, 실제 모의 HTTP 프로세스와 제품 요청/오류/cleanup 함수를 사용한다. 선택 입력은 서로 다른 topology, sparse CPU, affinity/online 제한, idle 확보 실패, fallback, gate 전환 경쟁을 포함한다. HTTP 프로세스는 LLM이 아니며 probe·SCHED_EXT·link 통계는 attach 대역이다. 모의 PASS를 실제 BPF나 추론 성공으로 표현하지 않는다.

검사 대상은 연속 Prefill, Decode 이후 비활성, 세대 초기화, UNKNOWN/MIXED·누락·중복·중첩, PID/TID/context 불일치, 취소/오류 반환, ACK 누락·EOF, 제어 단절, 실제 프로세스 종료, 첫 오류/정리 오류 보존, root asset hash·owner·symlink, source/BTF 불일치와 기존 AMD/Intel 회귀다. 결과와 빌드 기록은 [H 통합 검증 기록](NEW_A_PREFILL_GATE_VALIDATION.ko.md)에 정리한다.

저장 증거 감사에서 이번 호스트의 관리자 receipt 갱신·실제 load/attach·worker SCHED_EXT/affinity·세 요청과 정상 STOP을 확인했다. 실제 인증 만료 후 재인증, 오류/신호/timeout cleanup, 다른 커널·토폴로지·서버, 전역 link/FD inventory는 남는다. 성능 비교는 NOT_RUN이며 원 연구의 작은 전체 시간 차이를 통합 구현의 성능 우위로 전용하지 않는다.

## 팀원용 단일 터미널 configuration

새 checkout은 다음처럼 받는다. 기존 사용자 작업 트리에서는 임의 switch하지 않는다.

```bash
git clone --branch feature/new-a-prefill-gate --single-branch \
  https://github.com/euichan0418/llama-scheduler-integration.git llama-scheduler-h
cd llama-scheduler-h
```

위 비특권 빌드·h-check와 **관리자의 수동 h-install**을 먼저 완료한다. `h-once`는 첫 native 설치를 대신하지 않으며 설치가 없으면 거부한다. 저장소·커널/BTF·도구에 맞는 자산을 생성하고, 검증된 Frozen GGUF는 별도로 준비한다. 아래는 위 빌드 절차의 `$engine`/`$bundle`을 같은 터미널에서 설정했다는 전제의 **비특권 configuration 작성**이다. 새 터미널이면 각 경로 변수를 다시 지정한다.

```bash
engine="$PWD/new-a-workspace/state/integration-v2/h-engine"
bundle="$PWD/new-a-workspace/state/integration-v2/h-bundle"
model="$HOME/projects/model.gguf"  # 실제 Frozen 모델 경로를 지정
config="$PWD/new-a-workspace/state/integration-v2/h-once-config.json"
python3 - "$engine" "$bundle" "$model" "$config" <<'PY'
import json, os, pathlib, subprocess, sys
repo = pathlib.Path.cwd()
sys.path.insert(0, str(repo/'new-a-workspace/tools/integration_v2'))
import runtime
from hybrid import build, session
from hybrid.one_terminal import Product
engine, bundle, model, output = map(lambda s: pathlib.Path(s).resolve(), sys.argv[1:])
assert os.getuid() != 0, 'Use a normal-user terminal'
session.safe_boundary()
manifest = build.verify_bundle(bundle)
installation = pathlib.Path(manifest['install_root'])
build.verify_bundle(installation)
assert build.sha(installation/'h-manifest.json') == build.sha(bundle/'h-manifest.json')
build.server_contract(engine)
from intel_experiment import MODEL_SHA
assert build.sha(model) == MODEL_SHA
product = Product.__new__(Product)
product.runtime, product.manifest = runtime, manifest
effective = product.resource_configuration()
session.validate_mode(dict(effective, parallel=1))
value = dict(worktree=str(repo),
    head=subprocess.check_output(['git','rev-parse','HEAD'], text=True).strip(),
    branch=subprocess.check_output(['git','branch','--show-current'], text=True).strip(),
    engine=str(engine), bundle=str(bundle), installation=str(installation),
    manifest_sha256=build.sha(bundle/'h-manifest.json'), model=str(model),
    settings=session.host(effective['cpus'])['settings'], previous=None)
with output.open('x') as f:
    json.dump(value, f, indent=2)
    f.write('\n')
print('CONFIG_READY', output)
PY
```

configuration은 HEAD·branch·root/bundle receipt·model·전원 설정을 고정한다. 작성 뒤 checkout이나 전원 설정을 바꾸면 재사용하지 않는다. 경로가 이미 있으면 덮어쓰지 않고 새 이름을 정한다. `h-once`의 이번 승인 범위는 4/8·HTTP8·parallel1·P4+E4이며 다른 topology는 이 단일 검증 명령의 승인을 그대로 적용할 수 없다.

사용자가 해당 명령의 실제 관리자 실행·kernel checkpoint를 승인한 뒤 **일반 터미널에서 한 번** 실행한다. 전체 실행기를 sudo로 실행하지 않는다. 설정 경로는 방금 생성한 경로로 바꾸고 새 attempt 이름을 사용한다. 아래 3줄은 같은 터미널의 변수 의존 없이 실행할 수 있다.

```bash
bash new-a-workspace/scripts/integration_v2.sh h-once \
  --configuration "$PWD/new-a-workspace/state/integration-v2/h-once-config.json" \
  --output "$PWD/new-a-workspace/state/integration-v2/h-functional-team-01"
```

이 명령은 전경 sudo 인증, 필요한 좁은 controller receipt 갱신, 공식 prepare/두 preflight, Loader의 실제 ready, 공식 h-run의 warmup2/measured1, STOP/정리를 관리한다. native/서버/BTF 변경은 receipt-only 갱신으로 우회하지 않는다. 전원 설정을 변경하지 않으며 password·sudoers·백그라운드 인증 갱신을 저장·추가하지 않는다.

정상 완료 표시는 `H_ONE_TERMINAL_FUNCTIONAL_PASS`다. 새 output의 `supervisor-result.json`, `controller.log`, `checkpoint/{summary.json,h-control-complete.json,cleanup.json,loader.log,loader-exit.txt}`를 확인한다. 실패 시 자동 재시도하지 않고 동일 output을 보존한다. 최초 오류·제품 오류·후속 Cleanup 오류를 함께 확인하고 다음 실행은 별도 검토/승인한다. 기존 성공한 ready/run.sh와 attempt는 이미 소비됐으며 새 checkout의 검증으로 재사용하지 않는다.

## 새 Linux/D/H 대응 비교 준비

동일 통합 서버의 새 대응 비교는 [CDH 캠페인 안내](NEW_A_CDH_CAMPAIGN.ko.md)를 따른다. 정확한 D_PID_DIRECT를 별도 제품 소스로 연결했고 H 원본 정책·Loader는 유지했다. 기능6세션 통과 뒤 새6블록·18방문만 분석한다. 기존17.555059초와 독립 연구 표본은 합산하지 않는다. 현재 변경은 준비·비특권 검증이며 실제 sudo/새 broker 설치/새 C/D/H load·추론·성능은 NOT_RUN이다. 기존 H 단독 경로와 이 준비 캠페인의 검증 상태를 구분한다.
