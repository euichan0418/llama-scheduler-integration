# 통합 NEW_A H 실제 단일 터미널 기능 검증 감사 (2026-12-02)

사용자가 일반 터미널에서 수행한 **실제 통합본 H 정상 경로 1회**의 저장된 증거를 읽어 검증했다. 최종 출력은 `H_ONE_TERMINAL_FUNCTIONAL_PASS`다. 이 감사에서는 sudo, 설치, 커널 load/attach, 추론 또는 새 성능 실험을 실행하지 않았다. 정책·Loader·서버·요청 제어 코드는 변경하지 않았다. 공개용 [감사 JSON](NEW_A_PREFILL_GATE_FUNCTIONAL_VALIDATION.json)에는 원시 응답·PID·cookie·개인 설치 경로를 포함하지 않았다.

`NORMAL_PATH_FUNCTIONAL_VALIDATION=PASS`는 아래 호스트·소스·빌드·순차 요청 범위에 한정한다. **성능 우위·일반 안전성 승인·오류 복구 검증이 아니다.** 독립 연구의 `STRICT_ACCEPTANCE=FAILED`, `safety_verdict=FAIL`, `OVERHEAD_REVIEW_REQUIRED`와 통합 결과의 `integrated_safety_acceptance=NOT_EVALUATED`, `performance_claim=NOT_EVALUATED`를 유지한다.

## 실제 실행과 자산의 대응

- 실제 실행 브랜치: `feature/new-a-prefill-gate`.
- 실제 실행 커밋: **`5e1c4e8ffc93b294d12bdd95a6d2e3e2b29ccf8b`**. 실패했던 `43fa7e4`의 성공으로 기록하지 않는다. 이번 후속 문서 commit은 실행 커밋과 별개다.
- 원 저장소를 보존한 별도 worktree: `new-a-workspace/state/integration-v2/h-integration-20261202/worktree`.
- 커널 `7.0.0-44-generic`, Intel Core i5-1240P. engine build ID `55eed56072c2eb60a9f8f256f3bd3bccd62f101cc14680a58439c513272f4b6a`, engine source revision `a7ec61c1e724bdb8199abbc0d91b613d4e8048a6`, OpenMP/all-markers. controller revision과 재사용한 engine revision을 구분한다.

| 자산 | SHA256 |
|---|---|
| llama-server | `b3273d5d66a827f5d9ba4ae3567979e01da05f1e6bdb50137497c0260ef59293` |
| H BPF | `b6f34b9517b24bf8309409f8632177970f239ae7f643313c7553d13d22b210b6` |
| Loader | `ae84f3870db182f05b27d40c3e452c3b81358c8e802adbdf4c190722a202434a` |
| selected child | `42120d6d13092ff62dc8f248b8f6a3f3900517b7dbc506914883dde9d92d624c` |
| marker DSO | `13a475dfd4c9ea0b11a5c7d8e42787db666545578399c7ba23aec51bfa053a3a` |
| decode DSO | `5fc0a050e20d683a59f5ea5791ea78d1b3251e7bf12c22a87dcb6f948c30cf3c` |
| Frozen GGUF | `f3bdf9cf31dee4b57ae4e455a1cb0d01b5c2c1b50d72d3112141c195506c2840` |

실제 실행은 기존 native bytes를 재사용하고 controller receipt만 갱신했다. 초기 영수증 SHA256 `5ca5cf87217a55d1adb0faf6b7f2fc2199f822a3d4bd5db9aff0e5fabb1ca605`는 root 백업으로 보존됐다. 새 root·staged receipt·checkpoint manifest SHA256은 모두 `37450208dea2dacdd130cb67e019a8d84817aef78514131f00feac356feb8fc1`이다. 초기 `identity.json`의 이전 manifest hash를 새 설치 hash로 잘못 읽지 않는다. 새 영수증의 모든 source seal을 실제 실행 커밋의 Git blob 및 현재 동일 제품 소스와 대조했다. 11개 native/engine 자산의 해시와 alias, 현재 BTF·서버 호출 계약도 공식 읽기 전용 검증으로 확인했다.

실제 Loader 로그의 H object hash, 중복 없는 12개 program ID/BTF ID, 해당 서버를 대상으로 한 `H_PROBES_READY`, 선택 child 등록, partial enable, terminal state, 정상 disable을 공식 `verify_loader()`로 다시 확인했다. 서버의 각 라이브러리 snapshot은 봉인된 project DSO hash·OpenMP·모델 매핑과 일치한다. 이는 설치 파일 존재만을 확인한 결과가 아니다.

## 실행 조건과 준비 상태

| 항목 | 저장된 실제 조건 |
|---|---|
| Compute / Batch / HTTP / parallel | 4 / 8 / 8 / 1 |
| Runtime | unified-conservative / phase-fixed / roles / scalar / mixed off |
| affinity | `0,2,4,6,8,9,10,11` = P 대표 4 + E 4, P SMT 미선택 |
| context / batch / ubatch | 8192 / 512 / 256 |
| GPU / speculative | 0 layers / none |
| warmup | 서버 내장 warmup off, 명시적 요청 2회 후 측정 1회 |
| sampling | seed 424242, temperature 0, ignore_eos true, stream false |
| 전원 | AC, no_turbo=1, powersave governor, EPP/performance profile |
| 선택 CPU 주파수 제한 | P 400–1700 MHz, E 400–1200 MHz |
| 환경 기록 | 48 host 표본, 최고 기록 65°C, 기준 대비 설정·throttle counter 변화 없음 |
| FULL Guard | 65 표본, failures 0, kernel log 열림, kernel records 2 |

CPU 번호는 이 호스트에서 관측한 결과이며 제품 상수가 아니다. `intel-hybrid-auto`가 실제 allowed/online·P/E·물리 코어를 검증했다. worker snapshot은 시작 시 19개, 각 요청 후 15개이며 모든 기록에서 SCHED_EXT(7)와 동일 affinity였다. 표본 사이의 모든 순간·모든 단명 태스크까지 관찰했다고 주장하지 않는다. 별도 외부 부하를 추가한 실험은 아니지만, 일반 시스템의 CPU 부하가 항상 0이었다는 뜻은 아니다.

Loader ready는 선택 child를 받을 준비이고 HTTP ready와 별개다. 저장된 health 기록은 **정상 model-loading 503 34회 → 200 READY 1회 → 첫 ARM** 순서다. 이번에는 로딩 중 서버를 종료하지 않았으며 제품 초기화 수정이 실제 모델 경로에서 동작했다.

## 요청 제어와 H 활성화

| 요청 | 세대 | ARM ACK | DISARM ACK | Prefill enter/return | Decode enter/return |
|---|---:|---|---|---:|---:|
| warmup-1 | 1 | status 0 | status 0 | 2 / 2 | 127 / 127 |
| warmup-2 | 2 | status 0 | status 0 | 2 / 2 | 127 / 127 |
| measured | 3 | status 0 | status 0 | 2 / 2 | 127 / 127 |

각 ACK의 ABI·세대·등록 TGID·start ticks·exe identity는 일치한다. 모든 경계에서 gate=0/call_depth=0, DISARM 뒤 armed=0이다. STOP ACK는 세대 3/status 0/stopped=1이다. 최초 ARM 전 inactive enter/return 1/1도 오류 없이 닫혔다. 최종 합계는 ARM/DISARM/STOP=3/3/1, Prefill=6/6, Decode=381/381, first_error/last_error/error_count/fault_event=0이다. 요청별 함수 호출 수 127과 생성 토큰 수 128은 서로 다른 계수다.

정책 lifetime counter는 Prefill X 시도 63,692회, 성공 28,801회다. 나머지 34,891회의 idle 선택 실패에서 D로 돌아가는 것은 정상 경로다. 성공 횟수는 CPU 선택 시점의 idle 확보이며 성능 이득이나 CPU 체류시간이 아니다. Decode·inactive X counter는 0이지만 해당 필드에는 증가 코드가 없어 **독립적인 음성 계측 증거로 사용할 수 없다**. 실제 scope의 근거는 검토된 gate 분기, 오류 없는 호출/세대 대응, 양수 Prefill 선택 계측의 조합이다.

H는 유효 Prefill 호출 중 등록 서버 TGID에 적용된다. 배치 전용 OS TID만 식별하지 않으며 같은 프로세스 보조 태스크도 포함될 수 있다. Decode·비활성·X 선택 실패에서는 D 선택을 유지한다. 이미 큐에 들어간 작업·진행 중 선택을 취소하지 않고 Prefill/cache 잔여 효과도 배제하지 않는다. per-CPU counter의 CPU 열은 callback 실행 CPU이며 선택 목적지·P/E 체류 비율이 아니다. 선택 mask 밖 callback CPU의 계수만으로 worker mask 위반이라 판정하지 않는다. 실제 mask/tracking/drop/export 오류는 모두 0이었다.

## 출력·토큰·캐시

3개 응답 모두 완료(limit stop), 입력 평가 920/출력 128 tokens, prompt_n=920/predicted_n=128, truncated=false다. 응답 prompt는 동결 fixture에 서버의 BOS 표현만 추가된 형태다. sampling 설정을 실제 응답과 대조했다. `cache_prompt=false`, `n_cache_reuse=0`, 세 응답의 `timings.cache_n=0`으로 입력 캐시 미사용을 확인했다. `tokens_cached=1047`은 요청 종료 시 slot에 남은 cache 상태로, 이번 입력을 재사용했다는 뜻이 아니다.

세 출력 문자열 SHA256은 모두 `bd0d3815332e9aed95755e9016c64ccd461167ed7358bdf9098356c3a28c1067`이다. 이 실행 내 deterministic text 일치이며 외부 golden 출력과의 일치는 NOT_VERIFIED다. fixture가 return_tokens=false이므로 생성 token-ID 배열은 NOT_AVAILABLE다. 완료·토큰수·동일 문자열을 넘어 token-ID 동일성을 주장하지 않는다.

## 저장된 시간과 성능 해석

| 역할 | 순수 HTTP ms | 제어 포함 완료 ms | Prefill ms | Prefill tok/s | Decode ms | Decode tok/s |
|---|---:|---:|---:|---:|---:|---:|
| warmup-1 | 17926.343033 | 17928.671063 | 11566.741 | 79.5384 | 6353.325 | 20.1469 |
| warmup-2 | 17666.617071 | 17668.484680 | 11498.342 | 80.0115 | 6162.459 | 20.7709 |
| measured | **17555.058659** | **17556.759805** | **11461.657** | **80.2676** | **6087.468** | **21.0268** |

HTTP는 제품 `request()` 안의 POST 연결부터 response body/JSON 읽기 완료까지 실측한 wall time이며 모델 로드·서버 기동·선행 warmup을 포함하지 않는다.제어 포함 시간은 ARM/DISARM ACK와 해당 요청의 응답 검증·증거 저장까지 포함하는 상위 경계이며, 이후 worker/library snapshot과 STOP은 포함하지 않는다. Prefill/Decode는 서버 응답의 timings다. HTTP 17.555059초와 Prefill+Decode 17.549125초는 측정 경계가 다르며 차이를 순수 스케줄러 비용으로 해석하지 않는다.

측정 요청의 전체 생성 처리량은 `128 / 17.555058659 = 7.291346 tok/s`다. Decode tok/s와 다르다. 요청별 서버 Process CPU Time, 요청별 Migration, phase별 P/E 실행 비율은 **NOT_AVAILABLE**다. lifetime BPF runtime/migrations를 요청 구간의 CPU clock이나 P↔E 이동으로 바꾸어 쓰지 않는다. 외부 observer는 OFF지만 FULL Guard·uprobe·제어 비용은 분리되지 않았다.

측정 표본은 **n=1**이며 두 warmup을 반복 측정으로 합치지 않는다. 대조군·구간·확증 통계가 없고 Linux/D 대비 개선이나 Decode 동등성을 판단할 수 없다. 과거 독립 연구 수치와도 동일 서버·HTTP/context·계측 조건의 성능 비교로 취급하지 않는다.

## 정상 종료와 남은 검증

| 항목 | 감사 결과 |
|---|---|
| 최초/후속 오류 | primary_error/product_failure 없음, cleanup_errors 빈 배열 |
| 직접 관리 stage 종료 | 초기 인증·receipt 갱신·prepare·두 preflight·Loader·tee·controller 모두 0 |
| STOP/terminal | gate=0, armed=0, stopped=1, call_depth=0, 오류 0 |
| decode call links | attach 2 / close 2 / error 0; marker/struct_ops와 다른 계수 |
| 제품 Cleanup | PASS, errors 없음, Loader 정상 unregister/disable |
| 소유 프로세스·제어 socket | 저장된 서버·Launcher·root peer·supervisor·stage PID 부재 및 socket 부재를 읽기 전용 재확인 |
| 최종 및 감사 시 sched_ext | disabled |
| 전역 link/FD inventory | **NOT_VERIFIED**; 비특권 `bpftool link show`는 Operation not permitted |
| 내부 서버/Launcher 숫자 wait status | **NOT_AVAILABLE**; controller exit 0을 개별 wait status로 바꾸지 않음 |
| sudo | 최초 전경 인증/receipt 갱신 성공. 만료 후 재인증은 **NOT_RUN** |
| 실제 오류·Ctrl+C·timeout Cleanup | 이번 정상 실행에서 **NOT_RUN**; 과거 모의 시험과 구분 |

Loader가 먼저 0으로 종료됐을 때 소유자는 controller drain을 기다렸고 controller도 0으로 끝났다. 저장 이벤트에 추가 SIGNAL은 없었다. process exit에 따른 FD 해제·명시적 link cleanup과 전역 누수 부재 증명은 구분한다. disabled만으로 전역 Cleanup PASS를 선언하지 않는다.

## 증거·재검산·보존

원 저장소 기준 성공 증거는 `new-a-workspace/state/integration-v2/h-startup-repair-20261202/ready/attempt/`다. `identity.json`, `controller-receipt.json`, `controller-update-complete.json`, `supervisor-result.json`, `events.jsonl`, checkpoint의 `summary.json`, 3개 response, 7개 ACK, `h-control-complete.json`, `scheduler-stats.json`, `loaded-object-identity.json`, `loader.log`, worker/library/host/health snapshot과 `cleanup.json`을 대조했다.

로컬 재검산 절차·49파일 SHA256 seal·파생 요약은 별도 ignored 경로 `new-a-workspace/state/integration-v2/h-functional-success-audit-20261202/{audit.py,successful-attempt-seal.json,audit-result.json}`에 있다. 원 PC에서 다음은 저장 증거와 자산만 읽으며 sudo/load/추론을 실행하지 않는다.

```bash
python3 new-a-workspace/state/integration-v2/h-functional-success-audit-20261202/audit.py
```

감사 script는 파일 seal → 실제 commit/source/native/receipt/model → 공식 `verify_bundle`/`server_contract`/`validate_terminal`/`verify_loader` → 7 ACK identity/세대 → fixture·응답·시간·worker·library·host → scoped 종료 → 보존 seal 순으로 검증한다. 공유 JSON은 이 결과의 공개 가능한 필드만 포함한다. 로컬 원시 증거는 팀원 checkout의 실행 의존성이 아니다.

43fa 실패 attempt와 그 cleanup FAIL, 이전 A-only 체크포인트, 기존 연구 결과는 수정하지 않았다. 원 작업 트리의 기존 13개 미커밋 파일도 이전 SHA256과 같다. 이번 commit에는 문서·작은 요약 JSON만 포함하며 모델·바이너리·대용량 raw·개인정보를 넣지 않는다.

팀원 실행 절차는 [기본 안내](NEW_A_PREFILL_GATE.ko.md)의 빌드/설치와 아래 단일 터미널 준비 절차를 따른다. 이미 소비한 성공 attempt나 이전 ready/run.sh를 재실행하지 않는다. 향후 실제 실행은 새 승인·새 configuration·새 output을 사용하고, 다른 커널/BTF·서버·토폴로지는 별도 검증해야 한다. Draft PR과 기존 정책 복귀 경로를 유지한다.
