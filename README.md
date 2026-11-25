# llama-scheduler-integration — Intel Integration V2

CPU-only LLM 추론의 userspace runtime과 Linux sched_ext scheduler를 통합한 연구 코드입니다.
이 저장소는 `euichan0418` 계정의 **독립 Private 저장소용 배포본**이며 GitHub Fork/PR 방식이 아닙니다.
원본 저장소와 팀원들의 기여·라이선스·Git 이력을 유지하고 Intel 호환성 수정 및 자동 resource 설정을 추가했습니다.

- 원본: [codinghuman0/llama-scheduler](https://github.com/codinghuman0/llama-scheduler), 기준 branch `integration-v2`
- 기준 및 Intel 측정 runtime commit: `2050ff940a38177405f0b00f858349a39209c65a`
- 공유 branch: `feature/intel-hybrid-auto`
- [최종 기술보고서](INTEL_4_8_INTEGRATION_VALIDATION_REPORT.md) · [자동 설정 사용법](new-a-workspace/docs/INTEL_HYBRID_AUTO.ko.md) · [공유용 숫자·identity·raw 경로](new-a-workspace/experiments/intel-4-8-validation-v1/published-summary.json)

## 기여와 라이선스

기존 통합본의 설계·구현·AMD 연구 결과는 원래 팀원들의 기여입니다. 이번 수정의 범위는
Intel resource 선택/전달, 검증·측정 harness, 합성 테스트와 보고입니다. 새로운 스케줄링 알고리즘을 주장하지 않습니다.

- `codinghuman0/llama-scheduler`: Base project와 Integration V2 통합 이력 및 기존 실험
- `hsju2021/llama.cpp-fork`: explicit compute profiles, pool/state-v2, serving 기능
- `euichan0418/new-a-llm-scheduler`: topology/CPUID, scheduler·guard·계측 기반
- R/E 수치 경로와 원래 GGML/llama.cpp 기여: 기존 source headers와 이력·NOTICE를 그대로 보존

[통합 기여 고지](new-a-workspace/experiments/team-integration-v2/NOTICE.md)와
[source pins](new-a-workspace/experiments/team-integration-v2/sources.lock.json)을 따릅니다.
루트/scheduler의 [GPL-2.0](LICENSE), runtime의 [MIT](new-a-workspace/src/llama/LICENSE),
[third-party notices](new-a-workspace/src/llama/THIRD_PARTY_NOTICES.md)를 유지합니다.
Private 공유가 원래 라이선스·기여자 고지를 제거하는 의미는 아닙니다.

## Intel 호환성 수정과 자동 설정

이전 portable placement 경로는 resource를 명시하지 않아 Intel에서도 `intel-fixed6`의 5/6을 선택했습니다.
명시적 `intel-4-8`, doctor/visit의 frozen configuration 비교 및 실제 server/worker 검증으로 이를 수정했습니다.
호환되지 않는 legacy `fixed6`를 4/8에 강제하지 않고 세 arm 모두 기존 `phase-fixed`를 사용했습니다.

새 `intel-hybrid-auto` 및 검증된 Hybrid에서의 `auto`는 다음처럼 동작합니다.

```text
usable logical CPUs = online ∩ process allowed ∩ optional --cpus
Decode / --threads = available physical P-core count
Prefill / --threads-batch = usable logical CPU count // 2
affinity = all P representatives + required additional physical E cores
HTTP / Parallel = 8 / 8 (유지)
```

| 합성 topology | 논리 CPU | Decode | Prefill |
| --- | ---: | ---: | ---: |
| 4P+8E | 16 | 4 | 8 |
| 6P+8E | 20 | 6 | 10 |
| 8P+8E | 24 | 8 | 12 |
| 8P+16E | 32 | 8 | 16 |

실제 i5-1240P 결과는 4/8, affinity `0,2,4,6,8,9,10,11`입니다. 이 번호는 탐지 결과이며 하드코딩하지 않았습니다.
partial SMT/cpuset에서도 물리 코어 중복·부족, unknown type, quota/mask/policy 불일치를 fail-closed로 처리합니다.
AMD auto 및 `amd-5-6`, 일반 Intel fallback, 명시적 `intel-4-8`·`intel-fixed6`는 유지합니다.
기존 Hybrid auto의 5/6 동작은 `intel-fixed6`를 명시하여 선택할 수 있습니다.
자동화는 기본 구성 규칙이며 성능 최적값 보장이 아닙니다.

## Intel 4/8 커널 실험 — 성능 우위 미달

3 blocks × ambient/cpu25 × Linux/Neutral/Prefill-Pcore = **18 visits / 36 measured cohorts**,
각 8 concurrent requests 또는 singleton, 요청당 64 tokens입니다. 동일 runtime·모델·CPU set·userspace profile로 비교했습니다.
Raw 결과 AUDITED, 18/18 visits 재감사 PASS입니다.

| 조건 | Linux tok/s | Neutral tok/s | Pcore tok/s | N/L paired | P/L paired | P/N paired |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ambient-eight | 32.32 | 30.21 | 29.53 | -5.30% | -7.07% | -2.53% |
| ambient-single | 20.30 | 18.26 | 16.16 | -10.00% | -20.52% | -11.58% |
| cpu25-eight | 27.80 | 27.57 | 24.50 | -0.23% | -11.92% | -10.91% |
| cpu25-single | 19.79 | 16.34 | 14.80 | -17.43% | -25.16% | -9.54% |

처리량은 산술평균, 변화율은 블록별 비율을 계산한 뒤 평균한 값입니다. **두 커널 arm은 네 조건 모두 Linux보다 평균적으로 느렸습니다.**
Prefill-Pcore는 실제 attempts 406,954 / hits 258,365가 관측됐지만 성능 우위로 이어지지 않았습니다.
이는 6개 Pcore visits의 warmup·측정 및 사이 구간을 포함한 카운터입니다.

기존 Intel 5/6의 36회 실험과는 governor(performance→powersave), cpuinfo_max_freq 기록,
fixed6→phase-fixed, CPU 수와 P/E 비율, 표본 수가 다릅니다. 새 절대 tok/s 증가를 4/8 자원 변경의 인과적 효과로 단정하지 않습니다.
AMD Pcore는 P 대표가 없는 Neutral fallback(attempts=hits=0)이었으므로 P placement 성공 근거가 아닙니다.

## Intel Linux-only B0/I Runtime 탐색

커널 실험과 분리된 12 visits, 3 blocks/조건, 8요청×128 tokens입니다. 모두 SCHED_OTHER입니다.
B0는 `7a2db1a0cf38e5f4eb278a58c3903d295258d0ea`, I는 위 Intel 측정 commit입니다.

| 부하 | B0 mean tok/s | I mean tok/s | Paired I/B0 | 중앙값 | 승/무/패 |
| --- | ---: | ---: | ---: | ---: | ---: |
| ambient | 36.299 | 39.051 | +8.31% | +2.14% | 2/0/1 |
| cpu25 | 34.350 | 37.710 | +9.77% | +5.23% | 3/0/0 |

모든 warmup/measured 및 paired token IDs/count 검증은 PASS입니다. 하지만 n=3의 변동이 크므로 확증 우위를 주장하지 않습니다.
정확한 역사 A는 NOT_AVAILABLE입니다. `unified-conservative / phase-fixed / roles / state` 대체 profile과
heldout-1/2를 사용했으므로 AMD pressure profile의 재현 또는 전체 통합 기능의 독립 기여로 해석하지 않습니다.

## 테스트·미해결 문제·후속 연구

- canonical OpenMP build/reuse, `make -j2`, `make check` 검증. make check의 기존 dependency skip 2개는 별도 기록합니다.
- topology/serving/integration/portable model-free **101 tests**, attribution pair-audit 테스트 및 raw 36/18/12 visits 검증
- 기존 실험 1,456개 파일 보존. 모델·build·raw responses·PID/TID 로그·인증 정보는 새 commit에 포함하지 않습니다.
- 온도/실제 주파수 time series, TTFT/TPOT, Lite P/E CPU time은 NOT_AVAILABLE입니다. 전역 BPF link 목록은 비특권 조회 제한으로 미확인입니다.
- 다음 연구는 Minimal Neutral과 Integration Neutral 비교, DSQ/CPU selection·phase synchronization·migration의 controlled ablation입니다.
  이번 변경에는 Minimal Neutral 구현이나 기존 최적화 제거가 없습니다.

## 실행 및 재현

아래 명령은 **현재 feature checkout의 코드**를 직접 사용합니다. 일반 사용자 계정, Ubuntu x86-64,
Git/Python3.10+/CMake/GCC/G++/Make와 OpenSSL 개발 헤더 및 AVX2/FMA/F16C/SSE4.2가 필요합니다.
기존 원본 README의 curl/updater는 원본 codinghuman0 저장소를 대상으로 하는 과거 사용법이므로 이 배포본은 다음 직접 wrapper 경로를 사용합니다.

```bash
git clone --branch feature/intel-hybrid-auto https://github.com/euichan0418/llama-scheduler-integration.git
cd llama-scheduler-integration

bash new-a-workspace/scripts/integration_v2.sh build \
  --build-dir new-a-workspace/state/integration-v2/builds/intel-auto-openmp \
  --backend openmp --markers state-only --jobs 2

bash new-a-workspace/scripts/integration_v2.sh doctor \
  --build-dir new-a-workspace/state/integration-v2/builds/intel-auto-openmp \
  --resources auto --profile unified-conservative --pool roles --transport state

python3 -B new-a-workspace/tools/integration_v2/runtime.py test
python3 -B -m unittest discover -s new-a-workspace/experiments/intel-4-8-validation-v1 -p 'test_*.py'
python3 -B new-a-workspace/experiments/intel-4-8-validation-v1/report.py
```

Build 경로가 이미 있으면 검증 후 `--reuse`를 사용합니다. 실제 모델은 별도로 준비해야 하며 모델 파일은 배포하지 않습니다.
서버 기능 검증 명령은 [자동 profile 안내](new-a-workspace/docs/INTEL_HYBRID_AUTO.ko.md)를 따릅니다.
커널 실험은 sched_ext/BTF·동일 kernel headers와 clang/bpftool/libbpf/libelf/zlib가 필요하며,
[AGENTS.md](AGENTS.md)의 **수동 kernel-load checkpoint**를 반드시 따릅니다. 이번 업로드 준비에서는 추론·커널 로드를 하지 않았습니다.

raw evidence는 `new-a-workspace/state/integration-v2/`의 캠페인별 경로에 로컬 보존되어 있습니다.
새 clone에는 raw가 없으므로 결과 재감사를 새로 실행했다고 주장할 수 없습니다. 작은
[published-summary.json](new-a-workspace/experiments/intel-4-8-validation-v1/published-summary.json)에
숫자·model/build/object identity와 raw 결과 해시·로컬 경로를 기록했습니다.
과거 성능 캠페인을 재실행하려면 해당 sealed B0/I build와 frozen source/fixtures가 별도로 필요합니다.

---

## 원본 README 보존

아래는 원본 프로젝트와 초기 Base Project의 사용법·이력입니다. 현재 Intel 결과와 새 독립 저장소 사용법은 위 안내를 우선합니다.

# llama-scheduler

## Intel·AMD CPU 실험

Ubuntu x86-64 일반 계정에서 원본 모델을 `~/projects/model.gguf`에 둡니다. 아래 명령은 `integration-v2`를 처음에는 얕게 클론하고 기존 `~/projects/llama-scheduler` 또는 `~/projects/llama-scheduler-integration-v2`가 있으면 그 폴더에서 업데이트합니다. 변경이 있거나 커밋 이력이 갈라진 체크아웃은 경로와 함께 알려줍니다.

```bash
runner=$(mktemp) &&
curl -fsSL https://raw.githubusercontent.com/codinghuman0/llama-scheduler/integration-v2/scripts/run-cpu-experiment.sh -o "$runner" &&
bash "$runner" smoke
```

| 모드 | 측정 또는 검증 |
|---|---|
| `smoke` (기본) | 서로 다른 8개 요청을 두 세트로 실행하고 단일 요청도 검사합니다. 입력마다 새 서버를 시작해 측정 tok/s와 결과 경로를 출력합니다. |
| `m4` | native 백엔드로 Decode 4개와 긴 Prefill 1개를 겹쳐 cap128/head64 처리와 출력 토큰을 비교합니다. 허용된 물리 코어 6개가 필요합니다. |
| `prefill-linux` | 기본 Linux 정책에서 짧은 단일·다중 요청과 phase 전송을 확인합니다. |
| `prepare` | 호스트 커널용 BPF를 일반 계정으로 빌드하고 두 정책의 체크포인트를 생성합니다. |
| `scx` | FULL 계측으로 선택된 서버의 neutral/prefill-pcore 배치와 생성 토큰을 비교합니다. 화면에 출력된 각 loader 명령을 다른 터미널에서 실행합니다. |
| `placement` | 평상시·cpu25 각각 6블록, 세 정책 총 36회 실행 후 블록별 생성 처리율과 95% 구간을 계산합니다. sudo 인증이 가능한 일반 터미널에서 실행합니다. |

다시 실행할 때는 클론 안에서 `bash scripts/run-cpu-experiment.sh 모드`를 사용합니다. 모델 경로는 두 번째 인자, 기존 다른 경로의 저장소는 `NEWA_CHECKOUT`으로 지정할 수 있습니다. 결과·빌드·로그는 `new-a-workspace/state/integration-v2/`에 보관합니다. `smoke`, `prefill-linux`, `prepare`, `scx`, `placement`는 같은 OpenMP 런타임을 검증해 재사용하고 `m4`에는 별도의 native 빌드를 사용합니다.

기본 실험에는 Git, Python 3.10 이상, CMake, GCC/G++, Make, util-linux 및 OpenSSL 개발 헤더가 필요합니다. CPU의 AVX2/FMA/F16C/SSE4.2, cpuset과 할당량에서 실제 사용 가능한 코어를 확인합니다. i5-1240P 형상의 P/E와 동종 Ryzen을 지원합니다. `prepare`, `scx`, `placement`에는 sched_ext/BTF 지원 커널과 clang BPF, bpftool, libbpf·libelf·zlib 개발 파일도 필요합니다. 커널 모드에서 제어용 CPU는 서버 범위 밖에 둡니다.

온도 센서와 고정 디스크·RAM 여유량을 검사하지 않습니다. 데스크톱에 AC 정보가 없어도 공용 실험은 진행합니다. 파일 쓰기·할당·권한 오류는 실제로 발생한 단계에서 한국어로 안내하며 외부 도구의 원문은 로그에 보관합니다. [팀원 실행 안내](new-a-workspace/experiments/team-integration-v2/INTEL_HANDOFF.md) · [AMD 런타임 측정](new-a-workspace/experiments/amd-published-direct-v1/result-summary.md) · [AMD 커널 배치 측정](new-a-workspace/experiments/amd-prefill-placement-ac-v1/result-summary.md)

Ryzen 5 5500U에서 이 스크립트로 반복한 36회 스케줄러 비교와 별도 `m4` 지연시간 측정을 확인할 수 있습니다. [AMD 실측 보고서](new-a-workspace/experiments/amd-prefill-placement-ac-v1/portable-amd-recheck.md)

## Historical Base Project

CPU-only llama.cpp semantic phase-aware `sched_ext` Base Project

## 1. 프로젝트 소개

`llama-scheduler`는 Linux `sched_ext`를 이용해 CPU-only LLM scheduling을 연구하기 위한 공통 Base Project다. 수정된 semantic `llama-server`가 inference 중의 `PREFILL`, `DECODE`, `MIXED`, `UNKNOWN` phase를 제공하고, PID-specific `uprobe`가 이 정보를 eBPF의 TGID별 phase state로 전달한다. `sched_ext` callback에서는 선택된 `llama-server` worker가 실제로 실행될 때의 phase를 관측할 수 있다.

```text
modified llama-server
        |
        | semantic phase marker
        v
      uprobe
        |
        v
 BPF phase state
        |
        v
 sched_ext callbacks
```

현재 scheduler는 phase를 관측하고 계측할 뿐, CPU 선택, DSQ, queue order, vtime, slice 같은 scheduling 결정에는 phase를 사용하지 않는 neutral baseline이다. 따라서 성능을 개선하는 scheduling policy가 구현되었다거나 성능 향상이 입증되었다고 보지 않는다. 이 저장소는 팀원이 동일한 semantic phase 입력과 selected-child isolation 위에서 독립적인 policy 실험을 시작하기 위한 기반이다.

## 2. 현재 상태

| 항목 | 상태 |
|---|---|
| Semantic PREFILL/DECODE detection | 완료 |
| PID-specific uprobe integration | 완료 |
| sched_ext phase observation | 완료 |
| selected-child isolation | 완료 |
| reproducible setup/validation | 완료 |
| phase-aware scheduling policy | 미구현 |
| load-aware scheduling policy | 미구현 |
| performance improvement evaluation | 미수행 |

즉, `phase-aware observability`는 구현되어 있지만 `phase-aware scheduling policy`는 아직 구현되어 있지 않다.

## 3. Codex에 전달할 프로젝트 설명

새 Codex 세션에는 아래 내용을 그대로 전달할 수 있다.

```text
이 저장소는 CPU-only llama.cpp inference를 위한 Linux sched_ext scheduler 연구의 Base Project다.

modified llama-server가 semantic PREFILL/DECODE/MIXED/UNKNOWN phase를 제공하고,
PID-specific uprobe를 통해 eBPF의 TGID별 phase state로 전달된다.

sched_ext callback에서는 실제 selected llama-server worker의 phase를 관측할 수 있다.
현재 scheduling policy 자체는 phase 정보를 scheduling 결정에 사용하지 않는 neutral baseline이다.

이 저장소를 수정할 때:
- semantic phase input을 유지할 것
- selected-child isolation을 유지할 것
- llama-server workload는 normal user로 실행할 것
- privileged loader만 root로 실행할 것
- 한 번에 하나의 scheduling dimension만 변경할 것
- baseline validation을 깨뜨리지 말 것
- 성능 향상은 반복 실험 전에는 주장하지 말 것
- 실험 변경은 가급적 experiment/<name> 브랜치에서 진행할 것
```

## 4. 빠른 설치

지원 경로는 `sched_ext`, kernel BTF, 실행 중인 kernel과 일치하는 headers를 갖춘 Ubuntu x86-64 환경이다.

```bash
git clone https://github.com/codinghuman0/llama-scheduler.git
cd llama-scheduler

./scripts/bootstrap_ubuntu.sh --install-deps
```

bootstrap은 환경과 kernel capability를 검사하고, [config/versions.env](config/versions.env)에 고정된 semantic llama.cpp fork를 `.deps/llama.cpp-semantic`에 받아 CPU-only semantic server를 빌드한다. 이어서 scheduler와 BPF 구성 요소를 빌드하고 unprivileged tests를 실행한다.

현재 고정된 semantic revision은 `5219055a578fd741e029e81fefef6f3a5695086d`다. bootstrap은 kernel을 변경하거나 scheduler를 load하지 않으며 GPU dependency와 model도 설치하지 않는다. 시스템 dependency가 이미 준비되어 있다면 `--install-deps` 없이 실행할 수 있다.

## 5. Phase 연결 검증

호환되는 CPU-runnable GGUF model을 준비한 뒤 normal user shell에서 실행한다.

```bash
./scripts/validate_phase.sh \
    --model /path/to/model.gguf
```

이 검증은 semantic `llama-server -> uprobe -> BPF phase state -> sched_ext callback` 경로와 selected-child isolation을 한 번의 controlled inference로 확인한다. 내부적으로 `llama_scx_simple` loader만 `sudo`를 사용하며, `llama_scx_child`와 `llama-server`는 계속 normal-user process로 실행된다.

성공한 실행의 마지막에는 다음 결과와 run별 evidence directory가 출력된다.

```text
semantic_acceptance=PASS
result_dir=/absolute/path/to/result
```

GGUF model은 이 저장소에 포함되지 않으며 validation script가 자동으로 다운로드하지도 않는다.

## 6. 실험 시작

먼저 위 validation이 통과하는지 확인한 뒤 별도 브랜치를 만든다.

```bash
git checkout -b experiment/<name>
```

초기에는 `CPU selection`, `SMT avoidance`, `migration policy`, `DSQ policy`, `phase-dependent slice`, `load-aware scheduling` 중 하나처럼 한 번에 하나의 scheduling dimension만 변경한다. baseline validation과 semantic phase 입력을 유지하고, 반복 실험 전에는 성능 향상을 주장하지 않는다. 실험 원칙과 기록 항목은 [docs/EXPERIMENT_GUIDE.md](docs/EXPERIMENT_GUIDE.md)를 참고한다.
